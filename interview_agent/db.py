"""SQLite 六表索引。

数据库只做索引和结构化查询；原始音频、转写全文和报告 Markdown
仍然留在 data/ 目录里，数据库保存相对路径。
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from . import config

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS interviews (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    round TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'recorded',
    consent INTEGER NOT NULL DEFAULT 0,
    duration_sec REAL NOT NULL DEFAULT 0,
    source_dir TEXT NOT NULL DEFAULT '',
    self_review TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS recordings (
    id TEXT PRIMARY KEY,
    interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('system', 'mic', 'full')),
    role TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL UNIQUE,
    duration_sec REAL NOT NULL DEFAULT 0,
    rms_dbfs REAL NOT NULL DEFAULT -120,
    sample_rate INTEGER NOT NULL DEFAULT 0,
    channels INTEGER NOT NULL DEFAULT 0,
    derived INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL DEFAULT 0,
    question TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,
    type TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY,
    interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,
    question_id TEXT,
    text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    due TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL DEFAULT '',
    key TEXT NOT NULL DEFAULT '',
    value TEXT NOT NULL DEFAULT '',
    interview_id TEXT,
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_recordings_interview ON recordings(interview_id);
CREATE INDEX IF NOT EXISTS idx_questions_interview ON questions(interview_id);
CREATE INDEX IF NOT EXISTS idx_findings_interview ON findings(interview_id);
CREATE INDEX IF NOT EXISTS idx_actions_interview ON actions(interview_id);
CREATE INDEX IF NOT EXISTS idx_memories_scope ON memories(scope);
"""


def db_path(override: str | Path | None = None) -> Path:
    return config.data_dir(override) / "interviews.db"


@contextmanager
def connect(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(interviews)")}
    if "self_review" not in columns:
        conn.execute("ALTER TABLE interviews ADD COLUMN self_review TEXT NOT NULL DEFAULT ''")


def upsert_interview(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO interviews
            (id, created_at, company, role, round, status, consent, duration_sec, source_dir)
        VALUES (:id, :created_at, :company, :role, :round, :status, :consent, :duration_sec, :source_dir)
        ON CONFLICT(id) DO UPDATE SET
            created_at=excluded.created_at,
            company=excluded.company,
            role=excluded.role,
            round=excluded.round,
            status=excluded.status,
            consent=excluded.consent,
            duration_sec=excluded.duration_sec,
            source_dir=excluded.source_dir
        """,
        row,
    )


def update_interview_meta(conn: sqlite3.Connection, interview_id: str, company: str, role: str, round_: str) -> None:
    conn.execute(
        "UPDATE interviews SET company = ?, role = ?, round = ? WHERE id = ?",
        (company.strip(), role.strip(), round_.strip(), interview_id),
    )


def update_interview_review(conn: sqlite3.Connection, interview_id: str, review: str) -> None:
    conn.execute(
        "UPDATE interviews SET self_review = ? WHERE id = ?",
        (review.strip(), interview_id),
    )


def update_interview_status(conn: sqlite3.Connection, interview_id: str, status: str) -> None:
    conn.execute("UPDATE interviews SET status = ? WHERE id = ?", (status, interview_id))


def replace_recordings(conn: sqlite3.Connection, interview_id: str, rows: list[dict]) -> None:
    conn.execute("DELETE FROM recordings WHERE interview_id = ?", (interview_id,))
    conn.executemany(
        """
        INSERT INTO recordings
            (id, interview_id, kind, role, path, duration_sec, rms_dbfs,
             sample_rate, channels, derived)
        VALUES
            (:id, :interview_id, :kind, :role, :path, :duration_sec, :rms_dbfs,
             :sample_rate, :channels, :derived)
        """,
        rows,
    )


def counts(conn: sqlite3.Connection) -> dict:
    out = {}
    for table in ("interviews", "recordings", "questions", "findings", "actions", "memories"):
        out[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return out


def list_interviews(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT i.*,
                   (SELECT COUNT(*) FROM recordings r WHERE r.interview_id = i.id) AS recording_count
            FROM interviews i
            ORDER BY i.created_at DESC, i.id DESC
            """
        )
    )


def list_recordings(conn: sqlite3.Connection, interview_id: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM recordings WHERE interview_id = ? ORDER BY kind, path",
            (interview_id,),
        )
    )


def verify(conn: sqlite3.Connection, data_root: str | Path | None = None) -> dict:
    root = Path(data_root) if data_root else config.data_dir()
    missing: list[str] = []
    for row in conn.execute("SELECT path FROM recordings"):
        p = Path(row["path"])
        if not p.is_absolute():
            p = root / p
        if not p.exists():
            missing.append(str(p))
    orphan_recordings = conn.execute(
        "SELECT COUNT(*) FROM recordings r LEFT JOIN interviews i ON i.id = r.interview_id WHERE i.id IS NULL"
    ).fetchone()[0]
    dup_paths = conn.execute(
        "SELECT COUNT(*) FROM (SELECT path FROM recordings GROUP BY path HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    return {
        "counts": counts(conn),
        "missing_files": missing,
        "orphan_recordings": orphan_recordings,
        "duplicate_paths": dup_paths,
    }
