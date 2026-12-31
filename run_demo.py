"""CiteForge CLI demo entrypoint.

Usage:
  python run_demo.py --topic "How bacteriophages kill resistant bacteria" --mock
  python run_demo.py --topic "Neural network grokking phase transition" --live-research
"""
from __future__ import annotations

import argparse
import json
import sys

from citeforge.pipeline import run_demo_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        description="CiteForge: Evidence-Grounded Educational Content Engine (Open-Core Demo)"
    )
    parser.add_argument(
        "--topic",
        default="How bacteriophages target antibiotic-resistant bacteria",
        help="Educational topic to research, verify, and render",
    )
    parser.add_argument(
        "--live-research",
        action="store_true",
        help="Query public arXiv & OpenAlex APIs (free, no key needed)",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run strictly offline using deterministic demo fixtures (default when --live-research is omitted)",
    )
    parser.add_argument(
        "--format",
        dest="format_id",
        default="short_9x16",
        choices=["short_9x16", "carousel_4x5"],
        help="Target content format",
    )
    parser.add_argument(
        "--no-render",
        action="store_true",
        help="Skip slide/MP4 rendering and only run research, verification, and captions",
    )
    args = parser.parse_args()

    live = bool(args.live_research and not args.mock)
    result = run_demo_pipeline(
        args.topic,
        live_research=live,
        force_mock_llm=True,
        format_id=args.format_id,
        render_video=not args.no_render,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
