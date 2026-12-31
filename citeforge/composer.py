"""Minimal 9:16 citation card renderer and optional FFmpeg MP4 assembler."""
from __future__ import annotations

import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def render_citation_slide(
    *,
    heading: str,
    narration: str,
    citation_label: str,
    role: str,
    scene_index: int,
    total_scenes: int,
    channel_name: str,
    out_path: Path,
    size: tuple[int, int] = (1080, 1920),
) -> Path:
    """Render a clean, neutral dark-slate 9:16 educational evidence card (zero private branding)."""
    w, h = size
    img = Image.new("RGB", (w, h), (15, 23, 42))  # Neutral slate #0F172A
    draw = ImageDraw.Draw(img)

    # Subtle accent bar and structural frame
    accent = (56, 189, 248)  # Neutral sky cyan #38BDF8
    card_bg = (30, 41, 59)
    border = (71, 85, 105)
    text_main = (248, 250, 252)
    text_muted = (148, 163, 184)

    draw.rectangle((0, 0, w, 14), fill=accent)
    draw.rounded_rectangle((72, 260, w - 72, h - 320), radius=28, fill=card_bg, outline=border, width=3)

    f_badge = _load_font(34)
    f_title = _load_font(62)
    f_body = _load_font(44)
    f_meta = _load_font(32)

    draw.text((112, 130), channel_name, fill=text_muted, font=f_meta)
    draw.text((w - 280, 130), f"SCENE {scene_index}/{total_scenes}", fill=accent, font=f_meta)

    role_label = role.upper()
    draw.rounded_rectangle((116, 320, 420, 392), radius=14, fill=(14, 116, 144))
    draw.text((146, 336), role_label, fill=text_main, font=f_badge)

    y = 450
    for line in textwrap.wrap(heading, width=24)[:3]:
        draw.text((116, y), line, fill=text_main, font=f_title)
        y += 80

    y += 40
    for line in textwrap.wrap(narration, width=34)[:8]:
        draw.text((116, y), line, fill=(226, 232, 240), font=f_body)
        y += 62

    # Citation footer pill inside card
    draw.line((116, h - 465, w - 116, h - 465), fill=border, width=2)
    draw.text((116, h - 430), f"Source: {citation_label[:54]}", fill=accent, font=f_meta)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_slides_and_optional_mp4(
    *,
    scene_timings: list[dict[str, Any]],
    wav_path: Path,
    channel_name: str,
    out_dir: Path,
    ffmpeg_bin: str = "",
) -> dict[str, Any]:
    """Render all 9:16 citation slides and optionally mux an MP4 if FFmpeg is installed."""
    frames_dir = out_dir / "slides"
    slide_paths: list[Path] = []
    total = len(scene_timings)

    for item in scene_timings:
        sp = frames_dir / f"scene_{int(item['scene']):02d}.png"
        render_citation_slide(
            heading=str(item.get("heading") or "Verified Evidence"),
            narration=str(item.get("narration") or ""),
            citation_label=str(item.get("citation_label") or "Open-access source"),
            role=str(item.get("role") or "evidence"),
            scene_index=int(item["scene"]),
            total_scenes=total,
            channel_name=channel_name,
            out_path=sp,
        )
        slide_paths.append(sp)

    ffmpeg = ffmpeg_bin or shutil.which("ffmpeg") or ""
    video_path = out_dir / "demo_video.mp4"
    muxed = False
    if ffmpeg and slide_paths and wav_path.exists():
        concat_file = out_dir / "slides_concat.txt"
        lines: list[str] = []
        for sp, item in zip(slide_paths, scene_timings):
            dur = max(1.0, float(item.get("duration_s") or 2.0))
            escaped = sp.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
            lines.append(f"duration {dur:.2f}")
        # FFmpeg concat demuxer requires repeating the final image entry
        last_escaped = slide_paths[-1].resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{last_escaped}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        cmd = [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-i", str(wav_path),
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-pix_fmt", "yuv420p",
            "-r", "24",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            "-movflags", "+faststart",
            str(video_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        muxed = res.returncode == 0 and video_path.exists()

    return {
        "slides": [str(p) for p in slide_paths],
        "video_path": str(video_path) if muxed else None,
        "ffmpeg_used": bool(muxed),
    }
