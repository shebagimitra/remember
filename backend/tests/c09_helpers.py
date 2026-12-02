"""C9 test support: valid C1 builders, the spec's intent profile table, and a reference ranker.
Purpose: Give every C9 test file one way to build valid `Contribution` and `IntentCard` models and
    one plain restatement of the ranking rules to compare `build_shortlist` against.
Input: Enum tags, ids, and flags passed to the builders; C1 fixture builders.
Output: `note`, `bare`, `intent`, `ids`, `expect_error`, `PROFILES`, and `reference_ids`.
Called by: The C9 unit, property, and adversarial tests.
Calls: `backend.app.contracts.*` and the standard library. It never imports C9.
If it breaks check: `.kiro/specs/c9-filter/design.md` (Intent_Profile table, Algorithm) and
    `.kiro/specs/c9-filter/requirements.md` (Introduction, requirements 3 to 5).
    Every synthetic text starts with `FIXTURE:`. Ids contain no whitespace so C1 accepts them.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import pytest

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution, make_index_card, make_intent_card
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.vocab import (
    EmotionalJob as J,
)
from backend.app.contracts.vocab import (
    ErrorCode,
    IntentPreference,
)
from backend.app.contracts.vocab import (
    Situation as S,
)
from backend.app.contracts.vocab import (
    Tone as T,
)

CAP = 8
FLOOR = 5

# Design "Intent_Profile" table: preference -> (target jobs, target situations).
PROFILES: dict[IntentPreference, tuple[frozenset[J], frozenset[S]]] = {
    IntentPreference.COMFORT: (
        frozenset({J.COMFORT, J.REASSURANCE, J.UNCONDITIONAL_LOVE, J.THINKING_OF_YOU, J.ENCOURAGEMENT}),
        frozenset({S.HARD_DAY, S.LONELINESS, S.HEARTBREAK, S.SELF_DOUBT, S.AFTER_EMBARRASSMENT}),
    ),
    IntentPreference.RECONCILE: (
        frozenset({J.RECONCILIATION, J.PATIENCE, J.SHARED_MEMORY, J.UNCONDITIONAL_LOVE}),
        frozenset({S.WANTS_TO_RECONCILE, S.ANGER_AT_SENDER}),
    ),
    IntentPreference.SPACE: (
        frozenset({J.SPACE_RESPECT, J.PATIENCE, J.UNCONDITIONAL_LOVE}),
        frozenset({S.WANTS_SPACE}),
    ),
    IntentPreference.CELEBRATE: (
        frozenset({J.CELEBRATION, J.PRIDE, J.ADMIRATION, J.RECOGNITION, J.GRATITUDE}),
        frozenset({S.AFTER_SUCCESS, S.LIGHT_MOOD}),
    ),
    IntentPreference.DISTRACTION: (
        frozenset({J.HUMOR, J.SHARED_MEMORY}),
        frozenset({S.DULL_DAY, S.LIGHT_MOOD}),
    ),
    IntentPreference.NONE: (frozenset(), frozenset()),
}


def note(
    cid: str,
    *,
    jobs: Iterable[J] = (),
    suits: Iterable[S] = (),
    avoid: Iterable[S] = (),
    tone: Iterable[T] = (),
    card_safe: bool = True,
    **overrides: Any,
) -> Contribution:
    """A valid contribution whose index card carries exactly the given enum tags."""
    card = make_index_card(
        contribution_id=cid,
        emotional_jobs=list(jobs),
        suits=list(suits),
        avoid_when=list(avoid),
        tone=list(tone),
        reveal_safe=card_safe,
    )
    return make_contribution(id=cid, index_card=card, text=f"FIXTURE: text of {cid}", **overrides)


def bare(cid: str, **overrides: Any) -> Contribution:
    """A valid contribution with no index card."""
    return make_contribution(id=cid, index_card=None, text=f"FIXTURE: text of {cid}", **overrides)


def intent(
    preference: IntentPreference = IntentPreference.COMFORT,
    tone: Iterable[T] = (),
    *,
    crisis: bool = False,
    **overrides: Any,
) -> IntentCard:
    return make_intent_card(
        preference=preference, tone_wanted=list(tone), crisis_flag=crisis, **overrides
    )


def ids(items: Iterable[Contribution]) -> list[str]:
    return [c.id for c in items]


def expect_error(
    exc: pytest.ExceptionInfo[AppError], step: str, code: ErrorCode, *, retryable: bool | None = False
) -> None:
    """Assert an AppError names component C9, the given step and code (and retryable if not None)."""
    err = exc.value
    assert (err.component, err.step, err.code) == ("C9", step, code)
    if retryable is not None:
        assert err.retryable is retryable


def _score(c: Contribution, jobs: frozenset[J], sits: frozenset[S], tone_wanted: Sequence[T]) -> int:
    card = c.index_card
    if card is None:
        return 0
    return (
        2 * len(set(card.suits) & sits)
        + 2 * len(set(card.emotional_jobs) & jobs)
        + len(set(card.tone) & set(tone_wanted))
    )


def reference_ids(pool: Sequence[Contribution], card: IntentCard) -> list[str]:
    """The spec's ranking written the plain way. Returns the expected candidate ids in order."""
    jobs, sits = PROFILES[card.preference]
    kept: list[Contribution] = []
    for c in pool:
        ic = c.index_card
        if ic is not None:
            if not ic.reveal_safe:
                continue
            if card.preference is IntentPreference.SPACE and S.WANTS_SPACE in ic.avoid_when:
                continue
            if set(ic.avoid_when) & sits:
                continue
        kept.append(c)
    scores = {c.id: _score(c, jobs, sits, card.tone_wanted) for c in kept}
    tier1 = sorted((c for c in kept if scores[c.id] > 0), key=lambda c: -scores[c.id])
    tier2 = [c for c in kept if scores[c.id] == 0]
    widen = len(tier1) < FLOOR or card.preference is IntentPreference.NONE
    return ids((tier1 + tier2 if widen else tier1)[:CAP])


__all__ = [
    "CAP",
    "FLOOR",
    "PROFILES",
    "ErrorCode",
    "IntentPreference",
    "J",
    "S",
    "T",
    "bare",
    "expect_error",
    "ids",
    "intent",
    "note",
    "reference_ids",
]
