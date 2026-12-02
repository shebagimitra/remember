"""C14 adversarial tests: a tampered or broken seed.json must fail loudly and never half-build.

Purpose: Guard the rules that would hurt most: verbatim text, J5 thinking_of_you, James as sender,
    the fixed chip menu, a naive clock, and an atomic template build.
Input: Copies of the committed seed/seed.json altered in a temporary directory.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c14`, `python scripts/verify.py`.
Calls: `backend.app.demo.seed_loader`.
If it breaks check: backend/app/demo/seed_loader.py checks and seed/seed.json.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.demo.seed_loader import build_seed_template, load_seed

SEED_JSON = Path(__file__).resolve().parents[3] / "seed" / "seed.json"


def _note(doc: dict[str, Any], note_id: str) -> dict[str, Any]:
    return next(c for c in doc["contributions"] if c["id"] == note_id)


def _drop_thinking(doc: dict[str, Any]) -> None:
    _note(doc, "J5")["index_card"]["emotional_jobs"] = ["comfort"]


def _tamper_text(doc: dict[str, Any]) -> None:
    _note(doc, "S3")["text"] = _note(doc, "S3")["text"].replace("sliuegflrshg", "slieugflrshg")


def _trailing_space(doc: dict[str, Any]) -> None:
    _note(doc, "S1")["text"] += " "


def _rename_sam_to_james(doc: dict[str, Any]) -> None:
    next(p for p in doc["people"] if p["id"] == "p_sam")["name"] = "James"


def _extra_chip(doc: dict[str, Any]) -> None:
    doc["chips"].append({**doc["chips"][0], "id": "chip_extra"})


def _naive_clock(doc: dict[str, Any]) -> None:
    doc["demo_start_date"] = "2026-11-23T12:00:00"


def _drop_note(doc: dict[str, Any]) -> None:
    doc["contributions"] = [c for c in doc["contributions"] if c["id"] != "S13"]


def _card_mismatch(doc: dict[str, Any]) -> None:
    _note(doc, "P1")["index_card"]["contribution_id"] = "P2"


def _write(tmp_path: Path, mutate: Callable[[dict[str, Any]], None]) -> Path:
    doc = json.loads(SEED_JSON.read_text(encoding="utf-8"))
    mutate(doc)
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "mutate",
    [
        _tamper_text, _trailing_space, _drop_thinking, _rename_sam_to_james,
        _extra_chip, _naive_clock, _drop_note, _card_mismatch,
    ],
)  # fmt: skip
def test_tampered_seed_is_rejected(tmp_path: Path, mutate: Callable[[dict[str, Any]], None]) -> None:
    with pytest.raises(AppError) as err:
        load_seed(_write(tmp_path, mutate))
    assert err.value.component == "C14" and err.value.code == ErrorCode.VALIDATION_ERROR
    assert "sliuegflrshg" not in err.value.message_dev and "bus stop" not in err.value.message_dev


def test_missing_and_malformed_seed_fail_loudly(tmp_path: Path) -> None:
    with pytest.raises(AppError) as missing:
        load_seed(tmp_path / "absent.json")
    assert missing.value.code == ErrorCode.CONFIG_MISSING
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(AppError) as bad:
        load_seed(broken)
    assert bad.value.code == ErrorCode.VALIDATION_ERROR


def test_failed_rebuild_leaves_existing_template_untouched(tmp_path: Path) -> None:
    db = tmp_path / "seed.db"
    build_seed_template(SEED_JSON, db)
    before = db.read_bytes()
    with pytest.raises(AppError):
        build_seed_template(_write(tmp_path, _tamper_text), db)
    assert db.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["seed.db", "seed.json"]
