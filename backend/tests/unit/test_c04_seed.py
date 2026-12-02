"""C4 unit tests: `build_seed_db`.

Purpose: Prove the seed database holds exactly the supplied contracts verbatim, is rebuilt
    identically, is replaced atomically, and rejects dangling references, duplicates, wrong types,
    and a naive time before writing any file.
Input: Synthetic `FIXTURE:` people, relationships, and contributions built in a temporary directory.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c04`, `python scripts/verify.py`.
Calls: `backend.app.db`, `backend.app.contracts.*`, `backend.tests.c04_helpers`.
If it breaks check: `.kiro/specs/c4-database-sandbox/requirements.md` requirement 8. Do not edit
    this file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.db flips once C4 exists; keep lint stable)

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution, make_index_card, make_person
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import SCHEMA_VERSION, build_seed_db
from backend.tests.c04_helpers import (
    NOW,
    RECIPIENT,
    SEED_SPACED_TEXT,
    build_seed,
    dump_tables,
    seed_contributions,
    seed_people,
    seed_relationships,
    user_version,
)


def _build(path: Path, **over: Any) -> None:
    args: dict[str, Any] = {
        "people": seed_people(), "relationships": seed_relationships(),
        "contributions": seed_contributions(), "initial_now": NOW,
    }  # fmt: skip
    build_seed_db(path, **{**args, **over})


def _fails(path: Path, **over: Any) -> AppError:
    with pytest.raises(AppError) as exc:
        _build(path, **over)
    assert exc.value.component == "C4"
    return exc.value


def test_seed_contains_exactly_the_supplied_rows(tmp_path: Path) -> None:
    path = build_seed(tmp_path)
    dump = dump_tables(path)
    assert [r[0] for r in dump["people"]] == ["p_sam", "p_maya", "p_lee"]
    assert len(dump["relationships"]) == 2
    assert len(dump["clock"]) == 1
    assert dump["nudges"] == []
    assert [r for r in dump["contributions"] if SEED_SPACED_TEXT in r], "text was not stored verbatim"
    assert user_version(path) == SCHEMA_VERSION
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT count(*) FROM sandbox_meta").fetchone() == (0,)
    finally:
        conn.close()


def test_rebuild_gives_identical_tables(tmp_path: Path) -> None:
    path = build_seed(tmp_path)
    first = dump_tables(path)
    _build(path)
    assert dump_tables(path) == first


def test_stored_reveal_safe_and_index_card_are_kept_as_supplied(tmp_path: Path) -> None:
    dump = dump_tables(build_seed(tmp_path))
    rows = {r[1]: r for r in dump["contributions"]}
    assert rows["c_seed_3"][-1] == 0 and rows["c_seed_1"][-1] == 1  # reveal_safe is the last column
    assert rows["c_seed_3"][-2] is not None  # the card JSON is stored


def test_failed_build_keeps_previous_seed_and_leaves_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = build_seed(tmp_path)
    before = path.read_bytes()

    def boom(*_a: object, **_k: object) -> None:
        raise OSError("FIXTURE: disk gone")

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", boom)
        err = _fails(path, contributions=[make_contribution(id="c_new", recipient_id=RECIPIENT)])
    assert err.step == "build_seed_db"
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["seed.db"]


@pytest.mark.parametrize(
    "over",
    [
        {"relationships": [*seed_relationships()[:1], seed_relationships()[0].model_copy(update={"recipient_id": "p_ghost"})]},
        {"contributions": [make_contribution(id="c_x", sender_id="p_ghost", recipient_id=RECIPIENT)]},
        {"contributions": [make_contribution(id="c_x", sender_id="p_sam", recipient_id="p_ghost")]},
        {"people": [*seed_people(), make_person(id="p_sam", name="FIXTURE: twin")]},
        {"contributions": [*seed_contributions(), seed_contributions()[0]]},
        {"relationships": [*seed_relationships(), seed_relationships()[0]]},
    ],
    ids=["dangling rel", "dangling sender", "dangling recipient", "dup person", "dup contribution", "dup pair"],
)
def test_bad_references_and_duplicates_raise_before_any_file_is_written(tmp_path: Path, over: dict[str, Any]) -> None:
    err = _fails(tmp_path / "seed.db", **over)
    assert (err.step, err.code) == ("build_seed_db", ErrorCode.VALIDATION_ERROR)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "over",
    [
        {"people": [{"id": "p_sam", "name": "FIXTURE: dict"}]},
        {"relationships": ["FIXTURE: not a relationship"]},
        {"contributions": [make_index_card()]},
        {"initial_now": datetime(2025, 1, 1)},
        {"initial_now": "2025-01-01T00:00:00+00:00"},
    ],
    ids=["dict person", "str relationship", "wrong model", "naive now", "str now"],
)
def test_wrong_types_and_naive_time_raise_typed_errors(tmp_path: Path, over: dict[str, Any]) -> None:
    err = _fails(tmp_path / "seed.db", **over)
    assert err.code is ErrorCode.VALIDATION_ERROR
    assert list(tmp_path.iterdir()) == []
