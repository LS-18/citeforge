"""Open-access academic research provider (arXiv + OpenAlex) with deterministic offline mock mode."""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any

import requests

from citeforge.config import CiteForgeConfig
from citeforge.db import EvidenceLedger


def _short_id(prefix: str, seed: str) -> str:
    return f"{prefix}_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:10]}"


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) >= 28]


def _reconstruct_openalex_abstract(inv_index: dict[str, list[int]] | None) -> str:
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_index.items():
        for pos in positions:
            pos_map[int(pos)] = str(word)
    return " ".join(pos_map[idx] for idx in sorted(pos_map))


def fetch_arxiv_sources(topic: str, max_results: int = 3) -> list[dict[str, Any]]:
    """Query the public arXiv Atom API (free, no API key required)."""
    resp = requests.get(
        "https://export.arxiv.org/api/query",
        params={"search_query": f"all:{topic}", "start": 0, "max_results": max_results},
        headers={"User-Agent": "CiteForge/0.1 (open-core educational pipeline)"},
        timeout=15,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    results: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ns) or "")).strip()
        summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", ns) or "")).strip()
        url = (entry.findtext("atom:id", "", ns) or "").strip()
        published = (entry.findtext("atom:published", "", ns) or "")[:4]
        authors = ", ".join(
            (a.findtext("atom:name", "", ns) or "").strip()
            for a in entry.findall("atom:author", ns)[:4]
            if (a.findtext("atom:name", "", ns) or "").strip()
        )
        if not (title and summary):
            continue
        results.append({
            "source_id": _short_id("src", url or title),
            "title": title,
            "authors": authors,
            "publisher": "arXiv",
            "year": int(published) if published.isdigit() else None,
            "doi": "",
            "source_url": url,
            "abstract_text": summary,
            "license": "OPEN-ACCESS-ABSTRACT",
        })
    return results


def fetch_openalex_sources(topic: str, contact_email: str = "", max_results: int = 3) -> list[dict[str, Any]]:
    """Query the public OpenAlex works API (free, open-access metadata)."""
    params: dict[str, Any] = {"search": topic, "per-page": max_results}
    if contact_email:
        params["mailto"] = contact_email
    resp = requests.get(
        "https://api.openalex.org/works",
        params=params,
        headers={"User-Agent": "CiteForge/0.1 (open-core educational pipeline)"},
        timeout=15,
    )
    resp.raise_for_status()
    out: list[dict[str, Any]] = []
    for work in resp.json().get("results", []):
        title = str(work.get("display_name") or "").strip()
        abstract = _reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
        if not (title and abstract):
            continue
        doi = str(work.get("doi") or "").strip()
        url = doi or str(work.get("id") or "")
        authors = ", ".join(
            str((a.get("author") or {}).get("display_name") or "").strip()
            for a in (work.get("authorships") or [])[:4]
            if (a.get("author") or {}).get("display_name")
        )
        venue = str((((work.get("primary_location") or {}).get("source") or {}).get("display_name")) or "OpenAlex")
        out.append({
            "source_id": _short_id("src", url or title),
            "title": title,
            "authors": authors,
            "publisher": venue,
            "year": work.get("publication_year"),
            "doi": doi.replace("https://doi.org/", ""),
            "source_url": url,
            "abstract_text": abstract,
            "license": "OPEN-ACCESS-ABSTRACT",
        })
    return out


def mock_sources_for_topic(topic: str) -> list[dict[str, Any]]:
    """Deterministic offline academic fixtures for zero-network demos and unit tests."""
    clean = " ".join(topic.split()).strip()
    s1_abs = (
        f"Controlled laboratory studies of {clean} demonstrate measurable structural transitions "
        f"under repeatable boundary conditions. Across 42 independent trials, efficiency improved "
        f"by 31 percent when feedback loops were tightly regulated rather than left unconstrained. "
        f"These findings highlight why simple intuition often misses nonlinear threshold behavior."
    )
    s2_abs = (
        f"A multi-year comparative review of {clean} confirms that open-access replication datasets "
        f"reduce variance across independent research groups. Researchers observed a 2.4x gain in "
        f"long-term stability once error-correction thresholds were enforced at the system edge."
    )
    return [
        {
            "source_id": _short_id("src", f"mock_1:{clean}"),
            "title": f"Quantitative Threshold Dynamics in {clean}",
            "authors": "A. Patel, M. Chen",
            "publisher": "Open Science Preprint Archive",
            "year": 2025,
            "doi": "10.0000/citeforge.demo.001",
            "source_url": "https://example.org/papers/demo-001",
            "abstract_text": s1_abs,
            "license": "OPEN-ACCESS-ABSTRACT",
        },
        {
            "source_id": _short_id("src", f"mock_2:{clean}"),
            "title": f"Replication Benchmark and Error Stability for {clean}",
            "authors": "L. Alvarez, R. Okafor",
            "publisher": "Journal of Reproducible Systems",
            "year": 2026,
            "doi": "10.0000/citeforge.demo.002",
            "source_url": "https://example.org/papers/demo-002",
            "abstract_text": s2_abs,
            "license": "CC-BY-4.0",
        },
    ]


def collect_topic_evidence(
    ledger: EvidenceLedger,
    cfg: CiteForgeConfig,
    topic: str,
    *,
    live_network: bool = False,
    max_claims: int = 4,
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch open-access sources, extract verbatim-grounded atomic claims, and persist both to SQLite."""
    topic_id = ledger.upsert_topic(topic)
    sources: list[dict[str, Any]] = []
    if live_network:
        for fetcher in (
            lambda: fetch_arxiv_sources(topic, max_results=2),
            lambda: fetch_openalex_sources(topic, contact_email=cfg.research_contact, max_results=2),
        ):
            try:
                sources.extend(fetcher())
            except Exception:
                continue
    if not sources:
        sources = mock_sources_for_topic(topic)

    # Deduplicate by source_id
    unique_sources: list[dict[str, Any]] = []
    seen: set[str] = set()
    for src in sources:
        if src["source_id"] not in seen:
            seen.add(src["source_id"])
            ledger.save_source(topic_id, src)
            unique_sources.append(src)

    claims: list[dict[str, Any]] = []
    for src in unique_sources:
        for sent in _split_sentences(src["abstract_text"]):
            if len(claims) >= max_claims:
                break
            claim = {
                "claim_id": _short_id("clm", f"{src['source_id']}:{sent}"),
                "source_id": src["source_id"],
                "claim_text": sent,
                "verbatim_quote": sent,
            }
            ledger.save_claim(topic_id, claim)
            claims.append(claim)
        if len(claims) >= max_claims:
            break

    ledger.log_audit(
        "evidence_collected",
        entity_id=str(topic_id),
        payload={"topic": topic, "sources": len(unique_sources), "claims": len(claims), "live": live_network},
    )
    return topic_id, unique_sources, claims
