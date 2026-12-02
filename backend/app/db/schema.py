"""
Purpose: SQLite schema definition and configuration for C4's database layer.
Input: None at runtime; SCHEMA_VERSION, TABLE_NAMES, and DDL are module constants.
Output: Schema version constant, table names tuple, DDL statements, and helper functions.
Called by: backend.app.db.seed, backend.app.db.sandbox, backend.app.db.repository.
Calls: Python standard library (sqlite3).
If it breaks check: docs/build_guide.md section C4; ensure user_version is set on every connection
    and foreign_keys is ON. The schema never changes without updating SCHEMA_VERSION.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

SCHEMA_VERSION: Final[int] = 1
TABLE_NAMES: Final[tuple[str, ...]] = (
    "people",
    "relationships",
    "contributions",
    "nudges",
    "clock",
    "sandbox_meta",
)

DDL: Final[str] = """
CREATE TABLE people (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    avatar_key  TEXT
);
CREATE TABLE relationships (
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    label        TEXT NOT NULL,
    PRIMARY KEY (sender_id, recipient_id),
    CHECK (sender_id <> recipient_id)
);
CREATE TABLE contributions (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    id           TEXT NOT NULL UNIQUE,
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    type         TEXT NOT NULL,
    text         TEXT NOT NULL,
    media_path   TEXT,
    caption      TEXT,
    event_id     TEXT,
    written_at   TEXT NOT NULL,
    unlock_at    TEXT,
    index_card   TEXT,
    reveal_safe  INTEGER NOT NULL CHECK (reveal_safe IN (0, 1)),
    CHECK (sender_id <> recipient_id)
);
CREATE INDEX contributions_by_recipient ON contributions(recipient_id, seq);
CREATE INDEX contributions_by_sender    ON contributions(sender_id, seq);
CREATE TABLE nudges (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    id           TEXT NOT NULL UNIQUE,
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    prompt_text  TEXT NOT NULL
);
CREATE TABLE clock (
    id       INTEGER PRIMARY KEY CHECK (id = 1),
    demo_now TEXT NOT NULL
);
CREATE TABLE sandbox_meta (
    key   TEXT PRIMARY KEY CHECK (key IN ('created_at', 'last_seen')),
    value TEXT NOT NULL
);
PRAGMA user_version = 1;
"""


def create_schema(conn: sqlite3.Connection) -> None:
    """Create all C4 tables and set user_version.

    IN: conn (sqlite3.Connection).
    OUT: None. FAILS-WITH: sqlite3.Error on any SQL failure.
    """
    conn.executescript(DDL)


def configure_connection(conn: sqlite3.Connection) -> None:
    """Enable foreign keys and configure journal mode.

    IN: conn (sqlite3.Connection).
    OUT: None. FAILS-WITH: sqlite3.Error on PRAGMA failure.
    """
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = DELETE")

def encode_instant(value: datetime) -> str:
    """Return the UTC ISO-8601 text that stores an aware datetime.

    IN: value (aware datetime).
    OUT: ISO-8601 string in UTC; the instant round-trips exactly, the offset is not kept.
    FAILS-WITH: nothing; callers validate with require_aware_now first.
    """
    return value.astimezone(UTC).isoformat()


def decode_instant(text: str) -> datetime:
    """Return the aware datetime stored by encode_instant.

    IN: text (ISO-8601 string with an offset).
    OUT: aware datetime.
    FAILS-WITH: ValueError if text is not ISO-8601; AppError(C4, decode_instant) if it has no offset.
    """
    value = datetime.fromisoformat(text)
    if value.utcoffset() is None:
        raise AppError(
            component="C4",
            step="decode_instant",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="decode_instant: stored instant has no offset",
            retryable=False,
        )
    return value

def storage_error(step: str, exc: BaseException) -> AppError:
    """Build the AppError for a failed storage operation, without any stored value in it.

    IN: step (str), exc (the sqlite3, OS, or encoding error that was raised).
    OUT: AppError(component C4, code VALIDATION_ERROR). retryable is True only for a locked or busy
        database or a refused file operation (PermissionError). Callers chain it with rom exc.
    FAILS-WITH: nothing; it only builds the error.
    """
    message = str(exc).lower()
    transient = isinstance(exc, PermissionError) or (
        isinstance(exc, sqlite3.OperationalError) and ("locked" in message or "busy" in message)
    )
    return AppError(
        component="C4",
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=f"{step}: storage operation failed ({type(exc).__name__})",
        retryable=transient,
    )
