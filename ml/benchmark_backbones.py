"""
RescueReady Studio v2.2 - 5-Backbone Vision Pareto Benchmark (Accuracy vs Browser ONNX Size)
Benchmarks 5 pretrained torchvision backbones on the exact same 5-Fold KFold split of all
9,912 real PetFinder Pawpularity photos using RTX 5070 (AMP fp16).

Backbones:
  1. mobilenet_v3_small  (576-d, lightweight browser baseline)
  2. mobilenet_v3_large  (960-d, midweight browser candidate)
  3. efficientnet_b0     (1280-d, classic CNN accuracy/size sweet spot)
  4. convnext_tiny       (768-d, modern ConvNet ceiling reference)
  5. swin_t              (768-d, Vision Transformer ceiling reference)

Saves full results to experiments/backbone_pareto.json (and prints structured log).
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from PIL import Image
from sklearn.linear_model import Ridge
from sklearn.metrics import brier_score_loss, mean_absolute_error, mean_squared_error, roc_auc_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

import torch
import torch.nn as nn
import torchvision.models as models

from train_rescueready import PAWPULARITY_FLAGS, export_mobilenetv3_onnx, make_logistic_regression, resolve_dataset_paths

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def make_backbone(name: str) -> Tuple[nn.Module, int, int]:
    """Returns (cpu_encoder_returning_flat_vec, emb_dim, batch_size)."""
    if name == "mobilenet_v3_small":
        m = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
        return nn.Sequential(m.features, m.avgpool, nn.Flatten()), 576, 256
    if name == "mobilenet_v3_large":
        m = models.mobilenet_v3_large(weights=models.MobileNet_V3_Large_Weights.DEFAULT)
        return nn.Sequential(m.features, m.avgpool, nn.Flatten()), 960, 192
    if name == "efficientnet_b0":
        m = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.DEFAULT)
        return nn.Sequential(m.features, m.avgpool, nn.Flatten()), 1280, 160
    if name == "convnext_tiny":
        m = models.convnext_tiny(weights=models.ConvNeXt_Tiny_Weights.DEFAULT)
        return nn.Sequential(m.features, m.avgpool, nn.Flatten()), 768, 96
    if name == "swin_t":
        m = models.swin_t(weights=models.Swin_T_Weights.DEFAULT)
        # Keep everything up to flattened pooled representation (exclude classification head)
        m.head = nn.Identity()
        return m, 768, 96
    raise ValueError(f"Unknown backbone: {name}")


def preload_images(img_paths, size=224) -> np.ndarray:
    t0 = time.perf_counter()
    arr = np.empty((len(img_paths), size, size, 3), dtype=np.uint8)
    for i, p in enumerate(img_paths):
        with Image.open(p) as im:
            arr[i] = np.asarray(im.convert("RGB").resize((size, size), Image.Resampling.BILINEAR), dtype=np.uint8)
    print(f"[pareto] Preloaded {len(img_paths)} images in {time.perf_counter()-t0:.1f}s", flush=True)
    return arr


def extract_features(encoder: nn.Module, imgs_nhwc: np.ndarray, device: torch.device, batch_size: int) -> Tuple[np.ndarray, float]:
    encoder = encoder.to(device).eval()
    mean_t = torch.tensor(IMAGENET_MEAN, device=device).view(1, 3, 1, 1)
    std_t = torch.tensor(IMAGENET_STD, device=device).view(1, 3, 1, 1)
    t0 = time.perf_counter()
    out = []
    with torch.no_grad():
        for start in range(0, len(imgs_nhwc), batch_size):
            x = torch.from_numpy(imgs_nhwc[start : start + batch_size]).to(device, non_blocking=True)
            x = x.permute(0, 3, 1, 2).float().div_(255.0)
            x = (x - mean_t) / std_t
            with torch.amp.autocast("cuda", enabled=device.type == "cuda"):
                f = encoder(x)
            out.append(f.float().cpu().numpy())
    elapsed = time.perf_counter() - t0
    return np.vstack(out).astype(np.float32), elapsed


def eval_backbone(paw_df: pd.DataFrame, emb: np.ndarray) -> Dict:
    y = paw_df["Pawpularity"].values.astype(np.float32)
    kf = KFold(n_splits=5, shuffle=True, random_state=42)

    # Tune Ridge alpha cleanly via 5-fold CV
    best_alpha = 500.0
    best_rmse = 1e9
    best_oof = None
    for alpha in (200.0, 500.0, 1500.0, 3000.0, 6000.0):
        oof = np.zeros_like(y)
        for tr, va in kf.split(emb):
            sc = StandardScaler().fit(emb[tr])
            reg = Ridge(alpha=alpha).fit(sc.transform(emb[tr]), y[tr])
            oof[va] = np.clip(reg.predict(sc.transform(emb[va])), 1.0, 100.0)
        rmse = float(np.sqrt(mean_squared_error(y, oof)))
        if rmse < best_rmse:
            best_rmse = rmse
            best_alpha = alpha
            best_oof = oof

    mae = float(mean_absolute_error(y, best_oof))
    corr = float(np.corrcoef(y, best_oof)[0, 1])

    aucs = []
    flag_map = {}
    for flag in PAWPULARITY_FLAGS:
        yf = paw_df[flag].values.astype(int)
        oof_p = np.zeros(len(yf), dtype=np.float32)
        for tr, va in kf.split(emb):
            sc = StandardScaler().fit(emb[tr])
            clf = make_logistic_regression(0.25, max_iter=350).fit(sc.transform(emb[tr]), yf[tr])
            oof_p[va] = clf.predict_proba(sc.transform(emb[va]))[:, 1]
        auc = float(roc_auc_score(yf, oof_p))
        aucs.append(auc)
        flag_map[flag] = round(auc, 4)

    return {
        "best_ridge_alpha": best_alpha,
        "ridge_rmse": round(best_rmse, 3),
        "ridge_mae": round(mae, 3),
        "pearson_r": round(corr, 4),
        "mean_flag_roc_auc": round(float(np.mean(aucs)), 4),
        "flag_aucs": flag_map,
    }


def measure_onnx_sizes(name: str, encoder: nn.Module) -> Dict:
    """Exports single-file FP32 ONNX to temp dir and measures exact FP32 + FP16-approx + INT8 size."""
    import onnx
    import torch

    with tempfile.TemporaryDirectory() as td:
        fp32_path = Path(td) / f"{name}.onnx"
        sidecar = Path(str(fp32_path) + ".data")
        dummy = torch.randn(1, 3, 224, 224, dtype=torch.float32)
        encoder = encoder.cpu().eval()
        try:
            torch.onnx.export(
                encoder,
                dummy,
                str(fp32_path),
                input_names=["image"],
                output_names=["embedding"],
                dynamic_axes={"image": {0: "batch"}, "embedding": {0: "batch"}},
                opset_version=17,
                dynamo=False,
            )
        except Exception as exc:
            return {"fp32_mb": None, "int8_mb": None, "export_note": str(exc)[:180]}
        if sidecar.exists():
            m = onnx.load(str(fp32_path), load_external_data=True)
            onnx.save_model(m, str(fp32_path), save_as_external_data=False)
            sidecar.unlink()
        fp32_mb = round(fp32_path.stat().st_size / (1024 * 1024), 2)
        int8_mb = None
        try:
            from onnxruntime.quantization import QuantType, quantize_dynamic

            qpath = Path(td) / f"{name}_int8.onnx"
            quantize_dynamic(str(fp32_path), str(qpath), weight_type=QuantType.QUInt8)
            int8_mb = round(qpath.stat().st_size / (1024 * 1024), 2)
        except Exception:
            pass
        return {"fp32_mb": fp32_mb, "int8_mb": int8_mb}


def main():
    root = Path(__file__).resolve().parent.parent
    data_dir = root / "data"
    exp_dir = root / "experiments"
    exp_dir.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    paw_csv, paw_img_dir, _ = resolve_dataset_paths(data_dir)
    paw_df = pd.read_csv(paw_csv)
    paw_paths = [paw_img_dir / f"{pid}.jpg" for pid in paw_df["Id"].values]
    imgs_nhwc = preload_images(paw_paths, size=224)

    backbones = ["mobilenet_v3_small", "mobilenet_v3_large", "efficientnet_b0", "convnext_tiny", "swin_t"]
    results = []
    for name in backbones:
        print(f"\n[pareto] === {name} ===", flush=True)
        try:
            encoder, dim, bsz = make_backbone(name)
            params_m = sum(p.numel() for p in encoder.parameters()) / 1e6
            if name == "mobilenet_v3_small" and (data_dir / "paw_frozen_emb.npy").exists():
                emb = np.load(data_dir / "paw_frozen_emb.npy")
                ext_s = 0.0
                print(f"[pareto] Reused cached embeddings for {name}", flush=True)
            else:
                emb, ext_s = extract_features(encoder, imgs_nhwc, device, batch_size=bsz)
            metrics = eval_backbone(paw_df, emb)
            sizes = measure_onnx_sizes(name, encoder)
            row = {
                "backbone": name,
                "params_m": round(params_m, 2),
                "embedding_dim": dim,
                "extract_seconds_rtx5070": round(ext_s, 1),
                **sizes,
                **metrics,
            }
            results.append(row)
            print(
                f"[pareto][{name}] params={row['params_m']}M | fp32={row['fp32_mb']}MB | int8={row['int8_mb']}MB | "
                f"RMSE={row['ridge_rmse']} (alpha={row['best_ridge_alpha']}) | r={row['pearson_r']} | mean_auc={row['mean_flag_roc_auc']}",
                flush=True,
            )
            del encoder
            if device.type == "cuda":
                torch.cuda.empty_cache()
        except Exception as exc:
            print(f"[pareto][{name}] SKIPPED due to error: {exc}", flush=True)
            results.append({"backbone": name, "error": str(exc)})

    out_path = exp_dir / "backbone_pareto.json"
    out_path.write_text(
        json.dumps(
            {
                "dataset": "PetFinder Pawpularity (n=9,912)",
                "cv_scheme": "5-Fold KFold (Ridge alpha tuned in {200,500,1500,3000,6000} + 12 Logistic heads)",
                "results": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n[pareto] Saved {out_path}", flush=True)


if __name__ == "__main__":
    main()
