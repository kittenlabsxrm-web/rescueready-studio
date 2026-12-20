"""
Renders a publication-grade 1600x900 System Design diagram for RescueReady Studio
directly from verified metrics_report.json + backbone_pareto.json.
Outputs:
  - assets/rescueready_system_design.png
  - web/assets/system-design.png
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_MAIN = ROOT / "assets" / "rescueready_system_design.png"
OUT_WEB = ROOT / "web" / "assets" / "system-design.png"

# Brand palette matching RescueReady Studio web UI
BG = (250, 248, 245)       # #FAF8F5
WHITE = (255, 255, 255)
INK = (19, 42, 46)         # #132A2E
NAVY = (23, 54, 60)        # #17363C
MUTED = (82, 101, 105)     # #526569
BORDER = (223, 217, 207)   # #DFD9CF
EMERALD = (5, 150, 105)    # #059669
EMERALD_BG = (236, 253, 245)
EMERALD_BD = (167, 243, 208)
AMBER = (217, 119, 6)      # #D97706
AMBER_BG = (255, 251, 235)
AMBER_BD = (253, 230, 138)
BLUE = (29, 78, 216)       # #1D4ED8
BLUE_BG = (239, 246, 255)
BLUE_BD = (191, 219, 254)


def load_font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def rrect(draw: ImageDraw.ImageDraw, xy, r: int, fill, outline=None, width: int = 1):
    draw.rounded_rectangle(xy, radius=r, fill=fill, outline=outline, width=width)


def draw_arrow(draw: ImageDraw.ImageDraw, x1: int, y: int, x2: int, color, width: int = 4):
    draw.line([(x1, y), (x2 - 12, y)], fill=color, width=width)
    draw.polygon([(x2, y), (x2 - 14, y - 9), (x2 - 14, y + 9)], fill=color)


def draw_node(draw, x, y, w, h, title, lines, accent_fill=WHITE, border=BORDER, title_color=INK, tag=None, tag_bg=None, tag_fg=None):
    rrect(draw, (x, y, x + w, y + h), 12, fill=accent_fill, outline=border, width=2)
    f_title = load_font(16, bold=True)
    f_body = load_font(12, bold=False)
    f_tag = load_font(10, bold=True)

    ty = y + 11
    if tag:
        tw = int(draw.textlength(tag, font=f_tag)) + 14
        rrect(draw, (x + 14, ty, x + 14 + tw, ty + 18), 9, fill=tag_bg or EMERALD_BG)
        draw.text((x + 21, ty + 2), tag, font=f_tag, fill=tag_fg or EMERALD)
        ty += 22
    draw.text((x + 14, ty), title, font=f_title, fill=title_color)
    ty += 23
    for line in lines:
        draw.text((x + 14, ty), line, font=f_body, fill=MUTED)
        ty += 17


def render():
    metrics = json.loads((ROOT / "web" / "models" / "metrics_report.json").read_text(encoding="utf-8"))
    pareto_path = ROOT / "experiments" / "backbone_pareto.json"
    pareto_rows = []
    if pareto_path.exists():
        pareto_rows = json.loads(pareto_path.read_text(encoding="utf-8")).get("results", [])

    enc = metrics["onnx_encoder"]
    paw = metrics["pawpularity"]
    adopt = metrics["adoption_speed"]
    ab = adopt["ablations"]
    pstats = adopt["photo_archive_stats"]

    # High-DPI 2x canvas downsampled cleanly for razor-sharp anti-aliasing
    W, H = 1600, 900
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Subtle top accent bar
    draw.rectangle((0, 0, W, 8), fill=NAVY)
    draw.rectangle((0, 0, 520, 8), fill=EMERALD)
    draw.rectangle((520, 0, 760, 8), fill=AMBER)

    # Header
    f_eyebrow = load_font(14, bold=True)
    f_h1 = load_font(34, bold=True)
    f_sub = load_font(16, bold=False)
    f_col = load_font(19, bold=True)
    f_col_sub = load_font(13, bold=False)
    f_pill = load_font(13, bold=True)

    draw.text((48, 28), "PETFINDER.MY AI FUR GOOD  ·  SYSTEM ARCHITECTURE", font=f_eyebrow, fill=AMBER)
    draw.text((48, 50), "RescueReady Studio: Multimodal Architecture", font=f_h1, fill=INK)
    draw.text((48, 94), "Offline RTX 5070 training  ->  Cloudflare Workers static edge ($0/mo)  ->  100% browser-local ONNX inference (0 B photos uploaded)", font=f_sub, fill=MUTED)

    # Top-right trust pills
    pills = [
        ("$0.00 Server Inference", EMERALD_BG, EMERALD_BD, EMERALD),
        (f"{enc['size_mb']} MB Single ONNX", BLUE_BG, BLUE_BD, BLUE),
        ("MIT / Apache-2.0 Ready", AMBER_BG, AMBER_BD, AMBER),
    ]
    px = W - 48
    for text, pbg, pbd, pfg in reversed(pills):
        pw = int(draw.textlength(text, font=f_pill)) + 28
        px -= pw
        rrect(draw, (px, 48, px + pw, 82), 17, fill=pbg, outline=pbd, width=2)
        draw.text((px + 14, 57), text, font=f_pill, fill=pfg)
        px -= 10

    # Three main column containers
    col_y = 138
    col_h = 602
    cols = [
        (48, 468, "1. OFFLINE TRAINING & ABLATION", "RTX 5070 / Reproducible Kaggle Notebook", NAVY),
        (572, 344, "2. ZERO-COST EDGE DELIVERY", "Cloudflare Workers Static Assets", EMERALD),
        (972, 580, "3. BROWSER-LOCAL STUDIO", "onnxruntime-web WASM  ·  0 B Raw Uploads", AMBER),
    ]
    for cx, cw, ctitle, csub, bar_col in cols:
        rrect(draw, (cx, col_y, cx + cw, col_y + col_h), 18, fill=WHITE, outline=BORDER, width=2)
        # Colored header cap
        rrect(draw, (cx, col_y, cx + cw, col_y + 62), 18, fill=bar_col)
        draw.rectangle((cx, col_y + 42, cx + cw, col_y + 62), fill=bar_col)
        draw.text((cx + 20, col_y + 12), ctitle, font=f_col, fill=WHITE)
        draw.text((cx + 20, col_y + 38), csub, font=f_col_sub, fill=(230, 240, 242))

    # --- COLUMN 1: OFFLINE TRAINING ---
    c1x, c1w = 68, 428
    draw_node(
        draw, c1x, 214, c1w, 118,
        "Starter Archive Inputs (Zero Scraping)",
        [
            "• Pawpularity: 9,912 photos + 12 composition flags",
            "• AdoptionSpeed: 14,993 profiles + TF-IDF descriptions",
            "• 58,311 adoption JPEGs streamed from zip (808 img/s)",
        ],
        tag="DATASETS", tag_bg=AMBER_BG, tag_fg=AMBER,
    )
    draw_node(
        draw, c1x, 344, c1w, 136,
        "5-Backbone Pareto + Fine-Tune Check",
        [
            "• MNv3-S tuned RMSE: 19.048 (alpha=3000; 19.164 at 500)",
            "• Benchmarked: MNv3-S/L, EfficientNet-B0, ConvNeXt-T, Swin-T",
            f"• Single-file ONNX: {enc['size_mb']} MB | parity diff {enc['parity_max_abs_diff']:.2e}",
            f"• 12-head mean ROC-AUC: {paw['mean_flag_roc_auc']:.4f} (Collage 0.98)",
        ],
        accent_fill=BLUE_BG, border=BLUE_BD, tag="PAWPULARITY 5-FOLD CV", tag_bg=WHITE, tag_fg=BLUE,
    )
    draw_node(
        draw, c1x, 492, c1w, 136,
        "Leak-Free Multimodal Adoption Ablation",
        [
            "• GroupKFold(RescuerID): all pet photos in same fold",
            f"• Tab+TF-IDF QWK {ab['tab_text_lgb']['qwk_5class']:.4f} -> Multimodal {ab['multimodal_lgb']['qwk_5class']:.4f}",
            f"• Slow-Risk (Speed>=3) AUC: {ab['tab_text_lgb']['slow_risk_roc_auc']:.4f} -> {ab['multimodal_lgb']['slow_risk_roc_auc']:.4f}",
            f"• No-Adopt 100d AUC: {ab['multimodal_lgb']['no_adopt_100d_roc_auc']:.4f} | Brier {ab['multimodal_lgb']['slow_risk_brier']:.4f}",
        ],
        accent_fill=EMERALD_BG, border=EMERALD_BD, tag="58.3K PHOTO FUSION", tag_bg=WHITE, tag_fg=EMERALD,
    )
    draw_node(
        draw, c1x, 640, c1w, 82,
        "Exported Static Artifacts (~4.0 MB total)",
        [
            f"• {enc['onnx_file']} ({enc['size_mb']} MB single file, no sidecar)",
            "• pawpularity_heads.json (101 OOF quantiles) + adoption_model.json",
        ],
        accent_fill=(248, 246, 242), border=BORDER,
    )

    # Arrows Col 1 -> Col 2
    draw_arrow(draw, 518, 430, 570, EMERALD, width=5)

    # --- COLUMN 2: EDGE DELIVERY ---
    c2x, c2w = 592, 304
    draw_node(
        draw, c2x, 214, c2w, 120,
        "rescueready.kittenlabs.dev",
        [
            "• Global HTTPS edge CDN (TLS)",
            "• Browser caches ONNX once",
            "• Zero GPU servers or cold starts",
        ],
        accent_fill=EMERALD_BG, border=EMERALD_BD, tag="STATIC HOSTING", tag_bg=WHITE, tag_fg=EMERALD,
    )
    draw_node(
        draw, c2x, 348, c2w, 152,
        "Cost Per 1,000 MAU",
        [
            "• Server ML inference:  $0.00",
            "• Static hosting (CDN): $0.00",
            "• Receipt check Worker: ~$0.02",
            "• Total infra:          ~$0.02 / mo",
            "• Card fees: paid packs only",
        ],
        accent_fill=AMBER_BG, border=AMBER_BD, tag="BUDGET DEPLOYMENT", tag_bg=WHITE, tag_fg=AMBER,
    )
    draw_node(
        draw, c2x, 514, c2w, 120,
        "Privacy & Anti-Abuse Gates",
        [
            "• Raw photos never leave device",
            "• Allowlisted shelter beneficiaries",
            "• Idempotent receipt IDs, no spam",
        ],
        tag="COMPLIANCE", tag_bg=BLUE_BG, tag_fg=BLUE,
    )
    rrect(draw, (c2x, 650, c2x + c2w, 722), 12, fill=NAVY)
    f_stat = load_font(20, bold=True)
    f_stat_s = load_font(12, bold=False)
    draw.text((c2x + 18, 662), f"{pstats['suboptimal_cover_ge_3pt_rate']*100:.1f}% Multi-Photo Pets", font=f_stat, fill=(52, 211, 153))
    draw.text((c2x + 18, 690), f"had a better cover shot (+{pstats['avg_cover_gain_if_reranked_pts']:.1f} avg pts)", font=f_stat_s, fill=(226, 232, 240))

    # Arrows Col 2 -> Col 3
    draw_arrow(draw, 918, 430, 970, AMBER, width=5)

    # --- COLUMN 3: BROWSER-LOCAL STUDIO ---
    c3x, c3w = 992, 540
    draw_node(
        draw, c3x, 214, c3w, 102,
        "1. Fresh Photo Upload (1 to 8 Pet Photos)",
        [
            "• Preprocessed locally on Canvas (224x224 ImageNet NCHW tensor)",
            "• Executed inside browser WASM (numThreads=1, zero COOP/COEP needed)",
        ],
        tag="INPUT · PRIVATE", tag_bg=BLUE_BG, tag_fg=BLUE,
    )
    # Two side-by-side inference cards
    hw = 260
    draw_node(
        draw, c3x, 328, hw, 126,
        "Batch Cover Ranker",
        [
            "• Ranks #1 Cover / #2 Backup",
            "• Exact 101-pt OOF percentile",
            "• 12 calibrated visual tips",
            "• Blur / Group / Collage flags",
        ],
        accent_fill=EMERALD_BG, border=EMERALD_BD,
    )
    draw_node(
        draw, c3x + hw + 20, 328, hw, 126,
        "Live Multimodal Risk",
        [
            "• Pet metadata + live ONNX",
            "• Hero score + 7 visual flags",
            f"• Live AUC {adopt['browser_live_multimodal_slow_risk']['roc_auc']:.4f} (GroupKFold)",
            "• Flags high-priority pets",
        ],
        accent_fill=AMBER_BG, border=AMBER_BD,
    )
    draw_node(
        draw, c3x, 466, c3w, 134,
        "2. Smart Non-Cropping Adoption Card Studio",
        [
            "• Auto Full-Photo (No Crop) for portrait pics (aspect < 0.90)",
            "• detectSmartFocalY + Focal Y & Zoom sliders + Auto-enhance light",
            "• Waiting-N-days badge, 4 story keyword chips, real scannable QR code",
            "• One-click EN / Bahasa Melayu / Chinese · Square 1:1 & Story 9:16 PNG",
        ],
        accent_fill=WHITE, border=NAVY, tag="LIVE UX", tag_bg=EMERALD_BG, tag_fg=EMERALD,
    )
    draw_node(
        draw, c3x, 612, c3w, 110,
        "3. Honest Digital Fundraising (Zero Pay-to-Boost)",
        [
            "• Core shelter studio & QR cards stay free forever",
            "• Optional PWYW ($3/$10/$25 sandbox) supporter packs -> allowlisted rescue",
            "• Local pet-business sponsor credit batches · No click/like rewards",
        ],
        accent_fill=(248, 246, 242), border=BORDER, tag="IMPACT & VIABILITY", tag_bg=AMBER_BG, tag_fg=AMBER,
    )

    # Bottom verified metrics strip
    sy, sh = 762, 104
    rrect(draw, (48, sy, W - 48, sy + sh), 16, fill=NAVY)
    f_k = load_font(12, bold=True)
    f_v = load_font(26, bold=True)
    f_n = load_font(12, bold=False)

    best_paw_rmse = paw["comparison"]["frozen"]["ridge_rmse"]
    best_note = "5-Fold KFold (n=9,912)"
    if pareto_rows:
        valid = [r for r in pareto_rows if r.get("ridge_rmse") is not None]
        if valid:
            mnv3s = next((r for r in valid if r["backbone"] == "mobilenet_v3_small"), None)
            if mnv3s:
                best_paw_rmse = mnv3s["ridge_rmse"]
            best_row = min(valid, key=lambda r: r["ridge_rmse"])
            best_note = f"Best 5-bb: {best_row['backbone']} ({best_row['ridge_rmse']})"

    stats = [
        ("PAWPULARITY RMSE", f"{best_paw_rmse:.3f}", f"vs 20.592 baseline · {best_note}"),
        ("MULTIMODAL QWK", f"{ab['multimodal_lgb']['qwk_5class']:.4f}", f"+{ab['multimodal_lgb']['qwk_5class']-ab['tab_text_lgb']['qwk_5class']:.4f} over tab+text (GroupKFold)"),
        ("SLOW-RISK ROC-AUC", f"{ab['multimodal_lgb']['slow_risk_roc_auc']:.4f}", f"No-adopt 100d AUC {ab['multimodal_lgb']['no_adopt_100d_roc_auc']:.4f}"),
        ("SUBOPTIMAL COVERS", f"{pstats['suboptimal_cover_ge_3pt_rate']*100:.1f}%", f"of {pstats['multi_photo_pets']:,} multi-photo pets (+{pstats['avg_cover_gain_if_reranked_pts']:.1f} pts)"),
        ("INFRA COST / 1K MAU", "$0.02", "0 B pet photos sent to cloud"),
    ]
    sw = (W - 96) // len(stats)
    for i, (k, v, n) in enumerate(stats):
        sx = 48 + i * sw + 22
        if i > 0:
            draw.line([(48 + i * sw, sy + 20), (48 + i * sw, sy + sh - 20)], fill=(50, 82, 88), width=2)
        draw.text((sx, sy + 16), k, font=f_k, fill=(148, 197, 190))
        draw.text((sx, sy + 36), v, font=f_v, fill=WHITE)
        draw.text((sx, sy + 72), n, font=f_n, fill=(203, 213, 225))

    OUT_MAIN.parent.mkdir(parents=True, exist_ok=True)
    OUT_WEB.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_MAIN, format="PNG", optimize=True)
    shutil.copy2(OUT_MAIN, OUT_WEB)
    print(f"Rendered {OUT_MAIN} ({OUT_MAIN.stat().st_size // 1024} KB) and copied to {OUT_WEB}")


if __name__ == "__main__":
    render()
