/*
 * RescueReady Studio - Client-Side Inference Module (web/inference.js)
 *
 * Loads trained MobileNetV3-Small ONNX encoder (single self-contained file) +
 * Ridge / 12 Logistic composition heads + AdoptionSpeed JSON weights from ./models/.
 * Runs 100% locally in the browser via onnxruntime-web WASM (zero server uploads).
 * Falls back transparently to deterministic Canvas telemetry if ONNX is unavailable.
 */

(function (global) {
  const ORT_WASM_CDN = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/";
  const IMAGENET_MEAN = [0.485, 0.456, 0.406];
  const IMAGENET_STD = [0.229, 0.224, 0.225];

  const state = {
    mode: "heuristic_preview",
    dataMode: "unknown",
    heads: null,
    adoptionModel: null,
    metrics: null,
    ortSession: null,
    onnxError: null,
    telemetry: {
      modelVariant: "fp32",
      modelFile: "mobilenetv3_embed.onnx",
      modelSizeMb: 3.54,
      loadMs: null,
      lastInferMs: null,
    },
  };

  // Real PetFinder Pawpularity dataset reference distribution (n = 9,912, mean = 38.039, std = 20.592)
  // Ridge OOF std ≈ r * std = 0.3713 * 20.592 ≈ 7.65. Shown strictly as distribution context.
  const REF_DIST = { mean: 38.039, ridgeStd: 7.65, nPhotos: 9912 };

  function normalCdf(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp((-z * z) / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? 1 - p : p;
  }

  function computeReferencePercentile(score) {
    // Prefer exact empirical 101-point OOF quantiles exported from real 5-fold CV
    const q = state.heads && state.heads.reference_distribution && state.heads.reference_distribution.oof_quantiles;
    if (Array.isArray(q) && q.length >= 2) {
      if (score <= q[0]) return 1;
      if (score >= q[q.length - 1]) return 99;
      let lo = 0;
      let hi = q.length - 1;
      while (lo + 1 < hi) {
        const mid = (lo + hi) >> 1;
        if (q[mid] <= score) lo = mid;
        else hi = mid;
      }
      const span = Math.max(1e-6, q[hi] - q[lo]);
      const frac = (score - q[lo]) / span;
      const pct = ((lo + frac) / (q.length - 1)) * 100;
      return Math.min(99, Math.max(1, Math.round(pct)));
    }
    const z = (score - REF_DIST.mean) / REF_DIST.ridgeStd;
    return Math.min(99, Math.max(1, Math.round(normalCdf(z) * 100)));
  }

  function sigmoid(x) {
    if (x >= 0) {
      const z = Math.exp(-x);
      return 1 / (1 + z);
    }
    const z = Math.exp(x);
    return z / (1 + z);
  }

  async function tryLoadModels() {
    try {
      const ASSET_VER = "2.5";
      const [hResp, aResp, mResp] = await Promise.all([
        fetch(`./models/pawpularity_heads.json?v=${ASSET_VER}`, { cache: "default" }),
        fetch(`./models/adoption_model.json?v=${ASSET_VER}`, { cache: "default" }),
        fetch(`./models/metrics_report.json?v=${ASSET_VER}`, { cache: "default" }).catch(() => null),
      ]);
      if (hResp.ok && aResp.ok) {
        state.heads = await hResp.json();
        state.adoptionModel = await aResp.json();
        if (mResp && mResp.ok) {
          state.metrics = await mResp.json();
          state.dataMode = state.metrics.mode || "unknown";
        }
        state.mode = "json_heads_loaded";

        // Attempt to initialize real browser-local onnxruntime-web session
        // Uses verified FP32 MobileNetV3-Small (3.54 MB) because naive dynamic QUInt8 failed parity gate (cosine 0.023, Top-1 18%).
        if (global.ort && global.ort.InferenceSession) {
          try {
            global.ort.env.wasm.numThreads = 1;
            global.ort.env.wasm.wasmPaths = ORT_WASM_CDN;
            const tLoad0 = performance.now();
            state.ortSession = await global.ort.InferenceSession.create(
              `./models/mobilenetv3_embed.onnx?v=${ASSET_VER}`,
              { executionProviders: ["wasm"] }
            );
            state.telemetry.loadMs = Math.round(performance.now() - tLoad0);
            state.telemetry.modelVariant = "fp32";
            state.telemetry.modelFile = "mobilenetv3_embed.onnx";
            state.telemetry.modelSizeMb = 3.54;
            state.mode = "onnx_ready";
            state.onnxError = null;
          } catch (onnxErr) {
            state.ortSession = null;
            state.onnxError = String(onnxErr && onnxErr.message ? onnxErr.message : onnxErr);
            state.mode = "json_heads_loaded";
          }
        }
      }
    } catch (err) {
      state.onnxError = String(err && err.message ? err.message : err);
      state.mode = "heuristic_preview";
    }
    return state.mode;
  }

  function preprocessImageToTensorData(imgEl) {
    const size = 224;
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    // Matches PyTorch T.Resize((224, 224)) + ToTensor() + ImageNet Normalize
    ctx.drawImage(imgEl, 0, 0, size, size);
    const rgba = ctx.getImageData(0, 0, size, size).data;
    const plane = size * size;
    const out = new Float32Array(3 * plane);
    for (let i = 0; i < plane; i++) {
      const r = rgba[i * 4] / 255.0;
      const g = rgba[i * 4 + 1] / 255.0;
      const b = rgba[i * 4 + 2] / 255.0;
      out[i] = (r - IMAGENET_MEAN[0]) / IMAGENET_STD[0];
      out[plane + i] = (g - IMAGENET_MEAN[1]) / IMAGENET_STD[1];
      out[2 * plane + i] = (b - IMAGENET_MEAN[2]) / IMAGENET_STD[2];
    }
    return out;
  }

  // Base-rate calibrated thresholds derived from real PetFinder Pawpularity prevalences
  const NEGATIVE_THRESHOLDS = {
    Blur: 0.22,
    Collage: 0.25,
    Info: 0.25,
    Occlusion: 0.32,
    Human: 0.35,
    Group: 0.32,
  };
  const ESSENTIAL_POSITIVE_THRESHOLDS = {
    Eyes: 0.62,
    Face: 0.72,
    Near: 0.68,
  };
  const BONUS_POSITIVE_THRESHOLDS = {
    "Subject Focus": 0.15,
    Accessory: 0.20,
    Action: 0.12,
  };

  function buildTipsFromComposition(flagResults) {
    const tips = [];
    const warnings = [];
    const positives = [];

    Object.entries(flagResults).forEach(([flag, info]) => {
      const probPct = Math.round(info.prob * 100);
      if (Object.prototype.hasOwnProperty.call(NEGATIVE_THRESHOLDS, flag)) {
        const thr = NEGATIVE_THRESHOLDS[flag];
        if (info.prob >= thr) {
          warnings.push({
            score: info.prob / thr,
            ok: false,
            label: `${flag} risk (${probPct}%)`,
            detail: info.tip,
          });
        } else {
          positives.push({
            score: 1 - info.prob,
            ok: true,
            label: `Low ${flag.toLowerCase()} risk (${probPct}%)`,
            detail: info.tip,
          });
        }
      } else if (Object.prototype.hasOwnProperty.call(ESSENTIAL_POSITIVE_THRESHOLDS, flag)) {
        const thr = ESSENTIAL_POSITIVE_THRESHOLDS[flag];
        if (info.prob < thr) {
          warnings.push({
            score: (thr - info.prob) / Math.max(0.05, thr) + 0.2,
            ok: false,
            label: `Improve ${flag.toLowerCase()} (${probPct}%)`,
            detail: info.tip,
          });
        } else {
          positives.push({
            score: info.prob,
            ok: true,
            label: `${flag} strong (${probPct}%)`,
            detail: info.tip,
          });
        }
      } else if (Object.prototype.hasOwnProperty.call(BONUS_POSITIVE_THRESHOLDS, flag)) {
        // Rare bonus flags: celebrate when present, never nag when absent
        const thr = BONUS_POSITIVE_THRESHOLDS[flag];
        if (info.prob >= thr) {
          positives.push({
            score: Math.min(0.99, info.prob / Math.max(0.05, thr) * 0.45),
            ok: true,
            label: `${flag} bonus (${probPct}%)`,
            detail: info.tip,
          });
        }
      }
    });

    warnings.sort((a, b) => b.score - a.score);
    positives.sort((a, b) => b.score - a.score);

    // Show up to 3 top calibrated warnings + fill remaining up to 6 total tips with strongest positives
    warnings.slice(0, 3).forEach((w) => tips.push({ ok: false, label: w.label, detail: w.detail }));
    positives.slice(0, Math.max(2, 6 - tips.length)).forEach((p) => tips.push({ ok: true, label: p.label, detail: p.detail }));
    return tips;
  }

  function computePhotoQualityScore(flagResults, telemetry) {
    // Combines ONNX 12-flag composition probabilities (0.8536 AUC) with real exposure/sharpness telemetry
    const p = (k, def = 0) => (flagResults[k] ? flagResults[k].prob : def);
    let score = 58;
    // Composition positives
    score += 12 * p("Eyes", 0.5);
    score += 10 * p("Face", 0.5);
    score += 8 * p("Near", 0.5);
    score += 6 * p("Subject Focus", 0);
    // Composition penalties
    score -= 28 * p("Blur", 0);
    score -= 24 * p("Occlusion", 0);
    score -= 22 * p("Collage", 0);
    score -= 18 * p("Info", 0);
    score -= 14 * p("Group", 0);
    score -= 10 * p("Human", 0);

    // Real canvas lighting & sharpness check
    const meanLum = Number(telemetry?.mean ?? 128);
    const avgLap = Number(telemetry?.avgLap ?? 16);
    const std = Number(telemetry?.std ?? 50);
    if (meanLum < 75) score -= Math.min(20, (75 - meanLum) * 0.45);
    else if (meanLum < 95) score -= (95 - meanLum) * 0.25;
    else if (meanLum > 215) score -= Math.min(14, (meanLum - 215) * 0.35);
    if (avgLap < 9) score -= Math.min(22, (9 - avgLap) * 3.0);
    else if (avgLap >= 18) score += 4;
    if (std < 30) score -= Math.min(12, (30 - std) * 0.5);

    const photoQuality = Math.round(Math.min(98, Math.max(12, score)));
    const qualityVerdict =
      photoQuality >= 80
        ? "Great cover shot"
        : photoQuality >= 60
        ? "Usable, minor tweaks"
        : "Retake or pick backup";
    return { photoQuality, qualityVerdict };
  }

  async function analyzeImage(imgEl) {
    if (state.ortSession && state.heads && global.ort) {
      try {
        const tensorData = preprocessImageToTensorData(imgEl);
        const inputTensor = new global.ort.Tensor("float32", tensorData, [1, 3, 224, 224]);
        const tInfer0 = performance.now();
        const outputs = await state.ortSession.run({ image: inputTensor });
        state.telemetry.lastInferMs = Math.round(performance.now() - tInfer0);
        const emb = outputs.embedding.data;
        const mean = state.heads.scaler_mean;
        const scale = state.heads.scaler_scale;
        const n = emb.length;
        const z = new Float32Array(n);
        for (let i = 0; i < n; i++) {
          z[i] = (emb[i] - mean[i]) / Math.max(1e-6, scale[i]);
        }

        const ridge = state.heads.pawpularity_ridge;
        let rawScore = ridge.intercept;
        for (let i = 0; i < n; i++) {
          rawScore += ridge.coef[i] * z[i];
        }
        const appeal = Math.round(Math.min(100, Math.max(1, rawScore)));

        const flagResults = {};
        const compHeads = state.heads.composition_heads || {};
        Object.entries(compHeads).forEach(([flag, head]) => {
          let logit = head.intercept;
          for (let i = 0; i < n; i++) {
            logit += head.coef[i] * z[i];
          }
          flagResults[flag] = { prob: sigmoid(logit), tip: head.tip };
        });

        const canvasInfo = analyzeImageCanvas(imgEl);
        const { photoQuality, qualityVerdict } = computePhotoQualityScore(flagResults, canvasInfo.telemetry);
        const percentile = computeReferencePercentile(rawScore);
        const rankScore = Number((0.65 * photoQuality + 0.35 * rawScore).toFixed(2));
        return {
          source: "onnx",
          appeal,
          photoQuality,
          qualityVerdict,
          rankScore,
          percentile,
          rawScore: Number(rawScore.toFixed(2)),
          telemetry: canvasInfo.telemetry,
          compositionFlags: flagResults,
          tips: buildTipsFromComposition(flagResults),
        };
      } catch (err) {
        state.onnxError = String(err && err.message ? err.message : err);
      }
    }
    const fallback = analyzeImageCanvas(imgEl);
    fallback.source = "canvas_fallback";
    fallback.photoQuality = fallback.appeal;
    fallback.qualityVerdict = fallback.appeal >= 75 ? "Good preview shot" : "Check lighting & focus";
    fallback.rankScore = fallback.appeal;
    fallback.percentile = computeReferencePercentile(fallback.appeal);
    return fallback;
  }

  function analyzeImageCanvas(imgEl) {
    const size = 160;
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    const natW = imgEl.naturalWidth || imgEl.width || size;
    const natH = imgEl.naturalHeight || imgEl.height || size;
    const side = Math.min(natW, natH);
    const sx = (natW - side) / 2;
    const sy = (natH - side) / 2;
    ctx.drawImage(imgEl, sx, sy, side, side, 0, 0, size, size);

    const data = ctx.getImageData(0, 0, size, size).data;
    const gray = new Float32Array(size * size);
    let sum = 0;
    let sumSq = 0;
    for (let i = 0; i < size * size; i++) {
      const r = data[i * 4];
      const g = data[i * 4 + 1];
      const b = data[i * 4 + 2];
      const y = 0.299 * r + 0.587 * g + 0.114 * b;
      gray[i] = y;
      sum += y;
      sumSq += y * y;
    }
    const mean = sum / gray.length;
    const std = Math.sqrt(Math.max(0, sumSq / gray.length - mean * mean));

    // Laplacian sharpness proxy & center vs edge energy ratio
    let lapSum = 0;
    let centerLap = 0;
    let edgeLap = 0;
    let cCount = 0;
    let eCount = 0;
    for (let y = 1; y < size - 1; y++) {
      for (let x = 1; x < size - 1; x++) {
        const idx = y * size + x;
        const lap = Math.abs(
          gray[idx - 1] + gray[idx + 1] + gray[idx - size] + gray[idx + size] - 4 * gray[idx]
        );
        lapSum += lap;
        const inCenter = x >= 36 && x <= 124 && y >= 36 && y <= 124;
        if (inCenter) { centerLap += lap; cCount++; }
        else { edgeLap += lap; eCount++; }
      }
    }
    const avgLap = lapSum / ((size - 2) * (size - 2));
    const focusRatio = (centerLap / Math.max(1, cCount)) / Math.max(1e-3, edgeLap / Math.max(1, eCount));
    const aspectRatio = natW / Math.max(1, natH);

    // Normalize into clean interpretable Pawpularity proxy (30-95 range)
    const brightScore = 1 - Math.min(1, Math.abs(mean - 132) / 110);
    const contrastScore = Math.min(1, std / 64);
    const sharpScore = Math.min(1, avgLap / 26);
    const focusScore = Math.min(1, Math.max(0, (focusRatio - 0.85) / 0.85));
    const appeal = Math.round(
      Math.min(96, Math.max(24, 34 + 20 * brightScore + 16 * contrastScore + 18 * sharpScore + 10 * focusScore))
    );

    const tips = [
      {
        ok: sharpScore >= 0.45,
        label: sharpScore >= 0.45 ? "Sharp focus detected" : "Soft / slightly blurry image",
        detail: sharpScore >= 0.45
          ? "Fine edges look crisp around the subject."
          : "Shoot near soft window light and tap to focus on the pet's eyes.",
      },
      {
        ok: brightScore >= 0.6,
        label: brightScore >= 0.6 ? "Balanced lighting" : (mean < 100 ? "Underexposed / dim lighting" : "Overexposed highlights"),
        detail: brightScore >= 0.6
          ? "Good mid-tone brightness keeps fur texture readable on mobile feeds."
          : "Move closer to natural daylight and avoid harsh overhead backlight.",
      },
      {
        ok: focusRatio >= 1.12,
        label: focusRatio >= 1.12 ? "Strong center subject focus" : "Busy background competing with subject",
        detail: focusRatio >= 1.12
          ? "Subject detail stands out cleanly against the outer frame."
          : "Step closer or place a plain blanket behind the pet to reduce clutter.",
      },
      {
        ok: aspectRatio >= 0.72 && aspectRatio <= 1.45,
        label: aspectRatio >= 0.72 && aspectRatio <= 1.45 ? "Ideal social card framing" : "Extreme crop ratio",
        detail: aspectRatio >= 0.72 && aspectRatio <= 1.45
          ? "Crops cleanly into both 1:1 feed and 9:16 story adoption cards."
          : "Use a closer 4:5 or 1:1 photo so ears and eyes stay inside card safe zones.",
      },
    ];

    return {
      appeal,
      telemetry: { mean: Math.round(mean), std: Math.round(std), avgLap: avgLap.toFixed(1), focusRatio: focusRatio.toFixed(2) },
      tips,
    };
  }

  function predictAdoptionPriority({ type, ageMonths, fee, photoAmt, vaccinated, bio, visual }) {
    const model = state.adoptionModel;
    // Try trained JSON models when available
    if (model && model.coef && model.num_mean) {
      const numVals = [ageMonths, 1, fee, photoAmt, 0];
      const tabVec = numVals.map((v, i) => (v - model.num_mean[i]) / Math.max(1e-6, model.num_scale[i]));
      const cats = [String(type), "1", "1", String(vaccinated), "1", "1", "1"];
      model.cat_categories.forEach((allowed, ci) => {
        allowed.forEach((catVal) => {
          tabVec.push(cats[ci] === catVal ? 1 : 0);
        });
      });

      // Prefer calibrated multimodal slow-adoption risk (Speed >= 3) when live ONNX features exist
      const mm = model.slow_risk_model;
      if (mm && mm.coef && visual && visual.compositionFlags && Number.isFinite(visual.rawScore)) {
        const rawVis = [visual.rawScore];
        for (const col of mm.visual_cols.slice(1)) {
          const flagName = col.replace(/^flag_/, "");
          const fp = visual.compositionFlags[flagName];
          rawVis.push(fp ? fp.prob : 0.0);
        }
        const visVec = rawVis.map((v, i) => (v - mm.visual_mean[i]) / Math.max(1e-6, mm.visual_scale[i]));
        const fullVec = tabVec.concat(visVec);
        const logit = mm.coef.reduce((acc, w, j) => acc + w * (fullVec[j] || 0), mm.intercept);
        const slowProb = sigmoid(logit);
        const aucStr = mm.cv_roc_auc ? `, AUC ${Number(mm.cv_roc_auc).toFixed(2)}` : "";
        if (slowProb >= 0.58) {
          return {
            tier: "High Priority",
            slowProb,
            note: `${Math.round(slowProb * 100)}% chance of 31+ day wait. Prioritize cover photo & story (Local AI${aucStr}).`,
          };
        }
        if (slowProb >= 0.40) {
          return {
            tier: "Medium Priority",
            slowProb,
            note: `Moderate wait risk (${Math.round(slowProb * 100)}% for 31+ days). Strong photos help (Local AI${aucStr}).`,
          };
        }
        return {
          tier: "Fast-Match Candidate",
          slowProb,
          note: `Lower wait risk (${Math.round((1 - slowProb) * 100)}% likely adopted within 30 days; Local AI${aucStr}).`,
        };
      }

      const logits = model.coef.map((row, rIdx) =>
        row.reduce((acc, w, j) => acc + w * (tabVec[j] || 0), model.intercept[rIdx])
      );
      const maxL = Math.max(...logits);
      const exps = logits.map((l) => Math.exp(l - maxL));
      const denom = exps.reduce((a, b) => a + b, 0);
      const probs = exps.map((e) => e / denom);
      const slowProb = (probs[3] || 0) + (probs[4] || 0);
      if (slowProb >= 0.55) {
        return { tier: "High Priority", slowProb, note: `Slow-adoption risk ${Math.round(slowProb * 100)}% (tabular JSON model). Boost photo quality & bio.` };
      }
      if (slowProb >= 0.30) {
        return { tier: "Medium Priority", slowProb, note: `Moderate wait probability ${Math.round(slowProb * 100)}% (tabular JSON model).` };
      }
      return { tier: "Fast-Match Candidate", slowProb, note: `Lower wait risk (${Math.round((1 - slowProb) * 100)}% under 30d).` };
    }

    // Transparent baseline heuristic until real Kaggle weights load
    let risk = 0.25;
    if (ageMonths >= 48) risk += 0.25;
    if (ageMonths >= 84) risk += 0.15;
    if (photoAmt <= 2) risk += 0.15;
    if (vaccinated !== 1) risk += 0.12;
    if (fee >= 150) risk += 0.08;
    if ((bio || "").trim().length < 40) risk += 0.10;
    risk = Math.min(0.92, Math.max(0.08, risk));
    if (risk >= 0.58) return { tier: "High Priority", note: "Senior/sparse listing: hero card recommended." };
    if (risk >= 0.35) return { tier: "Medium Priority", note: "Add 2+ sunlit photos & personality details." };
    return { tier: "Standard Queue", note: "Strong baseline profile readiness." };
  }

  global.RescueReadyInference = {
    state,
    tryLoadModels,
    analyzeImage,
    analyzeImageCanvas,
    predictAdoptionPriority,
  };
})(window);
