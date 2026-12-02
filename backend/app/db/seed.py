"""
Purpose: Build the template seed.db from validated C1 contracts.
Input: seed_path (Path), people, relationships, contributions (sequences of C1 contracts), initial_now (aware datetime).
Output: None (writes seed.db atomically). Called by: C14 seed loader. Calls: backend.app.db.schema,
    backend.app.contracts.errors (AppError), backend.app.contracts.vocab (ErrorCode), sqlite3.
If it breaks check: docs/build_guide.md section C4; ensure atomic write and idempotent rebuilds.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Final

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.people import Person, Relationship
from backend.app.contracts.vocab import ErrorCode

from .schema import configure_connection, create_schema, encode_instant, storage_error

COMPONENT: Final[str] = "C4"


def build_seed_db(
    seed_path: Path,
    *,
    people: list[Person],
    relationships: list[Relationship],
    contributions: list[Contribution],
    initial_now: datetime,
) -> None:
    """Build seed.db atomically from validated contracts.

    IN: seed_path (Path), people (list[Person]), relationships (list[Relationship]),
        contributions (list[Contribution]), initial_now (aware datetime).
    OUT: None. FAILS-WITH: AppError with component C4 and step build_seed_db if any input
        is invalid, a reference is missing, or writing fails. The previous seed.db is unchanged
        on failure. No temp file remains.
    """
    # Validate inputs before creating ANY temp file
    _validate_people(people)
    _validate_relationships(relationships, people)
    _validate_contributions(contributions, people)
    _validate_now(initial_now)

    # Build in a temp file, then replace atomically
    parent = seed_path.parent
    fd, tmp_path = tempfile.mkstemp(prefix="seed_tmp_", suffix=".db", dir=str(parent))
    os.close(fd)
    try:
        _write_seed_db(Path(tmp_path), people, relationships, contributions, initial_now)
        os.replace(tmp_path, seed_path)
    except (sqlite3.Error, OSError, UnicodeEncodeError) as exc:
        raise storage_error("build_seed_db", exc) from exc
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _validate_people(people: list[Person]) -> None:
    seen = set()
    for p in people:
        if not isinstance(p, Person):
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev="people must contain only Person instances",
                retryable=False,
            )
        if p.id in seen:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"duplicate person id: {p.id}",
                retryable=False,
            )
        seen.add(p.id)


def _validate_contributions(contributions: list[Contribution], people: list[Person]) -> None:
    person_ids = {p.id for p in people}
    seen = set()
    for c in contributions:
        if not isinstance(c, Contribution):
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev="contributions must contain only Contribution instances",
                retryable=False,
            )
        if c.id in seen:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"duplicate contribution id: {c.id}",
                retryable=False,
            )
        seen.add(c.id)
        if c.sender_id not in person_ids:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"contribution references unknown sender: {c.sender_id}",
                retryable=False,
            )
        if c.recipient_id not in person_ids:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"contribution references unknown recipient: {c.recipient_id}",
                retryable=False,
            )


def _validate_relationships(relationships: list[Relationship], people: list[Person]) -> None:
    person_ids = {p.id for p in people}
    seen = set()
    for rel in relationships:
        if not isinstance(rel, Relationship):
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev="relationships must contain only Relationship instances",
                retryable=False,
            )
        key = (rel.sender_id, rel.recipient_id)
        if key in seen:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"duplicate relationship: {rel.sender_id} -> {rel.recipient_id}",
                retryable=False,
            )
        seen.add(key)
        if rel.sender_id not in person_ids:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"relationship references unknown person: {rel.sender_id}",
                retryable=False,
            )
        if rel.recipient_id not in person_ids:
            raise AppError(
                component=COMPONENT,
                step="build_seed_db",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"relationship references unknown person: {rel.recipient_id}",
                retryable=False,
            )


def _validate_now(now: object) -> None:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise AppError(
            component=COMPONENT,
            step="build_seed_db",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"build_seed_db: initial_now must be a timezone-aware datetime, got {type(now).__name__}",
            retryable=False,
        )


def _write_seed_db(
    path: Path,
    people: list[Person],
    relationships: list[Relationship],
    contributions: list[Contribution],
    initial_now: datetime,
) -> None:
    conn = sqlite3.connect(path)
    try:
        configure_connection(conn)
        create_schema(conn)
        _insert_seed_data(conn, people, relationships, contributions, initial_now)
        conn.commit()
    finally:
        conn.close()


def _insert_seed_data(
    conn: sqlite3.Connection,
    people: list[Person],
    relationships: list[Relationship],
    contributions: list[Contribution],
    initial_now: datetime,
) -> None:
    # people
    for p in people:
        conn.execute(
            "INSERT INTO people (id, name, avatar_key) VALUES (?, ?, ?)",
            (p.id, p.name, p.avatar_key),
        )
    # relationships
    for r in relationships:
        conn.execute(
            "INSERT INTO relationships (sender_id, recipient_id, label) VALUES (?, ?, ?)",
            (r.sender_id, r.recipient_id, r.label),
        )
    # contributions
    for c in contributions:
        conn.execute(
            """INSERT INTO contributions
            (id, sender_id, recipient_id, type, text, media_path, caption, event_id,
             written_at, unlock_at, index_card, reveal_safe)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                c.id,
                c.sender_id,
                c.recipient_id,
                c.type,
                c.text,
                c.media_path,
                c.caption,
                c.event_id,
                encode_instant(initial_now),
                encode_instant(c.unlock_at) if c.unlock_at else None,
                c.index_card.model_dump_json() if c.index_card else None,
                1 if c.reveal_safe else 0,
            ),
        )
    # clock
    conn.execute(
        "INSERT INTO clock (id, demo_now) VALUES (1, ?)",
        (encode_instant(initial_now),),
    )

