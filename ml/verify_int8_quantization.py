"""
RescueReady Studio v3 - Rigorous FP32 vs Dynamic INT8 ONNX Verification
Quantizes web/models/mobilenetv3_embed.onnx -> web/models/mobilenetv3_embed_int8.onnx
and evaluates exact embedding parity, Pawpularity score parity, 12-flag ROC-AUC,
batch Top-1 cover agreement (100x 5-photo batches), and CPU inference latency
on 500 deterministic real PetFinder Pawpularity images.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
from onnxruntime.quantization import QuantType, quantize_dynamic
from PIL import Image
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "web" / "models"
FP32_PATH = MODELS_DIR / "mobilenetv3_embed.onnx"
INT8_PATH = MODELS_DIR / "mobilenetv3_embed_int8.onnx"
HEADS_PATH = MODELS_DIR / "pawpularity_heads.json"
PAW_DIR = ROOT / "data" / "petfinder-pawpularity-score"
OUT_JSON = ROOT / "experiments" / "int8_verification.json"

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-x))


def load_batch(ids: list[str], img_dir: Path, size: int = 224) -> np.ndarray:
    arr = np.empty((len(ids), 3, size, size), dtype=np.float32)
    for i, img_id in enumerate(ids):
        p = img_dir / f"{img_id}.jpg"
        with Image.open(p) as im:
            rgb = np.asarray(im.convert("RGB").resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
        arr[i] = np.transpose(rgb, (2, 0, 1))
    return (arr - IMAGENET_MEAN) / IMAGENET_STD


def run_encoder(sess: ort.InferenceSession, x_all: np.ndarray, batch_size: int = 25) -> np.ndarray:
    inp_name = sess.get_inputs()[0].name
    outs = []
    for start in range(0, len(x_all), batch_size):
        xb = x_all[start : start + batch_size]
        outs.append(sess.run(None, {inp_name: xb})[0])
    return np.vstack(outs).astype(np.float32)


def measure_latency_ms(sess: ort.InferenceSession, sample_x: np.ndarray, runs: int = 50) -> float:
    inp_name = sess.get_inputs()[0].name
    for _ in range(5):
        sess.run(None, {inp_name: sample_x})
    t0 = time.perf_counter()
    for _ in range(runs):
        sess.run(None, {inp_name: sample_x})
    return (time.perf_counter() - t0) * 1000.0 / runs


def apply_heads(embs: np.ndarray, heads: dict) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    mean = np.asarray(heads["scaler_mean"], dtype=np.float32)
    scale = np.asarray(heads["scaler_scale"], dtype=np.float32)
    xs = (embs - mean) / np.where(scale == 0, 1.0, scale)

    ridge = heads["pawpularity_ridge"]
    w = np.asarray(ridge["coef"], dtype=np.float32)
    b = float(ridge["intercept"])
    scores = np.clip(xs @ w + b, 1.0, 100.0)

    probs = {}
    for flag, h in heads["composition_heads"].items():
        fw = np.asarray(h["coef"], dtype=np.float32)
        fb = float(h["intercept"])
        probs[flag] = sigmoid(xs @ fw + fb)
    return scores, probs


def main():
    assert FP32_PATH.exists(), f"Missing FP32 model: {FP32_PATH}"
    assert HEADS_PATH.exists(), f"Missing heads JSON: {HEADS_PATH}"
    assert (PAW_DIR / "train.csv").exists(), f"Missing Pawpularity train.csv: {PAW_DIR}"

    print("[int8] Quantizing MobileNetV3-Small FP32 -> dynamic QUInt8...")
    if INT8_PATH.exists():
        INT8_PATH.unlink()
    quantize_dynamic(
        model_input=str(FP32_PATH),
        model_output=str(INT8_PATH),
        weight_type=QuantType.QUInt8,
    )

    fp32_mb = FP32_PATH.stat().st_size / (1024 * 1024)
    int8_mb = INT8_PATH.stat().st_size / (1024 * 1024)
    size_reduction_pct = (1.0 - int8_mb / fp32_mb) * 100.0

    df = pd.read_csv(PAW_DIR / "train.csv")
    sample_df = df.sample(n=500, random_state=42).reset_index(drop=True)
    x_all = load_batch(sample_df["Id"].tolist(), PAW_DIR / "train")
    heads = json.loads(HEADS_PATH.read_text(encoding="utf-8"))

    sess_opts = ort.SessionOptions()
    sess_opts.intra_op_num_threads = 1
    sess_opts.inter_op_num_threads = 1
    fp32_sess = ort.InferenceSession(str(FP32_PATH), sess_options=sess_opts, providers=["CPUExecutionProvider"])
    int8_sess = ort.InferenceSession(str(INT8_PATH), sess_options=sess_opts, providers=["CPUExecutionProvider"])

    print("[int8] Running FP32 vs INT8 on 500 real Pawpularity photos...")
    fp32_emb = run_encoder(fp32_sess, x_all)
    int8_emb = run_encoder(int8_sess, x_all)

    # Cosine similarity
    num = np.sum(fp32_emb * int8_emb, axis=1)
    den = np.linalg.norm(fp32_emb, axis=1) * np.linalg.norm(int8_emb, axis=1)
    cos = num / np.clip(den, 1e-12, None)

    fp32_scores, fp32_probs = apply_heads(fp32_emb, heads)
    int8_scores, int8_probs = apply_heads(int8_emb, heads)
    y_true = sample_df["Pawpularity"].values.astype(np.float32)

    score_mae = float(mean_absolute_error(fp32_scores, int8_scores))
    score_max_abs = float(np.max(np.abs(fp32_scores - int8_scores)))
    pearson_r = float(np.corrcoef(fp32_scores, int8_scores)[0, 1])
    spearman_rho = float(spearmanr(fp32_scores, int8_scores).statistic)
    fp32_rmse = float(np.sqrt(mean_squared_error(y_true, fp32_scores)))
    int8_rmse = float(np.sqrt(mean_squared_error(y_true, int8_scores)))
    rmse_delta = float(int8_rmse - fp32_rmse)

    # 12-flag ROC-AUC (only flags with both classes present in the 500-photo slice)
    fp32_aucs, int8_aucs, per_flag = [], [], {}
    for flag in heads["composition_heads"].keys():
        yf = sample_df[flag].values.astype(int)
        if len(np.unique(yf)) < 2:
            continue
        a_f = float(roc_auc_score(yf, fp32_probs[flag]))
        a_i = float(roc_auc_score(yf, int8_probs[flag]))
        fp32_aucs.append(a_f)
        int8_aucs.append(a_i)
        per_flag[flag] = {"fp32_auc": round(a_f, 4), "int8_auc": round(a_i, 4), "delta": round(a_i - a_f, 4)}

    fp32_flag_auc = float(np.mean(fp32_aucs))
    int8_flag_auc = float(np.mean(int8_aucs))
    flag_auc_delta = float(int8_flag_auc - fp32_flag_auc)

    # 100 synthetic 5-photo batches: Top-1 cover agreement + mean Spearman rank correlation
    top1_agree = 0
    batch_rhos = []
    for bi in range(100):
        sl = slice(bi * 5, (bi + 1) * 5)
        f_b = fp32_scores[sl]
        i_b = int8_scores[sl]
        if int(np.argmax(f_b)) == int(np.argmax(i_b)):
            top1_agree += 1
        rho_b = spearmanr(f_b, i_b).statistic
        if np.isfinite(rho_b):
            batch_rhos.append(float(rho_b))
    top1_agreement = top1_agree / 100.0
    mean_batch_rho = float(np.mean(batch_rhos)) if batch_rhos else 0.0

    # Latency (single image, single-thread CPU, 50 runs)
    sample_x = x_all[:1]
    fp32_ms = measure_latency_ms(fp32_sess, sample_x, runs=50)
    int8_ms = measure_latency_ms(int8_sess, sample_x, runs=50)

    passed_gate = bool(
        spearman_rho >= 0.96
        and abs(rmse_delta) <= 0.35
        and flag_auc_delta >= -0.015
        and top1_agreement >= 0.85
    )
    recommended = "int8" if passed_gate else "fp32"

    report = {
        "n_images": 500,
        "seed": 42,
        "quant_method": "onnxruntime.quantization.quantize_dynamic(QUInt8)",
        "fp32_mb": round(fp32_mb, 3),
        "int8_mb": round(int8_mb, 3),
        "size_reduction_pct": round(size_reduction_pct, 2),
        "embedding_cosine_mean": round(float(np.mean(cos)), 5),
        "embedding_cosine_min": round(float(np.min(cos)), 5),
        "score_mae": round(score_mae, 4),
        "score_max_abs_diff": round(score_max_abs, 4),
        "score_pearson_r": round(pearson_r, 5),
        "score_spearman_rho": round(spearman_rho, 5),
        "fp32_rmse_sample500": round(fp32_rmse, 4),
        "int8_rmse_sample500": round(int8_rmse, 4),
        "rmse_delta": round(rmse_delta, 4),
        "n_eval_flags": len(fp32_aucs),
        "fp32_flag_mean_auc": round(fp32_flag_auc, 4),
        "int8_flag_mean_auc": round(int8_flag_auc, 4),
        "flag_auc_delta": round(flag_auc_delta, 4),
        "batch_count": 100,
        "batch_size": 5,
        "top1_cover_agreement": round(top1_agreement, 4),
        "mean_batch_spearman": round(mean_batch_rho, 4),
        "fp32_cpu_ms_1thread": round(fp32_ms, 2),
        "int8_cpu_ms_1thread": round(int8_ms, 2),
        "gate_thresholds": {
            "spearman_rho_min": 0.96,
            "abs_rmse_delta_max": 0.35,
            "flag_auc_delta_min": -0.015,
            "top1_cover_agreement_min": 0.85,
        },
        "passed_gate": passed_gate,
        "recommended_live_variant": recommended,
        "per_flag_auc": per_flag,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not passed_gate and INT8_PATH.exists():
        print("[int8] Gate FAILED -> removing unused INT8 artifact from web/models/")
        INT8_PATH.unlink()

    print(json.dumps({k: v for k, v in report.items() if k != "per_flag_auc"}, indent=2))


if __name__ == "__main__":
    main()
