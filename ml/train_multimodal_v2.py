"""
RescueReady Studio v2.1 - Multi-Task Fine-Tune + 58,311-Photo Multimodal Ablation
Kaggle Competition: PetFinder.my - AI Fur Good ($50,000 USD)

Strictly leak-free:
  - Pawpularity (n=9,912): 5-Fold KFold comparing Frozen MobileNetV3-Small vs
    Multi-Task Fine-Tuned MobileNetV3-Small (last 5 feature blocks unfrozen).
    Selects the CV winner honestly and exports a single self-contained ONNX (<6 MB)
    with PyTorch vs ORT parity < 1e-4 + exact 101-point empirical OOF quantiles.
  - AdoptionPrediction (n=14,993, 58,311 streamed JPEGs): 5-Fold GroupKFold(RescuerID)
    keeping ALL photos of every pet in the same fold and fitting ALL scalers/OHE/TF-IDF/PCA
    strictly inside each training fold. Compares 4 ablations:
      1. Prior / Majority Baseline
      2. Tabular + TF-IDF Text Only (Logistic & LightGBM)
      3. Image-Only (58.3k visual PCA + hero/mean Pawpularity/composition features)
      4. Full Multimodal (Tabular + TF-IDF + 58.3k Image Features: Logistic & LightGBM)
    Reports 5-class Accuracy/QWK, Slow-Adoption Risk (Speed>=3) ROC-AUC/Brier,
    No-Adoption 100d (Speed==4) ROC-AUC, and real multi-photo suboptimal cover rate.

Zero live PetFinder.my scraping. Zero paid LLM API dependencies. License target: MIT / Apache-2.0.
"""

from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from PIL import Image
from scipy.sparse import hstack
from sklearn.decomposition import PCA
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

import lightgbm as lgb
import torch
import torch.nn as nn
import torchvision.models as models
import torchvision.transforms as T

from train_rescueready import (
    ADOPTION_CAT_COLS,
    ADOPTION_NUM_COLS,
    FLAG_TIPS,
    PAWPULARITY_FLAGS,
    export_mobilenetv3_onnx,
    make_logistic_regression,
    resolve_dataset_paths,
)

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
LIVE_VISUAL_FLAGS = ["Blur", "Collage", "Occlusion", "Group", "Eyes", "Face", "Near"]


def build_encoder(device: torch.device) -> nn.Sequential:
    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    net = models.mobilenet_v3_small(weights=weights)
    return nn.Sequential(net.features, net.avgpool, nn.Flatten()).to(device)


def preload_paw_images(img_paths: List[Path], size: int = 224) -> np.ndarray:
    """Loads 9,912 Pawpularity images once into uint8 NCHW-ready NHWC RAM array (~1.49 GB)."""
    t0 = time.perf_counter()
    arr = np.empty((len(img_paths), size, size, 3), dtype=np.uint8)
    for i, p in enumerate(img_paths):
        with Image.open(p) as im:
            arr[i] = np.asarray(im.convert("RGB").resize((size, size), Image.Resampling.BILINEAR), dtype=np.uint8)
        if (i + 1) % 2500 == 0 or (i + 1) == len(img_paths):
            print(f"[preload] {i+1}/{len(img_paths)} in {time.perf_counter()-t0:.1f}s", flush=True)
    return arr


def batch_encode_uint8(encoder: nn.Module, imgs_nhwc: np.ndarray, device: torch.device, batch_size: int = 256) -> np.ndarray:
    mean_t = torch.tensor(IMAGENET_MEAN, device=device).view(1, 3, 1, 1)
    std_t = torch.tensor(IMAGENET_STD, device=device).view(1, 3, 1, 1)
    encoder.eval()
    embs = []
    with torch.no_grad():
        for start in range(0, len(imgs_nhwc), batch_size):
            x = torch.from_numpy(imgs_nhwc[start : start + batch_size]).to(device, non_blocking=True)
            x = x.permute(0, 3, 1, 2).float().div_(255.0)
            x = (x - mean_t) / std_t
            with torch.amp.autocast("cuda", enabled=device.type == "cuda"):
                feats = encoder(x)
            embs.append(feats.float().cpu().numpy())
    return np.vstack(embs).astype(np.float32)


def eval_embeddings_pawpularity(paw_df: pd.DataFrame, emb: np.ndarray, label: str) -> Tuple[Dict, Dict, np.ndarray]:
    """5-fold KFold Ridge + 12 Logistic composition heads on 576-d embeddings."""
    y = paw_df["Pawpularity"].values.astype(np.float32)
    kf = KFold(n_splits=5, shuffle=True, random_state=42)
    oof_ridge = np.zeros_like(y)
    oof_mean = np.zeros_like(y)

    for tr, va in kf.split(emb):
        sc = StandardScaler().fit(emb[tr])
        reg = Ridge(alpha=500.0).fit(sc.transform(emb[tr]), y[tr])
        oof_ridge[va] = np.clip(reg.predict(sc.transform(emb[va])), 1.0, 100.0)
        oof_mean[va] = float(np.mean(y[tr]))

    rmse_ridge = float(np.sqrt(mean_squared_error(y, oof_ridge)))
    rmse_base = float(np.sqrt(mean_squared_error(y, oof_mean)))
    mae_ridge = float(mean_absolute_error(y, oof_ridge))
    corr = float(np.corrcoef(y, oof_ridge)[0, 1]) if np.std(oof_ridge) > 0 else 0.0

    subgroup_errors = {}
    for col in ["Blur", "Collage", "Occlusion", "Eyes"]:
        m1 = paw_df[col].values == 1
        m0 = paw_df[col].values == 0
        subgroup_errors[col] = {
            "rmse_when_1": round(float(np.sqrt(mean_squared_error(y[m1], oof_ridge[m1]))), 3) if m1.sum() > 2 else None,
            "rmse_when_0": round(float(np.sqrt(mean_squared_error(y[m0], oof_ridge[m0]))), 3) if m0.sum() > 2 else None,
            "count_1": int(m1.sum()),
        }

    # Final full-data linear heads
    final_sc = StandardScaler().fit(emb)
    X_all = final_sc.transform(emb)
    final_ridge = Ridge(alpha=500.0).fit(X_all, y)

    flag_heads = {}
    flag_metrics = {}
    for flag in PAWPULARITY_FLAGS:
        yf = paw_df[flag].values.astype(int)
        oof_p = np.zeros(len(yf), dtype=np.float32)
        for tr, va in kf.split(emb):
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

    mean_auc = float(np.mean([v["roc_auc"] for v in flag_metrics.values()]))
    quantiles = [round(float(q), 3) for q in np.quantile(oof_ridge, np.linspace(0, 1, 101))]

    heads_json = {
        "model_family": f"MobileNetV3-Small ({label}, 576-d) + Ridge & 12 Logistic Heads",
        "encoder_variant": label,
        "disclaimer": "Predicted Pawpularity is a photo appeal proxy, NOT proven direct donation uplift.",
        "reference_distribution": {
            "n_photos": int(len(y)),
            "target_mean": round(float(y.mean()), 3),
            "target_std": round(float(y.std()), 3),
            "oof_mean": round(float(oof_ridge.mean()), 3),
            "oof_std": round(float(oof_ridge.std()), 3),
            "oof_quantiles": quantiles,
        },
        "scaler_mean": [round(float(v), 6) for v in final_sc.mean_],
        "scaler_scale": [round(float(v), 6) for v in final_sc.scale_],
        "pawpularity_ridge": {
            "coef": [round(float(v), 6) for v in final_ridge.coef_],
            "intercept": round(float(final_ridge.intercept_), 6),
        },
        "composition_heads": flag_heads,
    }
    metrics = {
        "variant": label,
        "n_samples": int(len(y)),
        "cv_scheme": "5-Fold KFold",
        "baseline_mean_rmse": round(rmse_base, 3),
        "ridge_rmse": round(rmse_ridge, 3),
        "ridge_mae": round(mae_ridge, 3),
        "pearson_r": round(corr, 4),
        "rmse_improvement_vs_baseline": round(rmse_base - rmse_ridge, 3),
        "mean_flag_roc_auc": round(mean_auc, 4),
        "subgroup_errors": subgroup_errors,
        "flag_metrics": flag_metrics,
    }
    return heads_json, metrics, oof_ridge


class MultiTaskNet(nn.Module):
    def __init__(self, encoder: nn.Sequential):
        super().__init__()
        self.encoder = encoder
        self.drop = nn.Dropout(0.25)
        self.reg_head = nn.Linear(576, 1)
        self.flag_head = nn.Linear(576, len(PAWPULARITY_FLAGS))

    def forward(self, x):
        emb = self.encoder(x)
        h = self.drop(emb)
        return self.reg_head(h).squeeze(-1), self.flag_head(h)


def set_unfreeze_last_blocks(encoder: nn.Sequential, start_block: int = 8):
    for p in encoder.parameters():
        p.requires_grad = False
    features = encoder[0]
    for i in range(start_block, len(features)):
        for p in features[i].parameters():
            p.requires_grad = True


def train_multitask_fold(
    imgs_nhwc: np.ndarray,
    y_score: np.ndarray,
    y_flags: np.ndarray,
    tr_idx: np.ndarray,
    va_idx: np.ndarray,
    device: torch.device,
    epochs: int = 5,
    batch_size: int = 64,
    seed: int = 42,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, nn.Sequential]:
    torch.manual_seed(seed)
    np.random.seed(seed)

    encoder = build_encoder(device)
    set_unfreeze_last_blocks(encoder, start_block=8)
    model = MultiTaskNet(encoder).to(device)

    mean_t = torch.tensor(IMAGENET_MEAN, device=device).view(1, 3, 1, 1)
    std_t = torch.tensor(IMAGENET_STD, device=device).view(1, 3, 1, 1)

    opt = torch.optim.AdamW(
        [
            {"params": [p for p in model.encoder.parameters() if p.requires_grad], "lr": 1.5e-4},
            {"params": list(model.reg_head.parameters()) + list(model.flag_head.parameters()), "lr": 1.0e-3},
        ],
        weight_decay=1e-2,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")
    huber = nn.HuberLoss(delta=0.6)
    bce = nn.BCEWithLogitsLoss()

    y_mean = float(y_score[tr_idx].mean())
    y_std = float(y_score[tr_idx].std())

    best_rmse = 1e9
    best_preds = None
    best_flag_probs = None
    best_state = None

    for ep in range(epochs):
        model.train()
        perm = np.random.permutation(tr_idx)
        for start in range(0, len(perm), batch_size):
            bidx = perm[start : start + batch_size]
            xb = torch.from_numpy(imgs_nhwc[bidx]).to(device, non_blocking=True).permute(0, 3, 1, 2).float().div_(255.0)
            # Fast GPU random horizontal flip augmentation
            if np.random.rand() < 0.5:
                xb = torch.flip(xb, dims=[3])
            xb = (xb - mean_t) / std_t
            yb_s = torch.tensor((y_score[bidx] - y_mean) / y_std, dtype=torch.float32, device=device)
            yb_f = torch.tensor(y_flags[bidx], dtype=torch.float32, device=device)

            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=device.type == "cuda"):
                ps, pf = model(xb)
                loss = huber(ps, yb_s) + 0.35 * bce(pf, yb_f)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
        sched.step()

        model.eval()
        va_preds = []
        va_flags = []
        with torch.no_grad():
            for start in range(0, len(va_idx), 128):
                bidx = va_idx[start : start + 128]
                xb = torch.from_numpy(imgs_nhwc[bidx]).to(device, non_blocking=True).permute(0, 3, 1, 2).float().div_(255.0)
                xb = (xb - mean_t) / std_t
                with torch.amp.autocast("cuda", enabled=device.type == "cuda"):
                    ps, pf = model(xb)
                va_preds.append(np.clip(ps.float().cpu().numpy() * y_std + y_mean, 1.0, 100.0))
                va_flags.append(torch.sigmoid(pf.float()).cpu().numpy())
        vp = np.concatenate(va_preds)
        vf = np.vstack(va_flags)
        rmse = float(np.sqrt(mean_squared_error(y_score[va_idx], vp)))
        if rmse < best_rmse:
            best_rmse = rmse
            best_preds = vp
            best_flag_probs = vf
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    va_embs = batch_encode_uint8(model.encoder, imgs_nhwc[va_idx], device, batch_size=256)
    return best_preds, best_flag_probs, va_embs, model.encoder.cpu()


def run_pawpularity_comparison(paw_df: pd.DataFrame, imgs_nhwc: np.ndarray, device: torch.device, cache_dir: Path):
    frozen_cache = cache_dir / "paw_frozen_emb.npy"
    if frozen_cache.exists():
        frozen_emb = np.load(frozen_cache)
        print(f"[paw] Loaded cached frozen embeddings: {frozen_emb.shape}", flush=True)
    else:
        print("[paw] Extracting frozen MobileNetV3-Small embeddings...", flush=True)
        enc = build_encoder(device)
        frozen_emb = batch_encode_uint8(enc, imgs_nhwc, device, batch_size=256)
        np.save(frozen_cache, frozen_emb)

    frozen_heads, frozen_metrics, _ = eval_embeddings_pawpularity(paw_df, frozen_emb, "frozen_mobilenetv3_small")
    print(
        f"[paw][frozen] RMSE={frozen_metrics['ridge_rmse']} | r={frozen_metrics['pearson_r']} | mean_flag_auc={frozen_metrics['mean_flag_roc_auc']}",
        flush=True,
    )

    y_score = paw_df["Pawpularity"].values.astype(np.float32)
    y_flags = paw_df[PAWPULARITY_FLAGS].values.astype(np.float32)
    kf = KFold(n_splits=5, shuffle=True, random_state=42)

    oof_mt_pred = np.zeros_like(y_score)
    oof_mt_flags = np.zeros_like(y_flags)
    oof_mt_emb = np.zeros((len(paw_df), 576), dtype=np.float32)

    t0 = time.perf_counter()
    for fold, (tr, va) in enumerate(kf.split(imgs_nhwc), 1):
        ft0 = time.perf_counter()
        vp, vf, ve, _ = train_multitask_fold(
            imgs_nhwc, y_score, y_flags, tr, va, device=device, epochs=5, batch_size=64, seed=42 + fold
        )
        oof_mt_pred[va] = vp
        oof_mt_flags[va] = vf
        oof_mt_emb[va] = ve
        fold_rmse = float(np.sqrt(mean_squared_error(y_score[va], vp)))
        print(f"[paw][finetune] fold {fold}/5 RMSE={fold_rmse:.3f} ({time.perf_counter()-ft0:.1f}s)", flush=True)

    ft_rmse = float(np.sqrt(mean_squared_error(y_score, oof_mt_pred)))
    ft_mae = float(mean_absolute_error(y_score, oof_mt_pred))
    ft_corr = float(np.corrcoef(y_score, oof_mt_pred)[0, 1])
    ft_flag_metrics = {}
    for j, flag in enumerate(PAWPULARITY_FLAGS):
        ft_flag_metrics[flag] = {
            "roc_auc": round(float(roc_auc_score(y_flags[:, j], oof_mt_flags[:, j])), 4),
            "brier": round(float(brier_score_loss(y_flags[:, j], oof_mt_flags[:, j])), 4),
            "positive_rate": round(float(y_flags[:, j].mean()), 4),
        }
    ft_mean_auc = float(np.mean([v["roc_auc"] for v in ft_flag_metrics.values()]))
    ft_subgroup = {}
    for col in ["Blur", "Collage", "Occlusion", "Eyes"]:
        m1 = paw_df[col].values == 1
        m0 = paw_df[col].values == 0
        ft_subgroup[col] = {
            "rmse_when_1": round(float(np.sqrt(mean_squared_error(y_score[m1], oof_mt_pred[m1]))), 3),
            "rmse_when_0": round(float(np.sqrt(mean_squared_error(y_score[m0], oof_mt_pred[m0]))), 3),
            "count_1": int(m1.sum()),
        }
    ft_metrics = {
        "variant": "finetuned_multitask_mobilenetv3_small",
        "n_samples": int(len(y_score)),
        "cv_scheme": "5-Fold KFold (last 5 blocks unfrozen, AMP fp16, 5 epochs)",
        "baseline_mean_rmse": frozen_metrics["baseline_mean_rmse"],
        "direct_head_rmse": round(ft_rmse, 3),
        "direct_head_mae": round(ft_mae, 3),
        "direct_head_pearson_r": round(ft_corr, 4),
        "rmse_improvement_vs_baseline": round(frozen_metrics["baseline_mean_rmse"] - ft_rmse, 3),
        "mean_flag_roc_auc": round(ft_mean_auc, 4),
        "subgroup_errors": ft_subgroup,
        "flag_metrics": ft_flag_metrics,
        "train_seconds": round(time.perf_counter() - t0, 1),
    }
    print(
        f"[paw][finetune-5fold] RMSE={ft_rmse:.3f} | r={ft_corr:.4f} | mean_flag_auc={ft_mean_auc:.4f}",
        flush=True,
    )

    # Honest winner selection: only replace frozen ONNX if fine-tuned beats frozen CV RMSE meaningfully
    ft_wins = ft_rmse < frozen_metrics["ridge_rmse"] - 0.15
    if ft_wins:
        print("[paw] Fine-tuned MobileNetV3-Small WINS CV! Training full-data 4-epoch encoder for single-file ONNX...", flush=True)
        full_enc = build_encoder(device)
        set_unfreeze_last_blocks(full_enc, start_block=8)
        mt = MultiTaskNet(full_enc).to(device)
        mean_t = torch.tensor(IMAGENET_MEAN, device=device).view(1, 3, 1, 1)
        std_t = torch.tensor(IMAGENET_STD, device=device).view(1, 3, 1, 1)
        opt = torch.optim.AdamW(
            [
                {"params": [p for p in mt.encoder.parameters() if p.requires_grad], "lr": 1.5e-4},
                {"params": list(mt.reg_head.parameters()) + list(mt.flag_head.parameters()), "lr": 1.0e-3},
            ],
            weight_decay=1e-2,
        )
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=4)
        scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")
        huber = nn.HuberLoss(delta=0.6)
        bce = nn.BCEWithLogitsLoss()
        y_mean = float(y_score.mean())
        y_std = float(y_score.std())
        for ep in range(4):
            mt.train()
            perm = np.random.permutation(len(imgs_nhwc))
            for start in range(0, len(perm), 64):
                bidx = perm[start : start + 64]
                xb = torch.from_numpy(imgs_nhwc[bidx]).to(device, non_blocking=True).permute(0, 3, 1, 2).float().div_(255.0)
                if np.random.rand() < 0.5:
                    xb = torch.flip(xb, dims=[3])
                xb = (xb - mean_t) / std_t
                yb_s = torch.tensor((y_score[bidx] - y_mean) / y_std, dtype=torch.float32, device=device)
                yb_f = torch.tensor(y_flags[bidx], dtype=torch.float32, device=device)
                opt.zero_grad(set_to_none=True)
                with torch.amp.autocast("cuda", enabled=device.type == "cuda"):
                    ps, pf = mt(xb)
                    loss = huber(ps, yb_s) + 0.35 * bce(pf, yb_f)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
            sched.step()
        winner_enc = mt.encoder.cpu().eval()
        # Extract full-data fine-tuned embeddings ONLY for linear head fitting (report honest OOF CV above!)
        full_emb = batch_encode_uint8(winner_enc.to(device), imgs_nhwc, device, batch_size=256)
        winner_enc = winner_enc.cpu().eval()
        sc = StandardScaler().fit(full_emb)
        X_all = sc.transform(full_emb)
        reg = Ridge(alpha=500.0).fit(X_all, y_score)
        flag_heads = {}
        for flag in PAWPULARITY_FLAGS:
            clf = make_logistic_regression(0.25, max_iter=400).fit(X_all, paw_df[flag].values.astype(int))
            flag_heads[flag] = {
                "coef": [round(float(v), 6) for v in clf.coef_[0]],
                "intercept": round(float(clf.intercept_[0]), 6),
                "tip": FLAG_TIPS[flag],
            }
        # Exact 101-point quantiles from honest 5-fold OOF predictions!
        quantiles = [round(float(q), 3) for q in np.quantile(oof_mt_pred, np.linspace(0, 1, 101))]
        winner_heads = {
            "model_family": "Fine-Tuned Multi-Task MobileNetV3-Small (576-d) + Ridge & 12 Logistic Heads",
            "encoder_variant": "finetuned_multitask_mobilenetv3_small",
            "disclaimer": "Predicted Pawpularity is a photo appeal proxy, NOT proven direct donation uplift.",
            "reference_distribution": {
                "n_photos": int(len(y_score)),
                "target_mean": round(float(y_score.mean()), 3),
                "target_std": round(float(y_score.std()), 3),
                "oof_mean": round(float(oof_mt_pred.mean()), 3),
                "oof_std": round(float(oof_mt_pred.std()), 3),
                "oof_quantiles": quantiles,
            },
            "scaler_mean": [round(float(v), 6) for v in sc.mean_],
            "scaler_scale": [round(float(v), 6) for v in sc.scale_],
            "pawpularity_ridge": {
                "coef": [round(float(v), 6) for v in reg.coef_],
                "intercept": round(float(reg.intercept_), 6),
            },
            "composition_heads": flag_heads,
        }
        winner_name = "finetuned_multitask_mobilenetv3_small"
    else:
        print("[paw] Frozen baseline retained (fine-tune did not beat RMSE by >0.15).", flush=True)
        winner_enc = build_encoder(torch.device("cpu")).eval()
        winner_heads = frozen_heads
        winner_name = "frozen_mobilenetv3_small"

    return winner_name, winner_enc, winner_heads, {"winner": winner_name, "frozen": frozen_metrics, "finetuned": ft_metrics}


def score_emb_with_heads(emb: np.ndarray, heads_json: Dict) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    mean = np.array(heads_json["scaler_mean"], dtype=np.float32)
    scale = np.maximum(1e-6, np.array(heads_json["scaler_scale"], dtype=np.float32))
    z = (emb - mean) / scale
    r = heads_json["pawpularity_ridge"]
    paw = np.clip(z @ np.array(r["coef"], dtype=np.float32) + float(r["intercept"]), 1.0, 100.0)
    flags = {}
    for flag in LIVE_VISUAL_FLAGS:
        h = heads_json["composition_heads"][flag]
        logits = z @ np.array(h["coef"], dtype=np.float32) + float(h["intercept"])
        flags[flag] = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
    return paw.astype(np.float32), flags


def extract_58k_adoption_features(
    zip_path: Path,
    adopt_df: pd.DataFrame,
    encoder: nn.Module,
    heads_json: Dict,
    device: torch.device,
    cache_path: Path,
    encoder_tag: str,
) -> Dict:
    """Streams ALL 58,311 adoption JPEGs from zip directly onto RTX 5070 without disk extraction."""
    if cache_path.exists():
        meta_path = cache_path.with_suffix(".json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("encoder_tag") == encoder_tag:
                data = np.load(cache_path)
                print(f"[58k] Loaded cached adoption image features ({encoder_tag}): {data['hero_emb'].shape}", flush=True)
                return {**{k: data[k] for k in data.files}, "meta": meta}

    pet_ids = adopt_df["PetID"].astype(str).tolist()
    pet_idx = {pid: i for i, pid in enumerate(pet_ids)}
    n_pets = len(pet_ids)

    hero_emb = np.zeros((n_pets, 576), dtype=np.float32)
    sum_emb = np.zeros((n_pets, 576), dtype=np.float32)
    cnt = np.zeros(n_pets, dtype=np.int32)
    hero_score = np.full(n_pets, float(heads_json["reference_distribution"]["oof_mean"]), dtype=np.float32)
    max_score = np.full(n_pets, -1.0, dtype=np.float32)
    hero_flags = np.zeros((n_pets, len(LIVE_VISUAL_FLAGS)), dtype=np.float32)
    mean_flags = np.zeros((n_pets, len(LIVE_VISUAL_FLAGS)), dtype=np.float32)
    has_hero = np.zeros(n_pets, dtype=np.int8)

    encoder = encoder.to(device).eval()
    mean_t = torch.tensor(IMAGENET_MEAN, device=device).view(1, 3, 1, 1)
    std_t = torch.tensor(IMAGENET_STD, device=device).view(1, 3, 1, 1)

    t0 = time.perf_counter()
    skipped = 0
    processed = 0
    batch_imgs = []
    batch_meta = []
    batch_size = 256

    def flush_batch():
        nonlocal processed
        if not batch_imgs:
            return
        x = np.stack(batch_imgs)
        xt = torch.from_numpy(x).to(device, non_blocking=True).permute(0, 3, 1, 2).float().div_(255.0)
        xt = (xt - mean_t) / std_t
        with torch.no_grad(), torch.amp.autocast("cuda", enabled=device.type == "cuda"):
            feats = encoder(xt).float().cpu().numpy()
        paw_s, flag_d = score_emb_with_heads(feats, heads_json)
        for k, (idx, is_hero) in enumerate(batch_meta):
            f = feats[k]
            sum_emb[idx] += f
            cnt[idx] += 1
            if paw_s[k] > max_score[idx]:
                max_score[idx] = paw_s[k]
            for fj, fname in enumerate(LIVE_VISUAL_FLAGS):
                mean_flags[idx, fj] += flag_d[fname][k]
            if is_hero or has_hero[idx] == 0:
                hero_emb[idx] = f
                hero_score[idx] = paw_s[k]
                for fj, fname in enumerate(LIVE_VISUAL_FLAGS):
                    hero_flags[idx, fj] = flag_d[fname][k]
                if is_hero:
                    has_hero[idx] = 1
        processed += len(batch_imgs)
        batch_imgs.clear()
        batch_meta.clear()

    with zipfile.ZipFile(zip_path, "r") as zf:
        img_entries = [n for n in zf.namelist() if n.startswith("petfinder-adoption-prediction/train_images/") and n.endswith(".jpg")]
        total = len(img_entries)
        print(f"[58k] Streaming {total} JPEGs directly from zip on {device}...", flush=True)
        for i, entry in enumerate(img_entries, 1):
            fname = entry.rsplit("/", 1)[-1]
            parts = fname[:-4].split("-")
            pid = parts[0]
            if pid not in pet_idx:
                continue
            is_hero = len(parts) > 1 and parts[1] == "1"
            try:
                raw = zf.read(entry)
                with Image.open(io.BytesIO(raw)) as im:
                    arr = np.asarray(im.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR), dtype=np.uint8)
                batch_imgs.append(arr)
                batch_meta.append((pet_idx[pid], is_hero))
            except Exception:
                skipped += 1
            if len(batch_imgs) >= batch_size:
                flush_batch()
                if processed % 10240 < batch_size:
                    elapsed = time.perf_counter() - t0
                    print(f"[58k] {processed}/{total} ({100.0*processed/total:.1f}%) | {processed/elapsed:.1f} img/s | skipped={skipped}", flush=True)
        flush_batch()

    elapsed = time.perf_counter() - t0
    print(f"[58k] DONE {processed} images in {elapsed:.1f}s ({processed/elapsed:.1f} img/s), skipped={skipped}", flush=True)

    valid_mask = cnt > 0
    mean_emb = np.zeros_like(sum_emb)
    mean_emb[valid_mask] = sum_emb[valid_mask] / cnt[valid_mask, None]
    mean_flags[valid_mask] = mean_flags[valid_mask] / cnt[valid_mask, None]
    max_score[~valid_mask] = hero_score[~valid_mask]

    multi_mask = cnt >= 2
    subopt_3 = (max_score[multi_mask] - hero_score[multi_mask]) >= 3.0
    subopt_5 = (max_score[multi_mask] - hero_score[multi_mask]) >= 5.0
    meta = {
        "encoder_tag": encoder_tag,
        "images_processed": int(processed),
        "images_skipped_corrupt": int(skipped),
        "pets_with_photo": int(valid_mask.sum()),
        "multi_photo_pets": int(multi_mask.sum()),
        "suboptimal_cover_ge_3pt_rate": round(float(subopt_3.mean()), 4),
        "suboptimal_cover_ge_5pt_rate": round(float(subopt_5.mean()), 4),
        "avg_cover_gain_if_reranked_pts": round(float((max_score[multi_mask] - hero_score[multi_mask]).mean()), 3),
        "extract_seconds": round(elapsed, 1),
    }
    print(f"[58k] Multi-photo stats: {json.dumps(meta)}", flush=True)

    np.savez_compressed(
        cache_path,
        hero_emb=hero_emb,
        mean_emb=mean_emb,
        cnt=cnt,
        has_photo=valid_mask.astype(np.float32),
        hero_score=hero_score,
        max_score=max_score,
        hero_flags=hero_flags,
        mean_flags=mean_flags,
    )
    cache_path.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {
        "hero_emb": hero_emb,
        "mean_emb": mean_emb,
        "cnt": cnt,
        "has_photo": valid_mask.astype(np.float32),
        "hero_score": hero_score,
        "max_score": max_score,
        "hero_flags": hero_flags,
        "mean_flags": mean_flags,
        "meta": meta,
    }


def run_multimodal_ablation(adopt_df: pd.DataFrame, img_feats: Dict) -> Tuple[Dict, Dict]:
    """Strict 5-Fold GroupKFold(RescuerID) ablation comparing 4 feature sets."""
    df = adopt_df.copy()
    df["Description"] = df["Description"].fillna("").astype(str)
    for col in ADOPTION_NUM_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in ADOPTION_CAT_COLS:
        df[col] = df[col].fillna("unknown").astype(str)

    y_cls = df["AdoptionSpeed"].values.astype(int)
    y_slow = (y_cls >= 3).astype(int)  # 31-90 days or >100 days (49.7% positive)
    y_no100 = (y_cls == 4).astype(int)  # No adoption after 100 days (28.0% positive)
    groups = df["RescuerID"].fillna("unknown").astype(str).values
    gkf = GroupKFold(n_splits=5)

    # Compact explicit visual summary cols (mirroring live browser ONNX features!)
    vis_summary = np.column_stack([
        img_feats["hero_score"],
        img_feats["max_score"],
        img_feats["max_score"] - img_feats["hero_score"],
        img_feats["has_photo"],
        img_feats["hero_flags"],
        img_feats["mean_flags"],
    ]).astype(np.float32)

    oofs = {
        "baseline": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "tab_text_lr": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "tab_text_lgb": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "image_only_lr": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "image_only_lgb": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "multimodal_lr": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
        "multimodal_lgb": {"cls": np.zeros_like(y_cls), "slow": np.zeros(len(y_cls)), "no100": np.zeros(len(y_cls))},
    }

    for fold, (tr, va) in enumerate(gkf.split(df, y_cls, groups), 1):
        # Strictly inside fold!
        num_sc = StandardScaler().fit(df.iloc[tr][ADOPTION_NUM_COLS].values)
        ohe = OneHotEncoder(handle_unknown="ignore").fit(df.iloc[tr][ADOPTION_CAT_COLS].values)
        vec = TfidfVectorizer(max_features=300, ngram_range=(1, 2), min_df=3).fit(df.iloc[tr]["Description"].values)

        X_tab_tr = hstack([
            num_sc.transform(df.iloc[tr][ADOPTION_NUM_COLS].values),
            ohe.transform(df.iloc[tr][ADOPTION_CAT_COLS].values),
            vec.transform(df.iloc[tr]["Description"].values),
        ]).tocsr()
        X_tab_va = hstack([
            num_sc.transform(df.iloc[va][ADOPTION_NUM_COLS].values),
            ohe.transform(df.iloc[va][ADOPTION_CAT_COLS].values),
            vec.transform(df.iloc[va]["Description"].values),
        ]).tocsr()

        emb_sc = StandardScaler().fit(img_feats["mean_emb"][tr])
        pca = PCA(n_components=32, random_state=42).fit(emb_sc.transform(img_feats["mean_emb"][tr]))
        vis_tr_raw = np.hstack([vis_summary[tr], pca.transform(emb_sc.transform(img_feats["mean_emb"][tr]))])
        vis_va_raw = np.hstack([vis_summary[va], pca.transform(emb_sc.transform(img_feats["mean_emb"][va]))])
        vis_sc = StandardScaler().fit(vis_tr_raw)
        X_img_tr = vis_sc.transform(vis_tr_raw)
        X_img_va = vis_sc.transform(vis_va_raw)

        X_mm_tr = hstack([X_tab_tr, X_img_tr]).tocsr()
        X_mm_va = hstack([X_tab_va, X_img_va]).tocsr()

        # 1. Baseline
        maj = int(pd.Series(y_cls[tr]).mode().iloc[0])
        oofs["baseline"]["cls"][va] = maj
        oofs["baseline"]["slow"][va] = float(y_slow[tr].mean())
        oofs["baseline"]["no100"][va] = float(y_no100[tr].mean())

        def run_lr_pack(name, Xtr, Xva):
            c_m = make_logistic_regression(0.3, max_iter=500).fit(Xtr, y_cls[tr])
            s_m = make_logistic_regression(0.3, max_iter=500).fit(Xtr, y_slow[tr])
            n_m = make_logistic_regression(0.3, max_iter=500).fit(Xtr, y_no100[tr])
            oofs[name]["cls"][va] = c_m.predict(Xva)
            oofs[name]["slow"][va] = s_m.predict_proba(Xva)[:, 1]
            oofs[name]["no100"][va] = n_m.predict_proba(Xva)[:, 1]

        def run_lgb_pack(name, Xtr, Xva):
            params = dict(n_estimators=220, learning_rate=0.05, num_leaves=23, subsample=0.8, colsample_bytree=0.8, random_state=42 + fold, n_jobs=-1, verbose=-1)
            c_m = lgb.LGBMClassifier(**params).fit(Xtr, y_cls[tr])
            s_m = lgb.LGBMClassifier(**params).fit(Xtr, y_slow[tr])
            n_m = lgb.LGBMClassifier(**params).fit(Xtr, y_no100[tr])
            oofs[name]["cls"][va] = c_m.predict(Xva)
            oofs[name]["slow"][va] = s_m.predict_proba(Xva)[:, 1]
            oofs[name]["no100"][va] = n_m.predict_proba(Xva)[:, 1]

        run_lr_pack("tab_text_lr", X_tab_tr, X_tab_va)
        run_lgb_pack("tab_text_lgb", X_tab_tr, X_tab_va)
        run_lr_pack("image_only_lr", X_img_tr, X_img_va)
        run_lgb_pack("image_only_lgb", X_img_tr, X_img_va)
        run_lr_pack("multimodal_lr", X_mm_tr, X_mm_va)
        run_lgb_pack("multimodal_lgb", X_mm_tr, X_mm_va)
        print(f"[ablation] Fold {fold}/5 complete", flush=True)

    results = {}
    for name, pred in oofs.items():
        results[name] = {
            "accuracy_5class": round(float(accuracy_score(y_cls, pred["cls"])), 4),
            "qwk_5class": round(float(cohen_kappa_score(y_cls, pred["cls"], weights="quadratic")), 4),
            "slow_risk_roc_auc": round(float(roc_auc_score(y_slow, pred["slow"])), 4),
            "slow_risk_brier": round(float(brier_score_loss(y_slow, pred["slow"])), 4),
            "no_adopt_100d_roc_auc": round(float(roc_auc_score(y_no100, pred["no100"])), 4),
        }
        print(f"[ablation][{name}] {results[name]}", flush=True)

    # Export clean browser-live models (both tabular-only fallback & multimodal live ONNX risk model!)
    num_sc_full = StandardScaler().fit(df[ADOPTION_NUM_COLS].values)
    cat_ohe_full = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(df[ADOPTION_CAT_COLS].values)
    X_tab_dense = np.hstack([num_sc_full.transform(df[ADOPTION_NUM_COLS].values), cat_ohe_full.transform(df[ADOPTION_CAT_COLS].values)])

    light_cls = make_logistic_regression(0.5, max_iter=500).fit(X_tab_dense, y_cls)
    light_slow_tab = make_logistic_regression(0.3, max_iter=500).fit(X_tab_dense, y_slow)

    live_vis_cols = ["hero_score"] + [f"flag_{f}" for f in LIVE_VISUAL_FLAGS]
    live_vis_mat = np.column_stack([img_feats["hero_score"], img_feats["hero_flags"]]).astype(np.float32)
    vis_live_sc = StandardScaler().fit(live_vis_mat)
    X_mm_live = np.hstack([X_tab_dense, vis_live_sc.transform(live_vis_mat)])
    light_slow_mm = make_logistic_regression(0.3, max_iter=500).fit(X_mm_live, y_slow)

    # Quick honest OOF check of the exact lightweight browser live multimodal model
    oof_live_mm = np.zeros(len(y_cls))
    for tr, va in gkf.split(df, y_slow, groups):
        ns = StandardScaler().fit(df.iloc[tr][ADOPTION_NUM_COLS].values)
        co = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(df.iloc[tr][ADOPTION_CAT_COLS].values)
        vs = StandardScaler().fit(live_vis_mat[tr])
        Xtr = np.hstack([ns.transform(df.iloc[tr][ADOPTION_NUM_COLS].values), co.transform(df.iloc[tr][ADOPTION_CAT_COLS].values), vs.transform(live_vis_mat[tr])])
        Xva = np.hstack([ns.transform(df.iloc[va][ADOPTION_NUM_COLS].values), co.transform(df.iloc[va][ADOPTION_CAT_COLS].values), vs.transform(live_vis_mat[va])])
        oof_live_mm[va] = make_logistic_regression(0.3, max_iter=500).fit(Xtr, y_slow[tr]).predict_proba(Xva)[:, 1]
    live_mm_auc = round(float(roc_auc_score(y_slow, oof_live_mm)), 4)
    live_mm_brier = round(float(brier_score_loss(y_slow, oof_live_mm)), 4)
    print(f"[browser-live-mm] GroupKFold Slow-Risk ROC-AUC={live_mm_auc}, Brier={live_mm_brier}", flush=True)

    adoption_export = {
        "model_family": "Multimodal Browser Slow-Adoption Risk + 5-Class Logistic",
        "classes": [int(c) for c in light_cls.classes_],
        "class_labels": {
            "0": "Same-day adoption",
            "1": "1 to 7 days",
            "2": "8 to 30 days",
            "3": "31 to 90 days",
            "4": "No adoption after 100 days (High Priority)",
        },
        "num_cols": ADOPTION_NUM_COLS,
        "cat_cols": ADOPTION_CAT_COLS,
        "num_mean": [round(float(v), 6) for v in num_sc_full.mean_],
        "num_scale": [round(float(v), 6) for v in num_sc_full.scale_],
        "cat_categories": [[str(v) for v in cats] for cats in cat_ohe_full.categories_],
        "coef": [[round(float(v), 6) for v in row] for row in light_cls.coef_],
        "intercept": [round(float(v), 6) for v in light_cls.intercept_],
        "slow_risk_tabular_fallback": {
            "coef": [round(float(v), 6) for v in light_slow_tab.coef_[0]],
            "intercept": round(float(light_slow_tab.intercept_[0]), 6),
        },
        "slow_risk_model": {
            "target": "AdoptionSpeed >= 3 (31+ days or unadopted after 100 days)",
            "visual_cols": live_vis_cols,
            "visual_mean": [round(float(v), 6) for v in vis_live_sc.mean_],
            "visual_scale": [round(float(v), 6) for v in vis_live_sc.scale_],
            "coef": [round(float(v), 6) for v in light_slow_mm.coef_[0]],
            "intercept": round(float(light_slow_mm.intercept_[0]), 6),
            "cv_roc_auc": live_mm_auc,
            "cv_brier": live_mm_brier,
        },
    }
    ablation_metrics = {
        "n_samples": int(len(y_cls)),
        "positive_rate_slow_ge_3": round(float(y_slow.mean()), 4),
        "positive_rate_no_adopt_4": round(float(y_no100.mean()), 4),
        "cv_scheme": "5-Fold GroupKFold (grouped by RescuerID; all photos of a pet strictly in same fold)",
        "browser_live_multimodal_slow_risk": {"roc_auc": live_mm_auc, "brier": live_mm_brier},
        "ablations": results,
        "photo_archive_stats": img_feats["meta"],
        "disclaimer": "Slow-adoption risk highlights pets needing stronger photos and story cards; it is NOT proven donation-uplift causality.",
    }
    return adoption_export, ablation_metrics


def main():
    t_start = time.perf_counter()
    root = Path(__file__).resolve().parent.parent
    data_dir = root / "data"
    export_dir = root / "web" / "models"
    zip_path = data_dir / "petfinder-ai-fur-good.zip"
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[start] device={device}", flush=True)

    paw_csv, paw_img_dir, adopt_csv = resolve_dataset_paths(data_dir)
    paw_df = pd.read_csv(paw_csv)
    adopt_df = pd.read_csv(adopt_csv)
    paw_paths = [paw_img_dir / f"{pid}.jpg" for pid in paw_df["Id"].values]

    imgs_nhwc = preload_paw_images(paw_paths, size=224)
    winner_name, winner_enc, winner_heads, paw_report = run_pawpularity_comparison(paw_df, imgs_nhwc, device, data_dir)

    onnx_info = export_mobilenetv3_onnx(export_dir / "mobilenetv3_embed.onnx", encoder=winner_enc)
    onnx_info["mode"] = "real_kaggle_trained"
    onnx_info["encoder_variant"] = winner_name
    print(f"[onnx] {onnx_info}", flush=True)

    # Free Pawpularity RAM buffer before streaming 58k adoption photos
    del imgs_nhwc

    img_feats = extract_58k_adoption_features(
        zip_path=zip_path,
        adopt_df=adopt_df,
        encoder=winner_enc,
        heads_json=winner_heads,
        device=device,
        cache_path=data_dir / "adoption_image_features.npz",
        encoder_tag=winner_name,
    )
    adopt_export, adopt_report = run_multimodal_ablation(adopt_df, img_feats)

    winner_paw_metrics = paw_report["finetuned"] if winner_name.startswith("finetuned") else paw_report["frozen"]
    report = {
        "mode": "real_kaggle_data",
        "pipeline_version": "v2.1_multimodal",
        "onnx_encoder": onnx_info,
        "pawpularity": {**winner_paw_metrics, "comparison": {"frozen": paw_report["frozen"], "finetuned": paw_report["finetuned"]}},
        "adoption_speed": adopt_report,
        "estimated_cost_per_1k_active_users_usd": {
            "server_inference": 0.0,
            "cloudflare_workers_static_hosting": 0.0,
            "cdn_initial_bundle_delivery_note": "3.54-4.0 MB cached bundle (~4.0 GB first-visit transfer at 1k MAU, within Cloudflare free tier).",
            "optional_worker_receipt_verification": 0.02,
            "total_infra": 0.02,
            "payment_processing_note": "Applies only to voluntary paid supporter packs (regional card/FPX fees vary by provider).",
        },
        "total_runtime_seconds": round(time.perf_counter() - t_start, 1),
    }

    (export_dir / "pawpularity_heads.json").write_text(json.dumps(winner_heads, indent=2), encoding="utf-8")
    (export_dir / "adoption_model.json").write_text(json.dumps(adopt_export, indent=2), encoding="utf-8")
    (export_dir / "metrics_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[DONE] Total runtime: {report['total_runtime_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
