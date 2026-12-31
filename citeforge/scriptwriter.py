"""Claim-grounded educational script and citation metadata builder."""
from __future__ import annotations

from typing import Any

from citeforge.llm import LLMClient


HOOK_TEMPLATES: dict[str, str] = {
    "paradox_question": "Why does {topic} behave the opposite of what intuition predicts?",
    "mechanism_reveal": "Inside {topic}, one subtle threshold controls the entire system.",
    "myth_correction": "Most explanations of {topic} miss the exact mechanism proven in the data.",
    "stat_headline": "New open-access findings reveal a striking shift in {topic}.",
}


def build_grounded_script(
    *,
    topic: str,
    claims: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    format_profile: dict[str, Any],
    llm: LLMClient,
) -> dict[str, Any]:
    """Assemble a concise scene-by-scene script strictly anchored to ledger claim & source IDs."""
    if not claims:
        raise ValueError("Cannot build a grounded script without verified ledger claims")

    sources_by_id = {str(s["source_id"]): s for s in sources}
    hook_style = str(format_profile.get("hook_style") or "paradox_question")
    hook_line = HOOK_TEMPLATES.get(hook_style, HOOK_TEMPLATES["paradox_question"]).format(topic=topic)

    if llm.backend != "mock":
        try:
            candidate = llm.generate_text(
                prompt=(
                    f"Write one plain-English curiosity hook (under 18 words) about '{topic}' "
                    f"grounded in this quote: {claims[0]['verbatim_quote']}"
                ),
                system="You write accurate, concise educational science narration. Never invent facts.",
                temperature=0.2,
            )
            if candidate and 4 <= len(candidate.split()) <= 24:
                hook_line = candidate.strip().strip('"')
        except Exception:
            pass

    scenes: list[dict[str, Any]] = []
    first_claim = claims[0]
    first_src = sources_by_id[str(first_claim["source_id"])]
    scenes.append({
        "scene": 1,
        "role": "hook",
        "heading": topic[:64],
        "narration": hook_line,
        "claim_ids": [first_claim["claim_id"]],
        "source_ids": [first_claim["source_id"]],
        "citation_label": f"{first_src.get('publisher', 'Source')} ({first_src.get('year') or 'n.d.'})",
    })

    for idx, clm in enumerate(claims[:3], start=2):
        src = sources_by_id[str(clm["source_id"])]
        role = "mechanism" if idx == 2 else "evidence"
        scenes.append({
            "scene": idx,
            "role": role,
            "heading": src["title"][:64],
            "narration": clm["claim_text"],
            "claim_ids": [clm["claim_id"]],
            "source_ids": [clm["source_id"]],
            "citation_label": f"{src.get('publisher', 'Source')} ({src.get('year') or 'n.d.'})",
        })

    all_source_ids = list({str(c["source_id"]) for c in claims[:3]})
    scenes.append({
        "scene": len(scenes) + 1,
        "role": "cta",
        "heading": "Verify Every Claim",
        "narration": "Every paper and timestamp behind this breakdown is linked in the source archive.",
        "claim_ids": [],
        "source_ids": all_source_ids,
        "citation_label": f"{len(all_source_ids)} verified open-access source(s)",
    })

    clean_topic = " ".join(topic.split()).strip()
    if clean_topic.lower().startswith(("how ", "why ", "what ", "when ")):
        title = clean_topic[:80]
    else:
        title = f"How {clean_topic} Actually Works"[:80]

    return {
        "title": title,
        "topic": topic,
        "format_id": str(format_profile.get("format_id") or "short_9x16"),
        "hook_style": hook_style,
        "target_wpm": int(format_profile.get("target_wpm") or 165),
        "scenes": scenes,
    }


def build_release_metadata(
    *,
    release_id: str,
    script: dict[str, Any],
    sources: list[dict[str, Any]],
    scene_timings: list[dict[str, Any]],
    channel_name: str,
    sources_base_url: str,
) -> dict[str, Any]:
    """Generate transparent, citation-backed publication metadata."""
    archive_url = f"{sources_base_url}/?v={release_id}"
    numbered_refs = []
    for idx, src in enumerate(sources, start=1):
        yr = f" ({src['year']})" if src.get("year") else ""
        link = src.get("source_url") or (f"https://doi.org/{src['doi']}" if src.get("doi") else "")
        numbered_refs.append(f"[{idx}] {src['title']} — {src.get('publisher', 'Open Access')}{yr} {link}".strip())

    description = (
        f"{script['title']}\n\n"
        f"Verified Sources:\n" + "\n".join(numbered_refs) + "\n\n"
        f"Full timestamped archive: {archive_url}\n"
        f"Channel: {channel_name}"
    )

    return {
        "release_id": release_id,
        "title": script["title"],
        "topic": script["topic"],
        "format_id": script["format_id"],
        "hook_style": script["hook_style"],
        "description": description,
        "archive_url": archive_url,
        "scene_timings": scene_timings,
        "sources": [
            {
                "source_id": s["source_id"],
                "title": s["title"],
                "authors": s.get("authors", ""),
                "publisher": s.get("publisher", ""),
                "year": s.get("year"),
                "url": s.get("source_url", ""),
                "license": s.get("license", "OPEN-ACCESS-ABSTRACT"),
            }
            for s in sources
        ],
    }
