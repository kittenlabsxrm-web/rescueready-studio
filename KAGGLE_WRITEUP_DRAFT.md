# RescueReady Studio: Zero-Inference-Cost Multimodal Pet Photo Coach & Honest Digital Fundraising

**Live Working App:** https://rescueready.kittenlabs.dev (no signup, 100% browser-local ONNX)  
**Demo Video (2:57, English Subtitles):** https://youtu.be/ImcqYStInOs  
**Target Awards:** Main Track + Budget Deployment Award ($5,000)  
**Open-Source Code (MIT):** https://github.com/kittenlabsxrm-web/rescueready-studio  
**Compliance:** Zero live PetFinder.my scraping; zero physical merchandise; all starter data used strictly offline for training and honest evaluation.

---

## 1. Problem & Real-World Motivation

Small animal shelters and independent rescuers rarely have budget for cloud GPU APIs, photo editors, or paid social tools. Yet photo presentation matters directly to adoption discovery. Streaming all **58,311 adoption JPEGs** from the official PetFinder.my starter archive revealed a striking practical insight:

- Across **11,577 multi-photo pet listings**, **55.01%** had a secondary photo (`-2.jpg` or later) scoring **at least 3 Pawpularity proxy points higher** than the chosen cover photo (`-1.jpg`), and **45.67%** scored at least 5 points higher (average cover gain: **+5.823 points**).

RescueReady Studio puts a privacy-first, multilingual photo coach, batch cover ranker, slow-adoption risk screener, and QR-ready adoption card studio directly in any rescuer's browser at **$0.00 server ML inference cost**.

---

## 2. System Architecture

![RescueReady Studio Engineering Dataflow](https://rescueready.kittenlabs.dev/assets/engineering-flow.png)

![RescueReady Studio Model Performance Comparison](https://rescueready.kittenlabs.dev/assets/model-comparison.png)

1. **Offline Training (RTX 5070 / Kaggle Notebook):** Trains and benchmarks lightweight vision encoders on `9,912` Pawpularity photos, then streams all `58,311` AdoptionPrediction JPEGs directly from the starter zip to run leak-free multimodal `GroupKFold(RescuerID)` ablations on `14,993` pet profiles.
2. **Zero-Cost Edge Delivery (Cloudflare Workers Static Assets):** Serves one self-contained `3.54 MB` `mobilenetv3_embed.onnx` encoder plus compact JSON heads (`~4.0 MB` total payload, cached in the browser after first load).
3. **Browser-Local Studio (`onnxruntime-web` WASM):** Volunteers drop 1 to 8 fresh pet photos. All resizing, ImageNet normalization, `576-d` embedding extraction, batch cover ranking, 12 composition diagnostics, multimodal slow-adoption risk scoring, smart non-cropping framing, QR encoding, and PNG card export run strictly on-device. **0 bytes of raw pet photos leave the device.**

---

## 3. Data Science, Modeling & Leak-Free Validation

### A. Frozen vs Multi-Task Fine-Tuning (Pawpularity, `n = 9,912`, 5-Fold KFold)
We compared frozen `MobileNetV3-Small` features (`Ridge + 12 Logistic heads`) against multi-task fine-tuning (last 5 blocks unfrozen, `HuberLoss + 0.35 * BCEWithLogitsLoss`, AMP fp16, 5 epochs/fold):
- **Frozen `MobileNetV3-Small`:** `RMSE 19.164` (vs `20.592` mean baseline), `r = 0.3714`, 12-flag mean `ROC-AUC = 0.8536`.
- **Multi-Task Fine-Tuned:** `RMSE 19.185`, `r = 0.3698`, mean `ROC-AUC = 0.8294`.

We enforced an honest CV gate and retained the **Frozen** encoder. Exported as a single self-contained ONNX file (`3.54 MB`, no external `.data` sidecar), PyTorch vs ONNX Runtime parity measured **`max_abs_diff = 1.43e-06`**.

### B. 5-Backbone Pareto Frontier (Accuracy vs Browser ONNX Size)
To verify whether a stronger vision model fits browser deployment better, we benchmarked five pretrained backbones on the exact same 5-Fold KFold split (tuning Ridge `alpha` in `{200, 500, 1500, 3000, 6000}` inside CV):

| Backbone | Params | FP32 / INT8 ONNX | Best Alpha | RMSE (vs 20.592) | Pearson r | 12-Flag Mean AUC |
|---|---:|---:|---:|---:|---:|---:|
| **MobileNetV3-Small (Deployed)** | 0.93M | 3.54 / 1.02 MB | 3000 | 19.048 | 0.3798 | **0.8536** |
| MobileNetV3-Large | 2.97M | 11.32 / 3.01 MB | 6000 | 18.761 | 0.4122 | 0.8352 |
| EfficientNet-B0 | 4.01M | 15.26 / 4.10 MB | 6000 | 18.573 | 0.4318 | 0.8254 |
| ConvNeXt-Tiny (Ref ceiling) | 27.82M | 106.18 / 26.86 MB | 6000 | 18.335 | 0.4555 | 0.8696 |
| Swin-T (Ref ceiling) | 27.52M | 107.26 / 29.28 MB | 6000 | 18.311 | 0.4579 | 0.8688 |

Key finding: `MobileNetV3-Small` achieves **higher 12-flag composition ROC-AUC (`0.8536`)** than both `MobileNetV3-Large` (`0.8352`) and `EfficientNet-B0` (`0.8254`) while remaining **30x smaller** than the 28M-parameter teacher models (`106-107 MB`), and within `0.016` AUC of the ceiling. Key composition AUCs include `Collage 0.9815`, `Info 0.9442`, `Human 0.9393`, `Near 0.9251`, `Occlusion 0.9178`, `Group 0.8802`, `Subject Focus 0.8801`, `Face 0.8325`, `Accessory 0.8052`, `Blur 0.7763`, and `Eyes 0.7710`.

### C. 58,311-Photo Multimodal `AdoptionSpeed` Ablation (`n = 14,993`)
Using strict **5-Fold `GroupKFold(RescuerID)`** (all photos of every pet stay in the same fold; all scalers, OHE, TF-IDF, and 32-component PCA fit strictly inside each training fold), we compared four feature sets:

| Model / Feature Set | 5-Class Acc | QWK | Slow-Risk (`>=3`) AUC | Brier | No-Adopt (`==4`) AUC |
|---|---:|---:|---:|---:|---:|
| Prior / Majority Baseline | 0.2654 | -0.0297 | 0.4762 | 0.2503 | 0.4623 |
| Tabular + TF-IDF (Logistic) | 0.3427 | 0.2076 | 0.6341 | 0.2368 | 0.6719 |
| Tabular + TF-IDF (LightGBM) | 0.3506 | 0.2309 | 0.6408 | 0.2358 | 0.7022 |
| Image-Only 58.3k (Logistic) | 0.3440 | 0.2461 | 0.6461 | 0.2337 | 0.6785 |
| **Full Multimodal (LightGBM)** | **0.3690** | **0.3010** | **0.6804** | **0.2256** | **0.7335** |
| **Live Browser Risk (JSON)** | n/a | n/a | **0.6604** | **0.2305** | n/a |

Adding visual features from all `58,311` photos boosted LightGBM **QWK by +0.0701**, **Slow-Adoption Risk AUC by +0.0396**, and **100-day Unadopted Risk AUC by +0.0313**. The live browser app uses a compact `~4 KB` JSON multimodal model (`AUC 0.6604`) that fuses pet metadata with the live ONNX hero score and 7 real-time visual flags.

### D. Honest Error Analysis & Modeling Caveats
- Subgroup RMSEs expose real failure modes: `Collage=1` (`19.752` vs `19.134`) and `Eyes=0` (`20.341` vs `18.804`) carry higher error than clean close-ups.
- Rare composition flags (`Action 1.0%`, `Subject Focus 2.76%`, `Accessory 6.78%`) caused noisy false warnings under flat `0.50` thresholds; we replaced those with base-rate-calibrated thresholds so the app surfaces genuine risks such as `Group`, `Blur`, and `Occlusion`.
- **Important caveat:** Predicted `Pawpularity` and `Slow-Adoption Risk` are practical triage proxies. They are **not** proven direct donation-uplift causality without a live shelter pilot. Reference percentiles use exact 101-point empirical OOF quantiles strictly for distribution context (dataset mean `38.039`).

### E. Dynamic INT8 Quantization Gate & Live Browser Telemetry (`experiments/int8_verification.json`)
To avoid assuming smaller weights automatically improve browser deployment, we ran an automated FP32 vs `quantize_dynamic(QUInt8)` parity gate on `500` real Pawpularity photos (`100` synthetic 5-photo batches, single-thread CPU):
- **Size:** `3.539 MB` (FP32) vs `1.019 MB` (INT8, `-71.2%`).
- **Accuracy Collapse:** Embedding cosine similarity collapsed to **`0.0233`**, Pawpularity Spearman rank correlation fell to **`-0.0599`**, 12-flag mean ROC-AUC dropped from **`0.9432` to `0.4864` (`-0.4568`)**, and Top-1 cover agreement in 5-photo batches dropped to **`18%`**.
- **Latency Regression:** Single-thread CPU inference was **5x slower** (`1.23 ms` FP32 vs `6.14 ms` dynamic QUInt8).
- **Decision:** Rejected dynamic QUInt8 and retained **`MobileNetV3-Small FP32` (`3.54 MB`)** with immutable edge/browser caching (`Cache-Control: public, max-age=31536000, immutable`). Live desktop browser telemetry measured **`408 ms` initial load / `17 ms` inference** and **`70 ms` warm reload / `6 ms` inference** (`0 bytes` uploaded).

### F. Live Browser Model vs Offline Research Models
For full transparency, the live web studio runs **`MobileNetV3-Small FP32` (`3.54 MB`) + `4 KB` JSON Slow-Risk model (`AUC 0.6604`)**, while the full `58.3k` LightGBM (`QWK 0.3010`, `Slow-Risk AUC 0.6804`) and `ConvNeXt-Tiny / Swin-T` rows serve strictly as offline research references.

---

## 4. Product UX & Digital Fundraising Model

RescueReady Studio ships working end-to-end features verified on desktop (`1440x900`) and mobile (`390x844`):
- **Batch Multi-Photo Cover Ranker & 1-Click 4-Photo Demo:** Drop up to 8 photos; local ONNX ranks `#1 Best Cover / #2 Backup` using a calibrated **Photo Quality Score** (`0-100`, fusing 12-flag ONNX probabilities with real exposure/sharpness telemetry) and flags risks like blur or occlusion. Visitors can also click **Try 4-Photo Batch Demo** to watch real browser-local ONNX rank clean daylight (`94/100`), dim light (`73/100`), cage-bar occlusion (`55/100`), and blur (`36/100`) live.
- **Non-Cropping Smart Card Framing & Pixel Auto-Enhance:** Auto-detects portrait photos (`aspect < 0.90`) on `Square 1:1` and switches to `Full Photo (No Crop)` with blurred matching backdrop and soft shadow. Landscape images use lower-frame-aware `detectSmartFocalY`, one-click `Auto / Top / Center / Low` framing presets, manual Focal Y/Zoom, **3 card themes** (`Forest Teal`, `Warm Terracotta`, `Sky Slate`), and cross-browser **adaptive pixel LUT auto-enhance** that visibly lifts dim shelter photos on both preview and exported PNG.
- **Adopter-First Storytelling, Localization & One-Click Publishing:** Public posters show `FREE TO ADOPT` / `FEE MYR XXX` (no internal ML score on the poster), optional `Location` (city/state), unobstructed pet photos (`Waiting X days` tucked bottom-right), grapheme-safe auto-sizing & ellipsis (`Intl.Segmenter`), editable shelter name (`localStorage` persisted), **New Pet** one-click reset, custom-bio language-mismatch notice, and a validated `http/https` client-side QR code (`4`-module quiet zone) bound to the shelter's official adoption or donation link. Switch between **English / Bahasa Melayu / Chinese / Tamil** (`Square 1:1` & IG-safe `Story 9:16` PNGs), click **Copy WhatsApp / IG Caption**, or download **Export Kit (ZIP)** (zero-dependency CRC32 ZIP bundling Square PNG, Story PNG, all 4 language captions, and `manifest.csv`).
- **Digital Fundraising (Zero Pay-to-Boost on Shelters):** Core shelter tools and QR cards remain free forever. Revenue flows from two honest paths (payment checkout simulated in sandbox, clearly labeled):
  1. **Pay-What-You-Want Supporter Packs (`$3 / $10 / $25`):** Pet lovers unlock high-res watermark-free card packs; net proceeds route to allowlisted verified rescues (regional processor and FX fees disclosed transparently, never hard-promising a single global net figure).
  2. **Sponsor-Funded Credit Batches:** Local pet shops/vets sponsor batches of shelter cards with a subtle footer attribution.
- **Anti-Abuse Controls:** Shelter beneficiary allowlist, idempotent receipt verification, zero rewards for clicks/likes/shares, and strict prohibition of presenting 2019 historical archive photos as currently adoptable pets. Live adoptable catalogs require fresh shelter-uploaded CSV/JSON feeds with `updated_at` and `expires_at` expiry checks.

---

## 5. Operating Cost Per 1,000 Monthly Active Users

| Line Item | Est. Cost / 1k MAU | Notes |
|---|---:|---|
| Server ML Inference | **$0.00** | 100% browser-local `onnxruntime-web` WASM |
| Static Hosting & CDN | **$0.00** | ~4.0 MB cached bundle (~4.0 GB first-visit transfer, within Cloudflare free tier) |
| Optional Receipt Worker | ~$0.02 | Idempotent allowlist verification for paid supporter packs |
| **Total Infra Cost** | **~$0.02 / mo** | Zero GPU bills as usage scales |
| Payment Processing | Paid orders only | Regional card/FPX fees apply strictly to voluntary paid packs |

---

## 6. Reproducibility & Next Steps
- **Live Demo:** https://rescueready.kittenlabs.dev
- **Full Experiment Logs:** `experiments/EXPERIMENT_HISTORY.md`, `experiments/backbone_pareto.json`, `experiments/run_02_metrics_report.json`
- **Source Code (MIT):** https://github.com/kittenlabsxrm-web/rescueready-studio (full ML pipeline, benchmarks, and 4-language `EN / BM / ZH / TA` web studio)
- **Security & Hardening:** Pure DOM `textContent` rendering (zero `innerHTML` interpolation), strict QR URL protocol validation (`http/https`, 240-char cap), automatic `1400px` image downscaling with `URL.revokeObjectURL` cleanup, keyboard-accessible dropzone & modals (`Escape` + backdrop close), inline SVG favicon, and OpenGraph social previews.
- **Next Milestones Before Close:** Collect honest usability feedback from initial Malaysian rescue outreach (`3` rescues contacted for blunt review) and attach any authorized quotes before the February 28, 2027 deadline.
