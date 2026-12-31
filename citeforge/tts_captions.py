"""Pluggable voiceover timing and synchronized SRT subtitle builder."""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _write_silent_demo_wav(path: Path, duration_s: float, sample_rate: int = 24000) -> None:
    """Create a clean soft-tone placeholder WAV for offline zero-GPU demos and CI tests."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(duration_s * sample_rate)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        # Gentle low-amplitude sine tone (-36 dBFS) so media players verify an active audio track
        amp = int(32767 * 0.015)
        frames = bytearray()
        for i in range(n_frames):
            val = int(amp * math.sin(2.0 * math.pi * 220.0 * (i / sample_rate)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


def synthesize_scene_audio_and_srt(
    script: dict[str, Any],
    out_dir: Path,
    *,
    pause_s: float = 0.25,
) -> tuple[Path, Path, list[dict[str, Any]]]:
    """Build per-scene timing estimates, demo narration WAV, and a synchronized SRT caption file.

    To connect a real local/cloud TTS engine (e.g. Kokoro ONNX, Piper, or OpenAI TTS),
    replace `_write_silent_demo_wav` with your TTS synthesizer and read the actual clip duration.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    wpm = max(110, int(script.get("target_wpm") or 165))
    cursor = 0.0
    timings: list[dict[str, Any]] = []
    srt_blocks: list[str] = []

    for idx, scene in enumerate(script.get("scenes") or [], start=1):
        text = " ".join(str(scene.get("narration") or "").split()).strip()
        word_count = max(3, len(text.split()))
        dur = max(1.8, round((word_count / wpm) * 60.0, 2))
        start_s = round(cursor, 2)
        end_s = round(cursor + dur, 2)
        cursor = end_s + pause_s

        timings.append({
            "scene": idx,
            "role": scene.get("role", "evidence"),
            "heading": scene.get("heading", ""),
            "narration": text,
            "start_s": start_s,
            "end_s": end_s,
            "duration_s": dur,
            "citation_label": scene.get("citation_label", ""),
            "source_ids": list(scene.get("source_ids") or []),
            "claim_ids": list(scene.get("claim_ids") or []),
        })
        srt_blocks.append(f"{idx}\n{_format_srt_ts(start_s)} --> {_format_srt_ts(end_s)}\n{text}\n")

    srt_path = out_dir / "captions.srt"
    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")

    wav_path = out_dir / "narration_demo.wav"
    _write_silent_demo_wav(wav_path, max(2.0, cursor))
    return wav_path, srt_path, timings
