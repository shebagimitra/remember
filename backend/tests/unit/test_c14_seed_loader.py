"""C14 unit tests: seed loading, blueprint fidelity, seed.db build, reset and clock helpers.

Purpose: Prove seed/seed.json parses into C1 contracts, matches docs/blueprint.md section 9 verbatim
    (and by SHA-256), keeps James out of the seed, gives J5 thinking_of_you, rebuilds seed.db
    identically, and that the reset and clock helpers behave.
Input: The committed seed/seed.json and docs/blueprint.md; `FIXTURE:` contributions for the reset test.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c14`, `python scripts/verify.py`.
Calls: `backend.app.demo.seed_loader`, `backend.app.db`, `backend.tests.c04_helpers`.
If it breaks check: backend/app/demo/seed_loader.py, seed/seed.json, docs/blueprint.md section 9.
"""

from __future__ import annotations

import hashlib
import re
from datetime import timedelta
from pathlib import Path

import pytest

from backend.app.config import DbConfig
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution_create
from backend.app.contracts.vocab import EmotionalJob, ErrorCode
from backend.app.db import SandboxManager
from backend.app.demo.seed_loader import (
    EXPECTED_CHIP_IDS,
    EXPECTED_TEXT_SHA256,
    SeedData,
    advance_demo_clock,
    build_seed_template,
    load_seed,
    reset_demo,
)
from backend.tests.c04_helpers import dump_tables, sid

ROOT = Path(__file__).resolve().parents[3]
SEED_JSON = ROOT / "seed" / "seed.json"
BLUEPRINT = ROOT / "docs" / "blueprint.md"

_TABLE_ROW = re.compile(r'^\| (S\d+) \| .*? \| "(.*)" \|$')
_BULLET = re.compile(r'^- \*\*([SJP]\d+)\*\*.*?: "(.*?)"(?: \(see 9\.5\))?$')


def _blueprint_notes() -> dict[str, str]:
    """Note texts from blueprint sections 9.2 and 9.3, with the table's escaped quotes undone."""
    text = BLUEPRINT.read_text(encoding="utf-8")
    section = text.split("### 9.2", 1)[1].split("### 9.4", 1)[0]
    notes: dict[str, str] = {}
    for line in section.splitlines():
        if match := _TABLE_ROW.match(line):
            notes[match.group(1)] = match.group(2).replace('\\"', '"')
        elif match := _BULLET.match(line):
            notes[match.group(1)] = match.group(2)
    return notes


@pytest.fixture(scope="module")
def seed() -> SeedData:
    return load_seed(SEED_JSON)


def test_seed_loads_into_c1_contracts(seed: SeedData) -> None:
    ids = [c.id for c in seed.contributions]
    assert ids == [*(f"S{i}" for i in range(1, 14)), *(f"J{i}" for i in range(1, 6)), "P1", "P2"]
    assert all(c.index_card is not None and c.index_card.contribution_id == c.id for c in seed.contributions)
    assert [c.id for c in seed.chips] == list(EXPECTED_CHIP_IDS)
    assert seed.initial_now.utcoffset() is not None


def test_seed_notes_verbatim(seed: SeedData) -> None:
    blueprint = _blueprint_notes()
    assert set(blueprint) == {c.id for c in seed.contributions}
    for c in seed.contributions:
        assert c.text == blueprint[c.id], c.id
    by_id = {c.id: c.text for c in seed.contributions}
    assert by_id["S3"].endswith("sliuegflrshg")
    assert by_id["S12"].startswith("if ur mad at me") and by_id["S13"].startswith("if ur upset w me")
    assert by_id["S10"] == 'No matter how today goes, remember we need to have a 12"TKP (tikka masala chicken pizza) soon'


def test_pinned_hashes_match_blueprint() -> None:
    blueprint = _blueprint_notes()
    for note_id, text in blueprint.items():
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == EXPECTED_TEXT_SHA256[note_id], note_id


def test_james_not_in_seed(seed: SeedData) -> None:
    assert all(p.name.casefold() != "james" for p in seed.people)
    assert {c.sender_id for c in seed.contributions} == {"p_sam", "p_jordan", "p_priya"}
    assert {r.sender_id for r in seed.relationships} <= {"p_sam", "p_jordan", "p_priya"}


def test_j5_has_thinking_of_you(seed: SeedData) -> None:
    j5 = next(c for c in seed.contributions if c.id == "J5")
    assert j5.index_card is not None
    assert EmotionalJob.THINKING_OF_YOU in j5.index_card.emotional_jobs
    assert j5.type == "voice" and j5.media_path == "assets/audio/j5_jordan_voice.mp3"
    assert j5.index_card.media_text == j5.text


def test_interview_notes_share_one_event(seed: SeedData) -> None:
    attached = {c.id: c.event_id for c in seed.contributions if c.event_id is not None}
    assert attached == dict.fromkeys(("J1", "J2", "J3"), "ev_grad_interview")
    assert [e.id for e in seed.events] == ["ev_grad_interview"]


def test_template_round_trips_verbatim_through_c4(seed: SeedData, tmp_path: Path) -> None:
    db = tmp_path / "seed.db"
    build_seed_template(SEED_JSON, db)
    boxes = tmp_path / "boxes"
    boxes.mkdir()
    manager = SandboxManager(seed_path=db, sandboxes_dir=boxes, config=DbConfig(sandbox_ttl_hours=6))
    manager.create(sid(1), seed.initial_now)
    with manager.open(sid(1), seed.initial_now) as repo:
        stored = {c.id: c for c in repo.list_contributions_for_recipient("p_maya")}
        assert repo.get_clock().now == seed.initial_now
    assert {k: v.text for k, v in stored.items()} == {c.id: c.text for c in seed.contributions}
    assert {k: v.index_card for k, v in stored.items()} == {c.id: c.index_card for c in seed.contributions}


def test_rebuild_is_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "seed.db"
    build_seed_template(SEED_JSON, db)
    first = dump_tables(db)
    build_seed_template(SEED_JSON, db)
    assert dump_tables(db) == first
    assert [p.name for p in tmp_path.iterdir()] == ["seed.db"]


def test_reset_and_clock_helpers(seed: SeedData, tmp_path: Path) -> None:
    db = tmp_path / "seed.db"
    build_seed_template(SEED_JSON, db)
    boxes = tmp_path / "boxes"
    boxes.mkdir()
    manager = SandboxManager(seed_path=db, sandboxes_dir=boxes, config=DbConfig(sandbox_ttl_hours=6))
    manager.create(sid(2), seed.initial_now)
    with manager.open(sid(2), seed.initial_now) as repo:
        repo.add_contribution(
            make_contribution_create(sender_id="p_sam", recipient_id="p_maya", text="FIXTURE: extra"),
            now=seed.initial_now,
        )
        moved = advance_demo_clock(repo, timedelta(days=2))
        assert moved.now == seed.initial_now + timedelta(days=2)
        assert repo.get_clock() == moved
    reset_demo(manager, sid(2), seed.initial_now)
    with manager.open(sid(2), seed.initial_now) as repo:
        assert len(repo.list_contributions_for_recipient("p_maya")) == len(seed.contributions)
        assert repo.get_clock().now == seed.initial_now


def test_helpers_reject_bad_input(seed: SeedData, tmp_path: Path) -> None:
    with pytest.raises(AppError) as unknown_session:
        db = tmp_path / "seed.db"
        build_seed_template(SEED_JSON, db)
        boxes = tmp_path / "boxes"
        boxes.mkdir()
        reset_demo(
            SandboxManager(seed_path=db, sandboxes_dir=boxes, config=DbConfig(sandbox_ttl_hours=6)),
            sid(3),
            seed.initial_now,
        )
    assert unknown_session.value.code == ErrorCode.SANDBOX_NOT_FOUND
    with pytest.raises(AppError) as wrong_type:
        reset_demo(object(), sid(3), seed.initial_now)  # type: ignore[arg-type]
    assert wrong_type.value.component == "C14"
