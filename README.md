# RescueReady Studio

Privacy-first, browser-local pet photo coach, batch cover ranker, slow-adoption risk screener, and QR-ready adoption card studio built by **KittenLabs** for the **Kaggle PetFinder.my - AI Fur Good** hackathon.

- **Live App (zero signup, $0 server ML inference):** https://rescueready.kittenlabs.dev
- **License:** MIT (`LICENSE`)
- **GitHub Repository:** `https://github.com/kittenlabsxrm-web/rescueready-studio`
- **Compliance:** Zero live PetFinder.my scraping; zero physical merchandise; starter archive used strictly offline for training and validation.

![Engineering Dataflow & Serving](assets/rescueready_engineering_flow.png)

## Key Capabilities
- **100% On-Device ONNX Inference:** Frozen `MobileNetV3-Small` exported as a single self-contained `3.54 MB` ONNX file (`opset 17`, PyTorch vs ORT `max_abs_diff = 1.43e-06`) running locally via `onnxruntime-web` WASM. Raw pet photos never leave the user's device.
- **Batch Cover Ranker:** Drop 1 to 8 fresh pet photos to rank `#1 Best Cover` vs backups locally and surface calibrated composition tips (`Blur`, `Collage`, `Group`, `Occlusion`, `Human`, `Info`, `Eyes`, `Face`, `Near`).
- **Non-Cropping Smart Card Studio:** Auto-switches portrait photos (`aspect < 0.90`) on `Square 1:1` to `Full Photo (No Crop)` with blurred matching backdrop and soft shadow. Landscape images use `detectSmartFocalY`, manual vertical shift and zoom sliders, one-click lighting enhance, optional `Days in Shelter` badge, 4 editable story keyword chips, real client-side QR codes (`qrcode.js`), and **English / Bahasa Melayu / Chinese / Tamil** card frames (`Square 1:1` and `Story 9:16` PNG export).
- **Honest Digital Fundraising:** Core shelter tools stay free forever (zero pay-to-boost fees). Optional Pay What You Want supporter packs (`$3 / $10 / $25`, sandboxed in demo) and sponsor-funded credit batches attribute funds to allowlisted verified rescues.

## Verified 5-Fold Benchmarks (RTX 5070)

![Model Performance Comparison](assets/rescueready_model_comparison.png)

- **5-Backbone Pareto (`Pawpularity`, `n = 9,912`, 5-Fold KFold):** `MobileNetV3-Small` (`3.54 MB` FP32 / `1.02 MB` INT8, tuned `alpha=3000` RMSE **`19.048`** vs `20.592` mean baseline) achieved **`0.8536`** mean 12-flag composition ROC-AUC, beating `MobileNetV3-Large` (`0.8352`) and `EfficientNet-B0` (`0.8254`), while staying 30x smaller than `ConvNeXt-Tiny` (`106 MB`, `0.8696`) and `Swin-T` (`107 MB`, `0.8688`).
- **58,311-Photo Multimodal Ablation (`AdoptionSpeed`, `n = 14,993`, 5-Fold `GroupKFold(RescuerID)`):**
  - Tabular + TF-IDF (LightGBM): `QWK 0.2309` | `Slow-Risk AUC 0.6408` | `No-Adopt 100d AUC 0.7022`
  - **Full Multimodal + 58.3k Photos (LightGBM):** **`QWK 0.3010`** | **`Slow-Risk AUC 0.6804`** | **`No-Adopt 100d AUC 0.7335`**
  - **Live Browser Multimodal Risk (JSON):** **`Slow-Risk AUC 0.6604`** (`Brier 0.2305`)
- **Multi-Photo Cover Opportunity:** Across `11,577` multi-photo listings in the starter archive, **`55.01%`** had a secondary photo scoring 3+ Pawpularity proxy points above the chosen cover (`+5.823` avg pts).

*Honest Modeling Note: Predicted photo appeal and wait-risk scores are triage proxies for rescuers, not proven direct donation-uplift causality without a live shelter pilot.*

## Operating Cost Per 1,000 Monthly Active Users
- Server ML inference: **`$0.00`** (browser-local WASM)
- Cloudflare Workers Static Assets hosting: **`$0.00`** (~4.0 MB cached bundle)
- Optional receipt verification Worker: **`~$0.02`**
- Total infra cost: **`~$0.02 / mo`** (payment processor fees apply only to voluntary paid packs)

## Repository Layout
- `web/`: Static frontend deployed to Cloudflare Workers Static Assets (`index.html`, `styles.css`, `app.js`, `inference.js`, `card-renderer.js`, `qrcode.js`, `models/`, `samples/`, `assets/`).
- `ml/`: Training, multi-task fine-tune, 58.3k-photo streaming multimodal ablation (`train_multimodal_v2.py`), and 5-backbone Pareto benchmark (`benchmark_backbones.py`).
- `experiments/`: Archived logs and verified JSON/Markdown benchmark reports.
- `kaggle_notebook/`: Self-contained Kaggle Notebook package.
- `assets/`: Diagram rendering scripts and high-DPI PNGs.
- `tests/`: Unit tests covering synthetic smoke, single-file ONNX parity (`< 1e-4`), and v2 export integrity.

## Quickstart
```bash
python -m unittest discover -s tests -v
python -m http.server 8791 --directory web
```
Full training (requires Kaggle starter archives under `./data`):
```bash
python ml/train_multimodal_v2.py
python ml/benchmark_backbones.py
```

## Contact
KittenLabs | https://kittenlabs.dev | hello@kittenlabs.dev
