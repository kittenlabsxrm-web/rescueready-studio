"""
Builds video/rescueready_demo_1080p.mp4 (~2:25, strictly < 3:00 YouTube-ready H.264/AAC 1080p30)
using msedge-tts narration + live browser screenshots + 1600x900 engineering/benchmark PNGs.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

import os
ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / "video" / "tmp"
OUT_MP4 = ROOT / "video" / "rescueready_demo_1080p.mp4"
FFMPEG = os.environ.get("FFMPEG_PATH", "ffmpeg")
NODE = os.environ.get("NODE_PATH_BIN", "node")
TTS_DIR = Path(os.environ.get("TTS_DIR", str(ROOT / "video" / "tts")))

W, H = 1920, 1080
NAVY = (19, 42, 46)
NAVY_2 = (29, 68, 74)
CREAM = (250, 248, 245)
EMERALD = (5, 150, 105)
EMERALD_LT = (52, 211, 153)
AMBER = (217, 119, 6)
WHITE = (255, 255, 255)
SLATE = (203, 213, 225)


def load_font(size: int, bold: bool = False):
    cands = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def compose_slide(src_path: Path, step_idx: int, total: int, badge: str, title: str, subtitle: str, out_png: Path):
    canvas = Image.new("RGB", (W, H), NAVY)
    draw = ImageDraw.Draw(canvas)

    # Subtle top-right accent glow
    draw.rectangle((0, 0, W, 6), fill=EMERALD)
    draw.rectangle((0, 0, int(W * step_idx / total), 6), fill=EMERALD_LT)

    # Top header bar
    f_badge = load_font(15, bold=True)
    f_step = load_font(15, bold=True)
    f_title = load_font(28, bold=True)
    f_sub = load_font(17, bold=False)

    bw = int(draw.textlength(badge, font=f_badge)) + 28
    draw.rounded_rectangle((56, 22, 56 + bw, 52), radius=15, fill=AMBER)
    draw.text((70, 28), badge, font=f_badge, fill=WHITE)
    draw.text((W - 56, 28), f"{step_idx} / {total}  ·  rescueready.kittenlabs.dev", font=f_step, fill=SLATE, anchor="ra")

    # Main content frame (cream stage with subtle border)
    sx0, sy0, sx1, sy1 = 56, 68, W - 56, H - 118
    draw.rounded_rectangle((sx0, sy0, sx1, sy1), radius=18, fill=CREAM, outline=(52, 86, 92), width=2)

    with Image.open(src_path) as im:
        im = im.convert("RGB")
        pad = 16
        max_w = (sx1 - sx0) - pad * 2
        max_h = (sy1 - sy0) - pad * 2
        scale = min(max_w / im.width, max_h / im.height)
        nw = int(im.width * scale)
        nh = int(im.height * scale)
        resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
        px = sx0 + (sx1 - sx0 - nw) // 2
        py = sy0 + (sy1 - sy0 - nh) // 2
        canvas.paste(resized, (px, py))

    # Bottom lower-third narration caption bar
    draw.text((56, H - 96), title, font=f_title, fill=WHITE)
    draw.text((56, H - 56), subtitle, font=f_sub, fill=SLATE)
    draw.text((W - 56, H - 72), "RescueReady Studio  ·  MIT Open Source", font=f_step, fill=EMERALD_LT, anchor="ra")

    canvas.save(out_png, format="PNG", optimize=True)


def synthesize_tts(scenes):
    js_path = TMP / "gen_tts.mjs"
    items_json = json.dumps([{"id": s["id"], "text": s["voice"]} for s in scenes])
    # Import msedge-tts from .tools/tts/node_modules
    tts_pkg = (TTS_DIR / "node_modules" / "msedge-tts" / "dist" / "index.js").as_posix()
    out_dir = TMP.as_posix()
    js = f"""
import {{ MsEdgeTTS, OUTPUT_FORMAT }} from "file:///{tts_pkg}";
import fs from "fs";
import path from "path";

const scenes = {items_json};
const outDir = "{out_dir}";
for (const s of scenes) {{
  const tts = new MsEdgeTTS();
  await tts.setMetadata("en-US-AvaMultilingualNeural", OUTPUT_FORMAT.AUDIO_24KHZ_96KBITRATE_MONO_MP3);
  const subDir = path.join(outDir, s.id);
  fs.mkdirSync(subDir, {{ recursive: true }});
  const {{ audioFilePath }} = await tts.toFile(subDir, s.text);
  const dst = path.join(outDir, s.id + ".mp3");
  fs.copyFileSync(audioFilePath, dst);
  console.log("TTS OK:", dst);
}}
"""
    js_path.write_text(js, encoding="utf-8")
    subprocess.run([NODE, str(js_path)], check=True)


def get_duration(media_path: Path) -> float:
    proc = subprocess.run([FFMPEG, "-i", str(media_path)], capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:")[1].split(",")[0].strip()
            hh, mm, ss = part.split(":")
            return int(hh) * 3600 + int(mm) * 60 + float(ss)
    raise RuntimeError(f"Could not read duration for {media_path}")


def main():
    if len(sys.argv) < 5:
        print("Usage: python build_demo_video.py <hero.png> <batch_ranker.png> <bm_card.png> <fundraising_cost.png>")
        sys.exit(2)

    shot_hero = Path(sys.argv[1])
    shot_batch = Path(sys.argv[2])
    shot_bm = Path(sys.argv[3])
    shot_fund = Path(sys.argv[4])
    shot_eng = ROOT / "assets" / "rescueready_engineering_flow.png"
    shot_cmp = ROOT / "assets" / "rescueready_model_comparison.png"

    for p in (shot_hero, shot_batch, shot_bm, shot_fund, shot_eng, shot_cmp):
        assert p.exists(), f"Missing frame image: {p}"

    TMP.mkdir(parents=True, exist_ok=True)

    scenes = [
        {
            "id": "scene_01",
            "img": shot_hero,
            "badge": "LIVE DEMO",
            "title": "Zero-Cost On-Device AI for Shelters & Rescuers",
            "subtitle": "100% browser-local ONNX inference  ·  0 photos uploaded  ·  ~$0.02 per 1,000 monthly users",
            "voice": "Small animal shelters and independent rescuers rarely have budget for cloud AI APIs or paid design tools. RescueReady Studio is a privacy-first pet photo coach and adoption card studio built for PetFinder.my AI Fur Good. Everything runs directly inside the user's browser via ONNX Runtime Web, so zero raw photos leave the device and server inference costs zero dollars.",
        },
        {
            "id": "scene_02",
            "img": shot_batch,
            "badge": "BATCH RANKER",
            "title": "Drop Multiple Photos, Rank the Best Cover in 1 Second",
            "subtitle": "55.0% of 11,577 multi-photo archive pets had a secondary photo scoring 3+ pts above the chosen cover",
            "voice": "Volunteers usually take several smartphone photos for every rescue pet. In fact, across eleven thousand five hundred multi-photo listings in the PetFinder archive, fifty-five percent had a secondary photo scoring at least three points higher than the cover. Dropping up to eight photos here ranks the strongest cover locally, flags risks like group shots or blur, and never crops vertical portraits by default.",
        },
        {
            "id": "scene_03",
            "img": shot_bm,
            "badge": "MULTILINGUAL",
            "title": "Adoption Cards with Wait Time, Keywords & Live QR Code",
            "subtitle": "One-click English, Bahasa Melayu, and Chinese frames  ·  Square 1:1 & Story 9:16 PNG exports",
            "voice": "Each card turns raw photos into a clear, shareable story with optional waiting days, up to four editable personality chips, and a real client-side QR code linking straight to the shelter page. Because PetFinder.my serves a multilingual community, volunteers can switch card frames between English, Bahasa Melayu, and Chinese in one click, and download Square or Story PNGs free forever.",
        },
        {
            "id": "scene_04",
            "img": shot_eng,
            "badge": "ARCHITECTURE",
            "title": "Engineering Dataflow & Static Edge Serving at $0",
            "subtitle": "Single-file 3.54 MB ONNX (opset 17, parity 1.43e-06) cached once on Cloudflare Workers Static Assets",
            "voice": "Here is how data flows end to end. Offline, we extract frozen five-hundred-seventy-six-dimensional MobileNetV3-Small embeddings and export one self-contained three point five megabyte ONNX encoder plus tiny JSON heads. Those static files are served over Cloudflare Workers Static Assets and cached in the browser once, keeping every live prediction strictly inside the user device boundary.",
        },
        {
            "id": "scene_05",
            "img": shot_cmp,
            "badge": "BENCHMARKS",
            "title": "5-Backbone Pareto & 58,311-Photo Multimodal Ablation",
            "subtitle": "GroupKFold(RescuerID): Multimodal LightGBM QWK 0.3010 (+0.070) · Slow-Risk AUC 0.6804 (+0.040)",
            "voice": "We benchmarked five vision backbones on all nine thousand nine hundred Pawpularity photos. MobileNetV3-Small outperformed larger browser CNNs on twelve-flag composition AUC at zero point eight five three six while staying thirty times smaller than ConvNeXt-Tiny and Swin-T. Streaming all fifty-eight thousand adoption photos under strict GroupKFold by RescuerID boosted multimodal LightGBM QWK from zero point two three to zero point three zero, and slow-adoption risk AUC to zero point six eight.",
        },
        {
            "id": "scene_06",
            "img": shot_fund,
            "badge": "FUNDRAISING",
            "title": "Honest Digital Fundraising & $0.02 / 1k MAU Cost",
            "subtitle": "Free shelter studio forever  ·  Pay What You Want supporter packs (sandbox)  ·  Sponsor credit batches",
            "voice": "We never charge shelters pay-to-boost fees, never reward clicks or likes, and never scrape live PetFinder.my. Core rescue tools stay free forever, sustained by optional Pay What You Want supporter card packs and local pet-business sponsor credit batches bound to allowlisted beneficiaries. Predicted scores remain honest triage proxies rather than proven donation uplift. Total infrastructure cost is roughly two cents per one thousand monthly active users. Try RescueReady Studio live today at rescueready dot kittenlabs dot dev.",
        },
    ]

    print("1. Synthesizing TTS narration...")
    synthesize_tts(scenes)

    print("2. Composing 1920x1080 slides & encoding per-scene clips...")
    concat_lines = []
    total_dur = 0.0
    for idx, s in enumerate(scenes, 1):
        frame_png = TMP / f"{s['id']}.png"
        audio_mp3 = TMP / f"{s['id']}.mp3"
        clip_mp4 = TMP / f"{s['id']}.mp4"
        compose_slide(s["img"], idx, len(scenes), s["badge"], s["title"], s["subtitle"], frame_png)
        aud_dur = get_duration(audio_mp3)
        clip_dur = aud_dur + 0.55
        total_dur += clip_dur
        print(f"  {s['id']}: audio={aud_dur:.2f}s -> clip={clip_dur:.2f}s")

        subprocess.run(
            [
                FFMPEG, "-y",
                "-loop", "1", "-framerate", "30", "-i", str(frame_png),
                "-i", str(audio_mp3),
                "-t", f"{clip_dur:.3f}",
                "-vf", "format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                "-af", "apad=pad_dur=0.6",
                str(clip_mp4),
            ],
            check=True,
            capture_output=True,
        )
        concat_lines.append(f"file '{clip_mp4.as_posix()}'")

    concat_txt = TMP / "concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    print(f"3. Stitching {len(scenes)} clips (est. total {total_dur:.1f}s)...")
    subprocess.run(
        [
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-c:a", "copy",
            "-movflags", "+faststart",
            str(OUT_MP4),
        ],
        check=True,
        capture_output=True,
    )
    final_dur = get_duration(OUT_MP4)
    size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print(f"DONE: {OUT_MP4} | duration={final_dur:.1f}s | size={size_mb:.2f} MB")


if __name__ == "__main__":
    main()
