"""C6 property tests: the "always" and "never" rules of the trust layer.
Purpose: Check with Hypothesis that a reveal always comes verbatim from an allowed candidate,
    none outcomes never depend on pool or people-map size, crisis overrides everything, errors
    never become none, private context never reaches a reveal or a nudge, and bad arguments only
    ever raise a C6 `AppError`.
Input: Generated pools of valid `FIXTURE:` contributions, decisions, intents, and errors.
Output: pytest pass/fail results with a shrunk counterexample on failure.
Called by: `python scripts/verify.py --component c06`, `python scripts/verify.py`.
Calls: `backend.app.harness.trust.verify_and_build_result`, `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c6-trust-layer/requirements.md` requirements 1, 2, 4 to 8 and
    12. Test names carry the spec's `prop_*` names behind pytest's `test_` prefix. Do not edit
    this file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.harness flips once C6 exists; keep lint stable)
from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.contracts.contributions import Contribution, IndexCard
from backend.app.contracts.decision import ErrorPayload, NonePayload, RevealPayload
from backend.app.contracts.errors import RESTING_MESSAGE, AppError
from backend.app.contracts.fixtures import make_decision, make_index_card
from backend.app.contracts.vocab import ContributionType, DecisionTier, ErrorCode, IntentPreference
from backend.tests.c06_helpers import (
    CRISIS_RESULT,
    OTHER_SENDER,
    RECIPIENT,
    RECIPIENT_NAME,
    SENDER,
    call,
    contribution,
    decision,
    expected_none_message,
    intent,
    nudge_prompt,
    people,
    pool,
)

PROP = settings(max_examples=100, deadline=None)
IDS = [f"c_{i}" for i in range(10)]
GHOSTS = ["c_ghost", "C_0", "c_"]
_CHARS = st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00")
fixture_text = st.text(_CHARS, max_size=40).map(lambda s: "FIXTURE: " + s)
prefs = st.sampled_from(list(IntentPreference))
tiers = st.sampled_from(list(DecisionTier))


@st.composite
def contribs(draw: st.DrawFn, max_size: int = 8) -> list[Contribution]:
    ids = draw(st.lists(st.sampled_from(IDS), unique=True, max_size=max_size))
    items = []
    for cid in ids:
        items.append(
            contribution(
                cid,
                sender_id=draw(st.sampled_from([SENDER, OTHER_SENDER])),
                text=f"FIXTURE: {cid} " + draw(fixture_text),
                caption=draw(st.none() | fixture_text),
                media_path=draw(st.none() | st.just("FIXTURE-media/x.jpg")),
                type=draw(st.sampled_from(list(ContributionType))),
            )
        )
    return items


@st.composite
def intents(draw: st.DrawFn, crisis: bool | None = None) -> Any:
    return intent(
        preference=draw(prefs),
        person_requested=draw(st.none() | fixture_text),
        topic_label=draw(fixture_text),
        crisis_flag=draw(st.booleans()) if crisis is None else crisis,
    )


@st.composite
def decisions(draw: st.DrawFn) -> Any:
    tier = draw(tiers)
    if tier is DecisionTier.NONE:
        d = decision(tier, reason=draw(fixture_text))
    else:
        d = make_decision(
            decision=tier,
            contribution_id=draw(st.sampled_from(IDS + GHOSTS)),
            tone_ok=draw(st.booleans()),
            reason=draw(fixture_text),
        )
    return d


app_errors = st.builds(
    lambda code, retry: AppError(
        component="C5", step="parse", code=code, message_dev="FIXTURE: dev detail", retryable=retry
    ),
    st.sampled_from(list(ErrorCode)),
    st.booleans(),
)


def _run(**kw: Any) -> Any:
    """The outcome, or the AppError the call raised."""
    try:
        return call(**kw)
    except AppError as err:
        return err


# ---- Requirement 1 ---------------------------------------------------------------------------


@PROP
@given(items=contribs(), tier=st.sampled_from([DecisionTier.STRONG, DecisionTier.NEAR]),
       cid=st.sampled_from(IDS + GHOSTS), tone_ok=st.booleans())
def test_prop_chosen_id_in_shortlist(
    items: list[Contribution], tier: DecisionTier, cid: str, tone_ok: bool
) -> None:
    d = make_decision(decision=tier, contribution_id=cid, tone_ok=tone_ok, reason="FIXTURE: r")
    out = _run(decision=d, shortlist=pool(*items), people_map=people())
    by_id = {c.id: c for c in items}
    if cid not in by_id:
        assert isinstance(out, AppError)
        assert (out.component, out.step, out.code) == ("C6", "verify_choice", ErrorCode.TRUST_VIOLATION)
        return
    result, _ = out
    if tier is DecisionTier.NEAR and not tone_ok:
        assert isinstance(result, NonePayload)
    else:
        assert isinstance(result, RevealPayload) and result.text == by_id[cid].text


# ---- Requirement 2 ---------------------------------------------------------------------------


@PROP
@given(
    text=st.text(_CHARS, max_size=80).map(lambda s: "FIXTURE:" + s),
    caption=st.none() | fixture_text,
    media=st.none() | st.just("FIXTURE-media/x.mp3"),
    kind=st.sampled_from(list(ContributionType)),
    tier=st.sampled_from([DecisionTier.STRONG, DecisionTier.NEAR]),
)
def test_prop_reveal_text_verbatim(
    text: str, caption: str | None, media: str | None, kind: ContributionType, tier: DecisionTier
) -> None:
    note = contribution(text=text, caption=caption, media_path=media, type=kind)
    result, _ = call(decision=decision(tier, tone_ok=True), shortlist=pool(note))
    assert isinstance(result, RevealPayload)
    assert result.text.encode("utf-8") == text.encode("utf-8")
    assert (result.type, result.media_url, result.caption) == (kind, media, caption)


@PROP
@given(summary=fixture_text, media_text=st.none() | fixture_text, text=fixture_text, caption=st.none() | fixture_text)
def test_prop_no_private_context_in_reveal(
    summary: str, media_text: str | None, text: str, caption: str | None
) -> None:
    marker = "FIXTURE: PRIV-" + summary
    card = make_index_card(contribution_id="c_fix_1", summary=marker, media_text=media_text)
    note = contribution(text=text, caption=caption, index_card=card)
    result, _ = call(shortlist=pool(note))
    dumped = result.model_dump()
    assert set(dumped) == {"kind", "tier", "framing", "sender_name", "type", "text", "media_url", "caption"}
    assert not any(isinstance(v, IndexCard) for v in dumped.values())
    for key in ("framing", "sender_name", "media_url", "kind", "tier"):
        assert marker not in str(dumped[key])


# ---- Requirement 4 and 9 ---------------------------------------------------------------------


@PROP
@given(card=intents(crisis=False), pool_a=contribs(), pool_b=contribs(), extra=st.integers(0, 50),
       sender=st.none() | st.just(SENDER))
def test_prop_none_response_identical_for_any_pool_size(
    card: Any, pool_a: list[Contribution], pool_b: list[Contribution], extra: int, sender: str | None
) -> None:
    common = {"intent": card, "nudge_sender_id": sender}
    base = _run(decision=decision(DecisionTier.NONE), shortlist=pool(*pool_a), **common)
    other = _run(
        decision=decision(DecisionTier.NONE), shortlist=pool(*pool_b), people_map=people(extra), **common
    )
    assert base == other and not isinstance(base, AppError)
    none, _ = base
    assert none.message == expected_none_message(card)
    if pool_b:
        near = _run(
            decision=make_decision(decision=DecisionTier.NEAR, contribution_id=pool_b[0].id, tone_ok=False, reason="FIXTURE: r"),
            shortlist=pool(*pool_b),
            people_map=people(extra),
            **common,
        )
        assert near == base


# ---- Requirement 5 ---------------------------------------------------------------------------


@PROP
@given(
    d=st.none() | decisions(),
    items=contribs(),
    err=st.none() | app_errors,
    pref=prefs,
    mapping=st.sampled_from([0, 7]),
)
def test_prop_crisis_overrides_everything(
    d: Any, items: list[Contribution], err: AppError | None, pref: IntentPreference, mapping: int
) -> None:
    out = _run(
        intent=intent(crisis_flag=True, preference=pref),
        decision=d,
        shortlist=pool(*items),
        error=err,
        people_map=people(mapping),
    )
    assert out == (CRISIS_RESULT, None)


# ---- Requirement 7 ---------------------------------------------------------------------------


@PROP
@given(err=app_errors, d=st.none() | decisions(), items=contribs(), card=intents(crisis=False))
def test_prop_error_never_becomes_none(
    err: AppError, d: Any, items: list[Contribution], card: Any
) -> None:
    result, nudge = call(error=err, decision=d, shortlist=pool(*items), intent=card)
    assert isinstance(result, ErrorPayload)
    assert (result.code, result.retryable, result.message) == (err.code, err.retryable, RESTING_MESSAGE)
    assert nudge is None


# ---- Requirement 6 ---------------------------------------------------------------------------


@PROP
@given(
    card=intents(crisis=False),
    d=st.none() | decisions(),
    items=contribs(),
    err=st.none() | app_errors,
    sender=st.none() | st.just(OTHER_SENDER),
)
def test_prop_nudge_only_when_due(
    card: Any, d: Any, items: list[Contribution], err: AppError | None, sender: str | None
) -> None:
    out = _run(intent=card, decision=d, shortlist=pool(*items), error=err, nudge_sender_id=sender, nudge_id="n_fix_9")
    if isinstance(out, AppError):
        return
    result, nudge = out
    if isinstance(result, NonePayload):
        assert result.nudge_eligible is (card.preference is not IntentPreference.SPACE)
    due = isinstance(result, NonePayload) and result.nudge_eligible and sender is not None
    assert (nudge is not None) is due
    if nudge is not None:
        assert (nudge.id, nudge.sender_id, nudge.recipient_id) == ("n_fix_9", OTHER_SENDER, RECIPIENT)


@PROP
@given(
    feeling=st.lists(fixture_text, max_size=3),
    event=st.none() | fixture_text,
    mentioned=st.none() | fixture_text,
    requested=st.none() | fixture_text,
    topic=fixture_text,
)
def test_prop_nudge_prompt_contains_only_name_and_topic(
    feeling: list[str], event: str | None, mentioned: str | None, requested: str | None, topic: str
) -> None:
    card = intent(
        feeling=feeling, event=event, person_mentioned=mentioned, person_requested=requested,
        topic_label=topic, preference=IntentPreference.COMFORT,
    )
    _, nudge = call(decision=decision(DecisionTier.NONE), intent=card)
    prompt = nudge_prompt(RECIPIENT_NAME, topic)
    assert nudge is not None and nudge.prompt_text == prompt
    for value in [*feeling, event, mentioned, requested]:
        if value is not None and value not in f"{topic}?" and value not in RECIPIENT_NAME:
            assert value not in nudge.prompt_text


# ---- Requirement 8 ---------------------------------------------------------------------------

_junk = st.one_of(st.integers(), st.text(max_size=5), st.lists(st.integers(), max_size=2),
                  st.booleans(), st.floats(), st.binary(max_size=4))
_bad_ids = st.one_of(st.none(), st.just(""), st.integers(), st.lists(st.integers(), max_size=2))
invalid_arg = st.one_of(
    st.tuples(st.just("intent"), st.none() | _junk, st.just("validate_intent")),
    st.tuples(st.just("shortlist"), st.none() | _junk, st.just("validate_shortlist")),
    st.tuples(st.just("decision"), _junk, st.just("validate_decision")),
    st.tuples(st.just("error"), _junk, st.just("validate_error")),
    st.tuples(st.just("people_map"), st.none() | _junk, st.just("validate_people_map")),
    st.tuples(st.just("people_map"), st.dictionaries(st.text(min_size=1, max_size=4), _junk, min_size=1, max_size=3),
              st.just("validate_people_map")),
    st.tuples(st.just("recipient_id"), _bad_ids, st.just("validate_nudge_args")),
    st.tuples(st.just("nudge_id"), _bad_ids, st.just("validate_nudge_args")),
    st.tuples(st.just("nudge_sender_id"), st.just("") | st.integers() | st.lists(st.integers(), max_size=2),
              st.just("validate_nudge_args")),
)


@PROP
@given(bad=invalid_arg, err=app_errors)
def test_prop_invalid_arguments_only_raise_c6_validation_errors(bad: tuple[str, Any, str], err: AppError) -> None:
    field, value, step = bad
    base: dict[str, Any] = {"intent": intent(crisis_flag=True), "error": err}
    with pytest.raises(AppError) as ei:
        call(**{**base, field: value})
    assert (ei.value.component, ei.value.step, ei.value.code) == ("C6", step, ErrorCode.VALIDATION_ERROR)
    assert ei.value.retryable is False


# ---- Requirement 10 --------------------------------------------------------------------------


@PROP
@given(card=intents(crisis=False), d=decisions(), items=contribs(), err=st.none() | app_errors)
def test_prop_outcome_is_deterministic(
    card: Any, d: Any, items: list[Contribution], err: AppError | None
) -> None:
    kwargs = {"intent": card, "decision": d, "shortlist": pool(*items), "error": err}
    first, second = _run(**kwargs), _run(**kwargs)
    if isinstance(first, AppError) and isinstance(second, AppError):
        assert vars(first) == vars(second)
    else:
        assert first == second
