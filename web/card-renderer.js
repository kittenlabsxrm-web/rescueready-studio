/*
 * RescueReady Studio v2 - HTML5 Canvas Adoption Card Renderer (web/card-renderer.js)
 * Renders crisp 1080x1080 (Square) and 1080x1920 (Story) PNG adoption cards entirely client-side
 * with non-cropping smart framing, focal-Y slider, keyword chips, wait-time badge, real QR code,
 * and EN / BM / ZH localization. Zero external server calls.
 */

(function (global) {
  const I18N = {
    en: {
      header: "ADOPT · DIGITAL RESCUE CARD",
      appeal: (s) => `Appeal ${s}/100`,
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
      beneficiary: "Beneficiary",
      freeFooter: "RescueReady · Free Card",
      packFooter: "SUPPORTER PACK",
      emptyPrompt: "Drop pet photos to preview",
    },
    bm: {
      header: "AMBIL ANGKAT · KAD PENYELAMAT",
      appeal: (s) => `Skor ${s}/100`,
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
      beneficiary: "Penerima",
      freeFooter: "RescueReady · Kad Percuma",
      packFooter: "PEK PENYOKONG",
      emptyPrompt: "Muat naik foto haiwan",
    },
    zh: {
      header: "领养 · 数字救助卡片",
      appeal: (s) => `评分 ${s}/100`,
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
      beneficiary: "受助机构",
      freeFooter: "RescueReady · 免费卡",
      packFooter: "公益支持纪念版",
      emptyPrompt: "拖入宠物照片即可预览",
    },
  };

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
        ctx.font = "700 14px 'Segoe UI', Arial, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("QR Error", x + boxSize / 2, y + boxSize / 2);
        ctx.textAlign = "left";
      }
    }

    ctx.fillStyle = "#526569";
    ctx.font = "700 15px 'Segoe UI', Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(caption, x + boxSize / 2, y + boxSize + 22);
    ctx.textAlign = "left";
    ctx.restore();
  }

  function drawAdoptionCard(canvas, opts) {
    const lang = I18N[opts.lang] ? opts.lang : "en";
    const t = I18N[lang];
    const isStory = opts.format === "story";
    const W = 1080;
    const H = isStory ? 1920 : 1080;
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    // Background gradient
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#132A2E");
    bg.addColorStop(1, "#1D444A");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Subtle decorative accent glow
    ctx.fillStyle = "rgba(5, 150, 105, 0.18)";
    ctx.beginPath();
    ctx.arc(W - 90, 120, 260, 0, Math.PI * 2);
    ctx.fill();

    // Top bar
    ctx.fillStyle = "#34D399";
    ctx.font = "800 26px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(t.header, 64, 74);

    const appealText = t.appeal(opts.appealScore || "--");
    ctx.font = "700 22px 'Segoe UI', Arial, sans-serif";
    const appealW = Math.max(186, Math.ceil(ctx.measureText(appealText).width) + 42);
    ctx.fillStyle = "rgba(255,255,255,0.16)";
    roundRect(ctx, W - 64 - appealW, 40, appealW, 48, 24);
    ctx.fill();
    ctx.fillStyle = "#ECFDF5";
    ctx.textAlign = "center";
    ctx.fillText(appealText, W - 64 - appealW / 2, 72);
    ctx.textAlign = "left";

    // Photo frame
    const px = 64;
    const py = isStory ? 124 : 112;
    const pw = W - 128;
    const ph = isStory ? 1000 : 515;

    ctx.save();
    roundRect(ctx, px, py, pw, ph, 28);
    ctx.fillStyle = "#183338";
    ctx.fill();
    ctx.clip();

    if (opts.imageEl) {
      const iw = opts.imageEl.naturalWidth || opts.imageEl.width;
      const ih = opts.imageEl.naturalHeight || opts.imageEl.height;
      const cropMode = opts.cropMode === "fit" ? "fit" : "fill";
      const zoom = Math.min(1.8, Math.max(1.0, Number(opts.zoom) || 1.0));
      const focalY = Math.min(1.0, Math.max(0.0, opts.focalY !== undefined ? Number(opts.focalY) : 0.2));
      const enhanceFilter = opts.enhance ? "brightness(1.08) contrast(1.08) saturate(1.06)" : "none";

      if (cropMode === "fit") {
        // Blurred tinted backdrop + 100% uncropped pet photo centered cleanly
        const bgScale = Math.max(pw / iw, ph / ih) * 1.08;
        const bw = iw * bgScale;
        const bh = ih * bgScale;
        try {
          ctx.filter = "blur(18px) brightness(0.68) saturate(0.9)";
        } catch (_) {}
        ctx.drawImage(opts.imageEl, px + (pw - bw) / 2, py + (ph - bh) / 2, bw, bh);
        try {
          ctx.filter = enhanceFilter;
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
        ctx.drawImage(opts.imageEl, fx, fy, dw, dh);
        ctx.restore();
        ctx.strokeStyle = "rgba(255, 255, 255, 0.28)";
        ctx.lineWidth = 2;
        ctx.strokeRect(fx, fy, dw, dh);
        try {
          ctx.filter = "none";
        } catch (_) {}
      } else {
        // Smart top-biased fill so pet heads & ears are never cropped off
        const scale = Math.max(pw / iw, ph / ih) * zoom;
        const dw = iw * scale;
        const dh = ih * scale;
        const dx = px + (pw - dw) / 2;
        const maxOffsetY = ph - dh; // negative or 0
        const dy = py + maxOffsetY * focalY;
        try {
          ctx.filter = enhanceFilter;
        } catch (_) {}
        ctx.drawImage(opts.imageEl, dx, dy, dw, dh);
        try {
          ctx.filter = "none";
        } catch (_) {}
      }
    } else {
      ctx.fillStyle = "#E5E0D8";
      ctx.fillRect(px, py, pw, ph);
      ctx.fillStyle = "#526569";
      ctx.font = "700 34px 'Segoe UI', Arial, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(t.emptyPrompt, W / 2, py + ph / 2);
      ctx.textAlign = "left";
    }
    ctx.restore();

    // Top-left priority badge (measured dynamic width, compact corner placement)
    if (opts.priorityTier) {
      const isHigh = String(opts.priorityTier).includes("High");
      const badgeText = isHigh ? t.priorityHigh : t.priorityStd;
      ctx.font = "800 20px 'Segoe UI', Arial, sans-serif";
      const pillW = Math.ceil(ctx.measureText(badgeText).width) + 44;
      ctx.fillStyle = isHigh ? "#D97706" : "#059669";
      roundRect(ctx, px + 18, py + 18, pillW, 44, 22);
      ctx.fill();
      ctx.fillStyle = "#FFFFFF";
      ctx.fillText(badgeText, px + 40, py + 47);
    }

    // Top-right optional Days-in-Shelter badge (only drawn when > 0)
    const days = Number(opts.daysWaiting) || 0;
    if (days > 0) {
      const waitText = t.waiting(Math.round(days));
      ctx.font = "800 19px 'Segoe UI', Arial, sans-serif";
      const waitW = Math.ceil(ctx.measureText(waitText).width) + 36;
      ctx.fillStyle = "rgba(19, 42, 46, 0.84)";
      roundRect(ctx, px + pw - waitW - 18, py + 18, waitW, 44, 22);
      ctx.fill();
      ctx.fillStyle = "#FDE68A";
      ctx.fillText(waitText, px + pw - waitW, py + 47);
    }

    // Bottom info card
    const cy = py + ph + 28;
    const ch = H - cy - 56;
    ctx.fillStyle = "#FFFFFF";
    roundRect(ctx, 64, cy, W - 128, ch, 28);
    ctx.fill();

    // QR Code block on bottom-right above footer bar
    const qrSize = isStory ? 186 : 154;
    const qrX = W - 64 - 32 - qrSize;
    const qrY = cy + (isStory ? 44 : 30);
    drawQRCodeBlock(ctx, opts.qrUrl, qrX, qrY, qrSize, t.scanLabel);

    const textMaxW = qrX - 104 - 28;

    // Pet Name & Stats
    ctx.fillStyle = "#132A2E";
    ctx.font = "800 54px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(opts.petName || "Sweet Pet", 104, cy + 68);

    const species = opts.petType === "1" ? t.dog : t.cat;
    const ageNum = Number(opts.ageMonths) || 1;
    const ageStr = ageNum >= 12 ? t.yrs((ageNum / 12).toFixed(1)) : t.mo(ageNum);
    const vacStr = opts.vaccinated === "1" ? t.vacYes : t.vacCheck;
    const feeStr = opts.fee > 0 ? `MYR ${opts.fee}` : t.feeFree;
    const meta = `${species} · ${ageStr} · ${vacStr} · ${t.feeLabel}: ${feeStr}`;
    ctx.fillStyle = "#059669";
    ctx.font = "700 23px 'Segoe UI', Arial, sans-serif";
    const metaLines = wrapText(ctx, meta, textMaxW, 1);
    ctx.fillText(metaLines[0] || meta, 104, cy + 106);

    // Keyword chips below meta (cleanly below photo, never covering face)
    const keywords = Array.isArray(opts.keywords)
      ? opts.keywords.map((k) => String(k).trim()).filter(Boolean).slice(0, 4)
      : [];
    let bioStartY = cy + 150;
    if (keywords.length > 0) {
      let kx = 104;
      const ky = cy + 124;
      ctx.font = "700 18px 'Segoe UI', Arial, sans-serif";
      for (const kw of keywords) {
        const kwW = Math.ceil(ctx.measureText(kw).width) + 28;
        if (kx + kwW > 104 + textMaxW) break;
        ctx.fillStyle = "#EDF2F3";
        roundRect(ctx, kx, ky, kwW, 34, 17);
        ctx.fill();
        ctx.fillStyle = "#17363C";
        ctx.fillText(kw, kx + 14, ky + 23);
        kx += kwW + 10;
      }
      bioStartY = cy + 190;
    }

    // Bio lines
    ctx.fillStyle = "#475569";
    ctx.font = "500 25px 'Segoe UI', Arial, sans-serif";
    const lines = wrapText(ctx, opts.bio || "", textMaxW, isStory ? 8 : 3);
    lines.forEach((line, i) => {
      ctx.fillText(line, 104, bioStartY + i * 34);
    });

    // Footer bar inside card
    const fy = cy + ch - 78;
    ctx.fillStyle = "#FAF8F5";
    roundRect(ctx, 96, fy, W - 192, 56, 14);
    ctx.fill();
    ctx.fillStyle = "#132A2E";
    ctx.font = "700 21px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(`${t.beneficiary}: ${opts.shelterLabel || "Demo Shelter"}`, 120, fy + 36);

    ctx.textAlign = "right";
    ctx.fillStyle = "#D97706";
    ctx.font = "800 20px 'Segoe UI', Arial, sans-serif";
    ctx.fillText(opts.unlocked ? t.packFooter : t.freeFooter, W - 120, fy + 36);
    ctx.textAlign = "left";
  }

  global.RescueReadyCard = { drawAdoptionCard };
})(window);
