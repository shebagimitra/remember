"""C4 property tests: the "always" and "never" rules of the sandbox layer.

Purpose: Check with Hypothesis that only 32 lowercase hex ids are ever accepted and nothing else
    creates a file, sessions never see each other's writes, contribution text round-trips verbatim
    and fails closed, expiry is exactly `now - last_seen > ttl`, and reset always restores the seed.
Input: Generated ids, texts, captions, instants in fixed offsets, TTLs, and write sequences.
Output: pytest pass/fail results with a shrunk counterexample on failure.
Called by: `python scripts/verify.py --component c04`, `python scripts/verify.py`.
Calls: `backend.app.db`, `backend.app.contracts.*`, `backend.tests.c04_helpers`.
If it breaks check: `.kiro/specs/c4-database-sandbox/design.md` correctness properties 1 to 4 and 7,
    8. Test names carry the spec's `prop_*` names behind pytest's `test_` prefix. Temporary
    directories are made inside the test body, not with function-scoped fixtures. Do not edit this
    file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.db flips once C4 exists; keep lint stable)

from __future__ import annotations

import re
import tempfile
from datetime import datetime, timedelta, timezone, UTC
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution_create, make_index_card
from backend.app.contracts.interactions import ClockState
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import validate_session_id
from backend.tests.c04_helpers import NOW, RECIPIENT, SENDER, box_path, dump_tables, make_manager, sid

PROP = settings(max_examples=100, deadline=None)
FILES = settings(max_examples=25, deadline=None)
OFFSETS = [UTC, timezone(timedelta(hours=14)), timezone(timedelta(hours=-12)), timezone(timedelta(minutes=330))]
PATTERN = re.compile(r"[0-9a-f]{32}")

safe_chars = st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00")
texts = st.text(safe_chars, min_size=1, max_size=40).filter(lambda t: bool(t.strip()))
locators = st.text(safe_chars, min_size=1, max_size=40)
instants = st.datetimes(min_value=datetime(1971, 1, 1), max_value=datetime(2200, 1, 1), timezones=st.sampled_from(OFFSETS))
hex_ids = st.from_regex(PATTERN, fullmatch=True)
mutated_ids = st.one_of(
    hex_ids.flatmap(lambda s: st.sampled_from([s + "\n", "\n" + s, s.upper() if s.upper() != s else s + "A", s[:-1], s + "0", s + ".db", "../" + s[3:], s[:31] + ":"])),
    st.text(max_size=40),
    st.one_of(st.none(), st.integers(), st.binary(max_size=40), st.lists(st.text(max_size=3), max_size=2)),
)


@PROP
@given(value=mutated_ids)
def test_prop_session_id_gate(value: Any) -> None:
    """validate_session_id accepts a value iff it is a str that fully matches 32 lowercase hex."""
    should_pass = type(value) is str and PATTERN.fullmatch(value) is not None
    if should_pass:
        assert validate_session_id(value, step="open_sandbox") == value
        return
    with pytest.raises(AppError) as exc:
        validate_session_id(value, step="open_sandbox")
    assert (exc.value.component, exc.value.code, exc.value.retryable) == ("C4", ErrorCode.VALIDATION_ERROR, False)


@FILES
@given(value=mutated_ids, good=hex_ids)
def test_prop_session_id_gate_no_file_for_rejected_ids_and_valid_ids_land_in_the_directory(value: Any, good: str) -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = make_manager(root)
        boxes = root / "sandboxes"
        if not (type(value) is str and PATTERN.fullmatch(value)):
            for call in (lambda: m.create(value, NOW), lambda: m.exists(value), lambda: m.reset(value, NOW), lambda: m.delete(value)):
                with pytest.raises(AppError):
                    call()
            assert list(boxes.iterdir()) == [] and sorted(p.name for p in root.iterdir()) == ["sandboxes", "seed.db"]
        m.create(good, NOW)
        assert [p.parent for p in root.rglob("*.db") if p.name != "seed.db"] == [boxes]
        assert [p.name for p in boxes.iterdir()] == [f"{good}.db"]


@FILES
@given(ops=st.lists(st.tuples(st.booleans(), texts), max_size=8))
def test_prop_sandboxes_are_isolated(ops: list[tuple[bool, str]]) -> None:
    """Every session's reads equal the seed plus only its own writes."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = make_manager(root)
        ids = (sid(1), sid(2))
        for s in ids:
            m.create(s, NOW)
        seed_texts = _texts(m, ids[0])
        model: dict[str, list[str]] = {ids[0]: [], ids[1]: []}
        for which, text in ops:
            s = ids[int(which)]
            with m.open(s, NOW) as repo:
                repo.add_contribution(make_contribution_create(text=text), now=NOW)
            model[s].append(text)
            for s2 in ids:
                assert _texts(m, s2) == seed_texts + model[s2]


def _texts(m: Any, s: str) -> list[str]:
    with m.open(s, NOW) as repo:
        return [c.text for c in repo.list_contributions_for_recipient(RECIPIENT)]


@FILES
@given(text=texts, caption=st.none() | texts, media=st.none() | locators, unlock=st.none() | instants)
def test_prop_contribution_roundtrip_verbatim(text: str, caption: str | None, media: str | None, unlock: datetime | None) -> None:
    """Stored text, caption, and media path come back character for character; new notes fail closed."""
    with tempfile.TemporaryDirectory() as d:
        m = make_manager(Path(d))
        m.create(sid(1), NOW)
        with m.open(sid(1), NOW) as repo:
            made = repo.add_contribution(
                make_contribution_create(text=text, caption=caption, media_path=media, unlock_at=unlock), now=NOW
            )  # fmt: skip
            for got in (made, repo.get_contribution(made.id), repo.list_contributions_for_recipient(RECIPIENT)[-1]):
                assert (got.text, got.caption, got.media_path) == (text, caption, media)
                assert got.unlock_at == unlock
                assert (got.reveal_safe, got.index_card) == (False, None)
                assert not hasattr(got, "written_at")
            card = make_index_card(contribution_id=made.id, reveal_safe=True)
            assert repo.set_index_card(made.id, card).text == text


@FILES
@given(
    ttl=st.integers(min_value=1, max_value=200),
    micros=st.one_of(st.integers(-3, 3), st.integers(-10**9, 10**9)),
    start=instants,
    tz=st.sampled_from(OFFSETS),
)
def test_prop_ttl_boundary(ttl: int, micros: int, start: datetime, tz: timezone) -> None:
    """cleanup_expired deletes a sandbox iff now - last_seen is strictly greater than the TTL."""
    with tempfile.TemporaryDirectory() as d:
        m = make_manager(Path(d), ttl_hours=ttl)
        m.create(sid(1), start)
        age = timedelta(hours=ttl, microseconds=micros)
        deleted = m.cleanup_expired((start + age).astimezone(tz))
        assert deleted == ([sid(1)] if age > timedelta(hours=ttl) else [])
        assert m.exists(sid(1)) == (not deleted)


write_ops = st.one_of(
    st.tuples(st.just("note"), texts),
    st.tuples(st.just("nudge"), texts),
    st.tuples(st.just("clock"), st.integers(1, 10_000)),
    st.tuples(st.just("card"), texts),
)


@FILES
@given(ops=st.lists(write_ops, max_size=8), reset_offset=st.integers(0, 10_000))
def test_prop_reset_restores_seed(ops: list[tuple[str, Any]], reset_offset: int) -> None:
    """Whatever was written, reset leaves every user table equal to the seed's."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = make_manager(root)
        m.create(sid(1), NOW)
        with m.open(sid(1), NOW) as repo:
            for kind, value in ops:
                if kind == "note":
                    repo.add_contribution(make_contribution_create(text=value), now=NOW)
                elif kind == "nudge":
                    repo.add_nudge(SENDER, RECIPIENT, value)
                elif kind == "clock":
                    repo.set_clock(ClockState(now=NOW + timedelta(minutes=value)))
                else:
                    made = repo.add_contribution(make_contribution_create(text=value), now=NOW)
                    repo.set_index_card(made.id, make_index_card(contribution_id=made.id))
        m.reset(sid(1), NOW + timedelta(seconds=reset_offset))
        assert dump_tables(box_path(root, sid(1))) == dump_tables(root / "seed.db")
