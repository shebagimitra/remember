"""
Purpose: Deterministic eligibility filter for contributions. Returns the subset of contributions
    that may be considered for a recipient at a specific moment.
Input: contributions (list[Contribution]), recipient_id (str), now (AwareDatetime), event_context (EventContext).
Output: list[Contribution] preserving order and identity, with only passing notes.
Called by: The pipeline orchestrator (C11) to gate what notes may be considered.
Calls: backend.app.contracts.errors (AppError), backend.app.contracts.contributions (Contribution),
    backend.app.contracts.pipeline (EventContext).
If it breaks check: docs/build_guide.md sections 1.9 and 2.4. The eligible() function is pure,
    deterministic, and uses only the injected now parameter—never the system clock.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.pipeline import EventContext
from backend.app.contracts.vocab import ErrorCode

COMPONENT: Final[str] = "C2"


def eligible(
    contributions: list[Contribution],
    recipient_id: str,
    now: datetime,
    event_context: EventContext,
) -> list[Contribution]:
    """Eligibility filter for contributions.

    IN: contributions (list[Contribution]), recipient_id (str), now (datetime with tzinfo),
        event_context (EventContext with event_id and sender_filter_id).
    OUT: list[Contribution] preserving order and identity, containing only passing notes.
    FAILS-WITH: AppError with component C2 and step validate_now if now is naive or not a datetime;
        with step validate_recipient_id if recipient_id is not a non-empty string;
        with step validate_contributions if any element is not a Contribution;
        with step validate_event_context if event_context is not an EventContext.
    """
    # Input validation happens first, before any contribution is examined
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise AppError(
            component=COMPONENT,
            step="validate_now",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"now must be a timezone-aware datetime, got {type(now).__name__}",
            retryable=False,
        )

    if not isinstance(recipient_id, str) or recipient_id == "":
        raise AppError(
            component=COMPONENT,
            step="validate_recipient_id",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="recipient_id must be a non-empty string",
            retryable=False,
        )

    if not isinstance(event_context, EventContext):
        raise AppError(
            component=COMPONENT,
            step="validate_event_context",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"event_context must be an EventContext, got {type(event_context).__name__}",
            retryable=False,
        )

    # Validate each contribution before filtering
    for i, contrib in enumerate(contributions):
        if not isinstance(contrib, Contribution):
            raise AppError(
                component=COMPONENT,
                step="validate_contributions",
                code=ErrorCode.VALIDATION_ERROR,
                message_dev=f"contributions[{i}] is not a Contribution instance",
                retryable=False,
            )

    # Filter: each rule must pass for a contribution to be eligible
    result: list[Contribution] = []
    for contrib in contributions:
        # R1: recipient must match exactly (case-sensitive, no whitespace trimming)
        if contrib.recipient_id != recipient_id:
            continue

        # R2: unlocked (unlock_at is None or <= now)
        if contrib.unlock_at is not None and contrib.unlock_at > now:
            continue

        # R3: reveal_safe must be True
        if not contrib.reveal_safe:
            continue

        # R4: sender filter (if present, must match)
        if event_context.sender_filter_id is not None:
            if contrib.sender_id != event_context.sender_filter_id:
                continue

        # R5: event filter (if present, must match; None-only notes are excluded when event_id is set)
        if event_context.event_id is not None:
            if contrib.event_id is None or contrib.event_id != event_context.event_id:
                continue

        result.append(contrib)

    return result
