"""
Purpose: Deterministic ranker that reduces the eligible contributions to a shortlist of at most
    8 candidates by comparing controlled enums of each index card with the enums implied by the intent.
Input: contributions (list[Contribution]) already gated by C2, intent (IntentCard) from C8 or a chip.
Output: CandidateShortlist with at most MAX_CANDIDATES candidates and the matching allowed_ids.
Called by: The pipeline orchestrator (C11); the shortlist goes on to C10 and C6.
Calls: backend.app.contracts.contributions (Contribution), backend.app.contracts.errors (AppError),
    backend.app.contracts.intent (IntentCard), backend.app.contracts.pipeline (CandidateShortlist,
    MAX_CANDIDATES), backend.app.contracts.vocab (EmotionalJob, ErrorCode, IntentPreference, Situation).
If it breaks check: docs/build_guide.md section C9 and .kiro/specs/c9-filter/requirements.md.
    Pure and deterministic: no clock, environment, I/O, logging, or model call, and no free-text
    field is ever read. Ties break by input position.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, NamedTuple

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.pipeline import MAX_CANDIDATES, CandidateShortlist
from backend.app.contracts.vocab import EmotionalJob, ErrorCode, IntentPreference, Situation

__all__ = ["COMPONENT", "MIN_CANDIDATES", "build_shortlist"]

COMPONENT: Final[str] = "C9"
MIN_CANDIDATES: Final[int] = 5

_MATCH_WEIGHT: Final[int] = 2


class _Profile(NamedTuple):
    jobs: frozenset[EmotionalJob]
    situations: frozenset[Situation]


_PROFILES: Final[Mapping[IntentPreference, _Profile]] = {
    IntentPreference.COMFORT: _Profile(
        jobs=frozenset(
            {
                EmotionalJob.COMFORT,
                EmotionalJob.REASSURANCE,
                EmotionalJob.UNCONDITIONAL_LOVE,
                EmotionalJob.THINKING_OF_YOU,
                EmotionalJob.ENCOURAGEMENT,
            }
        ),
        situations=frozenset(
            {
                Situation.HARD_DAY,
                Situation.LONELINESS,
                Situation.HEARTBREAK,
                Situation.SELF_DOUBT,
                Situation.AFTER_EMBARRASSMENT,
            }
        ),
    ),
    IntentPreference.RECONCILE: _Profile(
        jobs=frozenset(
            {
                EmotionalJob.RECONCILIATION,
                EmotionalJob.PATIENCE,
                EmotionalJob.SHARED_MEMORY,
                EmotionalJob.UNCONDITIONAL_LOVE,
            }
        ),
        situations=frozenset({Situation.WANTS_TO_RECONCILE, Situation.ANGER_AT_SENDER}),
    ),
    IntentPreference.SPACE: _Profile(
        jobs=frozenset(
            {
                EmotionalJob.SPACE_RESPECT,
                EmotionalJob.PATIENCE,
                EmotionalJob.UNCONDITIONAL_LOVE,
            }
        ),
        situations=frozenset({Situation.WANTS_SPACE}),
    ),
    IntentPreference.CELEBRATE: _Profile(
        jobs=frozenset(
            {
                EmotionalJob.CELEBRATION,
                EmotionalJob.PRIDE,
                EmotionalJob.ADMIRATION,
                EmotionalJob.RECOGNITION,
                EmotionalJob.GRATITUDE,
            }
        ),
        situations=frozenset({Situation.AFTER_SUCCESS, Situation.LIGHT_MOOD}),
    ),
    IntentPreference.DISTRACTION: _Profile(
        jobs=frozenset({EmotionalJob.HUMOR, EmotionalJob.SHARED_MEMORY}),
        situations=frozenset({Situation.DULL_DAY, Situation.LIGHT_MOOD}),
    ),
    IntentPreference.NONE: _Profile(jobs=frozenset(), situations=frozenset()),
}


def _error(step: str, code: ErrorCode, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _validate_contributions(contributions: list[Contribution]) -> None:
    if not isinstance(contributions, list):
        raise _error(
            "validate_contributions",
            ErrorCode.VALIDATION_ERROR,
            f"contributions must be a list, got {type(contributions).__name__}",
        )
    seen: set[str] = set()
    for index, contribution in enumerate(contributions):
        if not isinstance(contribution, Contribution):
            raise _error(
                "validate_contributions",
                ErrorCode.VALIDATION_ERROR,
                f"contributions[{index}] is not a Contribution instance",
            )
        if contribution.id in seen:
            raise _error(
                "validate_contributions",
                ErrorCode.VALIDATION_ERROR,
                f"contributions[{index}] repeats the id of an earlier contribution",
            )
        seen.add(contribution.id)
        if not contribution.reveal_safe:
            raise _error(
                "validate_contributions",
                ErrorCode.TRUST_VIOLATION,
                f"contributions[{index}] is not reveal_safe",
            )


def _validate_intent(intent: IntentCard) -> None:
    if not isinstance(intent, IntentCard):
        raise _error(
            "validate_intent",
            ErrorCode.VALIDATION_ERROR,
            f"intent must be an IntentCard, got {type(intent).__name__}",
        )
    if intent.crisis_flag:
        raise _error(
            "validate_intent",
            ErrorCode.VALIDATION_ERROR,
            "a crisis intent must not reach the filter",
        )


def _is_hard_excluded(contribution: Contribution, preference: IntentPreference) -> bool:
    card = contribution.index_card
    if card is None:
        return False
    if not card.reveal_safe:
        return True
    return preference is IntentPreference.SPACE and Situation.WANTS_SPACE in card.avoid_when


def _conflicts(contribution: Contribution, profile: _Profile) -> bool:
    card = contribution.index_card
    return card is not None and not profile.situations.isdisjoint(card.avoid_when)


def _score(contribution: Contribution, profile: _Profile, intent: IntentCard) -> int:
    card = contribution.index_card
    if card is None:
        return 0
    suits = len(profile.situations.intersection(card.suits))
    jobs = len(profile.jobs.intersection(card.emotional_jobs))
    tones = len(set(intent.tone_wanted).intersection(card.tone))
    return _MATCH_WEIGHT * suits + _MATCH_WEIGHT * jobs + tones


def build_shortlist(contributions: list[Contribution], intent: IntentCard) -> CandidateShortlist:
    """Rank eligible contributions against an intent and return at most 8 candidates.

    IN: contributions (list[Contribution], unique ids, all reveal_safe, already gated by C2),
        intent (IntentCard with crisis_flag False). No clock, no free text, no I/O.
    OUT: CandidateShortlist whose candidates are the same Contribution objects, ordered by
        score descending then input position, widened with zero-score non-conflicting
        contributions when fewer than 5 score above zero or the preference is none, and capped at
        MAX_CANDIDATES. Empty when nothing qualifies.
    FAILS-WITH: AppError with component C9, retryable False, at step validate_contributions
        (code VALIDATION_ERROR for a non-list, a non-Contribution element, or a duplicate id;
        code TRUST_VIOLATION for an element with reveal_safe False) or at step validate_intent
        (code VALIDATION_ERROR for a non-IntentCard or a crisis_flag of True).
    """
    # Input validation happens first, before any contribution is scored
    _validate_contributions(contributions)
    _validate_intent(intent)

    preference = intent.preference
    profile = _PROFILES[preference]

    scored: list[tuple[int, Contribution]] = []
    tier_2: list[Contribution] = []
    for contribution in contributions:
        if _is_hard_excluded(contribution, preference) or _conflicts(contribution, profile):
            continue
        score = _score(contribution, profile, intent)
        if score > 0:
            scored.append((score, contribution))
        else:
            tier_2.append(contribution)

    scored.sort(key=lambda pair: -pair[0])
    pool = [contribution for _, contribution in scored]
    if len(pool) < MIN_CANDIDATES or preference is IntentPreference.NONE:
        pool = pool + tier_2

    candidates = pool[:MAX_CANDIDATES]
    return CandidateShortlist(
        candidates=candidates,
        allowed_ids=frozenset(candidate.id for candidate in candidates),
    )
