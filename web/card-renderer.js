/*
 * RescueReady Studio v3.2 - HTML5 Canvas Adoption Card Renderer (web/card-renderer.js)
 * Renders crisp 1080x1080 (Square) and 1080x1920 (Story) PNG adoption cards entirely client-side
 * with grapheme-safe auto-sizing & ellipsis, unobstructed pet photos, IG Story safe zones,
 * validated QR codes with 4-module quiet zone, 3 color themes, pixel LUT auto-enhance,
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
      const probe = document.createElement("canvas");
      probe.width = 64;
      probe.height = 64;
      const pctx = probe.getContext("2d", { willReadFrequently: true });
      pctx.drawImage(imgEl, 0, 0, 64, 64);
      const pdata = pctx.getImageData(0, 0, 64, 64).data;
      let lumSum = 0;
      for (let i = 0; i < pdata.length; i += 4) {
        lumSum += 0.299 * pdata[i] + 0.587 * pdata[i + 1] + 0.114 * pdata[i + 2];
      }
      const meanLum = lumSum / (64 * 64);
      const gamma =
        meanLum < 120
          ? Math.max(0.62, Math.log(138 / 255) / Math.log(Math.max(12, meanLum) / 255))
          : 0.94;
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
      header: "ADOPT · RESCUE PET",
      statusPill: (fee) => (fee > 0 ? `FEE MYR ${fee}` : "FREE TO ADOPT"),
      waiting: (d) => `Waiting ${d} day${d === 1 ? "" : "s"}`,
      dog: "Dog",
      cat: "Cat",
      yrs: (y) => `${y} yrs`,
      mo: (m) => `${m} mo`,
      vacYes: "Vaccinated",
      vacNo: "Not vaccinated",
      vacCheck: "Check vet status",
      feeFree: "Free",
      feeLabel: "Fee",
      scanLabel: "Scan to Adopt",
      scanCta: "Scan to Adopt / Help",
      adoptFrom: "Adopt from",
      freeFooter: "RescueReady",
      packFooter: "SUPPORTER PACK",
      emptyPrompt: "Drop pet photos to preview",
      qrInvalid: "Add https:// link",
    },
    bm: {
      header: "AMBIL ANGKAT · HAIWAN",
      statusPill: (fee) => (fee > 0 ? `YURAN MYR ${fee}` : "PERCUMA"),
      waiting: (d) => `Menunggu ${d} hari`,
      dog: "Anjing",
      cat: "Kucing",
      yrs: (y) => `${y} thn`,
      mo: (m) => `${m} bln`,
      vacYes: "Divaksin",
      vacNo: "Belum divaksin",
      vacCheck: "Semak vaksin",
      feeFree: "Percuma",
      feeLabel: "Yuran",
      scanLabel: "Imbas untuk Bantu",
      scanCta: "Imbas untuk Ambil Angkat",
      adoptFrom: "Ambil angkat dari",
      freeFooter: "RescueReady",
      packFooter: "PEK PENYOKONG",
      emptyPrompt: "Muat naik foto haiwan",
      qrInvalid: "Tambah pautan https://",
    },
    zh: {
      header: "领养 · 待领养宠物",
      statusPill: (fee) => (fee > 0 ? `领养费 MYR ${fee}` : "免费领养"),
      waiting: (d) => `已等待 ${d} 天`,
      dog: "狗狗",
      cat: "猫咪",
      yrs: (y) => `${y} 岁`,
      mo: (m) => `${m} 个月`,
      vacYes: "已接种疫苗",
      vacNo: "未接种疫苗",
      vacCheck: "需核实疫苗",
      feeFree: "免费",
      feeLabel: "领养费",
      scanLabel: "扫码领养",
      scanCta: "扫码领养或支持助养",
      adoptFrom: "领养机构",
      freeFooter: "RescueReady",
      packFooter: "公益纪念版",
      emptyPrompt: "拖入宠物照片即可预览",
      qrInvalid: "请填有效链接",
    },
    ta: {
      header: "தத்தெடுப்பு · செல்லப்பிராணி",
      statusPill: (fee) => (fee > 0 ? `கட்டணம் MYR ${fee}` : "இலவசம்"),
      waiting: (d) => `${d} நாட்கள் காத்திருப்பு`,
      dog: "நாய்",
      cat: "பூனை",
      yrs: (y) => `${y} வயது`,
      mo: (m) => `${m} மாதம்`,
      vacYes: "தடுப்பூசி",
      vacNo: "தடுப்பூசி இல்லை",
      vacCheck: "சரிபார்க்கவும்",
      feeFree: "இலவசம்",
      feeLabel: "கட்டணம்",
      scanLabel: "ஸ்கேன் செய்க",
      scanCta: "தத்தெடுக்க ஸ்கேன் செய்க",
      adoptFrom: "தத்தெடுப்பு",
      freeFooter: "RescueReady",
      packFooter: "ஆதரவாளர்",
      emptyPrompt: "படம் சேர்க்கவும்",
      qrInvalid: "https:// இணைப்பு",
    },
  };

  const KEYWORD_MAP = {
    gentle: { bm: "Lembut", zh: "温顺亲人", ta: "அமைதியானது" },
    "good w/ kids": { bm: "Mesra Kanak-kanak", zh: "亲近儿童", ta: "குழந்தை நட்பு" },
    "senior sweetheart": { bm: "Haiwan Senior", zh: "温柔老宝贝", ta: "மூத்த செல்லம்" },
    "indoor calm": { bm: "Tenang Dalaman", zh: "安静居家", ta: "வீட்டுப் பிராணி" },
    vaccinated: { bm: "Divaksin", zh: "已接种疫苗", ta: "தடுப்பூசி" },
    playful: { bm: "Ceria & Aktif", zh: "活泼爱玩", ta: "விளையாட்டு" },
    "needs foster": { bm: "Perlu Jagaan", zh: "急需寄养", ta: "வளர்ப்பு தேவை" },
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

  function splitGraphemes(text) {
    const str = String(text || "");
    if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
      try {
        const seg = new Intl.Segmenter(undefined, { granularity: "grapheme" });
        return Array.from(seg.segment(str), (s) => s.segment);
      } catch (_) {}
    }
    return Array.from(str);
  }

  function ellipsizeToWidth(ctx, text, maxWidth) {
    const raw = String(text || "").trim();
    if (!raw || ctx.measureText(raw).width <= maxWidth) return raw;
    const ellipsis = "…";
    const clusters = splitGraphemes(raw);
    let out = "";
    for (let i = 0; i < clusters.length; i++) {
      const next = out + clusters[i];
      if (ctx.measureText(next + ellipsis).width > maxWidth) break;
      out = next;
    }
    return out.trimEnd() + ellipsis;
  }

  function fitSingleLine(ctx, text, maxWidth, weight, maxSize, minSize) {
    const raw = String(text || "").trim();
    for (let sz = maxSize; sz >= minSize; sz -= 2) {
      ctx.font = `${weight} ${sz}px ${FONT_STACK}`;
      if (ctx.measureText(raw).width <= maxWidth) {
        return { text: raw, fontSize: sz };
      }
    }
    ctx.font = `${weight} ${minSize}px ${FONT_STACK}`;
    return { text: ellipsizeToWidth(ctx, raw, maxWidth), fontSize: minSize };
  }

  function wrapText(ctx, text, maxWidth, maxLines) {
    const raw = String(text || "").trim().replace(/\s+/g, " ");
    if (!raw) return [];
    const hasSpaces = /\s/.test(raw);
    const tokens = hasSpaces ? raw.split(" ").filter(Boolean) : splitGraphemes(raw);
    const joiner = hasSpaces ? " " : "";
    const lines = [];
    let current = "";
    let truncated = false;

    for (let idx = 0; idx < tokens.length; idx++) {
      const w = tokens[idx];
      const test = current ? `${current}${joiner}${w}` : w;
      if (ctx.measureText(test).width > maxWidth && current) {
        lines.push(current);
        current = w;
        if (lines.length === maxLines) {
          truncated = true;
          break;
        }
      } else {
        current = test;
      }
    }
    if (!truncated && current && lines.length < maxLines) {
      lines.push(current);
    } else if (truncated && lines.length > 0) {
      const lastIdx = lines.length - 1;
      lines[lastIdx] = ellipsizeToWidth(ctx, lines[lastIdx], maxWidth);
    }
    if (lines.length > 0 && ctx.measureText(lines[lines.length - 1]).width > maxWidth) {
      lines[lines.length - 1] = ellipsizeToWidth(ctx, lines[lines.length - 1], maxWidth);
    }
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

  function validateQrUrl(raw) {
    const clean = String(raw || "").trim();
    if (!clean) return { ok: false, reason: "empty", url: "" };
    if (clean.length > 240) {
      return { ok: false, reason: "too_long", url: clean, message: "Link exceeds 240 chars (use a shorter URL so QR stays scannable)." };
    }
    try {
      const parsed = new URL(clean);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
        return { ok: false, reason: "bad_protocol", url: clean, message: "Only http:// or https:// links are allowed for QR codes." };
      }
      return { ok: true, url: parsed.toString(), message: "" };
    } catch (_) {
      return { ok: false, reason: "invalid", url: clean, message: "Enter a full valid link starting with https:// (e.g. https://petfinder.my/...)." };
    }
  }

  function drawQRCodeBlock(ctx, urlText, x, y, boxSize, caption, invalidLabel) {
    ctx.save();
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#E5E0D8";
    ctx.lineWidth = 2;
    roundRect(ctx, x, y, boxSize, boxSize, 16);
    ctx.fill();
    ctx.stroke();

    const check = validateQrUrl(urlText);
    let drewQr = false;
    if (check.ok && typeof global.qrcode === "function") {
      try {
        const qr = global.qrcode(0, "M");
        qr.addData(check.url);
        qr.make();
        const count = qr.getModuleCount();
        // Enforce at least 4-module quiet zone (minimum 14px white border inside rounded box)
        const cellIdeal = boxSize / (count + 8);
        const quiet = Math.max(14, Math.floor(cellIdeal * 4));
        const cell = (boxSize - quiet * 2) / count;
        ctx.fillStyle = "#132A2E";
        for (let r = 0; r < count; r++) {
          for (let c = 0; c < count; c++) {
            if (qr.isDark(r, c)) {
              ctx.fillRect(
                Math.floor(x + quiet + c * cell),
                Math.floor(y + quiet + r * cell),
                Math.ceil(cell),
                Math.ceil(cell)
              );
            }
          }
        }
        drewQr = true;
      } catch (_) {
        drewQr = false;
      }
    }

    if (!drewQr) {
      ctx.fillStyle = "#64748B";
      ctx.font = `700 13px ${FONT_STACK}`;
      ctx.textAlign = "center";
      const lines = wrapText(ctx, invalidLabel || "Add https:// link", boxSize - 24, 2);
      lines.forEach((ln, i) => {
        ctx.fillText(ln, x + boxSize / 2, y + boxSize / 2 - 4 + i * 18);
      });
      ctx.textAlign = "left";
    }

    if (caption) {
      ctx.fillStyle = "#526569";
      ctx.font = `700 14px ${FONT_STACK}`;
      ctx.textAlign = "center";
      const capFit = fitSingleLine(ctx, caption, boxSize + 18, 700, 14, 12);
      ctx.fillText(capFit.text, x + boxSize / 2, y + boxSize + 22);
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

    ctx.save();
    try {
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
      ctx.fillText(t.header, 64, isStory ? 84 : 74);

      const statusText = t.statusPill(Math.max(0, Number(opts.fee) || 0));
      ctx.font = `800 ${isStory ? (isTa ? 19 : 22) : (isTa ? 17 : 20)}px ${FONT_STACK}`;
      const pillH = isStory ? 50 : 46;
      const pillY = isStory ? 48 : 42;
      const statusW = Math.max(isStory ? 180 : 168, Math.ceil(ctx.measureText(statusText).width) + (isStory ? 44 : 38));
      ctx.fillStyle = "rgba(255,255,255,0.16)";
      roundRect(ctx, W - 64 - statusW, pillY, statusW, pillH, pillH / 2);
      ctx.fill();
      ctx.fillStyle = theme.pillText;
      ctx.textAlign = "center";
      ctx.fillText(statusText, W - 64 - statusW / 2, isStory ? 81 : 73);
      ctx.textAlign = "left";

      // Photo frame (Story lifts photo & card upward for IG Story bottom UI safe zone)
      const px = 64;
      const py = isStory ? 132 : 112;
      const pw = W - 128;
      const ph = isStory ? 1020 : 515;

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
          const scale = Math.max(pw / iw, ph / ih) * zoom;
          const dw = iw * scale;
          const dh = ih * scale;
          const dx = px + (pw - dw) / 2;
          const maxOffsetY = ph - dh;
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

      // Optional Waiting X days badge placed cleanly in bottom-right corner so ears/face stay unobstructed
      const days = Math.max(0, Math.round(Number(opts.daysWaiting) || 0));
      if (days > 0) {
        const badgeH = isStory ? 48 : 42;
        const badgePad = isStory ? 20 : 18;
        const waitText = t.waiting(days);
        ctx.font = `800 ${isStory ? (isTa ? 19 : 22) : (isTa ? 16 : 18)}px ${FONT_STACK}`;
        const waitW = Math.ceil(ctx.measureText(waitText).width) + (isStory ? 40 : 34);
        const bx = px + pw - waitW - badgePad;
        const by = py + ph - badgeH - badgePad;
        ctx.fillStyle = "rgba(19, 42, 46, 0.88)";
        ctx.strokeStyle = "rgba(255, 255, 255, 0.24)";
        ctx.lineWidth = 1.5;
        roundRect(ctx, bx, by, waitW, badgeH, badgeH / 2);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#FDE68A";
        ctx.fillText(waitText, bx + (isStory ? 20 : 17), by + (isStory ? 32 : 27));
      }

      // Bottom info card (Story reserves extra bottom space above IG Story reply UI)
      const cy = py + ph + (isStory ? 30 : 28);
      const ch = H - cy - (isStory ? 118 : 54);
      ctx.fillStyle = "#FFFFFF";
      roundRect(ctx, 64, cy, W - 128, ch, 28);
      ctx.fill();

      const species = opts.petType === "1" ? t.dog : t.cat;
      const ageNum = Math.max(1, Number(opts.ageMonths) || 1);
      const ageStr = ageNum >= 12 ? t.yrs((ageNum / 12).toFixed(1)) : t.mo(ageNum);
      const vacStr = opts.vaccinated === "1" ? t.vacYes : opts.vaccinated === "2" ? t.vacNo : t.vacCheck;
      const feeVal = Math.max(0, Number(opts.fee) || 0);
      const feeStr = feeVal > 0 ? `MYR ${feeVal}` : t.feeFree;
      const locClean = String(opts.location || "").trim();
      const meta = [species, ageStr, locClean, vacStr, `${t.feeLabel}: ${feeStr}`].filter(Boolean).join(" · ");
      const keywords = Array.isArray(opts.keywords)
        ? opts.keywords.map((k) => localizeKeyword(String(k).trim(), lang)).filter(Boolean).slice(0, 4)
        : [];
      const localizedShelter = localizeShelter(opts.shelterLabel || "Demo Shelter", lang);

      if (isStory) {
        const fullW = W - 208; // 872px

        // Pet Name (auto-sized + ellipsis safe)
        ctx.fillStyle = theme.ink;
        const nameFit = fitSingleLine(ctx, opts.petName || "Sweet Pet", fullW, 800, 72, 36);
        ctx.fillText(nameFit.text, 104, cy + 84);

        // Meta line (auto-sized)
        ctx.fillStyle = theme.accentSolid;
        const metaFit = fitSingleLine(ctx, meta, fullW, 700, isTa ? 24 : 29, 18);
        ctx.fillText(metaFit.text, 104, cy + 132);

        // Keyword chips (wrap cleanly up to 2 rows)
        let bioStartY = cy + 196;
        if (keywords.length > 0) {
          let kx = 104;
          let ky = cy + 156;
          let row = 0;
          const chipH = 44;
          const chipGap = 12;
          ctx.font = `700 ${isTa ? 20 : 23}px ${FONT_STACK}`;
          for (const kw of keywords) {
            const kwW = Math.min(fullW, Math.ceil(ctx.measureText(kw).width) + (isTa ? 28 : 34));
            if (kx > 104 && kx + kwW > 104 + fullW) {
              if (row >= 1) break;
              row += 1;
              kx = 104;
              ky += chipH + chipGap;
            }
            ctx.fillStyle = "#EDF2F3";
            roundRect(ctx, kx, ky, kwW, chipH, chipH / 2);
            ctx.fill();
            ctx.fillStyle = theme.chipText;
            ctx.fillText(kw, kx + (isTa ? 14 : 17), ky + 30);
            kx += kwW + chipGap;
          }
          bioStartY = ky + chipH + (row === 0 ? 48 : 42);
        }

        // Bottom QR + CTA strip
        const ctaH = 192;
        const ctaY = cy + ch - 218;
        ctx.fillStyle = "#FAF8F5";
        ctx.strokeStyle = "#E5E0D8";
        ctx.lineWidth = 2;
        roundRect(ctx, 96, ctaY, W - 192, ctaH, 20);
        ctx.fill();
        ctx.stroke();

        // Bio lines (mathematically bounded above CTA strip, with ellipsis)
        const storyBioLineH = isTa ? 39 : 44;
        const maxBioLines = Math.max(1, Math.min(3, Math.floor((ctaY - 26 - bioStartY) / storyBioLineH) + 1));
        ctx.fillStyle = "#334155";
        ctx.font = `500 ${isTa ? 27 : 32}px ${FONT_STACK}`;
        const lines = wrapText(ctx, opts.bio || "", fullW, maxBioLines);
        lines.forEach((line, i) => {
          ctx.fillText(line, 104, bioStartY + i * storyBioLineH);
        });

        // Right-side 166x166 QR code
        const qrSize = 166;
        const qrX = W - 116 - qrSize;
        const qrY = ctaY + 13;
        drawQRCodeBlock(ctx, opts.qrUrl, qrX, qrY, qrSize, "", t.qrInvalid);

        // Left-side CTA copy (allow 2 crisp wrapped lines for long shelter names instead of tiny text)
        const ctaMaxW = qrX - 124 - 28;
        ctx.fillStyle = theme.ink;
        const ctaFit = fitSingleLine(ctx, t.scanCta, ctaMaxW, 800, isTa ? 24 : 29, 17);
        ctx.fillText(ctaFit.text, 124, ctaY + 50);

        ctx.fillStyle = theme.accentSolid;
        const benFont = isTa ? 19 : 21;
        ctx.font = `700 ${benFont}px ${FONT_STACK}`;
        const benLines = wrapText(ctx, `${t.adoptFrom}: ${localizedShelter}`, ctaMaxW, 2);
        benLines.forEach((ln, bi) => {
          ctx.fillText(ln, 124, ctaY + 90 + bi * (benFont + 6));
        });

        ctx.fillStyle = "#D97706";
        const footText = opts.unlocked ? t.packFooter : t.freeFooter;
        ctx.font = `800 ${isTa ? 18 : 20}px ${FONT_STACK}`;
        ctx.fillText(footText, 124, ctaY + 158);
      } else {
        // Compact Square 1:1 layout with strictly reserved QR safe zone
        const qrSize = 164;
        const qrX = W - 64 - 30 - qrSize;
        const qrY = cy + 28;
        drawQRCodeBlock(ctx, opts.qrUrl, qrX, qrY, qrSize, t.scanLabel, t.qrInvalid);

        const textMaxW = qrX - 104 - 28; // Hard boundary protecting QR quiet zone

        // Pet Name (auto-sized + ellipsis safe: NEVER collides with QR)
        ctx.fillStyle = theme.ink;
        const nameFit = fitSingleLine(ctx, opts.petName || "Sweet Pet", textMaxW, 800, 54, 28);
        ctx.fillText(nameFit.text, 104, cy + 68);

        // Meta line
        ctx.fillStyle = theme.accentSolid;
        const metaFit = fitSingleLine(ctx, meta, textMaxW, 700, isTa ? 18 : 22, 15);
        ctx.fillText(metaFit.text, 104, cy + 106);

        // Keyword chips auto-fit on one row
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

        // Bio lines (strictly capped at 3 lines with ellipsis)
        ctx.fillStyle = "#475569";
        ctx.font = `500 ${isTa ? 21 : 25}px ${FONT_STACK}`;
        const sqBioLineH = isTa ? 30 : 34;
        const lines = wrapText(ctx, opts.bio || "", textMaxW, 3);
        lines.forEach((line, i) => {
          ctx.fillText(line, 104, bioStartY + i * sqBioLineH);
        });

        // Footer bar inside card: measure right signature FIRST so left text can NEVER collide
        const fy = cy + ch - 78;
        ctx.fillStyle = "#FAF8F5";
        roundRect(ctx, 96, fy, W - 192, 56, 14);
        ctx.fill();

        const rightText = opts.unlocked ? t.packFooter : t.freeFooter;
        ctx.font = `800 ${isTa ? 16 : 17}px ${FONT_STACK}`;
        const rightW = Math.ceil(ctx.measureText(rightText).width);
        ctx.textAlign = "right";
        ctx.fillStyle = "#D97706";
        ctx.fillText(rightText, W - 120, fy + 35);
        ctx.textAlign = "left";

        const leftMaxW = W - 120 - rightW - 28 - 120;
        ctx.fillStyle = theme.ink;
        const shelterFit = fitSingleLine(
          ctx,
          `${t.adoptFrom}: ${localizedShelter}`,
          Math.max(120, leftMaxW),
          700,
          isTa ? 17 : 20,
          14
        );
        ctx.fillText(shelterFit.text, 120, fy + 35);
      }
    } finally {
      ctx.restore();
    }
  }

  global.RescueReadyCard = { drawAdoptionCard, validateQrUrl };
})(window);
