# RescueReady Studio — Permanent Experiment History & Logs

All experiments ran locally on `NVIDIA GeForce RTX 5070` (`CUDA`, `PyTorch 2.11.0+cu128`, `scikit-learn 1.10.0`, `lightgbm 4.7.0`, `onnx 1.24.0`, `onnxruntime 1.32.0`) on the official Kaggle **PetFinder.my - AI Fur Good** starter archives (`9,912` Pawpularity photos, `14,993` AdoptionSpeed rows, `58,311` streamed adoption JPEGs). Zero live PetFinder.my scraping.

---

## Run Inventory
| Run ID | Artifact | Purpose | Key Outcome |
|---|---|---|---|
| `run_01_v1_frozen` | `ml/train_rescueready.py` | Initial real-data baseline (`9,912` + `14,993`) | Pawpularity RMSE `19.165` vs `20.592`, 12-head AUC up to `0.9815`, `GroupKFold` LightGBM QWK `0.2358`, `3.54 MB` single ONNX (`parity 2.8e-06`) |
| `run_02_v21_multimodal_58k` | [run_02_v21_multimodal_58k.log](./run_02_v21_multimodal_58k.log), [run_02_metrics_report.json](./run_02_metrics_report.json) | Frozen vs Multi-Task Fine-Tune + `58,311`-photo multimodal `GroupKFold` ablation | Frozen beat fine-tune (`19.164` / `0.8536` AUC vs `19.185` / `0.8294` AUC); **`55.01%`** of `11,577` multi-photo pets had a better cover (`+5.823` avg pts); Multimodal LightGBM jumped **`QWK 0.2309 -> 0.3010`**, **`Slow-Risk AUC 0.6408 -> 0.6804`**, **`No-Adopt 100d AUC 0.7022 -> 0.7335`** |
| `run_03_backbone_pareto` | [run_03_backbone_pareto.log](./run_03_backbone_pareto.log), [backbone_pareto.json](./backbone_pareto.json) | 5-Backbone Pareto frontier (accuracy vs browser ONNX size) | **`mobilenet_v3_small` (`3.54 MB` FP32 / `1.02 MB` INT8)** beats `mobilenet_v3_large` & `efficientnet_b0` on 12-flag composition AUC (`0.8536` vs `0.8352`/`0.8254`) and sits within `0.016` AUC of 30x-larger `convnext_tiny` (`106 MB`) & `swin_t` (`107 MB`) |

---

## 1. Pawpularity 5-Backbone Pareto Benchmark (`n = 9,912`, 5-Fold KFold)
| Backbone | Params | FP32 ONNX | INT8 ONNX | Best Alpha | RMSE (vs 20.592) | Pearson `r` | 12-Flag Mean ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`mobilenet_v3_small` (Deployed)** | `0.93M` | `3.54 MB` | `1.02 MB` | `3000` | `19.048` | `0.3798` | **`0.8536`** |
| `mobilenet_v3_large` | `2.97M` | `11.32 MB` | `3.01 MB` | `6000` | `18.761` | `0.4122` | `0.8352` |
| `efficientnet_b0` | `4.01M` | `15.26 MB` | `4.10 MB` | `6000` | `18.573` | `0.4318` | `0.8254` |
| `convnext_tiny` *(Teacher ceiling)* | `27.82M` | `106.18 MB` | `26.86 MB` | `6000` | `18.335` | `0.4555` | `0.8696` |
| `swin_t` *(Teacher ceiling)* | `27.52M` | `107.26 MB` | `29.28 MB` | `6000` | `18.311` | `0.4579` | `0.8688` |

## 2. AdoptionSpeed Multimodal Ablation (`n = 14,993`, `58,311` Streamed JPEGs, 5-Fold `GroupKFold(RescuerID)`)
| Model / Feature Set | 5-Class Acc | 5-Class QWK | Slow-Risk (`>=3`) ROC-AUC | Brier | No-Adopt (`==4`) ROC-AUC |
|---|---:|---:|---:|---:|---:|
| Majority / Prior Baseline | `0.2654` | `-0.0297` | `0.4762` | `0.2503` | `0.4623` |
| Tabular + TF-IDF (Logistic) | `0.3427` | `0.2076` | `0.6341` | `0.2368` | `0.6719` |
| Tabular + TF-IDF (LightGBM) | `0.3506` | `0.2309` | `0.6408` | `0.2358` | `0.7022` |
| Image-Only 58.3k (Logistic) | `0.3440` | `0.2461` | `0.6461` | `0.2337` | `0.6785` |
| Image-Only 58.3k (LightGBM) | `0.3372` | `0.2290` | `0.6424` | `0.2350` | `0.6721` |
| Full Multimodal (Logistic) | `0.3664` | `0.2896` | `0.6797` | `0.2259` | `0.7228` |
| **Full Multimodal (LightGBM)** | **`0.3690`** | **`0.3010`** | **`0.6804`** | **`0.2256`** | **`0.7335`** |
| **Browser-Live Multimodal Risk (JSON)** | — | — | **`0.6604`** | **`0.2305`** | — |
