"""C2 property tests: the "never" and "only" invariants of the eligibility filter.

Purpose: Check with Hypothesis that no wrong-recipient, locked, or unsafe note is ever eligible,
    that both filters are always enforced, and that output is an ordered, exact, pool-agnostic
    subset of the input.
Input: Generated pools of valid `FIXTURE:` contributions (small id alphabets so rules collide
    often, fixed-offset timezones, instants at +/- 1 microsecond of `now`), recipients, and contexts.
Output: pytest pass/fail results with a shrunk counterexample on failure.
Called by: `python scripts/verify.py --component c02`, `python scripts/verify.py`.
Calls: `backend.app.harness.eligibility.eligible`, `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c2-eligibility/requirements.md` requirements 1 to 6, 8, 10 and 12.
    Test names carry the spec's `prop_*` names behind pytest's `test_` prefix. Do not edit this
    file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.harness flips once C2 exists; keep lint stable)
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution, make_event_context, make_index_card
from backend.app.contracts.pipeline import EventContext
from backend.app.contracts.vocab import ErrorCode
from backend.app.harness.eligibility import eligible

PROP = settings(max_examples=150, deadline=None)

RECIPIENTS = ["p_maya", "p_lee", "p_kim"]
SENDERS = ["p_sam", "p_ann", "p_ben"]  # disjoint from RECIPIENTS: sender != recipient always holds
EVENTS = ["e_1", "e_2"]
TZS = [UTC, timezone(timedelta(hours=2)), timezone(timedelta(hours=-7)), timezone(timedelta(hours=5, minutes=30))]
EDGES = [timedelta(microseconds=-1), timedelta(0), timedelta(microseconds=1), timedelta(hours=-1), timedelta(hours=1)]

_TEXT = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), max_size=12
).map(lambda s: f"FIXTURE: {s}")
_WINDOW = {"min_value": datetime(2024, 6, 1), "max_value": datetime(2025, 6, 1)}
NOWS = st.datetimes(**_WINDOW, timezones=st.sampled_from(TZS))


@dataclass(frozen=True)
class Scenario:
    pool: list[Contribution]
    recipient_id: str
    now: datetime
    ctx: EventContext

    def run(self) -> list[Contribution]:
        return eligible(self.pool, self.recipient_id, self.now, self.ctx)


def passes(c: Contribution, rid: str, now: datetime, ctx: EventContext) -> bool:
    """Reference model: a plain restatement of requirements 1 to 5."""
    return (
        c.recipient_id == rid
        and (c.unlock_at is None or c.unlock_at <= now)
        and c.reveal_safe
        and (ctx.sender_filter_id is None or c.sender_id == ctx.sender_filter_id)
        and (ctx.event_id is None or c.event_id == ctx.event_id)
    )


@st.composite
def unlock_times(draw: st.DrawFn, now: datetime) -> datetime | None:
    kind = draw(st.sampled_from(["none", "edge", "random"]))
    if kind == "none":
        return None
    tz = draw(st.sampled_from(TZS))
    if kind == "edge":
        return (now + draw(st.sampled_from(EDGES))).astimezone(tz)
    return draw(st.datetimes(**_WINDOW, timezones=st.just(tz)))


@st.composite
def contributions(draw: st.DrawFn, now: datetime) -> Contribution:
    cid = draw(st.sampled_from([f"c_{i}" for i in range(6)]))  # repeats allowed on purpose
    card = draw(
        st.one_of(
            st.none(),
            st.builds(make_index_card, contribution_id=st.just(cid), reveal_safe=st.booleans()),
        )
    )
    return make_contribution(
        id=cid,
        sender_id=draw(st.sampled_from(SENDERS)),
        recipient_id=draw(st.sampled_from(RECIPIENTS)),
        text=draw(_TEXT),
        caption=draw(st.one_of(st.none(), _TEXT)),
        event_id=draw(st.sampled_from([None, *EVENTS])),
        unlock_at=draw(unlock_times(now)),
        index_card=card,
        reveal_safe=draw(st.booleans()),
    )


@st.composite
def scenarios(draw: st.DrawFn, max_size: int = 12) -> Scenario:
    now = draw(NOWS)
    return Scenario(
        pool=draw(st.lists(contributions(now), max_size=max_size)),
        recipient_id=draw(st.sampled_from(RECIPIENTS)),
        now=now,
        ctx=make_event_context(
            event_id=draw(st.sampled_from([None, *EVENTS])),
            sender_filter_id=draw(st.sampled_from([None, *SENDERS])),
        ),
    )


@st.composite
def ineligible_for(draw: st.DrawFn, s: Scenario) -> Contribution:
    """A valid contribution that breaks at least one rule for this scenario."""
    kinds = ["recipient", "locked", "unsafe"]
    kinds += ["sender"] if s.ctx.sender_filter_id is not None else []
    kinds += ["event"] if s.ctx.event_id is not None else []
    kind = draw(st.sampled_from(kinds))
    base = draw(contributions(s.now))
    update: dict[str, Any]
    if kind == "recipient":
        update = {"recipient_id": draw(st.sampled_from([r for r in RECIPIENTS if r != s.recipient_id]))}
    elif kind == "locked":
        extra = draw(st.timedeltas(min_value=timedelta(0), max_value=timedelta(days=300)))
        update = {
            "unlock_at": (s.now + timedelta(microseconds=1) + extra).astimezone(
                draw(st.sampled_from(TZS))
            )
        }
    elif kind == "unsafe":
        update = {"reveal_safe": False}
    elif kind == "sender":
        update = {"sender_id": draw(st.sampled_from([x for x in SENDERS if x != s.ctx.sender_filter_id]))}
    else:
        update = {"event_id": draw(st.sampled_from([e for e in [None, *EVENTS] if e != s.ctx.event_id]))}
    made = base.model_copy(update=update)
    assert not passes(made, s.recipient_id, s.now, s.ctx), "test strategy bug: contribution is eligible"
    return made


def _same_objects(actual: list[Contribution], expected: list[Contribution]) -> bool:
    return type(actual) is list and [id(c) for c in actual] == [id(c) for c in expected]


# ---- the four named "never / only" rules -------------------------------------------


@PROP
@given(s=scenarios())
def test_prop_wrong_recipient_never_eligible(s: Scenario) -> None:
    assert all(c.recipient_id == s.recipient_id for c in s.run())


@PROP
@given(s=scenarios())
def test_prop_locked_note_never_eligible(s: Scenario) -> None:
    assert not [c for c in s.run() if c.unlock_at is not None and c.unlock_at > s.now]


@PROP
@given(s=scenarios())
def test_prop_unsafe_note_never_eligible(s: Scenario) -> None:
    assert all(c.reveal_safe is True for c in s.run())


@PROP
@given(s=scenarios())
def test_prop_sender_and_event_filters_enforced(s: Scenario) -> None:
    for c in s.run():
        assert s.ctx.sender_filter_id is None or c.sender_id == s.ctx.sender_filter_id
        assert s.ctx.event_id is None or c.event_id == s.ctx.event_id


# ---- exactness, order, identity ----------------------------------------------------


@PROP
@given(s=scenarios())
def test_prop_result_is_the_ordered_exact_set_of_passing_contributions(s: Scenario) -> None:
    expected = [c for c in s.pool if passes(c, s.recipient_id, s.now, s.ctx)]
    assert _same_objects(s.run(), expected)


@PROP
@given(s=scenarios(), data=st.data())
def test_prop_adding_ineligible_contributions_never_changes_the_result(
    s: Scenario, data: st.DataObject
) -> None:
    extras = data.draw(st.lists(st.tuples(ineligible_for(s), st.integers(0, 12)), max_size=10))
    bigger = list(s.pool)
    for extra, position in extras:
        bigger.insert(min(position, len(bigger)), extra)
    baseline = s.run()
    assert _same_objects(eligible(bigger, s.recipient_id, s.now, s.ctx), baseline)


@PROP
@given(s=scenarios())
def test_prop_filter_is_pure_deterministic_and_never_mutates_its_input(s: Scenario) -> None:
    snapshot, dumps = list(s.pool), [c.model_dump() for c in s.pool]
    first, second = s.run(), s.run()
    assert _same_objects(first, second) and first is not s.pool
    first.clear()
    assert _same_objects(s.pool, snapshot)
    assert [c.model_dump() for c in s.pool] == dumps


@PROP
@given(s=scenarios(), data=st.data())
def test_prop_index_card_never_influences_the_result(s: Scenario, data: st.DataObject) -> None:
    def new_card(cid: str) -> st.SearchStrategy[Any]:
        card = st.builds(make_index_card, contribution_id=st.just(cid), reveal_safe=st.booleans())
        return st.one_of(st.none(), card)

    swapped = [c.model_copy(update={"index_card": data.draw(new_card(c.id))}) for c in s.pool]
    kept = {id(c) for c in s.run()}
    kept_swapped = {id(c) for c in eligible(swapped, s.recipient_id, s.now, s.ctx)}
    position = {id(c): i for i, c in enumerate(s.pool)}
    position_swapped = {id(c): i for i, c in enumerate(swapped)}
    assert {position[i] for i in kept} == {position_swapped[i] for i in kept_swapped}


# ---- recipient match is exact; unlock compares absolute instants --------------------


@PROP
@given(
    s=scenarios(),
    left=st.sampled_from(["", " ", "\t", "\n"]),
    right=st.sampled_from(["", " ", "\t", "\n"]),
    change=st.sampled_from([str.upper, str.title, str]),
)
def test_prop_recipient_differing_by_case_or_whitespace_matches_nothing(
    s: Scenario, left: str, right: str, change: Any
) -> None:
    variant = f"{left}{change(s.recipient_id)}{right}"
    assume(variant not in RECIPIENTS)
    assert eligible(s.pool, variant, s.now, s.ctx) == []


@PROP
@given(
    instant=NOWS,
    delta=st.sampled_from(EDGES),
    unlock_tz=st.sampled_from(TZS),
    now_tz=st.sampled_from(TZS),
)
def test_prop_unlock_is_compared_as_absolute_instants(
    instant: datetime, delta: timedelta, unlock_tz: Any, now_tz: Any
) -> None:
    note = make_contribution(unlock_at=(instant + delta).astimezone(unlock_tz))
    out = eligible([note], note.recipient_id, instant.astimezone(now_tz), make_event_context())
    assert (len(out) == 1) == (delta <= timedelta(0))


# ---- invalid input only ever raises a typed AppError --------------------------------

_NOT_AWARE_DATETIMES = st.one_of(
    st.none(), st.integers(), st.floats(), st.text(), st.binary(), st.dates(),
    st.lists(st.integers(), max_size=3), st.datetimes(),  # st.datetimes() is timezone-naive
)
_NOT_STR = st.one_of(st.none(), st.integers(), st.binary(), st.lists(st.text(max_size=3), max_size=2))
_NOT_CONTRIBUTION = st.one_of(st.none(), st.integers(), st.text(), st.dictionaries(st.text(max_size=3), st.integers(), max_size=2))


def _assert_typed(err: AppError, step: str) -> None:
    assert (err.component, err.step, err.code) == ("C2", step, ErrorCode.VALIDATION_ERROR)


@PROP
@given(s=scenarios(), bad=_NOT_AWARE_DATETIMES)
def test_prop_invalid_now_only_raises_app_error(s: Scenario, bad: Any) -> None:
    with pytest.raises(AppError) as info:
        eligible(s.pool, s.recipient_id, bad, s.ctx)
    _assert_typed(info.value, "validate_now")


@PROP
@given(s=scenarios(), bad=st.one_of(_NOT_STR, st.just("")))
def test_prop_invalid_recipient_only_raises_app_error(s: Scenario, bad: Any) -> None:
    with pytest.raises(AppError) as info:
        eligible(s.pool, bad, s.now, s.ctx)
    _assert_typed(info.value, "validate_recipient_id")


@PROP
@given(s=scenarios(), bad=_NOT_CONTRIBUTION, position=st.integers(0, 12))
def test_prop_invalid_element_only_raises_app_error(s: Scenario, bad: Any, position: int) -> None:
    pool = list(s.pool)
    pool.insert(min(position, len(pool)), bad)
    with pytest.raises(AppError) as info:
        eligible(pool, s.recipient_id, s.now, s.ctx)
    _assert_typed(info.value, "validate_contributions")


_NOT_CONTEXT = st.one_of(
    st.none(), st.text(), st.integers(), st.dictionaries(st.text(max_size=3), st.none(), max_size=2)
)


@PROP
@given(s=scenarios(), bad=_NOT_CONTEXT)
def test_prop_invalid_event_context_only_raises_app_error(s: Scenario, bad: Any) -> None:
    with pytest.raises(AppError) as info:
        eligible(s.pool, s.recipient_id, s.now, bad)
    _assert_typed(info.value, "validate_event_context")
