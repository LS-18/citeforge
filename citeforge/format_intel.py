"""Self-Updating Format Intelligence Engine.

Tracks anonymized post-publication retention and sharing signals per (format_id, hook_style)
and selects the next optimal configuration via an Upper Confidence Bound (UCB1) bandit scorer.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from citeforge.db import EvidenceLedger


@dataclass(frozen=True, slots=True)
class FormatProfile:
    format_id: str
    hook_style: str
    target_wpm: int
    scene_count: int
    description: str


DEFAULT_FORMAT_PROFILES: tuple[FormatProfile, ...] = (
    FormatProfile(
        format_id="short_9x16",
        hook_style="paradox_question",
        target_wpm=165,
        scene_count=4,
        description="Opens with a counter-intuitive question anchored to a verified statistic.",
    ),
    FormatProfile(
        format_id="short_9x16",
        hook_style="mechanism_reveal",
        target_wpm=160,
        scene_count=4,
        description="Opens directly on the hidden physical or algorithmic mechanism.",
    ),
    FormatProfile(
        format_id="short_9x16",
        hook_style="myth_correction",
        target_wpm=170,
        scene_count=4,
        description="Challenges a common assumption and immediately cites the peer-reviewed evidence.",
    ),
    FormatProfile(
        format_id="carousel_4x5",
        hook_style="stat_headline",
        target_wpm=145,
        scene_count=4,
        description="Multi-slide visual summary anchored by a single verified headline metric.",
    ),
)


def compute_composite_reward(
    *,
    hook_hold_3s: float,
    avg_view_pct: float,
    save_rate: float = 0.0,
    share_rate: float = 0.0,
) -> float:
    """Weighted educational-reach reward in [0.0, 1.0]."""
    h = max(0.0, min(1.0, float(hook_hold_3s)))
    v = max(0.0, min(1.0, float(avg_view_pct)))
    s = max(0.0, min(1.0, float(save_rate) * 10.0))
    sh = max(0.0, min(1.0, float(share_rate) * 10.0))
    return round(0.35 * h + 0.40 * v + 0.15 * s + 0.10 * sh, 4)


def rank_format_profiles(
    ledger: EvidenceLedger,
    *,
    format_filter: str | None = None,
    exploration_c: float = 0.35,
    profiles: tuple[FormatProfile, ...] = DEFAULT_FORMAT_PROFILES,
) -> list[dict[str, Any]]:
    """Score all candidate profiles using UCB1 so winning formats rise while untested hooks stay explored."""
    candidates = [p for p in profiles if not format_filter or p.format_id == format_filter]
    if not candidates:
        candidates = list(profiles)

    rows = ledger.get_format_metrics()
    stats: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        key = (str(row["format_id"]), str(row["hook_style"]))
        reward = compute_composite_reward(
            hook_hold_3s=row["hook_hold_3s"],
            avg_view_pct=row["avg_view_pct"],
            save_rate=row["save_rate"],
            share_rate=row["share_rate"],
        )
        stats.setdefault(key, []).append(reward)

    total_trials = max(1, sum(len(v) for v in stats.values()))
    ranked: list[dict[str, Any]] = []
    for prof in candidates:
        rewards = stats.get((prof.format_id, prof.hook_style), [])
        n = len(rewards)
        if n == 0:
            mean_reward = 0.5
            ucb_score = 1.0 + exploration_c  # Prioritize untested profiles for exploration
        else:
            mean_reward = sum(rewards) / n
            ucb_score = mean_reward + exploration_c * math.sqrt(math.log(total_trials + 1.0) / n)
        ranked.append({
            "format_id": prof.format_id,
            "hook_style": prof.hook_style,
            "target_wpm": prof.target_wpm,
            "scene_count": prof.scene_count,
            "trials": n,
            "mean_reward": round(mean_reward, 4),
            "ucb_score": round(ucb_score, 4),
            "description": prof.description,
        })

    ranked.sort(key=lambda item: (-item["ucb_score"], item["hook_style"]))
    return ranked


def select_best_format(
    ledger: EvidenceLedger,
    *,
    format_filter: str = "short_9x16",
    exploration_c: float = 0.35,
) -> dict[str, Any]:
    """Return the top-ranked format profile according to live UCB1 format intelligence."""
    ranked = rank_format_profiles(ledger, format_filter=format_filter, exploration_c=exploration_c)
    return ranked[0]
