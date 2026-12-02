"""C4 test support: builds a synthetic seed database, a manager, and table dumps for the C4 tests.

Purpose: Give every C4 test file one way to build its own seed under a temporary directory, open a
    `SandboxManager`, and compare full table contents, so no test touches `seed/`, `sandboxes/`, or `.env`.
Input: A temporary directory and an optional TTL in hours.
Output: Paths, a manager, and plain-Python table dumps read with a separate `sqlite3` connection.
Called by: The C4 unit, property, and adversarial tests.
Calls: `backend.app.db`, `backend.app.config`, `backend.app.contracts.*`, and `sqlite3`.
If it breaks check: `.kiro/specs/c4-database-sandbox/design.md` (schema, sandbox path rule) and
    `backend/app/contracts/fixtures.py`. Every synthetic text starts with `FIXTURE:`.
"""

# ruff: noqa: I001  (import order of backend.app.db flips once C4 exists; keep lint stable)

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

from backend.app.config import DbConfig
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.fixtures import (
    FIXTURE_NOW,
    make_contribution,
    make_index_card,
    make_person,
    make_relationship,
)
from backend.app.contracts.people import Person, Relationship
from backend.app.contracts.vocab import ContributionType
from backend.app.db import SandboxManager, build_seed_db

NOW = FIXTURE_NOW
USER_TABLES = ("people", "relationships", "contributions", "nudges", "clock")
SENDER = "p_sam"
RECIPIENT = "p_maya"
OTHER = "p_lee"
SEED_SPACED_TEXT = "  FIXTURE: keep every space\n and newline \U0001f600  "
SEED_TEXTS = [SEED_SPACED_TEXT, "FIXTURE: a locked note", "FIXTURE: an unsafe note"]


def sid(n: int) -> str:
    """A valid session id derived from a small integer."""
    return f"{n:032x}"


def seed_people() -> list[Person]:
    return [make_person(id=i, name=f"FIXTURE: {i}") for i in (SENDER, RECIPIENT, OTHER)]


def seed_relationships() -> list[Relationship]:
    return [
        make_relationship(sender_id=SENDER, recipient_id=RECIPIENT, label="FIXTURE: friend"),
        make_relationship(sender_id=OTHER, recipient_id=RECIPIENT, label="FIXTURE: cousin"),
    ]


def seed_contributions() -> list[Contribution]:
    """Three notes for the recipient: safe with a card, time-locked and event-tagged, and unsafe."""
    return [
        make_contribution(
            id="c_seed_1", sender_id=SENDER, recipient_id=RECIPIENT, text=SEED_TEXTS[0],
            index_card=make_index_card(contribution_id="c_seed_1"), reveal_safe=True,
        ),  # fmt: skip
        make_contribution(
            id="c_seed_2", sender_id=OTHER, recipient_id=RECIPIENT, text=SEED_TEXTS[1],
            type=ContributionType.EVENT_NOTE, event_id="ev_fix_1", unlock_at=NOW + timedelta(days=30),
            index_card=make_index_card(contribution_id="c_seed_2"), reveal_safe=True,
        ),  # fmt: skip
        make_contribution(
            id="c_seed_3", sender_id=SENDER, recipient_id=RECIPIENT, text=SEED_TEXTS[2],
            index_card=make_index_card(contribution_id="c_seed_3", reveal_safe=False), reveal_safe=False,
        ),  # fmt: skip
    ]


def build_seed(directory: Path) -> Path:
    """Build `seed.db` inside `directory` and return its path."""
    path = directory / "seed.db"
    build_seed_db(
        path, people=seed_people(), relationships=seed_relationships(),
        contributions=seed_contributions(), initial_now=NOW,
    )  # fmt: skip
    return path


def make_manager(directory: Path, ttl_hours: int = 6) -> SandboxManager:
    """A manager over a fresh seed and an empty `sandboxes/` directory under `directory`."""
    seed = build_seed(directory)
    boxes = directory / "sandboxes"
    boxes.mkdir()
    return SandboxManager(seed_path=seed, sandboxes_dir=boxes, config=DbConfig(sandbox_ttl_hours=ttl_hours))


def box_path(manager_dir: Path, session_id: str) -> Path:
    return manager_dir / "sandboxes" / f"{session_id}.db"


def dump_tables(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    """Every user table's rows in rowid order, read through a separate read-only connection."""
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return {t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in USER_TABLES}  # noqa: S608
    finally:
        conn.close()


def read_meta(path: Path) -> dict[str, str]:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return dict(conn.execute("SELECT key, value FROM sandbox_meta").fetchall())
    finally:
        conn.close()


def user_version(path: Path) -> int:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()
