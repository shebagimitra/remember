"""
Purpose: Deterministic trust gate. Verifies the model's proposed Decision against the shortlist and
    turns it into exactly one check-in result (reveal, none, crisis, or error) plus an optional nudge.
Input: decision (Decision | None), shortlist (CandidateShortlist), intent (IntentCard),
    people_map (Mapping[str, Person]), error (AppError | None), and keyword-only recipient_id,
    nudge_sender_id, nudge_id.
Output: tuple (result, nudge) where result is a RevealPayload, NonePayload, CrisisPayload, or
    ErrorPayload and nudge is a NudgeRecord or None.
Called by: The pipeline orchestrator (C11) and the API layer (C12).
Calls: backend.app.contracts.decision, backend.app.contracts.errors, backend.app.contracts.contributions,
    backend.app.contracts.intent, backend.app.contracts.interactions, backend.app.contracts.people,
    backend.app.contracts.pipeline, backend.app.contracts.vocab.
If it breaks check: docs/build_guide.md section C6 and .kiro/specs/c6-trust-layer/requirements.md.
    verify_and_build_result() is pure and deterministic: no I/O, no model call, no clock, no logging.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, Literal, TypeAlias

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import (
    CrisisPayload,
    Decision,
    ErrorPayload,
    NonePayload,
    RevealPayload,
    error_payload_from,
)
from backend.app.contracts.errors import AppError
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.interactions import NudgeRecord
from backend.app.contracts.people import Person
from backend.app.contracts.pipeline import CandidateShortlist
from backend.app.contracts.vocab import DecisionTier, ErrorCode, IntentPreference

__all__ = [
    "COMPONENT",
    "CRISIS_MESSAGE",
    "NEAR_FRAMING_TEMPLATE",
    "NONE_MESSAGE_CROSS_SENDER",
    "NONE_MESSAGE_NAMED_TEMPLATE",
    "NONE_MESSAGE_SPACE",
    "NUDGE_PROMPT_TEMPLATE",
    "verify_and_build_result",
]

COMPONENT: Final[str] = "C6"

NONE_MESSAGE_SPACE: Final[str] = (
    "Take all the space you need. We'll be here whenever you want to come back."
)
NONE_MESSAGE_CROSS_SENDER: Final[str] = (
    "Nothing to show for this today. Try again tomorrow, or ask in a different way."
)
NONE_MESSAGE_NAMED_TEMPLATE: Final[str] = (
    "{person_requested} hasn't written something about this yet, but they might soon. "
    "Try again tomorrow."
)
CRISIS_MESSAGE: Final[str] = (
    "It sounds like you are carrying something very heavy. Please reach out to someone you "
    "trust or a local crisis line right now. You deserve support from a real person."
)
NEAR_FRAMING_TEMPLATE: Final[str] = "This wasn't written for today, but {sender_name} left it for you."
NUDGE_PROMPT_TEMPLATE: Final[str] = "What would you say to {recipient_name} on a day when {topic_label}?"

_Result: TypeAlias = RevealPayload | NonePayload | CrisisPayload | ErrorPayload


def _invalid(step: str, message_dev: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=message_dev,
        retryable=False,
    )


def _verify_membership(decision: Decision, shortlist: CandidateShortlist) -> Contribution:
    violation = AppError(
        component=COMPONENT,
        step="verify_choice",
        code=ErrorCode.TRUST_VIOLATION,
        message_dev="the chosen contribution is not an allowed, reveal-safe candidate",
        retryable=False,
    )
    if decision.contribution_id not in shortlist.allowed_ids:
        raise violation
    for candidate in shortlist.candidates:
        if candidate.id == decision.contribution_id:
            if not candidate.reveal_safe:
                raise violation
            return candidate
    raise violation


def _build_reveal(
    contribution: Contribution,
    tier: Literal["strong", "near"],
    people_map: Mapping[str, Person],
) -> RevealPayload:
    sender = people_map.get(contribution.sender_id)
    if sender is None:
        raise _invalid("build_reveal", "the sender of the chosen contribution is not in people_map")
    framing = (
        None if tier == "strong" else NEAR_FRAMING_TEMPLATE.format(sender_name=sender.name)
    )
    return RevealPayload(
        kind="reveal",
        tier=tier,
        framing=framing,
        sender_name=sender.name,
        type=contribution.type,
        text=contribution.text,
        media_url=contribution.media_path,
        caption=contribution.caption,
    )


def _build_none(intent: IntentCard) -> NonePayload:
    if intent.preference is IntentPreference.SPACE:
        return NonePayload(kind="none", message=NONE_MESSAGE_SPACE, nudge_eligible=False)
    if intent.person_requested is not None:
        message = NONE_MESSAGE_NAMED_TEMPLATE.format(person_requested=intent.person_requested)
    else:
        message = NONE_MESSAGE_CROSS_SENDER
    return NonePayload(kind="none", message=message, nudge_eligible=True)


def _build_nudge(
    none_payload: NonePayload,
    intent: IntentCard,
    people_map: Mapping[str, Person],
    *,
    recipient_id: str,
    nudge_sender_id: str | None,
    nudge_id: str,
) -> NudgeRecord | None:
    if not none_payload.nudge_eligible or nudge_sender_id is None:
        return None
    recipient = people_map.get(recipient_id)
    if recipient is None:
        raise _invalid("build_nudge", "the recipient is not in people_map")
    return NudgeRecord(
        id=nudge_id,
        sender_id=nudge_sender_id,
        recipient_id=recipient_id,
        prompt_text=NUDGE_PROMPT_TEMPLATE.format(
            recipient_name=recipient.name, topic_label=intent.topic_label
        ),
    )


def verify_and_build_result(
    decision: Decision | None,
    shortlist: CandidateShortlist,
    intent: IntentCard,
    people_map: Mapping[str, Person],
    error: AppError | None,
    *,
    recipient_id: str,
    nudge_sender_id: str | None,
    nudge_id: str,
) -> tuple[_Result, NudgeRecord | None]:
    """Verify a proposed decision and build the single check-in result and optional nudge.

    IN: decision (Decision or None), shortlist (CandidateShortlist), intent (IntentCard),
        people_map (Mapping[str, Person]), error (AppError or None), recipient_id (non-empty str),
        nudge_sender_id (non-empty str or None), nudge_id (non-empty str).
    OUT: (result, nudge): result is a RevealPayload, NonePayload, CrisisPayload, or ErrorPayload;
        nudge is a NudgeRecord only for a NonePayload with nudge_eligible and a nudge sender.
    FAILS-WITH: AppError with component C6 and code VALIDATION_ERROR (retryable False) at step
        validate_intent, validate_shortlist, validate_decision, validate_error,
        validate_people_map, or validate_nudge_args for a malformed argument;
        validate_decision when decision is None with no crisis and no error;
        build_reveal when the chosen sender is not in people_map;
        build_nudge when a nudge is due and recipient_id is not in people_map;
        code TRUST_VIOLATION at step verify_choice when a strong or near choice is not an allowed,
        reveal-safe candidate.
    """
    # Input validation happens first, before crisis, error, or decision is examined
    if not isinstance(intent, IntentCard):
        raise _invalid("validate_intent", f"intent must be an IntentCard, got {type(intent).__name__}")
    if not isinstance(shortlist, CandidateShortlist):
        raise _invalid(
            "validate_shortlist",
            f"shortlist must be a CandidateShortlist, got {type(shortlist).__name__}",
        )
    if decision is not None and not isinstance(decision, Decision):
        raise _invalid(
            "validate_decision",
            f"decision must be a Decision or None, got {type(decision).__name__}",
        )
    if error is not None and not isinstance(error, AppError):
        raise _invalid(
            "validate_error", f"error must be an AppError or None, got {type(error).__name__}"
        )
    if not isinstance(people_map, Mapping) or not all(
        isinstance(person, Person) for person in people_map.values()
    ):
        raise _invalid("validate_people_map", "people_map must be a Mapping of Person values")
    if (
        not isinstance(recipient_id, str)
        or recipient_id == ""
        or not isinstance(nudge_id, str)
        or nudge_id == ""
        or (
            nudge_sender_id is not None
            and (not isinstance(nudge_sender_id, str) or nudge_sender_id == "")
        )
    ):
        raise _invalid(
            "validate_nudge_args",
            "recipient_id and nudge_id must be non-empty strings; "
            "nudge_sender_id must be None or a non-empty string",
        )

    if intent.crisis_flag:
        return CrisisPayload(kind="crisis", message=CRISIS_MESSAGE), None

    if error is not None:
        return error_payload_from(error), None

    if decision is None:
        raise _invalid("validate_decision", "decision is required when there is no error and no crisis")

    chosen = (
        None if decision.decision is DecisionTier.NONE else _verify_membership(decision, shortlist)
    )

    if chosen is None or (decision.decision is DecisionTier.NEAR and not decision.tone_ok):
        none_payload = _build_none(intent)
        nudge = _build_nudge(
            none_payload,
            intent,
            people_map,
            recipient_id=recipient_id,
            nudge_sender_id=nudge_sender_id,
            nudge_id=nudge_id,
        )
        return none_payload, nudge

    tier: Literal["strong", "near"] = "strong" if decision.decision is DecisionTier.STRONG else "near"
    return _build_reveal(chosen, tier, people_map), None
