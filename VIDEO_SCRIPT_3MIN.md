# RescueReady Studio: 3-Minute Walkthrough Video Script (Target: 2:45)

**Goal:** Clear the **PetFinder.my - AI Fur Good** Top-100 video shortlist immediately by proving (1) live browser-local ONNX works on fresh photos, (2) zero server inference cost (`$0.00`), (3) real leak-free multimodal DS/ML behind the product, and (4) honest digital fundraising without scraping or pay-to-boost fees on shelters.

*Visual pacing tip: Straightforward screen recording + calm narration. No flashy effects needed (official rubric explicitly states flashy editing earns zero extra points).*

---

## [0:00 - 0:25] Hook & The Real Shelter Problem
- **Screen:** Open `https://rescueready.kittenlabs.dev` (full desktop view showing `ONNX Model Ready (Browser-Local)`, `$0 Server Inference`, `$0.02 / 1k MAU`, `0 B uploaded`).
- **Voiceover:**
  > "Small shelters and independent rescuers rarely have budget for AI APIs, photo editors, or ad tools. RescueReady Studio is a privacy-first, zero-inference-cost web app built for PetFinder.my AI Fur Good. Everything runs directly in the browser via ONNX Runtime Web, so raw pet photos never leave the user's device and server ML inference costs exactly zero dollars per 1,000 active users."

## [0:25 - 1:05] Live Working Demo on Fresh Photos (Batch Ranker + Smart Framing)
- **Screen:**
  1. Drag-drop 4 fresh pet photos (mix of vertical smartphone shots, a blurry shot, and a multi-pet shot) into the dropzone.
  2. Show the **Batch Cover Ranker** strip ranking `#1 Best Cover` vs `#2 Backup` locally in ~1 second.
  3. Show a vertical portrait photo automatically triggering **`Full Photo (No Crop)`** (zero cropped heads/ears, blurred backdrop + soft shadow), then switch to `Smart Top Fill`, adjust the **Head Position (Focal Y)** slider, and toggle **Auto-enhance light**.
- **Voiceover:**
  > "Volunteers usually snap five to eight phone photos per rescued pet. Dropping them here ranks the best cover shot locally in under a second, flags risks like group shots or blur, and fixes vertical smartphone framing automatically so ears and faces are never cropped off. One click adds balanced lighting right in the browser."

## [1:05 - 1:40] Adoption Card Studio (Wait Time + Keywords + Real QR + EN/BM/ZH)
- **Screen:**
  1. Enter `Days in Shelter` (`47`), click quick keyword chips (`Gentle`, `Indoor Calm`, `Vaccinated`), show the **live QR code** on the card bottom-right.
  2. Switch language pills **`EN` -> `BM` (Bahasa Melayu) -> `中文`**, and toggle `Square 1:1` -> `Story 9:16`.
  3. Click **Download Free Shelter Card (PNG)**.
- **Voiceover:**
  > "Each card highlights how long the pet has waited, four scannable personality chips, and a real QR code linking straight to the shelter's verified adoption or donation page. Because PetFinder.my serves a multilingual community, volunteers can switch cards between English, Bahasa Melayu, and Chinese in one click, and export Square or Story formats free forever."

## [1:40 - 2:15] Real Data Science & Leak-Free Validation (Kaggle Notebook)
- **Screen:** Cut to the public Kaggle Notebook charts/tables (real 5-fold CV results from `metrics_report.json`):
  - `MobileNetV3-Small` single-file ONNX (`<6 MB`, PyTorch vs ORT parity `<1e-4`).
  - `Pawpularity` (`9,912` photos): frozen vs fine-tuned 5-fold RMSE, 12 composition head ROC-AUCs (highlighting `Collage`, `Info`, `Human`, `Near`, `Occlusion`, `Group`).
  - `AdoptionSpeed` (`14,993` pets, **`58,311` streamed photos**): strict 5-fold `GroupKFold(RescuerID)` ablation table (`Tabular+TF-IDF` vs `Image-Only` vs `Full Multimodal`) + `Slow-Adoption Risk ROC-AUC` + multi-photo suboptimal cover statistic.
- **Voiceover:**
  > "Under the hood, we trained and compared frozen versus fine-tuned MobileNetV3-Small on all 9,912 Pawpularity photos, then streamed all 58,311 adoption photos from the starter archive to run a leak-free GroupKFold ablation grouped by RescuerID. We show honest reference percentiles rather than fake cuteness scores, and explicitly state that predicted appeal is a triage proxy, not proven direct donation uplift."

## [2:15 - 2:45] Honest Fundraising, Anti-Abuse & Operating Cost
- **Screen:** Scroll to Section 3 (*Honest Digital Fundraising & Anti-Abuse*), open the PWYW (`$3 / $10 / $25`) sandbox modal, complete one simulated receipt, then show Section 4 (*Operating Cost Calculator*).
- **Voiceover:**
  > "We never charge shelters pay-to-boost fees, never reward clicks or likes, and never scrape live PetFinder.my. Core shelter tools stay free, sustained by optional Pay-What-You-Want supporter card packs and local pet-business sponsor batches bound to allowlisted beneficiaries with idempotent receipt checks. Total infra cost is about two cents per 1,000 monthly active users. Try it live now at rescueready.kittenlabs.dev."
