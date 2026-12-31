"""SQLite WAL Evidence Ledger and Format Intelligence storage schema."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS topics (
    topic_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL DEFAULT 'science',
    status TEXT NOT NULL DEFAULT 'queued',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    title TEXT NOT NULL,
    authors TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '',
    year INTEGER,
    doi TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    abstract_text TEXT NOT NULL,
    license TEXT NOT NULL DEFAULT 'OPEN-ACCESS-ABSTRACT',
    retrieved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    claim_text TEXT NOT NULL,
    verbatim_quote TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS releases (
    release_id TEXT PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    format_id TEXT NOT NULL,
    hook_style TEXT NOT NULL,
    title TEXT NOT NULL,
    script_json TEXT NOT NULL,
    qa_passed INTEGER NOT NULL DEFAULT 0,
    qa_report_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    staged_dir TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS format_metrics (
    metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
    release_id TEXT NOT NULL REFERENCES releases(release_id),
    format_id TEXT NOT NULL,
    hook_style TEXT NOT NULL,
    hook_hold_3s REAL NOT NULL DEFAULT 0.0,
    avg_view_pct REAL NOT NULL DEFAULT 0.0,
    save_rate REAL NOT NULL DEFAULT 0.0,
    share_rate REAL NOT NULL DEFAULT 0.0,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    entity_id TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""


class EvidenceLedger:
    """Thin SQLite persistence layer for sources, claims, releases, and format signals."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def upsert_topic(self, title: str, domain: str = "science") -> int:
        clean = " ".join(title.split()).strip()
        with self.connect() as conn:
            row = conn.execute("SELECT topic_id FROM topics WHERE title = ?", (clean,)).fetchone()
            if row:
                return int(row["topic_id"])
            cur = conn.execute(
                "INSERT INTO topics (title, domain, status, created_at) VALUES (?, ?, 'queued', ?)",
                (clean, domain, utc_now()),
            )
            return int(cur.lastrowid)

    def save_source(self, topic_id: int, source: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sources (
                    source_id, topic_id, title, authors, publisher, year,
                    doi, source_url, abstract_text, license, retrieved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(source["source_id"]),
                    int(topic_id),
                    str(source["title"]),
                    str(source.get("authors", "")),
                    str(source.get("publisher", "")),
                    source.get("year"),
                    str(source.get("doi", "")),
                    str(source.get("source_url", "")),
                    str(source["abstract_text"]),
                    str(source.get("license", "OPEN-ACCESS-ABSTRACT")),
                    utc_now(),
                ),
            )

    def save_claim(self, topic_id: int, claim: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO claims (
                    claim_id, topic_id, source_id, claim_text, verbatim_quote, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(claim["claim_id"]),
                    int(topic_id),
                    str(claim["source_id"]),
                    str(claim["claim_text"]),
                    str(claim["verbatim_quote"]),
                    utc_now(),
                ),
            )

    def get_sources_for_topic(self, topic_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM sources WHERE topic_id = ? ORDER BY source_id", (topic_id,)).fetchall()
            return [dict(r) for r in rows]

    def get_claims_for_topic(self, topic_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM claims WHERE topic_id = ? ORDER BY claim_id", (topic_id,)).fetchall()
            return [dict(r) for r in rows]

    def save_release(self, release: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO releases (
                    release_id, topic_id, format_id, hook_style, title,
                    script_json, qa_passed, qa_report_json, status, staged_dir, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(release["release_id"]),
                    int(release["topic_id"]),
                    str(release["format_id"]),
                    str(release["hook_style"]),
                    str(release["title"]),
                    json.dumps(release["script"], ensure_ascii=False),
                    1 if release.get("qa_passed") else 0,
                    json.dumps(release.get("qa_report", {}), ensure_ascii=False),
                    str(release.get("status", "pending")),
                    str(release.get("staged_dir", "")),
                    utc_now(),
                ),
            )

    def record_format_metric(
        self,
        *,
        release_id: str,
        format_id: str,
        hook_style: str,
        hook_hold_3s: float,
        avg_view_pct: float,
        save_rate: float = 0.0,
        share_rate: float = 0.0,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO format_metrics (
                    release_id, format_id, hook_style, hook_hold_3s,
                    avg_view_pct, save_rate, share_rate, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    release_id,
                    format_id,
                    hook_style,
                    float(hook_hold_3s),
                    float(avg_view_pct),
                    float(save_rate),
                    float(share_rate),
                    utc_now(),
                ),
            )

    def get_format_metrics(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM format_metrics ORDER BY metric_id ASC").fetchall()
            return [dict(r) for r in rows]

    def log_audit(self, event_type: str, entity_id: str = "", payload: dict[str, Any] | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO audit_log (event_type, entity_id, payload_json, created_at) VALUES (?, ?, ?, ?)",
                (event_type, entity_id, json.dumps(payload or {}, ensure_ascii=False), utc_now()),
            )
