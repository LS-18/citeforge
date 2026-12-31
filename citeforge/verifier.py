"""Deterministic Evidence-Grounding & License Verification Gate."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from citeforge.config import DEFAULT_ALLOWED_LICENSES


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


@dataclass(slots=True)
class VerificationReport:
    passed: bool
    grounded_ratio: float
    verbatim_failures: list[str] = field(default_factory=list)
    missing_citations: list[str] = field(default_factory=list)
    disallowed_licenses: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "grounded_ratio": round(self.grounded_ratio, 3),
            "verbatim_failures": self.verbatim_failures,
            "missing_citations": self.missing_citations,
            "disallowed_licenses": self.disallowed_licenses,
        }


def verify_script_and_licenses(
    script: dict[str, Any],
    sources: list[dict[str, Any]],
    claims: list[dict[str, Any]],
    *,
    extra_assets: list[dict[str, Any]] | None = None,
    allowed_licenses: frozenset[str] = DEFAULT_ALLOWED_LICENSES,
    min_grounded_ratio: float = 0.85,
) -> VerificationReport:
    """Enforce CiteForge's zero-hallucination and license-allowlist invariants before rendering.

    Checks:
    1. Every factual scene references valid ledger `source_id` / `claim_id` records.
    2. Every cited claim's `verbatim_quote` exists verbatim inside the ledger source abstract.
    3. Every source and visual asset carries an explicitly allowed open/commercial-safe license.
    """
    sources_by_id = {str(s["source_id"]): s for s in sources}
    claims_by_id = {str(c["claim_id"]): c for c in claims}
    allowed_norm = {lic.upper() for lic in allowed_licenses}

    missing_citations: list[str] = []
    verbatim_failures: list[str] = []
    disallowed_licenses: list[dict[str, str]] = []

    scenes = list(script.get("scenes") or [])
    factual_scenes = [s for s in scenes if s.get("role") not in {"cta", "outro"}]
    grounded_count = 0

    for idx, scene in enumerate(factual_scenes, start=1):
        cids = [str(cid) for cid in (scene.get("claim_ids") or []) if cid]
        sids = [str(sid) for sid in (scene.get("source_ids") or []) if sid]
        if not cids and not sids:
            missing_citations.append(f"scene_{idx}: no source_ids or claim_ids attached")
            continue

        scene_ok = True
        for cid in cids:
            claim = claims_by_id.get(cid)
            if not claim:
                missing_citations.append(f"scene_{idx}: unknown claim_id '{cid}'")
                scene_ok = False
                continue
            src = sources_by_id.get(str(claim["source_id"]))
            if not src:
                missing_citations.append(f"scene_{idx}: missing source_id '{claim['source_id']}'")
                scene_ok = False
                continue
            quote_norm = _normalize_text(str(claim.get("verbatim_quote") or ""))
            abs_norm = _normalize_text(str(src.get("abstract_text") or ""))
            if not quote_norm or quote_norm not in abs_norm:
                verbatim_failures.append(f"scene_{idx}: quote for '{cid}' not found verbatim in source '{src['source_id']}'")
                scene_ok = False

        for sid in sids:
            if sid not in sources_by_id:
                missing_citations.append(f"scene_{idx}: unknown source_id '{sid}'")
                scene_ok = False

        if scene_ok:
            grounded_count += 1

    # License allowlist check on all sources and visual assets
    for src in sources:
        lic = str(src.get("license") or "").strip().upper()
        if lic not in allowed_norm:
            disallowed_licenses.append({"entity": str(src["source_id"]), "license": lic or "MISSING"})

    for asset in extra_assets or []:
        lic = str(asset.get("license") or "").strip().upper()
        if lic not in allowed_norm:
            disallowed_licenses.append({"entity": str(asset.get("asset_id") or "asset"), "license": lic or "MISSING"})

    grounded_ratio = (grounded_count / len(factual_scenes)) if factual_scenes else 0.0
    passed = (
        grounded_ratio >= min_grounded_ratio
        and not missing_citations
        and not verbatim_failures
        and not disallowed_licenses
    )
    return VerificationReport(
        passed=passed,
        grounded_ratio=grounded_ratio,
        verbatim_failures=verbatim_failures,
        missing_citations=missing_citations,
        disallowed_licenses=disallowed_licenses,
    )
