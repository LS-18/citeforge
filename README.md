# CiteForge

**Evidence-Grounded Autonomous Generation and Publication of Educational Videos and Posts with Self-Updating Format Intelligence**

CiteForge is an open-core starter engine for building trustworthy, citation-first educational media pipelines. Every claim written into a video script or social post is anchored to an open-access source record in a local SQLite ledger, checked by a deterministic verbatim-grounding and license gate before rendering, and iteratively improved via a closed-loop format intelligence module.

> **Open-Core Starter Scope:** This repository provides the clean foundational architecture, evidence ledger, verification gates, format-intelligence engine, and a runnable offline/open-access demo pipeline. Production credentials, private channel branding, custom creative templates, and cloud deployment secrets are intentionally excluded.

---

## Architecture

```mermaid
flowchart LR
    T[Topic Queue] --> R[Research Agent<br/>arXiv & OpenAlex]
    R --> L[(SQLite Evidence Ledger<br/>sources · claims · audit)]
    L --> S[Grounded Scriptwriter<br/>Claim-ID Bound]
    S --> V{Verification Gate<br/>Verbatim + License Allowlist}
    V -- Reject --> S
    V -- Pass --> A[TTS & SRT Captions]
    A --> C[9:16 Card & Video Composer]
    C --> Q[Human Approval Queue<br/>pending → approved]
    Q --> P[Publisher Adapter<br/>Pluggable]
    P --> F[Format Intelligence<br/>UCB Bandits + Retention Signals]
    F -. Updates hook/pacing weights .-> S
```

## Core Design Principles

1. **Evidence-First Ledger (`citeforge/db.py`, `citeforge/research.py`)**
   Every script begins by persisting open-access source records (title, authors, venue, year, DOI/URL, abstract, license) and atomic claims into SQLite (`WAL` mode) before a single line of narration is drafted.
2. **Deterministic Fact & License Gate (`citeforge/verifier.py`)**
   A script cannot render unless:
   - Every scene cites valid `source_id` / `claim_id` records present in the ledger.
   - Supporting quotes match the stored source text verbatim (normalized substring check).
   - Every attached visual/source license passes a strict commercial-safe allowlist (`CC0`, `CC-BY-4.0`, `PUBLIC-DOMAIN`, `SELF-GENERATED`, `OPEN-ACCESS-ABSTRACT`).
3. **Self-Updating Format Intelligence (`citeforge/format_intel.py`)**
   Logs anonymized post-publication performance metrics (`hook_hold_3s`, `avg_view_pct`, `save_rate`, `share_rate`) per hook archetype and pacing profile, then uses an Upper Confidence Bound (UCB1) bandit scorer to prioritize high-retention formats while still exploring new variations.
4. **Human-in-the-Loop Safety & Privacy (`SECURITY.md`)**
   Generated outputs stage into `data/queue/pending/` with a structured citation manifest (`sources.json`) and QA report (`qa_report.json`) rather than auto-publishing blindly.

---

## Project Structure

```text
citeforge/
├── citeforge/
│   ├── __init__.py
│   ├── config.py          # Environment-driven config (zero hardcoded secrets)
│   ├── db.py              # SQLite WAL evidence ledger & audit schema
│   ├── llm.py             # Pluggable LLM interface (offline mock + OpenAI-compat / Gemini)
│   ├── research.py        # Open-access arXiv & OpenAlex fetcher + offline mock provider
│   ├── verifier.py        # Verbatim quote grounding & commercial-safe license gate
│   ├── scriptwriter.py    # Claim-grounded script & citation metadata generator
│   ├── tts_captions.py    # Pluggable TTS interface + synchronized SRT subtitle builder
│   ├── composer.py        # Minimal 9:16 citation card renderer & optional FFmpeg MP4 muxer
│   ├── format_intel.py    # Self-updating UCB1 format & hook intelligence engine
│   └── pipeline.py        # End-to-end demo orchestrator
├── tests/
│   └── test_citeforge.py  # Unit & end-to-end verification tests
├── .github/workflows/
│   └── ci.yml             # Automated pytest CI (no secrets required)
├── run_demo.py            # CLI entrypoint for instant local demos
├── .env.example           # Clean placeholder configuration template
├── SECURITY.md            # Privacy, credential hygiene & disclosure standards
├── requirements.txt
└── pyproject.toml
```

---

## Quickstart (Zero API Keys Required)

```bash
git clone https://github.com/<your-username>/citeforge.git
cd citeforge
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements.txt
```

### 1. Run the Offline End-to-End Demo
Runs the complete pipeline (Research → Ledger → Script → Verbatim & License Gate → Captions → 9:16 Slides + Optional MP4 → Staging Queue) without any API keys:

```bash
python run_demo.py --topic "How bacteriophages target antibiotic-resistant bacteria" --mock
```

### 2. Run with Live Open-Access Research (arXiv + OpenAlex — Free, No Key Needed)
Fetches real peer-reviewed / preprint abstracts from arXiv and OpenAlex, grounds the script verbatim, and runs the full verification gate:

```bash
python run_demo.py --topic "Neural network grokking phase transition" --live-research
```

### 3. Run the Test Suite
```bash
pytest -q
```

---

## Configuration

Copy `.env.example` to `.env` (never commit `.env`) to plug in your own LLM, TTS, or storage provider:

```bash
cp .env.example .env
```

All external integrations are strictly optional and read exclusively from environment variables.

## Security & Privacy

See [SECURITY.md](SECURITY.md) for credential hygiene, content licensing safeguards, and synthetic-media transparency practices.

## License

MIT — see [LICENSE](LICENSE).
