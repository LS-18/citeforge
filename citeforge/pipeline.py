"""End-to-end CiteForge demo orchestrator with human-in-the-loop queue staging."""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from citeforge.composer import render_slides_and_optional_mp4
from citeforge.config import CiteForgeConfig
from citeforge.db import EvidenceLedger
from citeforge.format_intel import select_best_format
from citeforge.llm import build_llm_client
from citeforge.research import collect_topic_evidence
from citeforge.scriptwriter import build_grounded_script, build_release_metadata
from citeforge.tts_captions import synthesize_scene_audio_and_srt
from citeforge.verifier import verify_script_and_licenses


def run_demo_pipeline(
    topic: str,
    *,
    cfg: CiteForgeConfig | None = None,
    live_research: bool = False,
    force_mock_llm: bool = True,
    format_id: str = "short_9x16",
    render_video: bool = True,
) -> dict[str, Any]:
    """Run the complete evidence-grounded CiteForge pipeline and stage output to `data/queue/pending/`."""
    cfg = cfg or CiteForgeConfig.from_env()
    cfg.ensure_dirs()
    ledger = EvidenceLedger(cfg.db_path)
    llm = build_llm_client(cfg, force_mock=force_mock_llm)

    # 1. Self-updating format intelligence picks the highest-scoring hook/pacing profile
    chosen_format = select_best_format(ledger, format_filter=format_id)

    # 2. Evidence-first research: populate SQLite ledger with verifiable open-access sources & verbatim claims
    topic_id, sources, claims = collect_topic_evidence(
        ledger,
        cfg,
        topic,
        live_network=live_research,
        max_claims=4,
    )

    # 3. Draft script strictly bound to ledger claim_ids & source_ids
    script = build_grounded_script(
        topic=topic,
        claims=claims,
        sources=sources,
        format_profile=chosen_format,
        llm=llm,
    )

    # 4. Deterministic verbatim-grounding & commercial-safe license gate
    qa = verify_script_and_licenses(
        script,
        sources,
        claims,
        extra_assets=[{"asset_id": "citation_slides", "license": "SELF-GENERATED"}],
        allowed_licenses=cfg.allowed_licenses,
    )

    release_id = f"rel_{uuid.uuid4().hex[:10]}"
    out_dir = cfg.output_dir / release_id
    out_dir.mkdir(parents=True, exist_ok=True)

    result: dict[str, Any] = {
        "ok": qa.passed,
        "release_id": release_id,
        "topic": topic,
        "format_profile": chosen_format,
        "qa_report": qa.to_dict(),
        "sources_count": len(sources),
        "claims_count": len(claims),
        "staged_dir": None,
    }

    if not qa.passed:
        ledger.save_release({
            "release_id": release_id,
            "topic_id": topic_id,
            "format_id": script["format_id"],
            "hook_style": script["hook_style"],
            "title": script["title"],
            "script": script,
            "qa_passed": False,
            "qa_report": qa.to_dict(),
            "status": "rejected",
            "staged_dir": "",
        })
        return result

    # 5. Synthesize voiceover timing & synchronized SRT captions
    wav_path, srt_path, timings = synthesize_scene_audio_and_srt(script, out_dir)

    # 6. Render 9:16 citation slides (+ optional MP4 via FFmpeg)
    render_info: dict[str, Any] = {"slides": [], "video_path": None, "ffmpeg_used": False}
    if render_video:
        render_info = render_slides_and_optional_mp4(
            scene_timings=timings,
            wav_path=wav_path,
            channel_name=cfg.channel_name,
            out_dir=out_dir,
            ffmpeg_bin=cfg.ffmpeg_bin,
        )

    # 7. Stage into human-in-the-loop pending queue with complete provenance manifest
    meta = build_release_metadata(
        release_id=release_id,
        script=script,
        sources=sources,
        scene_timings=timings,
        channel_name=cfg.channel_name,
        sources_base_url=cfg.sources_base_url,
    )
    staged_dir = cfg.queue_dir / "pending" / release_id
    staged_dir.mkdir(parents=True, exist_ok=True)
    (staged_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (staged_dir / "sources.json").write_text(json.dumps(sources, indent=2, ensure_ascii=False), encoding="utf-8")
    (staged_dir / "qa_report.json").write_text(json.dumps(qa.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copy2(srt_path, staged_dir / "captions.srt")
    if render_info.get("video_path"):
        shutil.copy2(Path(render_info["video_path"]), staged_dir / "demo_video.mp4")

    ledger.save_release({
        "release_id": release_id,
        "topic_id": topic_id,
        "format_id": script["format_id"],
        "hook_style": script["hook_style"],
        "title": script["title"],
        "script": script,
        "qa_passed": True,
        "qa_report": qa.to_dict(),
        "status": "pending",
        "staged_dir": str(staged_dir),
    })
    ledger.log_audit("release_staged", entity_id=release_id, payload={"staged_dir": str(staged_dir)})

    result.update({
        "title": script["title"],
        "captions_srt": str(staged_dir / "captions.srt"),
        "slides_count": len(render_info.get("slides") or []),
        "video_path": str(staged_dir / "demo_video.mp4") if render_info.get("video_path") else None,
        "staged_dir": str(staged_dir),
    })
    return result
