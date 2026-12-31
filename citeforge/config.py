"""Environment-driven configuration for CiteForge (zero hardcoded secrets or infrastructure IDs)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_ALLOWED_LICENSES: frozenset[str] = frozenset({
    "CC0",
    "CC-BY-4.0",
    "CC-BY-3.0",
    "CC-BY-SA-4.0",
    "PUBLIC-DOMAIN",
    "SELF-GENERATED",
    "OPEN-ACCESS-ABSTRACT",
})


@dataclass(slots=True)
class CiteForgeConfig:
    root_dir: Path
    data_dir: Path
    db_path: Path
    output_dir: Path
    queue_dir: Path
    channel_name: str = "CiteForge Educational"
    sources_base_url: str = "https://example.org/archive"
    llm_backend: str = "mock"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    research_contact: str = ""
    ffmpeg_bin: str = ""
    allowed_licenses: frozenset[str] = field(default_factory=lambda: DEFAULT_ALLOWED_LICENSES)

    @classmethod
    def from_env(cls, root_dir: Path | None = None) -> "CiteForgeConfig":
        root = (root_dir or Path(__file__).resolve().parents[1]).resolve()
        env_path = root / ".env"
        if env_path.exists():
            load_dotenv(env_path)

        data_dir = root / "data"
        return cls(
            root_dir=root,
            data_dir=data_dir,
            db_path=data_dir / "citeforge.db",
            output_dir=data_dir / "output",
            queue_dir=data_dir / "queue",
            channel_name=os.getenv("CITEFORGE_CHANNEL_NAME", "CiteForge Educational").strip() or "CiteForge Educational",
            sources_base_url=os.getenv("CITEFORGE_SOURCES_BASE_URL", "https://example.org/archive").strip().rstrip("/"),
            llm_backend=os.getenv("CITEFORGE_LLM_BACKEND", "mock").strip().lower() or "mock",
            llm_api_key=os.getenv("CITEFORGE_LLM_API_KEY", "").strip(),
            llm_base_url=os.getenv("CITEFORGE_LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
            llm_model=os.getenv("CITEFORGE_LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
            research_contact=os.getenv("CITEFORGE_RESEARCH_CONTACT", "").strip(),
            ffmpeg_bin=os.getenv("CITEFORGE_FFMPEG_BIN", "").strip(),
        )

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        for state in ("pending", "approved", "published", "rejected"):
            (self.queue_dir / state).mkdir(parents=True, exist_ok=True)
