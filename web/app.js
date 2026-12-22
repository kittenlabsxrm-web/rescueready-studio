(function () {
  const SAMPLE_BIOS = {
    default_cat: {
      en: "Gentle litter-trained tabby looking for a calm indoor home.",
      bm: "Kucing tabby lembut yang terlatih pasir, mencari rumah dalaman yang tenang.",
      zh: "温顺会用猫砂的虎斑猫，正在寻找安静温暖的室内新家。",
      ta: "அமைதியான, சுத்தமான பூனை; அமைதியான வீட்டுச் சூழலைத் தேடுகிறது.",
    },
    sample_cat: {
      en: "Calm senior tabby who prefers sunny windowsills and quiet homes.",
      bm: "Kucing senior yang tenang, gemar berjemur di tepi tingkap dan rumah yang damai.",
      zh: "性格安静的资深虎斑猫，喜欢在阳光窗台打盹，适合温馨安静的家庭。",
      ta: "வெயில் படும் ஜன்னல் ஓரத்தையும் அமைதியான வீட்டையும் விரும்பும் மூத்த பூனை.",
    },
    sample_dog: {
      en: "Playful vaccinated pup who loves morning walks, belly rubs, and gentle kids.",
      bm: "Anak anjing ceria yang sudah divaksin, suka berjalan pagi, dimanja, dan mesra kanak-kanak.",
      zh: "活泼已接种疫苗的小狗，喜欢清晨散步、被摸肚皮，对小朋友很温柔。",
      ta: "தடுப்பூசி போட்ட துறுதுறுப்பான நாய்க்குட்டி; காலை நடை, குழந்தைகளுடன் விளையாடப் பிடிக்கும்.",
    },
  };

  const state = {
    format: "square",
    lang: "en",
    theme: "teal",
    cropMode: "fill",
    focalY: 0.2,
    zoom: 1.0,
    enhance: false,
    pwywAmount: 3,
    imageEl: null,
    appealScore: 50,
    photoQuality: 85,
    rankScore: 65,
    percentile: 50,
    priorityTier: "Medium Priority",
    unlocked: false,
    receiptId: null,
    batchItems: [],
    activeBatchIdx: 0,
    imageLoadId: 0,
    activeSamplePreset: "default_cat",
  };

  const PREF_KEY = "rescueready_prefs_v1";

  function loadPrefs() {
    try {
      const raw = localStorage.getItem(PREF_KEY);
      if (!raw) return null;
      return JSON.parse(raw);
    } catch (_) {
      return null;
    }
  }

  function savePrefs() {
    try {
      localStorage.setItem(
        PREF_KEY,
        JSON.stringify({
          shelterName: els.shelterName ? els.shelterName.value.trim() : "",
          petLocation: els.petLocation ? els.petLocation.value.trim() : "",
          qrUrl: els.qrUrl ? els.qrUrl.value.trim() : "",
          lang: state.lang,
          theme: state.theme,
        })
      );
    } catch (_) {}
  }

  const activeObjectUrls = new Set();

  function trackObjectUrl(url) {
    if (url && String(url).startsWith("blob:")) activeObjectUrls.add(url);
    return url;
  }

  function revokeAllObjectUrls() {
    activeObjectUrls.forEach((u) => {
      try { URL.revokeObjectURL(u); } catch (_) {}
    });
    activeObjectUrls.clear();
  }

  function clampInt(val, min, max, fallback) {
    const n = Number(val);
    if (!Number.isFinite(n)) return fallback;
    return Math.max(min, Math.min(max, Math.round(n)));
  }

  function downscaleFileToObjectUrl(file, maxSide = 1400) {
    return new Promise((resolve) => {
      const rawUrl = URL.createObjectURL(file);
      const tmpImg = new Image();
      tmpImg.onload = () => {
        const iw = tmpImg.naturalWidth || tmpImg.width || 1;
        const ih = tmpImg.naturalHeight || tmpImg.height || 1;
        const scale = Math.min(1, maxSide / Math.max(iw, ih));
        if (scale >= 0.999) {
          resolve(trackObjectUrl(rawUrl));
          return;
        }
        try {
          const c = document.createElement("canvas");
          c.width = Math.max(1, Math.round(iw * scale));
          c.height = Math.max(1, Math.round(ih * scale));
          const ctx = c.getContext("2d");
          ctx.drawImage(tmpImg, 0, 0, c.width, c.height);
          c.toBlob(
            (blob) => {
              URL.revokeObjectURL(rawUrl);
              if (blob) resolve(trackObjectUrl(URL.createObjectURL(blob)));
              else resolve(trackObjectUrl(URL.createObjectURL(file)));
            },
            "image/jpeg",
            0.88
          );
        } catch (_) {
          resolve(trackObjectUrl(rawUrl));
        }
      };
      tmpImg.onerror = () => resolve(trackObjectUrl(rawUrl));
      tmpImg.src = rawUrl;
    });
  }

  const els = {
    dropzone: document.getElementById("dropzone"),
    photoInput: document.getElementById("photoInput"),
    dropPrompt: document.getElementById("dropPrompt"),
    previewThumb: document.getElementById("previewThumb"),
    batchStrip: document.getElementById("batchStrip"),
    batchHead: document.getElementById("batchHead"),
    batchGrid: document.getElementById("batchGrid"),
    petName: document.getElementById("petName"),
    petType: document.getElementById("petType"),
    petAge: document.getElementById("petAge"),
    petFee: document.getElementById("petFee"),
    photoAmt: document.getElementById("photoAmt"),
    daysWaiting: document.getElementById("daysWaiting"),
    petVaccinated: document.getElementById("petVaccinated"),
    petBio: document.getElementById("petBio"),
    bioCharCount: document.getElementById("bioCharCount"),
    bioLangHint: document.getElementById("bioLangHint"),
    petKeywords: document.getElementById("petKeywords"),
    petLocation: document.getElementById("petLocation"),
    qrUrl: document.getElementById("qrUrl"),
    qrUrlHint: document.getElementById("qrUrlHint"),
    shelterName: document.getElementById("shelterName"),
    btnNewPet: document.getElementById("btnNewPet"),
    btnMobileJump: document.getElementById("btnMobileJump"),
    studioSection: document.getElementById("studio"),
    studioCardPanel: document.getElementById("studioCardPanel"),
    appealScore: document.getElementById("appealScore"),
    appealBar: document.getElementById("appealBar"),
    appealPercentile: document.getElementById("appealPercentile"),
    qualityVerdictBadge: document.getElementById("qualityVerdictBadge"),
    riskTier: document.getElementById("riskTier"),
    riskNote: document.getElementById("riskNote"),
    tipsList: document.getElementById("tipsList"),
    cardCanvas: document.getElementById("cardCanvas"),
    modelModeBadge: document.getElementById("modelModeBadge"),
    engineStatusNum: document.getElementById("engineStatusNum"),
    engineStatusLbl: document.getElementById("engineStatusLbl"),
    btnSampleDog: document.getElementById("btnSampleDog"),
    btnSampleCat: document.getElementById("btnSampleCat"),
    btnSampleBatch: document.getElementById("btnSampleBatch"),
    btnDownloadFree: document.getElementById("btnDownloadFree"),
    btnCopyCaption: document.getElementById("btnCopyCaption"),
    btnExportZip: document.getElementById("btnExportZip"),
    btnOpenCheckout: document.getElementById("btnOpenCheckout"),
    runtimeTelemetryLine: document.getElementById("runtimeTelemetryLine"),
    checkoutModal: document.getElementById("checkoutModal"),
    btnCloseModal: document.getElementById("btnCloseModal"),
    modalShelter: document.getElementById("modalShelter"),
    modalAmount: document.getElementById("modalAmount"),
    modalFee: document.getElementById("modalFee"),
    modalNet: document.getElementById("modalNet"),
    btnConfirmSandbox: document.getElementById("btnConfirmSandbox"),
    receiptBox: document.getElementById("receiptBox"),
    fundOwnerPane: document.getElementById("fundOwnerPane"),
    fundShelterPane: document.getElementById("fundShelterPane"),
    mauRange: document.getElementById("mauRange"),
    convRange: document.getElementById("convRange"),
    cacheRange: document.getElementById("cacheRange"),
    mauLabel: document.getElementById("mauLabel"),
    convLabel: document.getElementById("convLabel"),
    cacheLabel: document.getElementById("cacheLabel"),
    workerCost: document.getElementById("workerCost"),
    grossFunds: document.getElementById("grossFunds"),
    netFunds: document.getElementById("netFunds"),
    focalYRange: document.getElementById("focalYRange"),
    focalYLabel: document.getElementById("focalYLabel"),
    zoomRange: document.getElementById("zoomRange"),
    zoomLabel: document.getElementById("zoomLabel"),
    framingSliders: document.getElementById("framingSliders"),
    framingPresets: document.getElementById("framingPresets"),
    cropTip: document.getElementById("cropTip"),
    slidersHint: document.getElementById("slidersHint"),
    enhanceToggle: document.getElementById("enhanceToggle"),
  };

  function makeSvgSampleDataUrl(kind) {
    const isDog = kind === "dog";
    const bg1 = isDog ? "#FDE68A" : "#DBEAFE";
    const bg2 = isDog ? "#F59E0B" : "#60A5FA";
    const emoji = isDog ? "🐶" : "🐱";
    const title = isDog ? "Sample Rescue Pup" : "Sample Senior Cat";
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="900" height="720">
      <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="${bg1}"/><stop offset="100%" stop-color="${bg2}"/>
      </linearGradient></defs>
      <rect width="900" height="720" fill="url(#g)"/>
      <circle cx="450" cy="300" r="175" fill="rgba(255,255,255,0.45)"/>
      <text x="450" y="365" font-size="200" text-anchor="middle">${emoji}</text>
      <text x="450" y="545" font-family="Segoe UI,Arial" font-size="36" font-weight="700" fill="#132A2E" text-anchor="middle">${title}</text>
    </svg>`;
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  }

  function loadImageElement(src, fallbackSrc = null) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve({ img, usedSrc: src });
      img.onerror = () => {
        if (fallbackSrc && src !== fallbackSrc) {
          loadImageElement(fallbackSrc, null).then(resolve, reject);
        } else {
          reject(new Error("Image load failed"));
        }
      };
      img.src = src;
    });
  }

  function detectSmartFocalY(imgEl) {
    try {
      const s = 64;
      const c = document.createElement("canvas");
      c.width = s;
      c.height = s;
      const ctx = c.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(imgEl, 0, 0, s, s);
      const data = ctx.getImageData(0, 0, s, s).data;
      const gray = new Float32Array(s * s);
      for (let i = 0; i < s * s; i++) {
        gray[i] = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
      }
      const x0 = Math.floor(s * 0.18);
      const x1 = Math.ceil(s * 0.82);
      const rowWeights = new Float32Array(s);
      let wSum = 0;
      let ySum = 0;
      for (let y = 1; y < s - 1; y++) {
        let rowEnergy = 0;
        for (let x = x0; x < x1; x++) {
          const idx = y * s + x;
          const gx = Math.abs(gray[idx + 1] - gray[idx - 1]);
          const gy = Math.abs(gray[idx + s] - gray[idx - s]);
          rowEnergy += gx + gy;
        }
        // Emphasize strong subject detail rows over uniform sky/floor
        const weight = rowEnergy * rowEnergy;
        rowWeights[y] = weight;
        wSum += weight;
        ySum += weight * (y / (s - 1));
      }
      if (wSum <= 1e-6) return 0.25;
      const centroid = ySum / wSum;
      let cum = 0;
      let y80 = centroid;
      for (let y = 1; y < s - 1; y++) {
        cum += rowWeights[y];
        if (cum >= 0.8 * wSum) {
          y80 = y / (s - 1);
          break;
        }
      }
      if (centroid > 0.52 || y80 > 0.72) {
        return Math.min(0.78, Math.max(0.15, centroid - 0.02));
      }
      return Math.min(0.65, Math.max(0.15, centroid - 0.05));
    } catch (_) {
      return 0.25;
    }
  }

  function setActiveFocalPreset(key) {
    document.querySelectorAll("[data-focal]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.focal === key);
    });
  }

  function updateFramingGuidance() {
    const isFit = state.cropMode === "fit";
    if (els.framingPresets) els.framingPresets.classList.toggle("is-disabled", isFit);
    if (!els.cropTip) return;
    if (isFit || !state.imageEl) {
      els.cropTip.hidden = true;
      els.cropTip.textContent = "";
      return;
    }
    const iw = state.imageEl.naturalWidth || state.imageEl.width || 1;
    const ih = state.imageEl.naturalHeight || state.imageEl.height || 1;
    const aspect = iw / Math.max(1, ih);
    if (state.format === "story" && aspect > 1.15 && state.zoom <= 1.01) {
      els.cropTip.textContent = "Wide photo in Story 9:16 crops left and right. Switch to Full Photo (No Crop) or zoom in to shift vertically.";
      els.cropTip.hidden = false;
    } else if (state.format === "square" && aspect < 1.55) {
      els.cropTip.textContent = "Tip: If ears or snout sit near the edge, tap Low (Snout), Top (Ears), or Full Photo (No Crop).";
      els.cropTip.hidden = false;
    } else {
      els.cropTip.hidden = true;
      els.cropTip.textContent = "";
    }
  }

  function syncSlidersState() {
    const isFit = state.cropMode === "fit";
    els.focalYRange.disabled = isFit;
    els.zoomRange.disabled = isFit;
    if (els.framingSliders) els.framingSliders.classList.toggle("is-disabled", isFit);
    if (els.slidersHint) els.slidersHint.hidden = !isFit;
    updateFramingGuidance();
  }

  function applyAutoFraming(imgEl, respectManualCrop = false) {
    if (!imgEl) return;
    const smartY = detectSmartFocalY(imgEl);
    state.focalY = smartY;
    const pct = Math.round(smartY * 100);
    els.focalYRange.value = String(pct);
    els.focalYLabel.textContent = `${pct}%`;
    setActiveFocalPreset("auto");

    if (!respectManualCrop) {
      const iw = imgEl.naturalWidth || imgEl.width || 1;
      const ih = imgEl.naturalHeight || imgEl.height || 1;
      const aspect = iw / Math.max(1, ih);
      const desiredCrop = state.format === "square" && aspect < 0.9 ? "fit" : "fill";
      state.cropMode = desiredCrop;
      document.querySelectorAll("[data-crop]").forEach((b) => {
        b.classList.toggle("active", b.dataset.crop === desiredCrop);
      });
    }
    syncSlidersState();
  }

  async function loadImageFromSrc(src, fallbackSrc = null) {
    const loadId = ++state.imageLoadId;
    try {
      const { img, usedSrc } = await loadImageElement(src, fallbackSrc);
      if (loadId !== state.imageLoadId) return;
      state.imageEl = img;
      state.manualCropOverride = false;
      applyAutoFraming(img, false);
      els.previewThumb.src = usedSrc;
      els.previewThumb.hidden = false;
      els.dropPrompt.hidden = true;
      await recomputeAll(true);
    } catch (_) {}
  }

  function renderTips(tips) {
    els.tipsList.innerHTML = "";
    tips.forEach((t) => {
      const li = document.createElement("li");
      li.className = t.ok ? "tip-ok" : "tip-warn";
      const badge = document.createElement("span");
      badge.className = "tip-badge";
      badge.textContent = t.ok ? "✓" : "!";
      const body = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = String(t.label || "");
      const detail = document.createElement("div");
      detail.style.fontSize = "12px";
      detail.style.color = "#526569";
      detail.textContent = String(t.detail || "");
      body.appendChild(strong);
      body.appendChild(detail);
      li.appendChild(badge);
      li.appendChild(body);
      els.tipsList.appendChild(li);
    });
  }

  function renderBatchStrip() {
    if (!state.batchItems.length) {
      els.batchStrip.hidden = true;
      els.batchGrid.innerHTML = "";
      return;
    }
    els.batchStrip.hidden = false;
    els.batchHead.textContent = `Batch Cover Ranker (${state.batchItems.length} photos ranked locally by ONNX)`;
    els.batchGrid.innerHTML = "";
    state.batchItems.forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "batch-item" + (idx === state.activeBatchIdx ? " active" : "");
      btn.setAttribute("aria-pressed", idx === state.activeBatchIdx ? "true" : "false");

      const img = document.createElement("img");
      img.src = item.src;
      img.alt = String(item.name || `Photo ${idx + 1}`);

      const rankDiv = document.createElement("div");
      rankDiv.className = "batch-rank";
      rankDiv.textContent = idx === 0 ? "#1 Best Cover" : `#${idx + 1} Backup`;

      const metaDiv = document.createElement("div");
      metaDiv.className = "batch-meta";
      metaDiv.textContent = `Quality ${item.result.photoQuality ?? item.result.appeal}/100`;

      const topWarn = item.result.tips.find((t) => !t.ok);
      const flagDiv = document.createElement("div");
      flagDiv.className = "batch-flag";
      flagDiv.textContent = topWarn ? topWarn.label : "Clean framing";

      btn.appendChild(img);
      btn.appendChild(rankDiv);
      btn.appendChild(metaDiv);
      btn.appendChild(flagDiv);

      btn.addEventListener("click", () => {
        state.activeBatchIdx = idx;
        state.imageLoadId++;
        state.imageEl = item.img;
        state._lastImageEl = item.img;
        state.manualCropOverride = false;
        applyAutoFraming(item.img, false);
        state.appealScore = item.result.appeal;
        state.percentile = item.result.percentile;
        els.previewThumb.src = item.src;
        els.previewThumb.hidden = false;
        els.dropPrompt.hidden = true;
        updateScoreDisplay(item.result);
        renderBatchStrip();
        recomputeAll(false);
      });
      els.batchGrid.appendChild(btn);
    });
  }

  async function handleFiles(fileList) {
    const files = Array.from(fileList || []).filter((f) => f.type.startsWith("image/")).slice(0, 8);
    if (!files.length) return;
    revokeAllObjectUrls();
    if (files.length === 1) {
      state.batchItems = [];
      renderBatchStrip();
      const objUrl = await downscaleFileToObjectUrl(files[0]);
      await loadImageFromSrc(objUrl);
      els.photoAmt.value = "1";
      return;
    }

    els.batchStrip.hidden = false;
    els.batchHead.textContent = `Analyzing ${files.length} photos locally with ONNX...`;
    els.batchGrid.innerHTML = "";

    const loaded = [];
    for (const file of files) {
      try {
        const objUrl = await downscaleFileToObjectUrl(file);
        const { img } = await loadImageElement(objUrl);
        const result = await window.RescueReadyInference.analyzeImage(img);
        loaded.push({ name: file.name, src: objUrl, img, result });
      } catch (_) {}
    }
    if (!loaded.length) {
      els.batchHead.textContent = "Could not decode selected image files (try JPG or PNG).";
      return;
    }
    loaded.sort((a, b) => (b.result.rankScore ?? b.result.appeal) - (a.result.rankScore ?? a.result.appeal) || b.result.rawScore - a.result.rawScore);
    state.batchItems = loaded;
    state.activeBatchIdx = 0;
    const best = loaded[0];
    state.imageLoadId++;
    state.imageEl = best.img;
    state._lastImageEl = best.img;
    state.manualCropOverride = false;
    applyAutoFraming(best.img, false);
    state.appealScore = best.result.appeal;
    state.percentile = best.result.percentile;
    els.previewThumb.src = best.src;
    els.previewThumb.hidden = false;
    els.dropPrompt.hidden = true;
    els.photoAmt.value = String(loaded.length);
    updateScoreDisplay(best.result);
    renderBatchStrip();
    recomputeAll(false);
  }

  function formatOrdinal(n) {
    const v = Math.round(Number(n) || 0);
    const mod100 = v % 100;
    if (mod100 >= 11 && mod100 <= 13) return `${v}th`;
    const mod10 = v % 10;
    if (mod10 === 1) return `${v}st`;
    if (mod10 === 2) return `${v}nd`;
    if (mod10 === 3) return `${v}rd`;
    return `${v}th`;
  }

  function updateScoreDisplay(res) {
    state.appealScore = res.appeal;
    state.photoQuality = res.photoQuality ?? res.appeal;
    state.rankScore = res.rankScore ?? res.appeal;
    state.percentile = res.percentile || 50;
    state.lastVisualResult = res;
    els.appealScore.textContent = String(state.photoQuality);
    els.appealBar.style.width = `${state.photoQuality}%`;
    if (els.qualityVerdictBadge) {
      const verdict = res.qualityVerdict || (state.photoQuality >= 80 ? "Great cover shot" : state.photoQuality >= 60 ? "Usable, minor tweaks" : "Retake or pick backup");
      els.qualityVerdictBadge.textContent = verdict;
      els.qualityVerdictBadge.classList.toggle("is-mid", state.photoQuality >= 60 && state.photoQuality < 80);
      els.qualityVerdictBadge.classList.toggle("is-low", state.photoQuality < 60);
    }
    const ref = window.RescueReadyInference.state.heads?.reference_distribution;
    const meanLbl = ref && ref.target_mean ? Math.round(ref.target_mean) : 38;
    els.appealPercentile.textContent = `Pawpularity proxy: ${res.appeal} (avg ${meanLbl}; use to compare shots of same pet)`;
    renderTips(res.tips);
    updateTelemetryDisplay();
  }

  function updateTelemetryDisplay() {
    if (!els.runtimeTelemetryLine) return;
    const tel = window.RescueReadyInference.state.telemetry || {};
    const variant = String(tel.modelVariant || "fp32").toUpperCase();
    const sizeTxt = tel.modelSizeMb ? `${Number(tel.modelSizeMb).toFixed(2)} MB` : "3.54 MB";
    if (tel.loadMs != null) {
      const inferTxt = tel.lastInferMs != null ? `${tel.lastInferMs} ms` : "pending";
      els.runtimeTelemetryLine.textContent = `Live device telemetry: MobileNetV3-Small ${variant} (${sizeTxt}) | session load ${tel.loadMs} ms | last photo inference ${inferTxt} | 0 bytes uploaded.`;
      if (window.RescueReadyInference.state.mode === "onnx_ready" && els.engineStatusLbl) {
        els.engineStatusLbl.textContent = `${variant} ${sizeTxt} | load ${tel.loadMs} ms | infer ${inferTxt}`;
      }
    }
  }

  function getActiveShelterLabel() {
    const val = els.shelterName ? els.shelterName.value.trim() : "";
    return val || "Demo Shelter";
  }

  function syncQuickChipsActive() {
    const cur = new Set(parseKeywords().map((k) => k.toLowerCase()));
    document.querySelectorAll("#quickChips .chip-btn").forEach((btn) => {
      btn.classList.toggle("active", cur.has(String(btn.dataset.kw || "").toLowerCase()));
    });
  }

  function buildSocialCaption(lang) {
    const name = els.petName.value.trim() || "Sweet Pet";
    const isDog = els.petType.value === "1";
    const ageNum = clampInt(els.petAge.value, 1, 300, 12);
    const fee = clampInt(els.petFee.value, 0, 10000, 0);
    const days = clampInt(els.daysWaiting.value, 0, 3650, 0);
    const loc = els.petLocation ? els.petLocation.value.trim() : "";
    const vac = els.petVaccinated.value === "1";
    const bio = els.petBio.value.trim();
    const kws = parseKeywords();
    const shelter = getActiveShelterLabel();
    const url = els.qrUrl.value.trim() || "https://rescueready.kittenlabs.dev/#demo-shelter";
    const tagStr = kws.map((k) => `#${k.replace(/[^a-zA-Z0-9]+/g, "")}`).filter((t) => t.length > 1).join(" ");
    const locPart = loc ? `, ${loc}` : "";

    if (lang === "bm") {
      const sp = isDog ? "Anjing" : "Kucing";
      const ageTxt = ageNum >= 12 ? `${(ageNum / 12).toFixed(1)} tahun` : `${ageNum} bulan`;
      const vacTxt = vac ? "Sudah divaksin" : els.petVaccinated.value === "2" ? "Belum divaksin" : "Semak status vaksin";
      const feeTxt = fee > 0 ? `MYR ${fee}` : "Percuma";
      const waitTxt = days > 0 ? `\nMenunggu rumah baru: ${days} hari` : "";
      return `Jom ambil angkat ${name}! (${sp}, ${ageTxt}${locPart})\n${vacTxt} | Yuran: ${feeTxt}${waitTxt}\n\n${bio}\n\nAmbil angkat dari: ${shelter}\nPautan rasmi: ${url}${tagStr ? `\n${tagStr}` : ""}\n#AdoptDontShop #RescueReady`;
    }
    if (lang === "zh") {
      const sp = isDog ? "狗狗" : "猫咪";
      const ageTxt = ageNum >= 12 ? `${(ageNum / 12).toFixed(1)} 岁` : `${ageNum} 个月`;
      const vacTxt = vac ? "已接种疫苗" : els.petVaccinated.value === "2" ? "未接种疫苗" : "需核实疫苗状态";
      const feeTxt = fee > 0 ? `MYR ${fee}` : "免费领养";
      const waitTxt = days > 0 ? `\n已在救助站等待：${days} 天` : "";
      return `领养代替购买 | 认识 ${name}（${sp}，${ageTxt}${loc ? `，${loc}` : ""}）\n${vacTxt} | 领养费：${feeTxt}${waitTxt}\n\n${bio}\n\n领养机构：${shelter}\n官方领养/助养链接：${url}${tagStr ? `\n${tagStr}` : ""}\n#领养代替购买 #RescueReady`;
    }
    if (lang === "ta") {
      const sp = isDog ? "நாய்" : "பூனை";
      const ageTxt = ageNum >= 12 ? `${(ageNum / 12).toFixed(1)} வயது` : `${ageNum} மாதம்`;
      const vacTxt = vac ? "தடுப்பூசி போடப்பட்டுள்ளது" : els.petVaccinated.value === "2" ? "தடுப்பூசி இல்லை" : "தடுப்பூசி நிலை சரிபார்க்கவும்";
      const feeTxt = fee > 0 ? `MYR ${fee}` : "இலவசம்";
      const waitTxt = days > 0 ? `\nகாத்திருப்பு: ${days} நாட்கள்` : "";
      return `தத்தெடுக்க வாருங்கள்: ${name} (${sp}, ${ageTxt}${locPart})\n${vacTxt} | கட்டணம்: ${feeTxt}${waitTxt}\n\n${bio}\n\nதத்தெடுப்பு: ${shelter}\nஅதிகாரப்பூர்வ இணைப்பு: ${url}${tagStr ? `\n${tagStr}` : ""}\n#AdoptDontShop #RescueReady`;
    }
    const sp = isDog ? "Dog" : "Cat";
    const ageTxt = ageNum >= 12 ? `${(ageNum / 12).toFixed(1)} yrs` : `${ageNum} mo`;
    const vacTxt = vac ? "Vaccinated" : els.petVaccinated.value === "2" ? "Not vaccinated" : "Check vet status";
    const feeTxt = fee > 0 ? `MYR ${fee}` : "Free";
    const waitTxt = days > 0 ? `\nWaiting for a home: ${days} day${days === 1 ? "" : "s"}` : "";
    return `Meet ${name} (${sp}, ${ageTxt}${locPart})\n${vacTxt} | Adoption fee: ${feeTxt}${waitTxt}\n\n${bio}\n\nAdopt from: ${shelter}\nOfficial link: ${url}${tagStr ? `\n${tagStr}` : ""}\n#AdoptDontShop #RescueReady`;
  }

  function csvCell(val) {
    const s = String(val ?? "").replace(/"/g, '""');
    return `"${s}"`;
  }

  function canvasToPngBytes(canvas) {
    return new Promise((resolve) => {
      canvas.toBlob(async (blob) => {
        if (!blob) {
          resolve(new Uint8Array());
          return;
        }
        resolve(new Uint8Array(await blob.arrayBuffer()));
      }, "image/png");
    });
  }

  async function copyActiveCaption() {
    const text = buildSocialCaption(state.lang);
    let copied = false;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (_) {}
    }
    if (!copied) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        copied = document.execCommand("copy");
      } catch (_) {}
      document.body.removeChild(ta);
    }
    if (els.btnCopyCaption) {
      const prev = els.btnCopyCaption.textContent;
      els.btnCopyCaption.textContent = copied ? "Copied Caption!" : "Copy Ready (check permissions)";
      setTimeout(() => { els.btnCopyCaption.textContent = prev; }, 2000);
    }
  }

  async function exportKitZip() {
    if (!window.RescueReadyZip || !els.btnExportZip) return;
    const prevLbl = els.btnExportZip.textContent;
    els.btnExportZip.disabled = true;
    els.btnExportZip.textContent = "Building ZIP...";
    try {
      const slug = (els.petName.value || "pet").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "pet";
      const shelterLabel = getActiveShelterLabel();
      const baseOpts = {
        lang: state.lang,
        theme: state.theme,
        cropMode: state.cropMode,
        focalY: state.focalY,
        zoom: state.zoom,
        enhance: state.enhance,
        imageEl: state.imageEl,
        appealScore: state.appealScore,
        priorityTier: state.priorityTier,
        daysWaiting: Number(els.daysWaiting.value) || 0,
        keywords: parseKeywords(),
        qrUrl: els.qrUrl.value.trim(),
        petName: els.petName.value.trim(),
        petType: els.petType.value,
        ageMonths: Number(els.petAge.value) || 1,
        fee: Number(els.petFee.value) || 0,
        vaccinated: els.petVaccinated.value,
        bio: els.petBio.value.trim(),
        shelterLabel,
        unlocked: state.unlocked,
      };
      const off = document.createElement("canvas");
      const entries = [];

      window.RescueReadyCard.drawAdoptionCard(off, { ...baseOpts, format: "square" });
      entries.push({ name: `01_${slug}_square_${state.lang}.png`, data: await canvasToPngBytes(off) });

      window.RescueReadyCard.drawAdoptionCard(off, { ...baseOpts, format: "story" });
      entries.push({ name: `01_${slug}_story_${state.lang}.png`, data: await canvasToPngBytes(off) });

      if (state.batchItems.length > 1) {
        const extras = state.batchItems.slice(0, 3);
        for (let i = 0; i < extras.length; i++) {
          const item = extras[i];
          if (item.img === state.imageEl) continue;
          window.RescueReadyCard.drawAdoptionCard(off, {
            ...baseOpts,
            format: "square",
            imageEl: item.img,
            appealScore: item.result.appeal,
          });
          entries.push({ name: `0${i + 1}_${slug}_rank${i + 1}_square.png`, data: await canvasToPngBytes(off) });
        }
      }

      const captionsDoc = [
        "=== ENGLISH (EN) ===",
        buildSocialCaption("en"),
        "",
        "=== BAHASA MELAYU (BM) ===",
        buildSocialCaption("bm"),
        "",
        "=== CHINESE (ZH) ===",
        buildSocialCaption("zh"),
        "",
        "=== TAMIL (TA) ===",
        buildSocialCaption("ta"),
        "",
      ].join("\n");
      entries.push({ name: "captions_EN_BM_ZH_TA.txt", data: captionsDoc });

      const header = ["pet_name", "location", "species", "age_months", "vaccinated", "fee_myr", "days_waiting", "photo_quality", "pawpularity_proxy", "priority_tier", "active_lang", "shelter", "official_url", "bio"].join(",");
      const row = [
        els.petName.value.trim(),
        els.petLocation ? els.petLocation.value.trim() : "",
        els.petType.value === "1" ? "Dog" : "Cat",
        clampInt(els.petAge.value, 1, 300, 12),
        els.petVaccinated.value === "1" ? "Yes" : els.petVaccinated.value === "2" ? "No" : "Not sure",
        clampInt(els.petFee.value, 0, 10000, 0),
        clampInt(els.daysWaiting.value, 0, 3650, 0),
        state.photoQuality,
        state.appealScore,
        state.priorityTier,
        state.lang,
        shelterLabel,
        els.qrUrl.value.trim(),
        els.petBio.value.trim(),
      ].map(csvCell).join(",");
      entries.push({ name: "manifest.csv", data: `${header}\n${row}\n` });

      const zipBlob = window.RescueReadyZip.buildZipBlob(entries);
      const url = URL.createObjectURL(zipBlob);
      const a = document.createElement("a");
      a.download = `${slug}-rescueready-kit.zip`;
      a.href = url;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      els.btnExportZip.textContent = "Kit Downloaded!";
      setTimeout(() => { els.btnExportZip.textContent = prevLbl; }, 2000);
    } catch (_) {
      els.btnExportZip.textContent = "ZIP Failed";
      setTimeout(() => { els.btnExportZip.textContent = prevLbl; }, 2000);
    } finally {
      els.btnExportZip.disabled = false;
    }
  }

  function parseKeywords() {
    const seen = new Set();
    const out = [];
    for (const raw of (els.petKeywords.value || "").split(",")) {
      const k = raw.trim();
      if (!k) continue;
      const lower = k.toLowerCase();
      if (seen.has(lower)) continue;
      seen.add(lower);
      out.push(k);
      if (out.length >= 4) break;
    }
    return out;
  }

  function updateBioLangHint() {
    if (!els.bioLangHint) return;
    const isCustom = state.activeSamplePreset === null && els.petBio.value.trim().length > 0;
    if (isCustom && state.lang !== "en") {
      els.bioLangHint.textContent = "Note: Custom bio text is not auto-translated. Edit your bio above to match the selected card language.";
      els.bioLangHint.hidden = false;
    } else {
      els.bioLangHint.hidden = true;
      els.bioLangHint.textContent = "";
    }
  }

  function updateQrUrlHint() {
    if (!els.qrUrlHint || !window.RescueReadyCard || !window.RescueReadyCard.validateQrUrl) return;
    const raw = els.qrUrl.value.trim();
    if (!raw) {
      els.qrUrlHint.hidden = true;
      els.qrUrlHint.textContent = "";
      return;
    }
    const res = window.RescueReadyCard.validateQrUrl(raw);
    if (!res.ok) {
      els.qrUrlHint.textContent = res.message || "Enter a valid https:// link for the QR code.";
      els.qrUrlHint.hidden = false;
    } else {
      els.qrUrlHint.hidden = true;
      els.qrUrlHint.textContent = "";
    }
  }

  let analyzeRunId = 0;

  async function recomputeAll(imageChanged = false) {
    const runId = ++analyzeRunId;
    if (state.imageEl && (imageChanged === true || !state._lastImageEl || state._lastImageEl !== state.imageEl)) {
      state._lastImageEl = state.imageEl;
      const res = await window.RescueReadyInference.analyzeImage(state.imageEl);
      if (runId !== analyzeRunId) return;
      updateScoreDisplay(res);
    }

    const ageMonths = clampInt(els.petAge.value, 1, 300, 12);
    const fee = clampInt(els.petFee.value, 0, 10000, 0);
    const photoAmt = clampInt(els.photoAmt.value, 1, 20, 1);
    const daysWaiting = clampInt(els.daysWaiting.value, 0, 3650, 0);

    const adopt = window.RescueReadyInference.predictAdoptionPriority({
      type: Number(els.petType.value),
      ageMonths,
      fee,
      photoAmt,
      vaccinated: Number(els.petVaccinated.value),
      bio: els.petBio.value,
      visual: state.lastVisualResult || null,
    });
    state.priorityTier = adopt.tier;
    els.riskTier.textContent = adopt.tier;
    els.riskNote.textContent = adopt.note;

    const shelterLabel = getActiveShelterLabel();
    updateFramingGuidance();
    syncQuickChipsActive();
    updateBioLangHint();
    updateQrUrlHint();
    if (els.bioCharCount) {
      els.bioCharCount.textContent = `${els.petBio.value.length} / 260`;
    }
    if (els.cardCanvas) {
      const cardPet = els.petName.value.trim() || "Sweet Pet";
      els.cardCanvas.setAttribute("aria-label", `Adoption card preview for ${cardPet}`);
    }
    window.RescueReadyCard.drawAdoptionCard(els.cardCanvas, {
      format: state.format,
      lang: state.lang,
      theme: state.theme,
      cropMode: state.cropMode,
      focalY: state.focalY,
      zoom: state.zoom,
      enhance: state.enhance,
      imageEl: state.imageEl,
      appealScore: state.appealScore,
      priorityTier: state.priorityTier,
      daysWaiting,
      location: els.petLocation ? els.petLocation.value.trim() : "",
      keywords: parseKeywords(),
      qrUrl: els.qrUrl.value.trim(),
      petName: els.petName.value.trim(),
      petType: els.petType.value,
      ageMonths,
      fee,
      vaccinated: els.petVaccinated.value,
      bio: els.petBio.value.trim(),
      shelterLabel,
      unlocked: state.unlocked,
    });
  }

  function downloadCard(suffix) {
    const a = document.createElement("a");
    const slug = (els.petName.value || "pet").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "pet";
    a.download = `rescueready-${slug}-${state.format}-${state.lang}-${suffix}.png`;
    a.href = els.cardCanvas.toDataURL("image/png");
    a.click();
  }

  function computePwywCents(amt) {
    const totalCents = Math.round(Number(amt) * 100);
    const feeCents = Math.round((Number(amt) * 0.029 + 0.30) * 100);
    const netCents = Math.max(0, totalCents - feeCents);
    return { totalCents, feeCents, netCents };
  }

  function updatePwywModal() {
    const amt = state.pwywAmount;
    const { feeCents, netCents } = computePwywCents(amt);
    els.modalAmount.textContent = `$${amt.toFixed(2)} USD`;
    els.modalFee.textContent = `~$${(feeCents / 100).toFixed(2)} USD`;
    els.modalNet.textContent = `~$${(netCents / 100).toFixed(2)} USD`;
  }

  function resetForNewPet() {
    state.imageLoadId++;
    revokeAllObjectUrls();
    state.batchItems = [];
    state.activeBatchIdx = 0;
    state.imageEl = null;
    state._lastImageEl = null;
    state.lastVisualResult = null;
    state.unlocked = false;
    state.receiptId = null;
    state.activeSamplePreset = null;
    els.photoInput.value = "";
    els.previewThumb.hidden = true;
    els.previewThumb.removeAttribute("src");
    els.dropPrompt.hidden = false;
    els.petName.value = "";
    els.petAge.value = "12";
    els.petFee.value = "0";
    els.daysWaiting.value = "0";
    els.photoAmt.value = "1";
    els.petVaccinated.value = "3";
    els.petBio.value = "";
    els.petKeywords.value = "";
    els.appealScore.textContent = "--";
    els.appealBar.style.width = "0%";
    if (els.qualityVerdictBadge) {
      els.qualityVerdictBadge.textContent = "Ready";
      els.qualityVerdictBadge.classList.remove("is-mid", "is-low");
    }
    els.appealPercentile.textContent = "Drop 1 to 8 photos to analyze locally (0 bytes uploaded)";
    els.tipsList.innerHTML = "";
    renderBatchStrip();
    recomputeAll(false);
  }

  function updateCostCalc() {
    const mau = Number(els.mauRange.value);
    const conv = Number(els.convRange.value) / 100;
    const cache = Number(els.cacheRange.value) / 100;
    const paidOrders = mau * conv;
    const gross = paidOrders * 3.0;
    const stripeFees = paidOrders * 0.39;
    const workerCost = Math.max(0.02, (mau / 1000) * (1 - cache) * 0.14);
    const net = Math.max(0, gross - stripeFees - workerCost);

    els.mauLabel.textContent = mau.toLocaleString();
    els.convLabel.textContent = `${(conv * 100).toFixed(1)}%`;
    els.cacheLabel.textContent = `${Math.round(cache * 100)}%`;
    els.workerCost.textContent = `$${workerCost.toFixed(2)} / mo`;
    els.grossFunds.textContent = `$${gross.toFixed(2)} / mo`;
    els.netFunds.textContent = `$${net.toFixed(2)} / mo`;
  }

  // Wire events
  els.photoInput.addEventListener("change", (e) => handleFiles(e.target.files));

  ["dragover", "dragenter"].forEach((ev) =>
    els.dropzone.addEventListener(ev, (e) => { e.preventDefault(); els.dropzone.classList.add("dragover"); })
  );
  ["dragleave", "drop"].forEach((ev) =>
    els.dropzone.addEventListener(ev, (e) => { e.preventDefault(); els.dropzone.classList.remove("dragover"); })
  );
  els.dropzone.addEventListener("drop", (e) => handleFiles(e.dataTransfer?.files));

  els.btnSampleDog.addEventListener("click", () => {
    state.batchItems = [];
    renderBatchStrip();
    state.activeSamplePreset = "sample_dog";
    els.petName.value = "Barnaby";
    els.petType.value = "1";
    els.petAge.value = "14";
    els.petFee.value = "100";
    els.photoAmt.value = "4";
    els.daysWaiting.value = "18";
    els.petVaccinated.value = "1";
    els.petKeywords.value = "Playful, Good w/ Kids, Vaccinated, Solo Hero";
    els.petBio.value = SAMPLE_BIOS.sample_dog[state.lang] || SAMPLE_BIOS.sample_dog.en;
    loadImageFromSrc("./samples/sample-dog.jpg", makeSvgSampleDataUrl("dog"));
  });

  els.btnSampleCat.addEventListener("click", () => {
    state.batchItems = [];
    renderBatchStrip();
    state.activeSamplePreset = "sample_cat";
    els.petName.value = "Mochi";
    els.petType.value = "2";
    els.petAge.value = "78";
    els.petFee.value = "0";
    els.photoAmt.value = "1";
    els.daysWaiting.value = "47";
    els.petVaccinated.value = "1";
    els.petKeywords.value = "Gentle, Senior Sweetheart, Indoor Calm, Vaccinated";
    els.petBio.value = SAMPLE_BIOS.sample_cat[state.lang] || SAMPLE_BIOS.sample_cat.en;
    loadImageFromSrc("./samples/sample-cat.jpg", makeSvgSampleDataUrl("cat"));
  });

  function makeVariantDataUrl(baseImg, mode) {
    const w = baseImg.naturalWidth || baseImg.width || 720;
    const h = baseImg.naturalHeight || baseImg.height || 540;
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const ctx = c.getContext("2d");
    if (mode === "dim") {
      ctx.filter = "brightness(0.42) contrast(0.76) saturate(0.7)";
      ctx.drawImage(baseImg, 0, 0, w, h);
    } else if (mode === "blur") {
      ctx.filter = "blur(6px) brightness(0.9)";
      ctx.drawImage(baseImg, 0, 0, w, h);
    } else if (mode === "clutter") {
      ctx.fillStyle = "#1c1f22";
      ctx.fillRect(0, 0, w, h);
      const sw = Math.round(w * 0.56);
      const sh = Math.round(h * 0.56);
      ctx.drawImage(baseImg, Math.round((w - sw) / 2), Math.round((h - sh) / 2), sw, sh);
      // Simulated dark cage bars / frame border
      ctx.strokeStyle = "rgba(18, 18, 20, 0.72)";
      ctx.lineWidth = 10;
      for (let x = 80; x < w; x += 140) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
    } else {
      ctx.drawImage(baseImg, 0, 0, w, h);
    }
    return c.toDataURL("image/jpeg", 0.88);
  }

  async function runSampleBatchDemo() {
    if (!els.btnSampleBatch) return;
    const prevTxt = els.btnSampleBatch.textContent;
    els.btnSampleBatch.disabled = true;
    els.btnSampleBatch.textContent = "Ranking 4 photos...";
    els.batchStrip.hidden = false;
    els.batchHead.textContent = "Analyzing 4 demo shelter photos locally with ONNX...";
    els.batchGrid.innerHTML = "";
    try {
      state.activeSamplePreset = "sample_dog";
      els.petName.value = "Barnaby";
      els.petType.value = "1";
      els.petAge.value = "14";
      els.petFee.value = "100";
      els.photoAmt.value = "4";
      els.daysWaiting.value = "18";
      els.petVaccinated.value = "1";
      els.petKeywords.value = "Playful, Good w/ Kids, Vaccinated, Solo Hero";
      els.petBio.value = SAMPLE_BIOS.sample_dog[state.lang] || SAMPLE_BIOS.sample_dog.en;

      const { img: baseImg } = await loadImageElement("./samples/sample-dog.jpg", makeSvgSampleDataUrl("dog"));
      const variants = [
        { name: "01_clean_daylight.jpg", mode: "clean" },
        { name: "02_dim_shelter_light.jpg", mode: "dim" },
        { name: "03_soft_blurry.jpg", mode: "blur" },
        { name: "04_cage_bars_distant.jpg", mode: "clutter" },
      ];
      const loaded = [];
      for (const v of variants) {
        const src = makeVariantDataUrl(baseImg, v.mode);
        const { img } = await loadImageElement(src);
        const result = await window.RescueReadyInference.analyzeImage(img);
        loaded.push({ name: v.name, src, img, result });
      }
      loaded.sort((a, b) => (b.result.rankScore ?? b.result.appeal) - (a.result.rankScore ?? a.result.appeal) || b.result.rawScore - a.result.rawScore);
      state.batchItems = loaded;
      state.activeBatchIdx = 0;
      const best = loaded[0];
      state.imageLoadId++;
      state.imageEl = best.img;
      state._lastImageEl = best.img;
      state.manualCropOverride = false;
      applyAutoFraming(best.img, false);
      els.previewThumb.src = best.src;
      els.previewThumb.hidden = false;
      els.dropPrompt.hidden = true;
      updateScoreDisplay(best.result);
      renderBatchStrip();
      await recomputeAll(false);
    } finally {
      els.btnSampleBatch.disabled = false;
      els.btnSampleBatch.textContent = prevTxt;
    }
  }

  if (els.btnSampleBatch) {
    els.btnSampleBatch.addEventListener("click", runSampleBatchDemo);
  }

  document.querySelectorAll("#quickChips .chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kw = btn.dataset.kw;
      const cur = parseKeywords();
      const idx = cur.findIndex((k) => k.toLowerCase() === String(kw || "").toLowerCase());
      if (idx >= 0) {
        cur.splice(idx, 1);
      } else {
        if (cur.length >= 4) cur.shift();
        cur.push(kw);
      }
      els.petKeywords.value = cur.join(", ");
      syncQuickChipsActive();
      recomputeAll(false);
    });
  });

  els.petBio.addEventListener("input", () => {
    state.activeSamplePreset = null;
  });

  [
    els.petName,
    els.petType,
    els.petAge,
    els.petFee,
    els.photoAmt,
    els.daysWaiting,
    els.petVaccinated,
    els.petBio,
    els.petKeywords,
    els.qrUrl,
    els.shelterName,
  ].forEach((el) => {
    if (!el) return;
    el.addEventListener("input", () => {
      if (el === els.shelterName || el === els.qrUrl) savePrefs();
      recomputeAll(false);
    });
  });

  document.querySelectorAll("[data-format]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-format]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.format = btn.dataset.format;
      if (state.imageEl && !state.manualCropOverride) {
        applyAutoFraming(state.imageEl, false);
      }
      recomputeAll(false);
    });
  });

  document.querySelectorAll("[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-lang]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.lang = btn.dataset.lang;
      if (state.activeSamplePreset && SAMPLE_BIOS[state.activeSamplePreset]) {
        els.petBio.value = SAMPLE_BIOS[state.activeSamplePreset][state.lang] || SAMPLE_BIOS[state.activeSamplePreset].en;
      }
      savePrefs();
      recomputeAll(false);
    });
  });

  document.querySelectorAll("[data-theme]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-theme]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.theme = btn.dataset.theme || "teal";
      savePrefs();
      recomputeAll(false);
    });
  });

  document.querySelectorAll("[data-crop]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-crop]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.cropMode = btn.dataset.crop;
      state.manualCropOverride = true;
      syncSlidersState();
      recomputeAll(false);
    });
  });

  document.querySelectorAll("[data-focal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.focal;
      state.cropMode = "fill";
      state.manualCropOverride = true;
      document.querySelectorAll("[data-crop]").forEach((b) => {
        b.classList.toggle("active", b.dataset.crop === "fill");
      });
      if (key === "auto") {
        const smartY = state.imageEl ? detectSmartFocalY(state.imageEl) : 0.25;
        state.focalY = smartY;
        const pct = Math.round(smartY * 100);
        els.focalYRange.value = String(pct);
        els.focalYLabel.textContent = `${pct}%`;
        state.zoom = 1.0;
        els.zoomRange.value = "100";
        els.zoomLabel.textContent = "1.00x";
      } else {
        const val = Number(key);
        if (Number.isFinite(val)) {
          state.focalY = val / 100;
          els.focalYRange.value = String(val);
          els.focalYLabel.textContent = `${val}%`;
        }
      }
      setActiveFocalPreset(key);
      syncSlidersState();
      recomputeAll(false);
    });
  });

  els.focalYRange.addEventListener("input", () => {
    setActiveFocalPreset(null);
    state.focalY = Number(els.focalYRange.value) / 100;
    els.focalYLabel.textContent = `${els.focalYRange.value}%`;
    recomputeAll(false);
  });
  els.zoomRange.addEventListener("input", () => {
    state.zoom = Number(els.zoomRange.value) / 100;
    els.zoomLabel.textContent = `${state.zoom.toFixed(2)}x`;
    recomputeAll(false);
  });
  els.enhanceToggle.addEventListener("change", () => {
    state.enhance = els.enhanceToggle.checked;
    recomputeAll(false);
  });

  document.querySelectorAll("[data-fundtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-fundtab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const owner = btn.dataset.fundtab === "owner";
      els.fundOwnerPane.hidden = !owner;
      els.fundShelterPane.hidden = owner;
    });
  });

  document.querySelectorAll("[data-amount]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-amount]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.pwywAmount = Number(btn.dataset.amount);
      updatePwywModal();
    });
  });

  function closeCheckoutModal() {
    if (els.checkoutModal.hidden) return;
    els.checkoutModal.hidden = true;
    if (els.btnOpenCheckout) els.btnOpenCheckout.focus();
  }

  els.btnDownloadFree.addEventListener("click", () => downloadCard("shelter-free"));
  if (els.btnCopyCaption) els.btnCopyCaption.addEventListener("click", copyActiveCaption);
  if (els.btnExportZip) els.btnExportZip.addEventListener("click", exportKitZip);
  if (els.btnNewPet) els.btnNewPet.addEventListener("click", resetForNewPet);
  els.btnOpenCheckout.addEventListener("click", () => {
    els.modalShelter.textContent = getActiveShelterLabel();
    els.receiptBox.hidden = true;
    updatePwywModal();
    els.checkoutModal.hidden = false;
    if (els.btnCloseModal) els.btnCloseModal.focus();
  });
  els.btnCloseModal.addEventListener("click", closeCheckoutModal);
  els.checkoutModal.addEventListener("click", (e) => {
    if (e.target === els.checkoutModal) closeCheckoutModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !els.checkoutModal.hidden) closeCheckoutModal();
  });
  els.btnConfirmSandbox.addEventListener("click", () => {
    state.unlocked = true;
    state.receiptId = `RR-SANDBOX-${Date.now().toString(36).toUpperCase()}`;
    const { netCents } = computePwywCents(state.pwywAmount);
    els.receiptBox.hidden = false;
    els.receiptBox.textContent = `Simulated receipt verified: ${state.receiptId}. Est. ~$${(netCents / 100).toFixed(2)} net (varies by region) attributed to ${els.modalShelter.textContent}. Exporting high-res pack now.`;
    recomputeAll(false);
    downloadCard("supporter-pack");
  });

  if (els.petLocation) {
    els.petLocation.addEventListener("input", () => {
      savePrefs();
      recomputeAll(false);
    });
  }
  if (els.dropzone) {
    els.dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        els.photoInput.click();
      }
    });
  }
  if (els.btnMobileJump) {
    const syncMobileJump = () => {
      const studioRect = els.studioSection ? els.studioSection.getBoundingClientRect() : null;
      const inStudio = studioRect && studioRect.bottom > 180 && studioRect.top < window.innerHeight * 0.9;
      els.btnMobileJump.hidden = !inStudio;
      if (!inStudio) return;
      const cardRect = els.studioCardPanel ? els.studioCardPanel.getBoundingClientRect() : null;
      const onCard = cardRect && cardRect.top < window.innerHeight * 0.5 && cardRect.bottom > 160;
      els.btnMobileJump.textContent = onCard ? "Back to Form ↑" : "Preview Card ↓";
    };
    els.btnMobileJump.addEventListener("click", () => {
      const cardRect = els.studioCardPanel ? els.studioCardPanel.getBoundingClientRect() : null;
      const onCard = cardRect && cardRect.top < window.innerHeight * 0.5 && cardRect.bottom > 160;
      const target = onCard ? els.studioSection : els.studioCardPanel;
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    window.addEventListener("scroll", syncMobileJump, { passive: true });
    syncMobileJump();
  }
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());
  window.addEventListener("pagehide", revokeAllObjectUrls);

  document.querySelectorAll("[data-archtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-archtab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const imgEl = document.getElementById("archImg");
      if (!imgEl) return;
      const srcMap = {
        eng: "./assets/engineering-flow.png",
        cmp: "./assets/model-comparison.png",
        sys: "./assets/system-design.png",
      };
      const altMap = {
        eng: "RescueReady Studio Engineering Dataflow & Serving Diagram",
        cmp: "RescueReady Studio Model Performance Comparison Charts",
        sys: "RescueReady Studio System Architecture Overview",
      };
      const key = btn.dataset.archtab;
      imgEl.src = srcMap[key] || srcMap.eng;
      imgEl.alt = altMap[key] || altMap.eng;
    });
  });

  [els.mauRange, els.convRange, els.cacheRange].forEach((r) => r.addEventListener("input", updateCostCalc));

  // Restore saved volunteer preferences (shelter name, official link, language, theme)
  const saved = loadPrefs();
  if (saved) {
    if (saved.shelterName && els.shelterName) els.shelterName.value = saved.shelterName;
    if (saved.petLocation && els.petLocation) els.petLocation.value = saved.petLocation;
    if (saved.qrUrl && els.qrUrl) els.qrUrl.value = saved.qrUrl;
    if (saved.lang && ["en", "bm", "zh", "ta"].includes(saved.lang)) {
      state.lang = saved.lang;
      document.querySelectorAll("[data-lang]").forEach((b) => b.classList.toggle("active", b.dataset.lang === saved.lang));
      if (state.activeSamplePreset && SAMPLE_BIOS[state.activeSamplePreset]) {
        els.petBio.value = SAMPLE_BIOS[state.activeSamplePreset][state.lang] || SAMPLE_BIOS[state.activeSamplePreset].en;
      }
    }
    if (saved.theme && ["teal", "terracotta", "slate"].includes(saved.theme)) {
      state.theme = saved.theme;
      document.querySelectorAll("[data-theme]").forEach((b) => b.classList.toggle("active", b.dataset.theme === saved.theme));
    }
  }
  syncQuickChipsActive();

  // Boot
  window.RescueReadyInference.tryLoadModels().then((mode) => {
    if (mode === "onnx_ready") {
      const isReal = window.RescueReadyInference.state.dataMode === "real_kaggle_data";
      els.modelModeBadge.textContent = isReal
        ? "ONNX Model Ready (Browser-Local)"
        : "ONNX Ready (Smoke Weights)";
      els.engineStatusNum.textContent = "On-Device AI";
      els.engineStatusLbl.textContent = isReal
        ? "MobileNetV3 + Multimodal Risk running locally"
        : "MobileNetV3 ONNX active (awaiting real Kaggle training)";
    } else if (mode === "json_heads_loaded") {
      els.modelModeBadge.textContent = "JSON Heads Loaded (Awaiting ONNX Encoder)";
      els.engineStatusNum.textContent = "Hybrid";
      els.engineStatusLbl.textContent = "Adoption model loaded; awaiting real image weights";
    }
    updateCostCalc();
    updatePwywModal();
    loadImageFromSrc("./samples/sample-cat.jpg", makeSvgSampleDataUrl("cat"));
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => recomputeAll(false)).catch(() => {});
    }
  });
})();
