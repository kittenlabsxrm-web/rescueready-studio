/*
 * RescueReady Studio v2 - HTML5 Canvas Adoption Card Renderer (web/card-renderer.js)
 * Renders crisp 1080x1080 (Square) and 1080x1920 (Story) PNG adoption cards entirely client-side
 * with non-cropping smart framing, focal-Y slider, keyword chips, wait-time badge, real QR code,
 * and EN / BM / ZH / TA localization. Zero external server calls.
 */

(function (global) {
  const FONT_STACK = "'Segoe UI', 'Nirmala UI', 'Noto Sans Tamil', 'Tamil Sangam MN', Arial, sans-serif";

  const THEMES = {
    teal: {
      bg1: "#132A2E",
      bg2: "#1D444A",
      glow: "rgba(5, 150, 105, 0.18)",
      accentText: "#34D399",
      accentSolid: "#059669",
      pillText: "#ECFDF5",
      frameBg: "#183338",
      ink: "#132A2E",
      chipText: "#17363C",
    },
    terracotta: {
      bg1: "#3B1F1B",
      bg2: "#5A2E25",
      glow: "rgba(217, 119, 6, 0.22)",
      accentText: "#FDBA74",
      accentSolid: "#D97706",
      pillText: "#FFF7ED",
      frameBg: "#2E1916",
      ink: "#3B1F1B",
      chipText: "#5A2E25",
    },
    slate: {
      bg1: "#1E293B",
      bg2: "#334155",
      glow: "rgba(56, 189, 248, 0.18)",
      accentText: "#38BDF8",
      accentSolid: "#0284C7",
      pillText: "#F0F9FF",
      frameBg: "#172030",
      ink: "#1E293B",
      chipText: "#1E3A5F",
    },
  };

  const enhanceCache = new WeakMap();

  function enhanceImageOffscreen(imgEl) {
    if (!imgEl) return imgEl;
    if (enhanceCache.has(imgEl)) return enhanceCache.get(imgEl);
    try {
      const iw = imgEl.naturalWidth || imgEl.width || 1;
      const ih = imgEl.naturalHeight || imgEl.height || 1;
      // Compute average luminance on a fast 64x64 pass
      const probe = document.createElement("canvas");
      probe.width = 64;
      probe.height = 64;
      const pctx = probe.getContext("2d", { willReadFrequently: true });
      pctx.drawImage(imgEl, 0, 0, 64, 64);
      const pdata = pctx.getImageData(0, 0, 64, 64).data;
      let lumSum = 0;
      const pCount = 64 * 64;
      for (let i = 0; i < pdata.length; i += 4) {
        lumSum += 0.299 * pdata[i] + 0.587 * pdata[i + 1] + 0.114 * pdata[i + 2];
      }
      const meanLum = lumSum / pCount;

      // Adaptive gamma/exposure lift (strong boost for dim shelter photos, gentle polish for bright ones)
      const gamma = meanLum < 120 ? Math.max(0.62, Math.log(138 / 255) / Math.log(Math.max(12, meanLum) / 255)) : 0.94;
      const contrast = meanLum < 110 ? 1.12 : 1.07;
      const sat = 1.08;

      const maxDim = 1080;
      const scale = Math.min(1, maxDim / Math.max(iw, ih));
      const ow = Math.max(1, Math.round(iw * scale));
      const oh = Math.max(1, Math.round(ih * scale));
      const out = document.createElement("canvas");
      out.width = ow;
      out.height = oh;
      const ctx = out.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(imgEl, 0, 0, ow, oh);
      const imgData = ctx.getImageData(0, 0, ow, oh);
      const d = imgData.data;

      // Precompute 256-entry LUT for gamma + contrast
      const lut = new Uint8ClampedArray(256);
      for (let v = 0; v < 256; v++) {
        const gVal = Math.pow(v / 255, gamma) * 255;
        lut[v] = Math.max(0, Math.min(255, Math.round((gVal - 128) * contrast + 128)));
      }

      for (let i = 0; i < d.length; i += 4) {
        const r = lut[d[i]];
        const g = lut[d[i + 1]];
        const b = lut[d[i + 2]];
        const l = 0.299 * r + 0.587 * g + 0.114 * b;
        d[i] = Math.max(0, Math.min(255, Math.round(l + (r - l) * sat)));
        d[i + 1] = Math.max(0, Math.min(255, Math.round(l + (g - l) * sat)));
        d[i + 2] = Math.max(0, Math.min(255, Math.round(l + (b - l) * sat)));
      }
      ctx.putImageData(imgData, 0, 0);
      enhanceCache.set(imgEl, out);
      return out;
    } catch (_) {
      return imgEl;
    }
  }

  const I18N = {
    en: {
      header: "ADOPT · DIGITAL RESCUE CARD",
      statusPill: (fee) => (fee > 0 ? `FEE MYR ${fee}` : "FREE TO ADOPT"),
      priorityHigh: "★ Priority Rescue Match",
      priorityStd: "✓ Ready for Adoption",
      waiting: (d) => `Waiting ${d} day${d === 1 ? "" : "s"}`,
      dog: "Dog",
      cat: "Cat",
      yrs: (y) => `${y} yrs`,
      mo: (m) => `${m} mo`,
      vacYes: "Vaccinated",
      vacCheck: "Check Vet Status",
      feeFree: "Free",
      feeLabel: "Fee",
      scanLabel: "Scan to Adopt / Help",
      scanCta: "Scan to Adopt or Support",
      beneficiary: "Beneficiary",
      freeFooter: "RescueReady · Free Card",
      packFooter: "SUPPORTER PACK",
      emptyPrompt: "Drop pet photos to preview",
    },
    bm: {
      header: "AMBIL ANGKAT · KAD PENYELAMAT",
      statusPill: (fee) => (fee > 0 ? `YURAN MYR ${fee}` : "AMBIL ANGKAT PERCUMA"),
      priorityHigh: "★ Keutamaan Tinggi",
      priorityStd: "✓ Sedia Diambil Angkat",
      waiting: (d) => `Menunggu ${d} hari`,
      dog: "Anjing",
      cat: "Kucing",
      yrs: (y) => `${y} thn`,
      mo: (m) => `${m} bln`,
      vacYes: "Divaksin",
      vacCheck: "Semak Status Vaksin",
      feeFree: "Percuma",
      feeLabel: "Yuran",
      scanLabel: "Imbas untuk Bantu",
      scanCta: "Imbas untuk Bantu",
      beneficiary: "Penerima",
      freeFooter: "RescueReady · Kad Percuma",
      packFooter: "PEK PENYOKONG",
      emptyPrompt: "Muat naik foto haiwan",
    },
    zh: {
      header: "领养 · 数字救助卡片",
      statusPill: (fee) => (fee > 0 ? `领养费 MYR ${fee}` : "免费领养"),
      priorityHigh: "★ 优先关注待领养",
      priorityStd: "✓ 随时可领养",
      waiting: (d) => `已等待 ${d} 天`,
      dog: "狗狗",
      cat: "猫咪",
      yrs: (y) => `${y} 岁`,
      mo: (m) => `${m} 个月`,
      vacYes: "已接种疫苗",
      vacCheck: "需核实疫苗",
      feeFree: "免费",
      feeLabel: "领养费",
      scanLabel: "扫码领养 / 助养",
      scanCta: "扫码领养或支持助养",
      beneficiary: "受助机构",
      freeFooter: "RescueReady · 免费卡",
      packFooter: "公益支持纪念版",
      emptyPrompt: "拖入宠物照片即可预览",
    },
    ta: {
      header: "தத்தெடுப்பு · மீட்பு அட்டை",
      statusPill: (fee) => (fee > 0 ? `கட்டணம் MYR ${fee}` : "இலவச தத்தெடுப்பு"),
      priorityHigh: "★ அவசர தத்தெடுப்பு",
      priorityStd: "✓ தத்தெடுக்க தயார்",
      waiting: (d) => `${d} நாட்கள் காத்திருப்பு`,
      dog: "நாய்",
      cat: "பூனை",
      yrs: (y) => `${y} வயது`,
      mo: (m) => `${m} மாதம்`,
      vacYes: "தடுப்பூசி",
      vacCheck: "தடுப்பூசி சரிபார்",
      feeFree: "இலவசம்",
      feeLabel: "கட்டணம்",
      scanLabel: "உதவ ஸ்கேன் செய்க",
      scanCta: "தத்தெடுக்க ஸ்கேன் செய்க",
      beneficiary: "நிறுவனம்",
      freeFooter: "RescueReady · இலவசம்",
      packFooter: "ஆதரவாளர் அட்டை",
      emptyPrompt: "செல்லப்பிராணி படம் சேர்க்கவும்",
    },
  };

  const KEYWORD_MAP = {
    gentle: { bm: "Lembut", zh: "温顺亲人", ta: "அமைதியானது" },
    "good w/ kids": { bm: "Mesra Kanak-kanak", zh: "亲近儿童", ta: "குழந்தை நட்பு" },
    "senior sweetheart": { bm: "Kucing/Haiwan Senior", zh: "温柔老宝贝", ta: "மூத்த செல்லம்" },
    "indoor calm": { bm: "Tenang Dalam Rumah", zh: "安静居家", ta: "வீட்டுப் பிராணி" },
    vaccinated: { bm: "Divaksin", zh: "已接种疫苗", ta: "தடுப்பூசி" },
    playful: { bm: "Ceria & Aktif", zh: "活泼爱玩", ta: "விளையாட்டு" },
    "needs foster": { bm: "Perlu Penjaga Sementara", zh: "急需寄养", ta: "வளர்ப்பு தேவை" },
    "litter-trained": { bm: "Terlatih Pasir", zh: "会用猫砂", ta: "சுத்தமானது" },
    "solo hero": { bm: "Sesuai Tunggal", zh: "独宠小能手", ta: "தனி நாயகன்" },
  };

  const SHELTER_MAP = {
    "example shelter a": { bm: "Pusat Perlindungan Contoh A", zh: "示例救助站 A", ta: "மாதிரி காப்பகம் A" },
    "community rescue kl": { bm: "Penyelamat Komuniti KL", zh: "吉隆坡社区救助", ta: "கோலாலம்பூர் மீட்பு" },
    "independent foster cohort #04": { bm: "Kumpulan Penjaga Bebas #04", zh: "独立寄养小组 #04", ta: "தனி வளர்ப்பு குழு #04" },
  };

  function localizeKeyword(kw, lang) {
    if (lang === "en") return kw;
    const entry = KEYWORD_MAP[String(kw || "").trim().toLowerCase()];
    return entry && entry[lang] ? entry[lang] : kw;
  }

  function localizeShelter(label, lang) {
    const clean = String(label || "Demo Shelter").trim();
    if (lang === "en") return clean;
    const entry = SHELTER_MAP[clean.toLowerCase()];
    return entry && entry[lang] ? entry[lang] : clean;
  }

  function wrapText(ctx, text, maxWidth, maxLines) {
    const raw = String(text || "").trim();
    if (!raw) return [];
    // Support CJK text without spaces as well as space-delimited English/Malay
    const hasSpaces = /\s/.test(raw);
    const tokens = hasSpaces ? raw.split(/\s+/).filter(Boolean) : Array.from(raw);
    const joiner = hasSpaces ? " " : "";
    const lines = [];
    let current = "";
    for (const w of tokens) {
      const test = current ? `${current}${joiner}${w}` : w;
      if (ctx.measureText(test).width > maxWidth && current) {
        lines.push(current);
        current = w;
        if (lines.length === maxLines) break;
      } else {
        current = test;
      }
    }
    if (current && lines.length < maxLines) lines.push(current);
    return lines;
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawQRCodeBlock(ctx, urlText, x, y, boxSize, caption) {
    ctx.save();
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#E5E0D8";
    ctx.lineWidth = 2;
    roundRect(ctx, x, y, boxSize, boxSize, 16);
    ctx.fill();
    ctx.stroke();

    const safeText = String(urlText || "https://rescueready.kittenlabs.dev/#demo-shelter").trim();
    if (typeof global.qrcode === "function") {
      try {
        const qr = global.qrcode(0, "M");
        qr.addData(safeText);
        qr.make();
        const count = qr.getModuleCount();
        const pad = 12;
        const cell = (boxSize - pad * 2) / count;
        ctx.fillStyle = "#132A2E";
        for (let r = 0; r < count; r++) {
          for (let c = 0; c < count; c++) {
            if (qr.isDark(r, c)) {
              ctx.fillRect(
                Math.floor(x + pad + c * cell),
                Math.floor(y + pad + r * cell),
                Math.ceil(cell),
                Math.ceil(cell)
              );
            }
          }
        }
      } catch (_) {
        ctx.fillStyle = "#526569";
        ctx.font = `700 14px ${FONT_STACK}`;
        ctx.textAlign = "center";
        ctx.fillText("QR Error", x + boxSize / 2, y + boxSize / 2);
        ctx.textAlign = "left";
      }
    }

    if (caption) {
      ctx.fillStyle = "#526569";
      ctx.font = `700 14px ${FONT_STACK}`;
      ctx.textAlign = "center";
      ctx.fillText(caption, x + boxSize / 2, y + boxSize + 22);
      ctx.textAlign = "left";
    }
    ctx.restore();
  }

  function drawAdoptionCard(canvas, opts) {
    const lang = I18N[opts.lang] ? opts.lang : "en";
    const t = I18N[lang];
    const theme = THEMES[opts.theme] || THEMES.teal;
    const isStory = opts.format === "story";
    const W = 1080;
    const H = isStory ? 1920 : 1080;
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    // Background gradient
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, theme.bg1);
    bg.addColorStop(1, theme.bg2);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Subtle decorative accent glow
    ctx.fillStyle = theme.glow;
    ctx.beginPath();
    ctx.arc(W - 90, 120, 260, 0, Math.PI * 2);
    ctx.fill();

    const isTa = lang === "ta";

    // Top bar
    ctx.fillStyle = theme.accentText;
    ctx.font = `800 ${isStory ? (isTa ? 24 : 30) : (isTa ? 22 : 26)}px ${FONT_STACK}`;
    ctx.fillText(t.header, 64, isStory ? 80 : 74);

    const statusText = t.statusPill(Number(opts.fee) || 0);
    ctx.font = `800 ${isStory ? (isTa ? 19 : 22) : (isTa ? 17 : 20)}px ${FONT_STACK}`;
    const pillH = isStory ? 52 : 46;
    const pillY = isStory ? 44 : 42;
    const statusW = Math.max(isStory ? 198 : 178, Math.ceil(ctx.measureText(statusText).width) + (isStory ? 44 : 38));
    ctx.fillStyle = "rgba(255,255,255,0.16)";
    roundRect(ctx, W - 64 - statusW, pillY, statusW, pillH, pillH / 2);
    ctx.fill();
    ctx.fillStyle = theme.pillText;
    ctx.textAlign = "center";
    ctx.fillText(statusText, W - 64 - statusW / 2, isStory ? 78 : 73);
    ctx.textAlign = "left";

    // Photo frame
    const px = 64;
    const py = isStory ? 132 : 112;
    const pw = W - 128;
    const ph = isStory ? 1100 : 515;

    ctx.save();
    roundRect(ctx, px, py, pw, ph, 28);
    ctx.fillStyle = theme.frameBg;
    ctx.fill();
    ctx.clip();

    if (opts.imageEl) {
      const renderSrc = opts.enhance ? enhanceImageOffscreen(opts.imageEl) : opts.imageEl;
      const iw = renderSrc.naturalWidth || renderSrc.width;
      const ih = renderSrc.naturalHeight || renderSrc.height;
      const cropMode = opts.cropMode === "fit" ? "fit" : "fill";
      const zoom = Math.min(1.8, Math.max(1.0, Number(opts.zoom) || 1.0));
      const focalY = Math.min(1.0, Math.max(0.0, opts.focalY !== undefined ? Number(opts.focalY) : 0.2));

      if (cropMode === "fit") {
        // Blurred tinted backdrop + 100% uncropped pet photo centered cleanly
        const bgScale = Math.max(pw / iw, ph / ih) * 1.08;
        const bw = iw * bgScale;
        const bh = ih * bgScale;
        try {
          ctx.filter = "blur(18px) brightness(0.68) saturate(0.9)";
        } catch (_) {}
        ctx.drawImage(renderSrc, px + (pw - bw) / 2, py + (ph - bh) / 2, bw, bh);
        try {
          ctx.filter = "none";
        } catch (_) {}
        const fitScale = Math.min(pw / iw, ph / ih);
        const dw = iw * fitScale;
        const dh = ih * fitScale;
        const fx = px + (pw - dw) / 2;
        const fy = py + (ph - dh) / 2;
        ctx.save();
        ctx.shadowColor = "rgba(0, 0, 0, 0.34)";
        ctx.shadowBlur = 24;
        ctx.shadowOffsetY = 6;
        ctx.drawImage(renderSrc, fx, fy, dw, dh);
        ctx.restore();
        ctx.strokeStyle = "rgba(255, 255, 255, 0.28)";
        ctx.lineWidth = 2;
        ctx.strokeRect(fx, fy, dw, dh);
      } else {
        // Smart top-biased fill so pet heads & ears are never cropped off
        const scale = Math.max(pw / iw, ph / ih) * zoom;
        const dw = iw * scale;
        const dh = ih * scale;
        const dx = px + (pw - dw) / 2;
        const maxOffsetY = ph - dh; // negative or 0
        const dy = py + maxOffsetY * focalY;
        ctx.drawImage(renderSrc, dx, dy, dw, dh);
      }
    } else {
      ctx.fillStyle = "#E5E0D8";
      ctx.fillRect(px, py, pw, ph);
      ctx.fillStyle = "#526569";
      ctx.font = `700 32px ${FONT_STACK}`;
      ctx.textAlign = "center";
      ctx.fillText(t.emptyPrompt, W / 2, py + ph / 2);
      ctx.textAlign = "left";
    }
    ctx.restore();

    // Top-left priority badge (measured dynamic width, compact corner placement)
    const badgeH = isStory ? 54 : 44;
    const badgePad = isStory ? 22 : 18;
    const badgeBaseline = py + badgePad + (isStory ? 35 : 28);
    if (opts.priorityTier) {
      const isHigh = String(opts.priorityTier).includes("High");
      const badgeText = isHigh ? t.priorityHigh : t.priorityStd;
      ctx.font = `800 ${isStory ? (isTa ? 20 : 24) : (isTa ? 17 : 20)}px ${FONT_STACK}`;
      const pillW = Math.ceil(ctx.measureText(badgeText).width) + (isStory ? 48 : 42);
      ctx.fillStyle = isHigh ? "#D97706" : theme.accentSolid;
      roundRect(ctx, px + badgePad, py + badgePad, pillW, badgeH, badgeH / 2);
      ctx.fill();
      ctx.fillStyle = "#FFFFFF";
      ctx.fillText(badgeText, px + badgePad + (isStory ? 24 : 21), badgeBaseline);
    }

    // Top-right optional Days-in-Shelter badge (only drawn when > 0)
    const days = Number(opts.daysWaiting) || 0;
    if (days > 0) {
      const waitText = t.waiting(Math.round(days));
      ctx.font = `800 ${isStory ? (isTa ? 19 : 23) : (isTa ? 16 : 19)}px ${FONT_STACK}`;
      const waitW = Math.ceil(ctx.measureText(waitText).width) + (isStory ? 42 : 36);
      ctx.fillStyle = "rgba(19, 42, 46, 0.84)";
      roundRect(ctx, px + pw - waitW - badgePad, py + badgePad, waitW, badgeH, badgeH / 2);
      ctx.fill();
      ctx.fillStyle = "#FDE68A";
      ctx.fillText(waitText, px + pw - waitW - badgePad + (isStory ? 21 : 18), badgeBaseline);
    }

    // Bottom info card
    const cy = py + ph + (isStory ? 30 : 28);
    const ch = H - cy - (isStory ? 52 : 56);
    ctx.fillStyle = "#FFFFFF";
    roundRect(ctx, 64, cy, W - 128, ch, 28);
    ctx.fill();

    const species = opts.petType === "1" ? t.dog : t.cat;
    const ageNum = Number(opts.ageMonths) || 1;
    const ageStr = ageNum >= 12 ? t.yrs((ageNum / 12).toFixed(1)) : t.mo(ageNum);
    const vacStr = opts.vaccinated === "1" ? t.vacYes : t.vacCheck;
    const feeStr = opts.fee > 0 ? `MYR ${opts.fee}` : t.feeFree;
    const meta = `${species} · ${ageStr} · ${vacStr} · ${t.feeLabel}: ${feeStr}`;
    const keywords = Array.isArray(opts.keywords)
      ? opts.keywords.map((k) => localizeKeyword(String(k).trim(), lang)).filter(Boolean).slice(0, 4)
      : [];
    const localizedShelter = localizeShelter(opts.shelterLabel || "Demo Shelter", lang);

    if (isStory) {
      // Bold full-width Story 9:16 poster typography + rich bottom QR CTA strip
      const fullW = W - 208; // 872px

      // Pet Name
      ctx.fillStyle = theme.ink;
      ctx.font = `800 76px ${FONT_STACK}`;
      const nameLines = wrapText(ctx, opts.petName || "Sweet Pet", fullW, 1);
      ctx.fillText(nameLines[0] || "Sweet Pet", 104, cy + 88);

      // Meta line
      ctx.fillStyle = theme.accentSolid;
      ctx.font = `700 ${isTa ? 25 : 31}px ${FONT_STACK}`;
      const metaLines = wrapText(ctx, meta, fullW, 1);
      ctx.fillText(metaLines[0] || meta, 104, cy + 138);

      // Keyword chips (wrap cleanly up to 2 rows, never overlapping bio)
      let bioStartY = cy + 206;
      if (keywords.length > 0) {
        let kx = 104;
        let ky = cy + 162;
        let row = 0;
        const chipH = 46;
        const chipGap = 12;
        ctx.font = `700 ${isTa ? 21 : 24}px ${FONT_STACK}`;
        for (const kw of keywords) {
          const kwW = Math.ceil(ctx.measureText(kw).width) + (isTa ? 30 : 36);
          if (kx > 104 && kx + kwW > 104 + fullW) {
            if (row >= 1) break;
            row += 1;
            kx = 104;
            ky += chipH + chipGap;
          }
          ctx.fillStyle = "#EDF2F3";
          roundRect(ctx, kx, ky, kwW, chipH, chipH / 2);
          ctx.fill();
          ctx.fillStyle = "#17363C";
          ctx.fillText(kw, kx + (isTa ? 15 : 18), ky + 31);
          kx += kwW + chipGap;
        }
        bioStartY = ky + chipH + (row === 0 ? 50 : 44);
      }

      // Bottom QR + CTA strip
      const ctaH = 190;
      const ctaY = cy + ch - 216;
      ctx.fillStyle = "#FAF8F5";
      ctx.strokeStyle = "#E5E0D8";
      ctx.lineWidth = 2;
      roundRect(ctx, 96, ctaY, W - 192, ctaH, 20);
      ctx.fill();
      ctx.stroke();

      // Bio lines (mathematically bounded above CTA strip)
      const storyBioLineH = isTa ? 40 : 44;
      const maxBioLines = Math.max(1, Math.min(3, Math.floor((ctaY - 22 - bioStartY) / storyBioLineH) + 1));
      ctx.fillStyle = "#334155";
      ctx.font = `500 ${isTa ? 28 : 33}px ${FONT_STACK}`;
      const lines = wrapText(ctx, opts.bio || "", fullW, maxBioLines);
      lines.forEach((line, i) => {
        ctx.fillText(line, 104, bioStartY + i * storyBioLineH);
      });

      // Right-side 164x164 QR code
      const qrSize = 164;
      const qrX = W - 116 - qrSize;
      const qrY = ctaY + 13;
      drawQRCodeBlock(ctx, opts.qrUrl, qrX, qrY, qrSize, "");

      // Left-side CTA copy
      const ctaMaxW = qrX - 124 - 28;
      ctx.fillStyle = "#132A2E";
      ctx.font = `800 ${isTa ? 25 : 30}px ${FONT_STACK}`;
      const ctaLines = wrapText(ctx, t.scanCta, ctaMaxW, 1);
      ctx.fillText(ctaLines[0] || t.scanCta, 124, ctaY + 58);

      ctx.fillStyle = theme.accentSolid;
      ctx.font = `700 ${isTa ? 21 : 25}px ${FONT_STACK}`;
      const benText = `${t.beneficiary}: ${localizedShelter}`;
      const benLines = wrapText(ctx, benText, ctaMaxW, 1);
      ctx.fillText(benLines[0] || benText, 124, ctaY + 106);

      ctx.fillStyle = "#D97706";
      ctx.font = `800 ${isTa ? 20 : 23}px ${FONT_STACK}`;
      const footText = opts.unlocked ? t.packFooter : t.freeFooter;
      ctx.fillText(footText, 124, ctaY + 150);
    } else {
      // Compact Square 1:1 layout
      const qrSize = 154;
      const qrX = W - 64 - 32 - qrSize;
      const qrY = cy + 30;
      drawQRCodeBlock(ctx, opts.qrUrl, qrX, qrY, qrSize, t.scanLabel);

      const textMaxW = qrX - 104 - 28;

      // Pet Name & Stats
      ctx.fillStyle = theme.ink;
      ctx.font = `800 54px ${FONT_STACK}`;
      ctx.fillText(opts.petName || "Sweet Pet", 104, cy + 68);

      ctx.fillStyle = theme.accentSolid;
      ctx.font = `700 ${isTa ? 19 : 23}px ${FONT_STACK}`;
      const metaLines = wrapText(ctx, meta, textMaxW, 1);
      ctx.fillText(metaLines[0] || meta, 104, cy + 106);

      // Keyword chips below meta: auto-fit font/padding so all 4 chips fit cleanly on one row
      let bioStartY = cy + 150;
      if (keywords.length > 0) {
        const chipPlans = isTa
          ? [
              { font: 16, padX: 20, gap: 8 },
              { font: 14, padX: 16, gap: 6 },
              { font: 13, padX: 12, gap: 6 },
            ]
          : [
              { font: 18, padX: 26, gap: 10 },
              { font: 16, padX: 20, gap: 8 },
              { font: 15, padX: 16, gap: 6 },
              { font: 13, padX: 14, gap: 6 },
            ];
        let chosen = chipPlans[chipPlans.length - 1];
        for (const plan of chipPlans) {
          ctx.font = `700 ${plan.font}px ${FONT_STACK}`;
          const totalW =
            keywords.reduce((acc, kw) => acc + Math.ceil(ctx.measureText(kw).width) + plan.padX, 0) +
            Math.max(0, keywords.length - 1) * plan.gap;
          if (totalW <= textMaxW) {
            chosen = plan;
            break;
          }
        }
        let kx = 104;
        const ky = cy + 124;
        ctx.font = `700 ${chosen.font}px ${FONT_STACK}`;
        for (const kw of keywords) {
          const kwW = Math.ceil(ctx.measureText(kw).width) + chosen.padX;
          if (kx + kwW > 104 + textMaxW) break;
          ctx.fillStyle = "#EDF2F3";
          roundRect(ctx, kx, ky, kwW, 34, 17);
          ctx.fill();
          ctx.fillStyle = theme.chipText;
          ctx.fillText(kw, kx + chosen.padX / 2, ky + 23);
          kx += kwW + chosen.gap;
        }
        bioStartY = cy + 190;
      }

      // Bio lines
      ctx.fillStyle = "#475569";
      ctx.font = `500 ${isTa ? 21 : 25}px ${FONT_STACK}`;
      const sqBioLineH = isTa ? 30 : 34;
      const lines = wrapText(ctx, opts.bio || "", textMaxW, 3);
      lines.forEach((line, i) => {
        ctx.fillText(line, 104, bioStartY + i * sqBioLineH);
      });

      // Footer bar inside card
      const fy = cy + ch - 78;
      ctx.fillStyle = "#FAF8F5";
      roundRect(ctx, 96, fy, W - 192, 56, 14);
      ctx.fill();
      ctx.fillStyle = "#132A2E";
      ctx.font = `700 ${isTa ? 18 : 21}px ${FONT_STACK}`;
      ctx.fillText(`${t.beneficiary}: ${localizedShelter}`, 120, fy + 36);

      ctx.textAlign = "right";
      ctx.fillStyle = "#D97706";
      ctx.font = `800 ${isTa ? 17 : 20}px ${FONT_STACK}`;
      ctx.fillText(opts.unlocked ? t.packFooter : t.freeFooter, W - 120, fy + 36);
      ctx.textAlign = "left";
    }
  }

  global.RescueReadyCard = { drawAdoptionCard };
})(window);
