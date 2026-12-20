"""
Renders two low-text, publication-grade 1600x900 engineering visuals (2x supersampled at 3200x1800
and downsampled with LANCZOS for razor-sharp anti-aliasing):
  1. assets/rescueready_model_comparison.png  (+ web/assets/model-comparison.png)
     Left:  5-Backbone Pareto Scatter (log10 FP32 ONNX MB vs 12-Flag Mean ROC-AUC + RMSE labels)
     Right: 58,311-Photo GroupKFold(RescuerID) Multimodal Ablation Grouped Bar Chart
  2. assets/rescueready_engineering_flow.png  (+ web/assets/engineering-flow.png)
     3 horizontal swimlanes with exact tensor shapes, file sizes, HTTP/CDN serving & privacy boundary.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_CMP = ROOT / "assets" / "rescueready_model_comparison.png"
OUT_CMP_WEB = ROOT / "web" / "assets" / "model-comparison.png"
OUT_ENG = ROOT / "assets" / "rescueready_engineering_flow.png"
OUT_ENG_WEB = ROOT / "web" / "assets" / "engineering-flow.png"

S = 2  # 2x supersampling
W, H = 1600, 900

BG = (250, 248, 245)       # #FAF8F5
WHITE = (255, 255, 255)
INK = (19, 42, 46)         # #132A2E
NAVY = (23, 54, 60)        # #17363C
MUTED = (82, 101, 105)     # #526569
GRID = (229, 224, 216)     # #E5E0D8
BORDER = (212, 206, 196)
EMERALD = (5, 150, 105)    # #059669
EMERALD_LT = (232, 250, 242)
EMERALD_BD = (110, 231, 183)
AMBER = (217, 119, 6)      # #D97706
AMBER_LT = (255, 251, 235)
AMBER_BD = (252, 211, 77)
BLUE = (29, 78, 216)       # #1D4ED8
BLUE_LT = (239, 246, 255)
BLUE_BD = (147, 197, 253)
SLATE = (100, 116, 139)
SLATE_LT = (241, 245, 249)
ROSE = (190, 24, 93)


def font(size: int, bold: bool = False):
    cands = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size * S)
    return ImageFont.load_default()


def mono(size: int, bold: bool = False):
    cands = [
        r"C:\Windows\Fonts\consolab.ttf" if bold else r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
    ]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size * S)
    return ImageFont.load_default()


def rr(draw, x1, y1, x2, y2, r, fill=None, outline=None, width=1):
    draw.rounded_rectangle((x1 * S, y1 * S, x2 * S, y2 * S), radius=r * S, fill=fill, outline=outline, width=width * S)


def line(draw, x1, y1, x2, y2, fill, width=2):
    draw.line([(x1 * S, y1 * S), (x2 * S, y2 * S)], fill=fill, width=width * S)


def dashed_line(draw, x1, y1, x2, y2, fill, width=2, dash=8, gap=6):
    dist = math.hypot(x2 - x1, y2 - y1)
    if dist < 1:
        return
    ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
    d = 0.0
    while d < dist:
        e = min(dist, d + dash)
        draw.line(
            [((x1 + ux * d) * S, (y1 + uy * d) * S), ((x1 + ux * e) * S, (y1 + uy * e) * S)],
            fill=fill,
            width=width * S,
        )
        d += dash + gap


def dashed_rect(draw, x1, y1, x2, y2, fill, width=2, dash=10, gap=7):
    dashed_line(draw, x1, y1, x2, y1, fill, width, dash, gap)
    dashed_line(draw, x2, y1, x2, y2, fill, width, dash, gap)
    dashed_line(draw, x2, y2, x1, y2, fill, width, dash, gap)
    dashed_line(draw, x1, y2, x1, y1, fill, width, dash, gap)


def arrow_r(draw, x1, y, x2, fill, width=3, head=11):
    line(draw, x1, y, x2 - head + 2, y, fill, width)
    draw.polygon(
        [(x2 * S, y * S), ((x2 - head) * S, (y - 7) * S), ((x2 - head) * S, (y + 7) * S)],
        fill=fill,
    )


def arrow_d(draw, x, y1, y2, fill, width=3, head=10):
    line(draw, x, y1, x, y2 - head + 2, fill, width)
    draw.polygon(
        [(x * S, y2 * S), ((x - 7) * S, (y2 - head) * S), ((x + 7) * S, (y2 - head) * S)],
        fill=fill,
    )


def arrow_elbow_d(draw, x1, y1, x2, y2, fill, width=3, head=10):
    mid_y = (y1 + y2) / 2
    line(draw, x1, y1, x1, mid_y, fill, width)
    line(draw, x1, mid_y, x2, mid_y, fill, width)
    arrow_d(draw, x2, mid_y, y2, fill, width, head)


def txt(draw, x, y, s, f, fill, anchor="la"):
    draw.text((x * S, y * S), s, font=f, fill=fill, anchor=anchor)


def render_model_comparison():
    pareto = json.loads((ROOT / "experiments" / "backbone_pareto.json").read_text(encoding="utf-8"))["results"]
    metrics = json.loads((ROOT / "web" / "models" / "metrics_report.json").read_text(encoding="utf-8"))
    ab = metrics["adoption_speed"]["ablations"]

    img = Image.new("RGB", (W * S, H * S), BG)
    draw = ImageDraw.Draw(img)

    # Top stripe
    draw.rectangle((0, 0, W * S, 8 * S), fill=NAVY)
    draw.rectangle((0, 0, 540 * S, 8 * S), fill=EMERALD)
    draw.rectangle((540 * S, 0, 820 * S, 8 * S), fill=AMBER)

    txt(draw, 48, 30, "RESCUEREADY STUDIO  ·  MODEL BENCHMARKS (RTX 5070)", font(13, True), AMBER)
    txt(draw, 48, 52, "Model Performance: Accuracy vs. Browser Size", font(32, True), INK)
    txt(draw, 48, 96, "5-Fold CV on 9,912 Pawpularity photos  ·  5-Fold GroupKFold(RescuerID) on 14,993 pets & 58,311 images", font(14), MUTED)

    # --- LEFT PANEL: PARETO SCATTER ---
    lx, ly, lw, lh = 48, 140, 740, 704
    rr(draw, lx, ly, lx + lw, ly + lh, 18, fill=WHITE, outline=BORDER, width=2)
    txt(draw, lx + 28, ly + 22, "A. Vision Backbone Pareto Frontier", font(20, True), INK)
    txt(draw, lx + 28, ly + 50, "Log10 FP32 ONNX Size (MB) vs 12-Flag Mean ROC-AUC", font(13), MUTED)

    # Plot bounds
    px0, py0, px1, py1 = lx + 82, ly + 98, lx + lw - 42, ly + lh - 114
    x_min_log, x_max_log = math.log10(1.8), math.log10(180.0)
    y_min, y_max = 0.815, 0.878

    def sx(mb):
        return px0 + (math.log10(mb) - x_min_log) / (x_max_log - x_min_log) * (px1 - px0)

    def sy(auc):
        return py1 - (auc - y_min) / (y_max - y_min) * (py1 - py0)

    # Shaded Browser-Ready Zone (< 10 MB)
    bz_x = sx(10.0)
    draw.rectangle((px0 * S, py0 * S, bz_x * S, py1 * S), fill=EMERALD_LT)
    dashed_line(draw, bz_x, py0, bz_x, py1, EMERALD_BD, width=2)
    txt(draw, (px0 + bz_x) / 2, py0 + 14, "BROWSER ZONE", font(11, True), EMERALD, anchor="ma")
    txt(draw, (px0 + bz_x) / 2, py0 + 29, "(< 10 MB FP32)", font(10, False), EMERALD, anchor="ma")

    # Grid lines Y
    for yv in (0.82, 0.83, 0.84, 0.85, 0.86, 0.87):
        yy = sy(yv)
        line(draw, px0, yy, px1, yy, GRID, width=1)
        txt(draw, px0 - 12, yy, f"{yv:.2f}", font(12, False), MUTED, anchor="rm")

    # Grid lines X (log ticks)
    for xv in (2, 3, 5, 10, 30, 100):
        xx = sx(xv)
        line(draw, xx, py0, xx, py1, GRID, width=1)
        txt(draw, xx, py1 + 12, f"{xv} MB", font(12, False), MUTED, anchor="ma")

    # Axes
    line(draw, px0, py0, px0, py1, INK, width=2)
    line(draw, px0, py1, px1, py1, INK, width=2)
    txt(draw, (px0 + px1) / 2, py1 + 38, "Single-File FP32 ONNX Size (MB, log scale)", font(13, True), INK, anchor="ma")

    # Rotated Y-axis label
    yl = Image.new("RGBA", (320 * S, 36 * S), (255, 255, 255, 0))
    yd = ImageDraw.Draw(yl)
    yd.text((160 * S, 18 * S), "12-Flag Mean ROC-AUC", font=font(13, True), fill=INK, anchor="mm")
    yl = yl.rotate(90, expand=True)
    img.paste(yl, (int((lx + 14) * S), int(((py0 + py1) / 2 - 160) * S)), yl)

    # Pareto frontier dashed line (MNv3-S -> ConvNeXt-Tiny -> Swin-T)
    pmap = {r["backbone"]: r for r in pareto}
    pts = [pmap["mobilenet_v3_small"], pmap["convnext_tiny"], pmap["swin_t"]]
    for a, b in zip(pts, pts[1:]):
        dashed_line(draw, sx(a["fp32_mb"]), sy(a["mean_flag_roc_auc"]), sx(b["fp32_mb"]), sy(b["mean_flag_roc_auc"]), EMERALD, width=2, dash=8, gap=6)

    # Label placements carefully hand-tuned for zero overlap
    specs = {
        "mobilenet_v3_small": ("MobileNetV3-Small (LIVE)", EMERALD, 18, +16, -46, "la"),
        "mobilenet_v3_large": ("MobileNetV3-Large", BLUE, 14, +16, -12, "la"),
        "efficientnet_b0": ("EfficientNet-B0", AMBER, 14, +16, +12, "la"),
        "convnext_tiny": ("ConvNeXt-Tiny (Ref)", SLATE, 21, -24, -46, "ra"),
        "swin_t": ("Swin-T (Ref)", NAVY, 21, -24, +24, "ra"),
    }
    for name, (label, col, rad, ox, oy, anch) in specs.items():
        r = pmap[name]
        cx, cy = sx(r["fp32_mb"]), sy(r["mean_flag_roc_auc"])
        if name == "mobilenet_v3_small":
            # Soft emerald halo
            draw.ellipse(((cx - rad - 8) * S, (cy - rad - 8) * S, (cx + rad + 8) * S, (cy + rad + 8) * S), fill=EMERALD_BD)
        draw.ellipse(((cx - rad) * S, (cy - rad) * S, (cx + rad) * S, (cy + rad) * S), fill=col, outline=WHITE, width=3 * S)

        lx_t, ly_t = cx + ox, cy + oy
        sub = f"{r['fp32_mb']:.1f} MB · RMSE {r['ridge_rmse']:.2f} · AUC {r['mean_flag_roc_auc']:.4f}"
        # Pill backdrop behind label for crisp contrast
        tw = max(draw.textlength(label, font=font(13, True)), draw.textlength(sub, font=font(11, False))) / S
        bx1 = lx_t - 8 if anch == "la" else lx_t - tw - 8
        bx2 = lx_t + tw + 8 if anch == "la" else lx_t + 8
        rr(draw, bx1, ly_t - 10, bx2, ly_t + 28, 7, fill=WHITE, outline=col if name == "mobilenet_v3_small" else GRID, width=1)
        txt(draw, lx_t, ly_t, label, font(13, True), col, anchor=anch.replace("a", "m"))
        txt(draw, lx_t, ly_t + 16, sub, font(11, False), MUTED, anchor=anch.replace("a", "m"))

    # Bottom callout bar inside Left Panel
    rr(draw, lx + 28, ly + lh - 40, lx + lw - 28, ly + lh - 12, 8, fill=EMERALD_LT)
    txt(draw, lx + lw / 2, ly + lh - 26, "30x smaller than ConvNeXt/Swin (106 MB), yet beats larger browser CNNs on composition AUC (+0.018 to +0.028)", font(11, True), INK, anchor="mm")

    # --- RIGHT PANEL: MULTIMODAL ABLATION GROUPED BAR CHART ---
    rx, ry, rw, rh = 812, 140, 740, 704
    rr(draw, rx, ry, rx + rw, ry + rh, 18, fill=WHITE, outline=BORDER, width=2)
    txt(draw, rx + 28, ry + 22, "B. 58,311-Photo Multimodal Ablation", font(20, True), INK)
    txt(draw, rx + 28, ry + 50, "GroupKFold(RescuerID) · All pet photos kept in same fold", font(13), MUTED)

    # Legend top-right
    leg_items = [
        ("5-Class QWK", BLUE),
        ("Slow-Risk AUC (>=3)", EMERALD),
        ("No-Adopt 100d AUC", AMBER),
    ]
    lx_leg = rx + 28
    for lname, lcol in leg_items:
        rr(draw, lx_leg, ry + 80, lx_leg + 14, ry + 94, 3, fill=lcol)
        txt(draw, lx_leg + 20, ry + 87, lname, font(12, True), INK, anchor="lm")
        lx_leg += draw.textlength(lname, font=font(12, True)) / S + 44

    # Plot bounds
    bx0, by0, bx1, by1 = rx + 66, ry + 122, rx + rw - 28, ry + rh - 102
    vmin, vmax = -0.08, 0.85

    def bsy(v):
        return by1 - (v - vmin) / (vmax - vmin) * (by1 - by0)

    # Grid lines
    for yv in (0.0, 0.2, 0.4, 0.6, 0.8):
        yy = bsy(yv)
        line(draw, bx0, yy, bx1, yy, GRID if yv != 0.0 else INK, width=1 if yv != 0.0 else 2)
        txt(draw, bx0 - 10, yy, f"{yv:.1f}", font(12, False), MUTED, anchor="rm")
    line(draw, bx0, by0, bx0, by1, INK, width=2)

    groups = [
        ("Prior\nBaseline", ab["baseline"], False),
        ("Tab + TF-IDF\n(LightGBM)", ab["tab_text_lgb"], False),
        ("Image 58.3k\n(Logistic)", ab["image_only_lr"], False),
        ("Multimodal\n(LightGBM)", ab["multimodal_lgb"], True),
    ]
    gw = (bx1 - bx0) / len(groups)
    bw = 36
    gap = 8
    y_zero = bsy(0.0)

    for gi, (glabel, d, highlight) in enumerate(groups):
        gcx = bx0 + gw * (gi + 0.5)
        if highlight:
            rr(draw, gcx - 72, by0 + 6, gcx + 72, by1 + 2, 12, fill=EMERALD_LT, outline=EMERALD_BD, width=2)
        vals = [
            (d["qwk_5class"], BLUE),
            (d["slow_risk_roc_auc"], EMERALD),
            (d["no_adopt_100d_roc_auc"], AMBER),
        ]
        total_w = 3 * bw + 2 * gap
        start_x = gcx - total_w / 2
        for vi, (val, col) in enumerate(vals):
            x_l = start_x + vi * (bw + gap)
            y_v = bsy(val)
            top, bot = min(y_zero, y_v), max(y_zero, y_v)
            rr(draw, x_l, top, x_l + bw, bot, 5, fill=col)
            ty = top - 12 if val >= 0 else bot + 12
            txt(draw, x_l + bw / 2, ty, f"{val:.3f}", font(10, True), INK, anchor="mm")

        lines_lbl = glabel.split("\n")
        txt(draw, gcx, by1 + 18, lines_lbl[0], font(12, True), INK if highlight else MUTED, anchor="ma")
        txt(draw, gcx, by1 + 35, lines_lbl[1], font(11, False), EMERALD if highlight else MUTED, anchor="ma")

    # Callout gain pill above Multimodal group
    mm_cx = bx0 + gw * 3.5
    rr(draw, mm_cx - 72, by0 + 14, mm_cx + 72, by0 + 44, 15, fill=NAVY)
    txt(draw, mm_cx, by0 + 29, "+0.070 QWK · +0.040 AUC", font(10, True), (52, 211, 153), anchor="mm")

    # Bottom takeaway strip inside Right Panel
    rr(draw, rx + 28, ry + rh - 40, rx + rw - 28, ry + rh - 12, 8, fill=AMBER_LT)
    txt(draw, rx + rw / 2, ry + rh - 26, "Live Browser Risk Model (4 KB JSON): Slow-Risk ROC-AUC = 0.6604 (GroupKFold) · 55.0% multi-photo covers suboptimal", font(11, True), INK, anchor="mm")

    # Downsample 2x -> 1x LANCZOS
    out = img.resize((W, H), Image.Resampling.LANCZOS)
    OUT_CMP.parent.mkdir(parents=True, exist_ok=True)
    OUT_CMP_WEB.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT_CMP, format="PNG", optimize=True)
    shutil.copy2(OUT_CMP, OUT_CMP_WEB)
    print(f"Saved {OUT_CMP} ({OUT_CMP.stat().st_size // 1024} KB)")


def draw_eng_box(draw, x, y, w, h, title, sub, fill=WHITE, border=BORDER, title_col=INK, tag=None, tag_col=EMERALD, tag_bg=EMERALD_LT):
    rr(draw, x, y, x + w, y + h, 12, fill=fill, outline=border, width=2)
    cy = y + h / 2
    if tag:
        tw = draw.textlength(tag, font=mono(9, True)) / S + 14
        rr(draw, x + (w - tw) / 2, y + 10, x + (w + tw) / 2, y + 26, 8, fill=tag_bg)
        txt(draw, x + w / 2, y + 18, tag, mono(9, True), tag_col, anchor="mm")
        txt(draw, x + w / 2, y + 45, title, font(14, True), title_col, anchor="mm")
        if sub:
            txt(draw, x + w / 2, y + 66, sub, mono(11, False), MUTED, anchor="mm")
    else:
        if sub:
            txt(draw, x + w / 2, cy - 10, title, font(14, True), title_col, anchor="mm")
            txt(draw, x + w / 2, cy + 12, sub, mono(11, False), MUTED, anchor="mm")
        else:
            txt(draw, x + w / 2, cy, title, font(14, True), title_col, anchor="mm")


def render_engineering_flow():
    img = Image.new("RGB", (W * S, H * S), BG)
    draw = ImageDraw.Draw(img)

    # Top stripe
    draw.rectangle((0, 0, W * S, 8 * S), fill=NAVY)
    draw.rectangle((0, 0, 540 * S, 8 * S), fill=EMERALD)
    draw.rectangle((540 * S, 0, 820 * S, 8 * S), fill=AMBER)

    txt(draw, 48, 30, "RESCUEREADY STUDIO  ·  ENGINEERING DATAFLOW & SERVING", font(13, True), AMBER)
    txt(draw, 48, 52, "How Data Enters the Model & Gets Served at $0", font(32, True), INK)
    txt(draw, 48, 96, "Tensor shapes, artifact sizes, HTTP edge delivery, and strict on-device privacy boundary", font(14), MUTED)

    # Legend pills top-right
    pills = [
        ("ONNX opset 17", BLUE_LT, BLUE_BD, BLUE),
        ("Parity 1.43e-06", EMERALD_LT, EMERALD_BD, EMERALD),
        ("0 B Photo Uploads", AMBER_LT, AMBER_BD, AMBER),
    ]
    px = W - 48
    for text, pbg, pbd, pfg in reversed(pills):
        pw = draw.textlength(text, font=font(12, True)) / S + 26
        px -= pw
        rr(draw, px, 48, px + pw, 80, 16, fill=pbg, outline=pbd, width=2)
        txt(draw, px + pw / 2, 64, text, font(12, True), pfg, anchor="mm")
        px -= 10

    # --- LANE 1: OFFLINE TRAINING & EXPORT ---
    l1y, l1h = 140, 232
    rr(draw, 48, l1y, W - 48, l1y + l1h, 16, fill=WHITE, outline=BORDER, width=2)
    rr(draw, 48, l1y, 70, l1y + l1h, 8, fill=NAVY)
    txt(draw, 92, l1y + 18, "LANE 1  ·  OFFLINE TRAINING & EXPORT  (RTX 5070 / Kaggle Notebook)", font(15, True), NAVY)

    # Nodes left-to-right
    y1 = l1y + 68
    bh = 82
    draw_eng_box(draw, 92, y1, 185, bh, "Starter Zip", "9.9k + 58.3k JPG", AMBER_LT, AMBER_BD, tag="DISK / STREAM", tag_col=AMBER, tag_bg=WHITE)
    arrow_r(draw, 277, y1 + bh / 2, 309, NAVY)
    draw_eng_box(draw, 309, y1, 175, bh, "Resize + Norm", "PIL 224x224 RGB", WHITE, BORDER, tag="PREPROCESS", tag_col=BLUE, tag_bg=BLUE_LT)
    arrow_r(draw, 484, y1 + bh / 2, 516, NAVY)
    draw_eng_box(draw, 516, y1, 180, bh, "Input Tensor", "FP32 [B,3,224,224]", BLUE_LT, BLUE_BD, tag="CUDA AMP", tag_col=BLUE, tag_bg=WHITE)
    arrow_r(draw, 696, y1 + bh / 2, 728, NAVY)
    draw_eng_box(draw, 728, y1, 196, bh, "MobileNetV3-Small", "0.93M params · Frozen", NAVY, NAVY, title_col=WHITE, tag="ENCODER", tag_col=(52, 211, 153), tag_bg=(38, 74, 82))
    # Sub text color override for dark box
    txt(draw, 728 + 98, y1 + 66, "0.93M params · Frozen", mono(11, False), (203, 213, 225), anchor="mm")
    arrow_r(draw, 924, y1 + bh / 2, 956, NAVY)
    draw_eng_box(draw, 956, y1, 165, bh, "Embeddings", "FP32 [B, 576]", EMERALD_LT, EMERALD_BD, tag="FEATURES", tag_col=EMERALD, tag_bg=WHITE)

    # Fork into 3 artifacts
    fx = 1158
    line(draw, 1121, y1 + bh / 2, 1142, y1 + bh / 2, EMERALD, width=3)
    line(draw, 1142, l1y + 62, 1142, l1y + 188, EMERALD, width=3)
    arrow_r(draw, 1142, l1y + 62, fx, EMERALD)
    arrow_r(draw, 1142, l1y + 125, fx, EMERALD)
    arrow_r(draw, 1142, l1y + 188, fx, EMERALD)

    aw = 358
    draw_eng_box(draw, fx, l1y + 42, aw, 42, "mobilenetv3_embed.onnx", "3.54 MB · single file", EMERALD_LT, EMERALD_BD)
    draw_eng_box(draw, fx, l1y + 104, aw, 42, "pawpularity_heads.json", "165 KB · Ridge + 12 Heads + p0..p100", BLUE_LT, BLUE_BD)
    draw_eng_box(draw, fx, l1y + 166, aw, 42, "adoption_model.json", "5.8 KB · Multimodal Slow-Risk + 5-cls", AMBER_LT, AMBER_BD)

    # Note strip inside Lane 1 bottom
    txt(draw, 92, l1y + 190, "Offline fit only:  StandardScaler  ·  Ridge(alpha=500/3000)  ·  12x LogisticRegression  ·  5-Fold GroupKFold(RescuerID) LightGBM (QWK 0.3010)", mono(11, False), MUTED)

    # Vertical transfer arrow Lane 1 -> Lane 2
    arrow_elbow_d(draw, fx + aw / 2, l1y + l1h, 800, 412, EMERALD, width=4)
    rr(draw, 955, 380, 1210, 405, 10, fill=EMERALD_LT, outline=EMERALD_BD, width=1)
    txt(draw, 1082, 392, "Upload ~4.0 MB static bundle once", mono(10, True), EMERALD, anchor="mm")

    # --- LANE 2: STATIC EDGE SERVING ---
    l2y, l2h = 412, 162
    rr(draw, 48, l2y, W - 48, l2y + l2h, 16, fill=WHITE, outline=BORDER, width=2)
    rr(draw, 48, l2y, 70, l2y + l2h, 8, fill=EMERALD)
    txt(draw, 92, l2y + 18, "LANE 2  ·  STATIC EDGE SERVING  (Cloudflare Workers Static Assets  ·  $0/mo)", font(15, True), EMERALD)

    y2 = l2y + 58
    bh2 = 76
    draw_eng_box(draw, 112, y2, 270, bh2, "Workers Assets API", "PUT /workers/scripts/rescueready", SLATE_LT, BORDER, tag="DEPLOY", tag_col=SLATE, tag_bg=WHITE)
    arrow_r(draw, 382, y2 + bh2 / 2, 434, EMERALD)
    draw_eng_box(draw, 434, y2, 330, bh2, "Global HTTPS Edge CDN", "rescueready.kittenlabs.dev (TLS)", EMERALD_LT, EMERALD_BD, tag="SERVING", tag_col=EMERALD, tag_bg=WHITE)
    arrow_r(draw, 764, y2 + bh2 / 2, 816, EMERALD)
    draw_eng_box(draw, 816, y2, 320, bh2, "Browser Cache (1st Visit)", "GET *.onnx + *.json (~4.0 MB)", BLUE_LT, BLUE_BD, tag="HTTP 200", tag_col=BLUE, tag_bg=WHITE)
    arrow_r(draw, 1136, y2 + bh2 / 2, 1188, EMERALD)
    draw_eng_box(draw, 1188, y2, 328, bh2, "Operating Cost", "$0 Inference · ~$0.02 / 1k MAU", AMBER_LT, AMBER_BD, tag="ZERO GPU", tag_col=AMBER, tag_bg=WHITE)

    # Vertical transfer arrow Lane 2 -> Lane 3
    arrow_d(draw, 976, l2y + l2h, 616, BLUE, width=4)
    rr(draw, 992, 581, 1218, 606, 10, fill=BLUE_LT, outline=BLUE_BD, width=1)
    txt(draw, 1105, 593, "Cached weights (no API calls)", mono(10, True), BLUE, anchor="mm")

    # --- LANE 3: BROWSER-LOCAL LIVE INFERENCE (PRIVACY BOUNDARY) ---
    l3y, l3h = 616, 232
    rr(draw, 48, l3y, W - 48, l3y + l3h, 16, fill=WHITE, outline=BORDER, width=2)
    dashed_rect(draw, 82, l3y + 44, W - 66, l3y + l3h - 14, AMBER, width=2, dash=10, gap=6)
    rr(draw, 48, l3y, 70, l3y + l3h, 8, fill=AMBER)
    txt(draw, 92, l3y + 18, "LANE 3  ·  CLIENT-SIDE LIVE INFERENCE  (User Device Boundary · 0 B Raw Photos Leave Device)", font(15, True), AMBER)

    y3 = l3y + 72
    bh3 = 90
    draw_eng_box(draw, 102, y3, 170, bh3, "Drop 1-8 JPGs", "FileReader (local)", WHITE, BORDER, tag="INPUT", tag_col=AMBER, tag_bg=AMBER_LT)
    arrow_r(draw, 272, y3 + bh3 / 2, 304, AMBER)
    draw_eng_box(draw, 304, y3, 190, bh3, "HTML5 Canvas", "224x224 ImageNet", WHITE, BORDER, tag="PREPROCESS", tag_col=BLUE, tag_bg=BLUE_LT)
    arrow_r(draw, 494, y3 + bh3 / 2, 526, AMBER)
    draw_eng_box(draw, 526, y3, 186, bh3, "Float32 Tensor", "[1, 3, 224, 224]", BLUE_LT, BLUE_BD, tag="MEM ONLY", tag_col=BLUE, tag_bg=WHITE)
    arrow_r(draw, 712, y3 + bh3 / 2, 744, AMBER)
    draw_eng_box(draw, 744, y3, 212, bh3, "ort.InferenceSession", "WASM · numThreads=1", NAVY, NAVY, title_col=WHITE, tag="ONNX WEB", tag_col=(52, 211, 153), tag_bg=(38, 74, 82))
    txt(draw, 744 + 106, y3 + 66, "WASM · numThreads=1", mono(11, False), (203, 213, 225), anchor="mm")
    arrow_r(draw, 956, y3 + bh3 / 2, 988, AMBER)
    draw_eng_box(draw, 988, y3, 220, bh3, "JS Linear Heads", "Dot-prod [576] + Sigmoid", EMERALD_LT, EMERALD_BD, tag="REAL-TIME", tag_col=EMERALD, tag_bg=WHITE)
    arrow_r(draw, 1208, y3 + bh3 / 2, 1240, AMBER)
    draw_eng_box(draw, 1240, y3, 272, bh3, "Card Studio -> PNG", "Fit/FocalY + QR + EN/BM/ZH", AMBER_LT, AMBER_BD, tag="OUTPUT", tag_col=AMBER, tag_bg=WHITE)

    # Tiny technical strip inside Lane 3 bottom
    txt(draw, 102, l3y + 186, "Outputs:  #1 Cover Rank  ·  Exact OOF Percentile (p0..p100)  ·  12 Calibrated Tips  ·  Multimodal Slow-Risk % (AUC 0.6604)  ·  1080x1080 / 1080x1920 PNG", mono(11, False), MUTED)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    OUT_ENG.parent.mkdir(parents=True, exist_ok=True)
    OUT_ENG_WEB.parent.mkdir(parents=True, exist_ok=True)
    out.save(OUT_ENG, format="PNG", optimize=True)
    shutil.copy2(OUT_ENG, OUT_ENG_WEB)
    print(f"Saved {OUT_ENG} ({OUT_ENG.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    render_model_comparison()
    render_engineering_flow()
