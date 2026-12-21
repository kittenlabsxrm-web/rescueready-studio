"""
Builds video/rescueready_demo_1080p.mp4 (~2:35, strictly < 3:00 YouTube-ready H.264/AAC 1080p30)
and video/rescueready_demo_en.srt using msedge-tts narration, live browser screenshots,
1600x900 engineering/benchmark PNGs, and crisp burned-in English subtitles via Pillow.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / "video" / "tmp"
OUT_MP4 = ROOT / "video" / "rescueready_demo_1080p.mp4"
OUT_SRT = ROOT / "video" / "rescueready_demo_en.srt"
FFMPEG = os.environ.get("FFMPEG_PATH", "ffmpeg")
NODE = os.environ.get("NODE_PATH_BIN", "node")
TTS_DIR = Path(os.environ.get("TTS_DIR", str(ROOT / "video" / "tts")))

W, H = 1920, 1080
NAVY = (19, 42, 46)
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


def format_srt_ts(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hh = total_ms // 3_600_000
    mm = (total_ms % 3_600_000) // 60_000
    ss = (total_ms % 60_000) // 1000
    ms = total_ms % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def split_caption_chunks(text: str, max_chars: int = 86) -> list[str]:
    """Split narration on sentence/clause boundaries into readable 1-2 line captions."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: list[str] = []
    for sent in sentences:
        if not sent:
            continue
        if len(sent) <= max_chars:
            chunks.append(sent)
            continue
        clauses = re.split(r"(?<=,)\s+|(?<=;)\s+", sent)
        buf = ""
        for cl in clauses:
            cand = f"{buf} {cl}".strip() if buf else cl
            if len(cand) <= max_chars:
                buf = cand
            else:
                if buf:
                    chunks.append(buf)
                if len(cl) <= max_chars:
                    buf = cl
                else:
                    words = cl.split()
                    sub = ""
                    for w in words:
                        wc = f"{sub} {w}".strip() if sub else w
                        if len(wc) <= max_chars:
                            sub = wc
                        else:
                            if sub:
                                chunks.append(sub)
                            sub = w
                    buf = sub
        if buf:
            chunks.append(buf)
    return chunks


def wrap_caption_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        if draw.textlength(cand, font=font) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:2]


def compose_base_slide(src_path: Path, step_idx: int, total: int, badge: str, title: str, subtitle: str) -> Image.Image:
    canvas = Image.new("RGB", (W, H), NAVY)
    draw = ImageDraw.Draw(canvas)

    draw.rectangle((0, 0, W, 6), fill=EMERALD)
    draw.rectangle((0, 0, int(W * step_idx / total), 6), fill=EMERALD_LT)

    f_badge = load_font(15, bold=True)
    f_step = load_font(15, bold=True)
    f_title = load_font(28, bold=True)
    f_sub = load_font(17, bold=False)

    bw = int(draw.textlength(badge, font=f_badge)) + 28
    draw.rounded_rectangle((56, 22, 56 + bw, 52), radius=15, fill=AMBER)
    draw.text((70, 28), badge, font=f_badge, fill=WHITE)
    draw.text((W - 56, 28), f"{step_idx} / {total}  ·  rescueready.kittenlabs.dev", font=f_step, fill=SLATE, anchor="ra")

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

    draw.text((56, H - 96), title, font=f_title, fill=WHITE)
    draw.text((56, H - 56), subtitle, font=f_sub, fill=SLATE)
    draw.text((W - 56, H - 72), "RescueReady Studio  ·  MIT Open Source", font=f_step, fill=EMERALD_LT, anchor="ra")
    return canvas


def draw_subtitle_overlay(base_img: Image.Image, caption: str, out_png: Path):
    img = base_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    f_cap = load_font(25, bold=True)

    sx1_margin = 148
    max_text_w = W - sx1_margin * 2 - 56
    lines = wrap_caption_lines(draw, caption, f_cap, max_text_w)
    line_h = 34
    text_w = max((draw.textlength(ln, font=f_cap) for ln in lines), default=0)
    pill_w = int(text_w) + 52
    pill_h = len(lines) * line_h + 22
    pill_x0 = (W - pill_w) // 2
    sy1 = H - 118
    pill_y1 = sy1 - 16
    pill_y0 = pill_y1 - pill_h

    draw.rounded_rectangle(
        (pill_x0, pill_y0, pill_x0 + pill_w, pill_y1),
        radius=16,
        fill=(12, 27, 30, 224),
        outline=(52, 211, 153, 120),
        width=2,
    )
    for i, ln in enumerate(lines):
        ly = pill_y0 + 11 + i * line_h
        draw.text((W // 2, ly), ln, font=f_cap, fill=(255, 255, 255, 255), anchor="ma")

    combined = Image.alpha_composite(img, overlay).convert("RGB")
    combined.save(out_png, format="PNG", optimize=True)


def synthesize_tts(scenes):
    missing = [s for s in scenes if not (TMP / f"{s['id']}.mp3").exists()]
    if not missing:
        print("  Reusing cached TTS mp3 files...")
        return
    js_path = TMP / "gen_tts.mjs"
    items_json = json.dumps([{"id": s["id"], "text": s["voice"]} for s in missing])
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
        print("Usage: python build_demo_video.py <hero.png> <framing.png> <multilang.png> <fundraising.png>")
        sys.exit(2)

    shot_hero = Path(sys.argv[1])
    shot_framing = Path(sys.argv[2])
    shot_multilang = Path(sys.argv[3])
    shot_fund = Path(sys.argv[4])
    shot_eng = ROOT / "assets" / "rescueready_engineering_flow.png"
    shot_cmp = ROOT / "assets" / "rescueready_model_comparison.png"

    for p in (shot_hero, shot_framing, shot_multilang, shot_fund, shot_eng, shot_cmp):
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
            "img": shot_framing,
            "badge": "BATCH & FRAMING",
            "title": "Rank Multi-Photo Covers & Frame Pets Without Cropping",
            "subtitle": "55.0% of 11,577 multi-photo pets had a secondary shot 3+ pts above cover  ·  Auto / Top / Center / Low presets",
            "voice": "Volunteers usually take several smartphone photos for every rescue pet. Across eleven thousand five hundred multi-photo listings in the PetFinder archive, fifty-five percent had a secondary photo scoring at least three points higher than the cover. Dropping up to eight photos ranks the strongest cover locally, flags risks like group shots or blur, and gives one-click Auto, Top, Center, and Low framing presets plus no-crop portrait mode.",
        },
        {
            "id": "scene_03",
            "img": shot_multilang,
            "badge": "4 LANGUAGES",
            "title": "Adoption Cards in English, BM, Chinese & Tamil",
            "subtitle": "EN / BM / Chinese / Tamil frames, localized chips & bios  ·  Live QR code  ·  Square 1:1 & Story 9:16 PNGs",
            "voice": "Each card turns raw photos into a clear, shareable story with optional waiting days, up to four editable personality chips, and a real client-side QR code linking straight to the shelter page. Because PetFinder.my serves a multilingual community, volunteers can switch card frames between English, Bahasa Melayu, Chinese, and Tamil in one click, and download Square or Story PNGs free forever.",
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

    print("2. Composing 1920x1080 slides with burned-in English subtitles...")
    concat_lines = []
    srt_entries = []
    srt_idx = 1
    cursor = 0.0
    pad_tail = 0.25

    for idx, s in enumerate(scenes, 1):
        audio_mp3 = TMP / f"{s['id']}.mp3"
        clip_mp4 = TMP / f"{s['id']}.mp4"
        aud_dur = get_duration(audio_mp3)
        clip_dur = aud_dur + pad_tail

        base_img = compose_base_slide(s["img"], idx, len(scenes), s["badge"], s["title"], s["subtitle"])
        chunks = split_caption_chunks(s["voice"], max_chars=112)
        weights = [max(8, len(c)) for c in chunks]
        total_w = float(sum(weights))

        seg_concat_lines = []
        local_t = 0.0
        for ci, (chunk, w) in enumerate(zip(chunks, weights)):
            if ci == len(chunks) - 1:
                seg_dur = max(0.8, aud_dur - local_t)
                video_seg_dur = seg_dur + pad_tail
            else:
                seg_dur = aud_dur * (w / total_w)
                video_seg_dur = seg_dur

            srt_entries.append(
                f"{srt_idx}\n{format_srt_ts(cursor + local_t)} --> {format_srt_ts(cursor + local_t + seg_dur)}\n{chunk}\n"
            )
            srt_idx += 1

            frame_png = TMP / f"{s['id']}_cap_{ci:02d}.png"
            seg_mp4 = TMP / f"{s['id']}_cap_{ci:02d}.mp4"
            draw_subtitle_overlay(base_img, chunk, frame_png)

            subprocess.run(
                [
                    FFMPEG, "-y",
                    "-loop", "1", "-framerate", "30", "-i", str(frame_png),
                    "-t", f"{video_seg_dur:.3f}",
                    "-vf", "format=yuv420p",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
                    "-an",
                    str(seg_mp4),
                ],
                check=True,
                capture_output=True,
            )
            seg_concat_lines.append(f"file '{seg_mp4.as_posix()}'")
            local_t += seg_dur

        seg_list_txt = TMP / f"{s['id']}_segs.txt"
        seg_list_txt.write_text("\n".join(seg_concat_lines) + "\n", encoding="utf-8")
        vid_only_mp4 = TMP / f"{s['id']}_vid.mp4"
        subprocess.run(
            [
                FFMPEG, "-y",
                "-f", "concat", "-safe", "0", "-i", str(seg_list_txt),
                "-c:v", "copy",
                str(vid_only_mp4),
            ],
            check=True,
            capture_output=True,
        )

        subprocess.run(
            [
                FFMPEG, "-y",
                "-i", str(vid_only_mp4),
                "-i", str(audio_mp3),
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                "-af", f"apad=pad_dur={pad_tail + 0.1:.2f}",
                "-shortest",
                str(clip_mp4),
            ],
            check=True,
            capture_output=True,
        )

        actual_dur = get_duration(clip_mp4)
        print(f"  {s['id']}: audio={aud_dur:.2f}s | captions={len(chunks)} | clip={actual_dur:.2f}s")
        concat_lines.append(f"file '{clip_mp4.as_posix()}'")
        cursor += actual_dur

    OUT_SRT.write_text("\n".join(srt_entries) + "\n", encoding="utf-8")
    concat_txt = TMP / "concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    print(f"3. Stitching {len(scenes)} clips (est. total {cursor:.1f}s)...")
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
    print(f"DONE: {OUT_MP4} | duration={final_dur:.1f}s | size={size_mb:.2f} MB | srt={OUT_SRT}")


if __name__ == "__main__":
    main()
