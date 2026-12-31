"""Unit and end-to-end verification tests for CiteForge."""
from __future__ import annotations

import json
from pathlib import Path

from citeforge.config import CiteForgeConfig
from citeforge.db import EvidenceLedger
from citeforge.format_intel import rank_format_profiles, select_best_format
from citeforge.pipeline import run_demo_pipeline
from citeforge.research import collect_topic_evidence
from citeforge.verifier import verify_script_and_licenses


def _temp_cfg(tmp_path: Path) -> CiteForgeConfig:
    data = tmp_path / "data"
    cfg = CiteForgeConfig(
        root_dir=tmp_path,
        data_dir=data,
        db_path=data / "citeforge.db",
        output_dir=data / "output",
        queue_dir=data / "queue",
    )
    cfg.ensure_dirs()
    return cfg


def test_end_to_end_offline_demo_pipeline(tmp_path: Path) -> None:
    cfg = _temp_cfg(tmp_path)
    res = run_demo_pipeline(
        "Discrete time crystals in driven spin chains",
        cfg=cfg,
        live_research=False,
        force_mock_llm=True,
        render_video=True,
    )
    assert res["ok"] is True
    assert res["qa_report"]["passed"] is True
    assert res["qa_report"]["grounded_ratio"] == 1.0
    assert res["slides_count"] >= 4

    staged = Path(res["staged_dir"])
    assert (staged / "meta.json").exists()
    assert (staged / "sources.json").exists()
    assert (staged / "qa_report.json").exists()
    assert (staged / "captions.srt").exists()

    meta = json.loads((staged / "meta.json").read_text(encoding="utf-8"))
    assert meta["sources"]
    assert "Verified Sources:" in meta["description"]


def test_verifier_rejects_hallucinated_quote_and_disallowed_license(tmp_path: Path) -> None:
    cfg = _temp_cfg(tmp_path)
    ledger = EvidenceLedger(cfg.db_path)
    _, sources, claims = collect_topic_evidence(ledger, cfg, "Quantum error correction", live_network=False)

    # 1. Tamper a claim quote so it is no longer verbatim in the source abstract
    bad_claims = [dict(claims[0], verbatim_quote="Invented claim not present anywhere in the source text.")]
    script = {
        "scenes": [
            {
                "scene": 1,
                "role": "evidence",
                "narration": "Fabricated line.",
                "claim_ids": [bad_claims[0]["claim_id"]],
                "source_ids": [bad_claims[0]["source_id"]],
            }
        ]
    }
    report = verify_script_and_licenses(script, sources, bad_claims)
    assert report.passed is False
    assert report.verbatim_failures

    # 2. Disallowed license on an external asset must fail the gate even when claims are grounded
    good_script = {
        "scenes": [
            {
                "scene": 1,
                "role": "evidence",
                "narration": claims[0]["claim_text"],
                "claim_ids": [claims[0]["claim_id"]],
                "source_ids": [claims[0]["source_id"]],
            }
        ]
    }
    lic_report = verify_script_and_licenses(
        good_script,
        sources,
        claims,
        extra_assets=[{"asset_id": "stock_1", "license": "ALL-RIGHTS-RESERVED"}],
    )
    assert lic_report.passed is False
    assert lic_report.disallowed_licenses == [{"entity": "stock_1", "license": "ALL-RIGHTS-RESERVED"}]


def test_self_updating_format_intelligence_adapts_to_retention(tmp_path: Path) -> None:
    cfg = _temp_cfg(tmp_path)
    ledger = EvidenceLedger(cfg.db_path)
    topic_id = ledger.upsert_topic("Antibiotic resistance")

    # Seed releases across all 3 short hook styles so UCB1 switches from pure exploration to exploitation
    for style, hold, avg_pct, save_r in (
        ("paradox_question", 0.48, 0.52, 0.01),
        ("mechanism_reveal", 0.84, 0.91, 0.06),
        ("myth_correction", 0.55, 0.60, 0.02),
    ):
        for i in range(4):
            rid = f"rel_{style}_{i}"
            ledger.save_release({
                "release_id": rid,
                "topic_id": topic_id,
                "format_id": "short_9x16",
                "hook_style": style,
                "title": f"Test {style}",
                "script": {"scenes": []},
                "qa_passed": True,
                "status": "published",
            })
            ledger.record_format_metric(
                release_id=rid,
                format_id="short_9x16",
                hook_style=style,
                hook_hold_3s=hold,
                avg_view_pct=avg_pct,
                save_rate=save_r,
                share_rate=save_r * 0.5,
            )

    ranked = rank_format_profiles(ledger, format_filter="short_9x16")
    assert ranked[0]["hook_style"] == "mechanism_reveal"
    assert ranked[0]["mean_reward"] > ranked[-1]["mean_reward"]

    best = select_best_format(ledger, format_filter="short_9x16")
    assert best["hook_style"] == "mechanism_reveal"
