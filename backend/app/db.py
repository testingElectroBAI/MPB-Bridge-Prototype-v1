from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("MPB_BRIDGE_DATA_DIR", PROJECT_ROOT / "storage")).resolve()
ATTACHMENTS_DIR = DATA_DIR / "attachments"
DB_PATH = DATA_DIR / "mpb-bridge.sqlite3"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 10000")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize() -> None:
    with connect() as db:
        db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('dashboard', 'companion')),
                token_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                revoked_at TEXT
            );
            CREATE TABLE IF NOT EXISTS pairing_codes (
                code_hash TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK(role IN ('dashboard', 'companion')),
                expires_at TEXT NOT NULL,
                used_at TEXT
            );
            CREATE TABLE IF NOT EXISTS captures (
                id TEXT PRIMARY KEY,
                device_id TEXT NOT NULL REFERENCES devices(id),
                source_package TEXT,
                capture_method TEXT NOT NULL,
                notification_key TEXT,
                notification_id INTEGER,
                notification_tag TEXT,
                posted_at TEXT,
                title TEXT,
                text TEXT,
                big_text TEXT,
                raw_text TEXT NOT NULL,
                raw_metadata_json TEXT NOT NULL,
                record_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                processing_status TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                notification_hash TEXT,
                received_at TEXT NOT NULL,
                UNIQUE(device_id, source_package, notification_key, notification_hash)
            );
            CREATE INDEX IF NOT EXISTS captures_order_idx ON captures(captured_at DESC, id);
            CREATE INDEX IF NOT EXISTS captures_type_idx ON captures(record_type, captured_at DESC);
            CREATE TABLE IF NOT EXISTS attachments (
                id TEXT PRIMARY KEY,
                capture_id TEXT NOT NULL REFERENCES captures(id),
                device_id TEXT NOT NULL REFERENCES devices(id),
                display_name TEXT NOT NULL,
                stored_name TEXT NOT NULL UNIQUE,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(capture_id, sha256)
            );
            CREATE INDEX IF NOT EXISTS attachment_capture_idx ON attachments(capture_id);
            """
        )
        pairing_columns = {row["name"] for row in db.execute("PRAGMA table_info(pairing_codes)")}
        if "role" not in pairing_columns:
            db.execute(
                "ALTER TABLE pairing_codes ADD COLUMN role TEXT NOT NULL DEFAULT 'companion' "
                "CHECK(role IN ('dashboard', 'companion'))"
            )


def capture_payload_hash(payload_json: str) -> str:
    import hashlib

    return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
