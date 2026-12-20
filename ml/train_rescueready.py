"""
RescueReady Studio - Core Training, Validation & Browser ONNX Export Pipeline
Kaggle Competition: PetFinder.my - AI Fur Good ($50,000 USD, Target: Budget Deployment + Main Track)

Supports two modes:
  1. Real Kaggle starter datasets:
       python ml/train_rescueready.py --data-dir ./data --export-dir ./web/models
  2. End-to-end synthetic smoke test (validates full training, CV, error analysis & ONNX export):
       python ml/train_rescueready.py --synthetic-smoke --export-dir ./web/models

License target (for winning submission): MIT / Apache-2.0.
Zero live PetFinder.my scraping. Zero paid LLM API dependencies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    cohen_kappa_score,
    mean_absolute_error,
    mean_squared_error,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold, KFold
from sklearn.preprocessing import OneHotEncoder, StandardScaler

PAWPULARITY_FLAGS = [
    "Subject Focus",
    "Eyes",
    "Face",
    "Near",
    "Action",
    "Accessory",
    "Group",
    "Collage",
    "Human",
    "Occlusion",
    "Info",
    "Blur",
]

FLAG_TIPS = {
    "Subject Focus": "Keep one pet clearly centered so adopters spot them instantly.",
    "Eyes": "Show sharp, well-lit eye contact at the pet's eye level.",
    "Face": "Frame the full face clearly without extreme shadows or side angles.",
    "Near": "Move closer so the pet fills 40% to 70% of the frame.",
    "Action": "Candid movement or playful posture works well when not blurry.",
    "Accessory": "A clean bandana or collar adds personality without clutter.",
    "Group": "Use a solo hero photo first; save group shots for slide 2+.",
    "Collage": "Avoid collages on the main card; single crisp frames convert better.",
    "Human": "Keep hands or partial torsos out of the hero adoption photo.",
    "Occlusion": "Remove cage bars, leashes across the face, or foreground clutter.",
    "Info": "Keep text overlays off the raw photo; let the card frame carry details.",
    "Blur": "Stabilize your phone and shoot near soft window light to avoid blur.",
}

ADOPTION_CAT_COLS = ["Type", "Gender", "Color1", "Vaccinated", "Dewormed", "Sterilized", "Health"]
ADOPTION_NUM_COLS = ["Age", "Quantity", "Fee", "PhotoAmt", "VideoAmt"]


def build_synthetic_datasets(rng: np.random.Generator, n_photos: int = 240, n_pets: int = 320):
    """Generates deterministic synthetic tables matching PetFinder.my schemas for smoke tests."""
    emb = rng.normal(0, 0.35, size=(n_photos, 576)).astype(np.float32)
    true_w = rng.normal(0, 0.25, size=576).astype(np.float32)
    score = np.clip(45.0 + emb @ true_w * 28.0 + rng.normal(0, 9.0, size=n_photos), 1, 100)

    paw_dict = {"Id": [f"photo_{i:04d}" for i in range(n_photos)], "Pawpularity": score.round(2)}
    for j, flag in enumerate(PAWPULARITY_FLAGS):
        logits = emb[:, j * 4] * 1.4 - 0.4 + rng.normal(0, 0.5, size=n_photos)
        paw_dict[flag] = (logits > 0).astype(int)
    paw_df = pd.DataFrame(paw_dict)

    n_rescuers = 40
    rescuer_ids = [f"rescuer_{i % n_rescuers:02d}" for i in range(n_pets)]
    age = rng.integers(1, 120, size=n_pets)
    fee = rng.choice([0, 0, 50, 100, 200, 300], size=n_pets)
    photo_amt = rng.integers(1, 8, size=n_pets)
    desc_pool = [
        "Friendly vaccinated puppy loves children and playful walks",
        "Quiet senior cat prefers calm indoor home needs patience",
        "Healthy rescued tabby litter trained ready for adoption",
        "Shy mixed breed dog improving daily needs gentle foster",
        "Playful kitten vaccinated dewormed affectionate energetic",
        "Older gentle dog calm leash walker good apartment fit",
    ]
    descs = [desc_pool[int(i % len(desc_pool))] + f" item {i}" for i in range(n_pets)]
    speed_latent = (
        0.025 * age
        - 0.22 * photo_amt
        + 0.002 * fee
        + np.array([0.8 if "shy" in d or "senior" in d else -0.5 for d in descs])
        + rng.normal(0, 0.7, size=n_pets)
    )
    bins = np.quantile(speed_latent, [0.10, 0.30, 0.55, 0.78])
    adoption_speed = np.digitize(speed_latent, bins)

    adopt_df = pd.DataFrame(
        {
            "PetID": [f"pet_{i:04d}" for i in range(n_pets)],
            "RescuerID": rescuer_ids,
            "Type": rng.choice([1, 2], size=n_pets),
            "Age": age,
            "Gender": rng.choice([1, 2, 3], size=n_pets),
            "Color1": rng.choice([1, 2, 3, 4, 5], size=n_pets),
            "Vaccinated": rng.choice([1, 2, 3], size=n_pets),
            "Dewormed": rng.choice([1, 2, 3], size=n_pets),
            "Sterilized": rng.choice([1, 2, 3], size=n_pets),
            "Health": rng.choice([1, 2, 3], size=n_pets),
            "Quantity": rng.integers(1, 4, size=n_pets),
            "Fee": fee,
            "PhotoAmt": photo_amt,
            "VideoAmt": rng.choice([0, 0, 0, 1], size=n_pets),
            "Description": descs,
            "AdoptionSpeed": adoption_speed,
        }
    )
    return paw_df, emb, adopt_df


def make_logistic_regression(c_value: float, max_iter: int = 400) -> LogisticRegression:
    """Version-safe LogisticRegression constructor (sklearn 1.10 uses alpha = 1 / C)."""
    import inspect

    params = inspect.signature(LogisticRegression.__init__).parameters
    if "alpha" in params:
        return LogisticRegression(alpha=1.0 / c_value, max_iter=max_iter)
    return LogisticRegression(C=c_value, max_iter=max_iter)


def resolve_dataset_paths(data_dir: Path) -> Tuple[Path, Path, Path]:
    """Finds PetFinder Pawpularity & AdoptionPrediction files under flexible extracted layouts."""
    # Pawpularity train.csv
    paw_candidates = [
        data_dir / "petfinder-pawpularity-score" / "train.csv",
        data_dir / "pawpularity" / "train.csv",
    ]
    paw_csv = next((p for p in paw_candidates if p.exists()), None)
    if paw_csv is None:
        for p in sorted(data_dir.rglob("train.csv")):
            try:
                cols = set(pd.read_csv(p, nrows=2).columns)
                if "Pawpularity" in cols and "Id" in cols:
                    paw_csv = p
                    break
            except Exception:
                continue
    if paw_csv is None:
        raise FileNotFoundError(f"Could not locate Pawpularity train.csv under {data_dir}")

    paw_img_dir = paw_csv.parent / "train"
    if not paw_img_dir.exists():
        alt = next((d for d in paw_csv.parent.rglob("train") if d.is_dir() and any(d.glob("*.jpg"))), None)
        if alt is not None:
            paw_img_dir = alt
    if not paw_img_dir.exists():
        raise FileNotFoundError(f"Could not locate Pawpularity train/ image folder under {paw_csv.parent}")

    # AdoptionPrediction train.csv
    adopt_candidates = [
        data_dir / "petfinder-adoption-prediction" / "train" / "train.csv",
        data_dir / "petfinder-adoption-prediction" / "train.csv",
    ]
    adopt_csv = next((p for p in adopt_candidates if p.exists()), None)
    if adopt_csv is None:
        for p in sorted(data_dir.rglob("train.csv")):
            if p == paw_csv:
                continue
            try:
                cols = set(pd.read_csv(p, nrows=2).columns)
                if "AdoptionSpeed" in cols and "PetID" in cols:
                    adopt_csv = p
                    break
            except Exception:
                continue
    if adopt_csv is None:
        raise FileNotFoundError(f"Could not locate AdoptionPrediction train.csv under {data_dir}")

    return paw_csv, paw_img_dir, adopt_csv


def extract_mobilenetv3_embeddings(image_paths: List[Path], batch_size: int = 128) -> Tuple[np.ndarray, object]:
    """Extracts frozen 576-d MobileNetV3-Small embeddings using CUDA (RTX 5070) if available."""
    import time
    import torch
    import torchvision.models as models
    import torchvision.transforms as T

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[embed] Using device={device}, batch_size={batch_size}, n_images={len(image_paths)}", flush=True)
    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    net = models.mobilenet_v3_small(weights=weights)
    encoder = torch.nn.Sequential(net.features, net.avgpool, torch.nn.Flatten()).to(device).eval()

    transform = T.Compose(
        [
            T.Resize((224, 224)),
            T.ToTensor(),
            T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )

    all_embs = []
    t0 = time.perf_counter()
    total = len(image_paths)
    with torch.no_grad():
        for start in range(0, total, batch_size):
            batch_tensors = []
            for p in image_paths[start : start + batch_size]:
                with Image.open(p) as im:
                    batch_tensors.append(transform(im.convert("RGB")))
            x = torch.stack(batch_tensors).to(device)
            feats = encoder(x).cpu().numpy().astype(np.float32)
            all_embs.append(feats)
            done = min(start + batch_size, total)
            if done == total or (start // batch_size) % 10 == 0:
                elapsed = time.perf_counter() - t0
                rate = done / max(elapsed, 1e-6)
                print(f"[embed] {done}/{total} ({100.0 * done / total:.1f}%) | {rate:.1f} img/s | {elapsed:.1f}s", flush=True)
    return np.vstack(all_embs), encoder.cpu()


def export_mobilenetv3_onnx(export_path: Path, encoder=None) -> Dict:
    """Exports frozen MobileNetV3-Small encoder as a SINGLE self-contained ONNX file + verifies parity."""
    import onnx
    import onnxruntime as ort
    import torch

    if encoder is None:
        import torchvision.models as models

        net = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
        encoder = torch.nn.Sequential(net.features, net.avgpool, torch.nn.Flatten()).cpu().eval()
    else:
        encoder = encoder.cpu().eval()

    dummy = torch.randn(1, 3, 224, 224, dtype=torch.float32)
    export_path.parent.mkdir(parents=True, exist_ok=True)
    sidecar = Path(str(export_path) + ".data")
    if sidecar.exists():
        sidecar.unlink()
    if export_path.exists():
        export_path.unlink()

    # Use legacy TorchScript exporter (dynamo=False) when supported to embed weights cleanly in 1 file
    try:
        torch.onnx.export(
            encoder,
            dummy,
            str(export_path),
            input_names=["image"],
            output_names=["embedding"],
            dynamic_axes={"image": {0: "batch"}, "embedding": {0: "batch"}},
            opset_version=17,
            dynamo=False,
        )
    except TypeError:
        torch.onnx.export(
            encoder,
            dummy,
            str(export_path),
            input_names=["image"],
            output_names=["embedding"],
            dynamic_axes={"image": {0: "batch"}, "embedding": {0: "batch"}},
            opset_version=17,
        )

    # Guarantee single self-contained ONNX file (no external .onnx.data sidecar)
    if sidecar.exists():
        model = onnx.load(str(export_path), load_external_data=True)
        onnx.save_model(model, str(export_path), save_as_external_data=False)
        sidecar.unlink()

    # Verify numerical parity between PyTorch and onnxruntime
    with torch.no_grad():
        torch_out = encoder(dummy).numpy()
    sess = ort.InferenceSession(str(export_path), providers=["CPUExecutionProvider"])
    ort_out = sess.run(["embedding"], {"image": dummy.numpy()})[0]
    max_abs_diff = float(np.max(np.abs(torch_out - ort_out)))
    if max_abs_diff >= 1e-4:
        raise AssertionError(f"ONNX parity check failed: max_abs_diff={max_abs_diff:.6f} >= 1e-4")

    size_mb = export_path.stat().st_size / (1024 * 1024)
    return {
        "onnx_file": export_path.name,
        "single_file": not sidecar.exists(),
        "embedding_dim": 576,
        "size_mb": round(size_mb, 2),
        "parity_max_abs_diff": float(f"{max_abs_diff:.2e}"),
    }


def train_pawpularity_heads(paw_df: pd.DataFrame, emb: np.ndarray) -> Tuple[Dict, Dict]:
    """5-fold CV Ridge regression (Pawpularity) + 12 calibrated Logistic heads + honest error analysis."""
    y = paw_df["Pawpularity"].values.astype(np.float32)
    kf = KFold(n_splits=5, shuffle=True, random_state=42)

    oof_ridge = np.zeros_like(y)
    oof_mean = np.zeros_like(y)
    for tr, va in kf.split(emb):
        scaler = StandardScaler().fit(emb[tr])
        X_tr, X_va = scaler.transform(emb[tr]), scaler.transform(emb[va])
        reg = Ridge(alpha=500.0).fit(X_tr, y[tr])
        oof_ridge[va] = np.clip(reg.predict(X_va), 1, 100)
        oof_mean[va] = float(np.mean(y[tr]))

    rmse_ridge = float(np.sqrt(mean_squared_error(y, oof_ridge)))
    rmse_base = float(np.sqrt(mean_squared_error(y, oof_mean)))
    mae_ridge = float(mean_absolute_error(y, oof_ridge))
    corr = float(np.corrcoef(y, oof_ridge)[0, 1]) if np.std(oof_ridge) > 0 else 0.0

    # Subgroup error breakdown (Blur vs Sharp, Collage vs Single)
    subgroup_errors = {}
    for col in ["Blur", "Collage", "Occlusion", "Eyes"]:
        if col in paw_df.columns:
            m1 = paw_df[col].values == 1
            m0 = paw_df[col].values == 0
            subgroup_errors[col] = {
                "rmse_when_1": round(float(np.sqrt(mean_squared_error(y[m1], oof_ridge[m1]))), 3) if m1.sum() > 2 else None,
                "rmse_when_0": round(float(np.sqrt(mean_squared_error(y[m0], oof_ridge[m0]))), 3) if m0.sum() > 2 else None,
                "count_1": int(m1.sum()),
            }

    # Final fit on full dataset for browser JSON weights
    final_scaler = StandardScaler().fit(emb)
    X_all = final_scaler.transform(emb)
    final_ridge = Ridge(alpha=500.0).fit(X_all, y)

    flag_heads = {}
    flag_metrics = {}
    for flag in PAWPULARITY_FLAGS:
        if flag not in paw_df.columns:
            continue
        yf = paw_df[flag].values.astype(int)
        if len(np.unique(yf)) < 2:
            continue
        oof_p = np.zeros(len(yf), dtype=np.float32)
        for tr, va in kf.split(emb):
            if len(np.unique(yf[tr])) < 2:
                oof_p[va] = float(yf[tr].mean())
                continue
            sc = StandardScaler().fit(emb[tr])
            clf = make_logistic_regression(0.25, max_iter=400).fit(sc.transform(emb[tr]), yf[tr])
            oof_p[va] = clf.predict_proba(sc.transform(emb[va]))[:, 1]
        auc = float(roc_auc_score(yf, oof_p))
        brier = float(brier_score_loss(yf, oof_p))
        full_clf = make_logistic_regression(0.25, max_iter=400).fit(X_all, yf)
        flag_heads[flag] = {
            "coef": [round(float(v), 6) for v in full_clf.coef_[0]],
            "intercept": round(float(full_clf.intercept_[0]), 6),
            "tip": FLAG_TIPS[flag],
        }
        flag_metrics[flag] = {"roc_auc": round(auc, 4), "brier": round(brier, 4), "positive_rate": round(float(yf.mean()), 4)}

    heads_json = {
        "model_family": "MobileNetV3-Small (576-d frozen) + Ridge & 12 Logistic Heads",
        "disclaimer": "Predicted Pawpularity is a photo appeal proxy, NOT proven direct donation uplift.",
        "scaler_mean": [round(float(v), 6) for v in final_scaler.mean_],
        "scaler_scale": [round(float(v), 6) for v in final_scaler.scale_],
        "pawpularity_ridge": {
            "coef": [round(float(v), 6) for v in final_ridge.coef_],
            "intercept": round(float(final_ridge.intercept_), 6),
        },
        "composition_heads": flag_heads,
    }
    metrics = {
        "n_samples": int(len(y)),
        "cv_scheme": "5-Fold KFold",
        "baseline_mean_rmse": round(rmse_base, 3),
        "ridge_rmse": round(rmse_ridge, 3),
        "ridge_mae": round(mae_ridge, 3),
        "pearson_r": round(corr, 4),
        "rmse_improvement_vs_baseline": round(rmse_base - rmse_ridge, 3),
        "subgroup_errors": subgroup_errors,
        "flag_metrics": flag_metrics,
    }
    return heads_json, metrics


def train_adoption_models(adopt_df: pd.DataFrame) -> Tuple[Dict, Dict]:
    """GroupKFold by RescuerID comparing Majority Baseline vs Logistic Regression vs LightGBM."""
    from scipy.sparse import hstack
    import lightgbm as lgb

    df = adopt_df.copy()
    df["Description"] = df["Description"].fillna("").astype(str)
    for col in ADOPTION_NUM_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in ADOPTION_CAT_COLS:
        df[col] = df[col].fillna("unknown").astype(str)

    y = df["AdoptionSpeed"].values.astype(int)
    groups = df["RescuerID"].fillna("unknown").astype(str).values
    gkf = GroupKFold(n_splits=5)

    oof_base = np.zeros_like(y)
    oof_lr = np.zeros_like(y)
    oof_lgb = np.zeros_like(y)

    for tr, va in gkf.split(df, y, groups):
        ohe = OneHotEncoder(handle_unknown="ignore")
        sc = StandardScaler()
        vec = TfidfVectorizer(max_features=300, ngram_range=(1, 2), min_df=2)

        X_tr = hstack([
            sc.fit_transform(df.iloc[tr][ADOPTION_NUM_COLS].values),
            ohe.fit_transform(df.iloc[tr][ADOPTION_CAT_COLS].values),
            vec.fit_transform(df.iloc[tr]["Description"].values),
        ]).tocsr()
        X_va = hstack([
            sc.transform(df.iloc[va][ADOPTION_NUM_COLS].values),
            ohe.transform(df.iloc[va][ADOPTION_CAT_COLS].values),
            vec.transform(df.iloc[va]["Description"].values),
        ]).tocsr()

        maj = int(pd.Series(y[tr]).mode().iloc[0])
        oof_base[va] = maj

        lr = make_logistic_regression(0.5, max_iter=500).fit(X_tr, y[tr])
        oof_lr[va] = lr.predict(X_va)

        gbm = lgb.LGBMClassifier(
            n_estimators=160,
            learning_rate=0.05,
            num_leaves=15,
            subsample_for_bin=10000,
            random_state=42,
            verbose=-1,
        )
        gbm.fit(X_tr, y[tr])
        oof_lgb[va] = gbm.predict(X_va)

    def score_pack(preds):
        return {
            "accuracy": round(float(accuracy_score(y, preds)), 4),
            "quadratic_weighted_kappa": round(float(cohen_kappa_score(y, preds, weights="quadratic")), 4),
        }

    # Export lightweight interpretable logistic model for instant zero-dependency JS inference
    num_sc = StandardScaler().fit(df[ADOPTION_NUM_COLS].values)
    cat_ohe = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(df[ADOPTION_CAT_COLS].values)
    X_light = np.hstack([num_sc.transform(df[ADOPTION_NUM_COLS].values), cat_ohe.transform(df[ADOPTION_CAT_COLS].values)])
    light_lr = make_logistic_regression(0.5, max_iter=500).fit(X_light, y)

    adoption_export = {
        "model_family": "Lightweight Multinomial Logistic (Browser JS Runtime)",
        "classes": [int(c) for c in light_lr.classes_],
        "class_labels": {
            "0": "Same-day adoption",
            "1": "1 to 7 days",
            "2": "8 to 30 days",
            "3": "31 to 90 days",
            "4": "No adoption after 100 days (High Priority)",
        },
        "num_cols": ADOPTION_NUM_COLS,
        "cat_cols": ADOPTION_CAT_COLS,
        "num_mean": [round(float(v), 6) for v in num_sc.mean_],
        "num_scale": [round(float(v), 6) for v in num_sc.scale_],
        "cat_categories": [[str(v) for v in cats] for cats in cat_ohe.categories_],
        "coef": [[round(float(v), 6) for v in row] for row in light_lr.coef_],
        "intercept": [round(float(v), 6) for v in light_lr.intercept_],
    }
    metrics = {
        "n_samples": int(len(y)),
        "cv_scheme": "5-Fold GroupKFold (grouped by RescuerID to prevent shelter leakage)",
        "baseline_majority": score_pack(oof_base),
        "multinomial_logistic_tfidf": score_pack(oof_lr),
        "lightgbm_tfidf": score_pack(oof_lgb),
        "disclaimer": "Adoption speed model identifies slow-adoption pets needing better photos and cards; it is NOT a proven donation-uplift model.",
    }
    return adoption_export, metrics


def run_pipeline(data_dir: Path | None, export_dir: Path, synthetic_smoke: bool = False, skip_onnx: bool = False) -> Dict:
    export_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    if synthetic_smoke:
        paw_df, emb, adopt_df = build_synthetic_datasets(rng)
        onnx_info = {"onnx_file": None, "embedding_dim": 576, "size_mb": 0.0, "mode": "synthetic_smoke"}
        if not skip_onnx:
            try:
                onnx_info = export_mobilenetv3_onnx(export_dir / "mobilenetv3_embed.onnx")
                onnx_info["mode"] = "pretrained_onnx_exported"
            except Exception as exc:
                onnx_info["export_warning"] = str(exc)
    else:
        assert data_dir is not None, "--data-dir is required when not using --synthetic-smoke"
        paw_csv, paw_img_dir, adopt_csv = resolve_dataset_paths(data_dir)
        print(f"[paths] paw_csv={paw_csv}", flush=True)
        print(f"[paths] paw_img_dir={paw_img_dir}", flush=True)
        print(f"[paths] adopt_csv={adopt_csv}", flush=True)
        paw_df = pd.read_csv(paw_csv)
        img_paths = [paw_img_dir / f"{pid}.jpg" for pid in paw_df["Id"].values]
        missing = [p for p in img_paths if not p.exists()]
        if missing:
            raise FileNotFoundError(f"Missing {len(missing)} Pawpularity images; first missing: {missing[0]}")
        emb, encoder = extract_mobilenetv3_embeddings(img_paths, batch_size=128)
        onnx_info = export_mobilenetv3_onnx(export_dir / "mobilenetv3_embed.onnx", encoder=encoder)
        onnx_info["mode"] = "real_kaggle_trained"
        adopt_df = pd.read_csv(adopt_csv)

    heads_json, paw_metrics = train_pawpularity_heads(paw_df, emb)
    adopt_json, adopt_metrics = train_adoption_models(adopt_df)

    report = {
        "mode": "synthetic_smoke" if synthetic_smoke else "real_kaggle_data",
        "onnx_encoder": onnx_info,
        "pawpularity": paw_metrics,
        "adoption_speed": adopt_metrics,
        "estimated_cost_per_1k_active_users_usd": {
            "server_inference": 0.0,
            "cloudflare_pages_static_hosting": 0.0,
            "optional_worker_receipt_verification": 0.02,
            "total": 0.02,
            "assumptions": "1,000 MAU x 10 browser-local analyses; ~5MB ONNX model cached via browser Cache API / CDN.",
        },
    }

    (export_dir / "pawpularity_heads.json").write_text(json.dumps(heads_json, indent=2), encoding="utf-8")
    (export_dir / "adoption_model.json").write_text(json.dumps(adopt_json, indent=2), encoding="utf-8")
    (export_dir / "metrics_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Train & export RescueReady Studio models.")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--export-dir", type=Path, default=Path("web/models"))
    parser.add_argument("--synthetic-smoke", action="store_true")
    parser.add_argument("--skip-onnx", action="store_true")
    args = parser.parse_args()
    report = run_pipeline(args.data_dir, args.export_dir, args.synthetic_smoke, args.skip_onnx)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
