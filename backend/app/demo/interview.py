"""
Purpose: Sender interview state machine (answer, skip, stop, depth cap) and the sender-only daily
    prompt card. Both are deterministic and ask questions only; they never draft an answer.
Input: InterviewStepRequest plus the caller-held InterviewState; for the daily prompt, the
    sender id, the Person being remembered, the sender's contributions, and the injected now.
Output: (InterviewStepResponse, InterviewState) and DailyPromptCard.
Called by: The API layer (C12) for POST /api/interview/next and the daily prompt endpoint.
Calls: backend.app.contracts.contributions, interactions, people, errors, vocab.
If it breaks check: .kiro/steering/failure_map.md (C13 row). Questions come only from the fixed
    templates below. Answer text is never echoed. Recipient check-ins are not an input at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import (
    DailyPromptCard,
    InterviewStepRequest,
    InterviewStepResponse,
)
from backend.app.contracts.people import Person
from backend.app.contracts.vocab import ErrorCode

__all__ = [
    "COMPONENT",
    "MAX_FOLLOW_UPS",
    "InterviewState",
    "build_daily_prompt",
    "interview_step",
    "start_interview",
]

COMPONENT: Final[str] = "C13"
MAX_FOLLOW_UPS: Final[int] = 3

# (topic label, opening question). Every question ends with "?" and asks; none states a memory.
_TOPICS: Final[tuple[tuple[str, str], ...]] = (
    ("a shared laugh", "What is a moment you and this person laughed together?"),
    ("a hard day", "What is a hard day you remember going through with this person?"),
    ("something learned", "What is something this person taught you without meaning to?"),
    ("a place together", "What is a place that reminds you of this person?"),
)
_FOLLOW_UPS: Final[tuple[str, ...]] = (
    "What else do you remember about that moment?",
    "Where were you, and what was around you?",
    "What would you want them to know about it today?",
)
_DAILY_PROMPTS: Final[tuple[str, ...]] = (
    "Is there another moment with {name} you would like to remember?",
    "What is something small about {name} that you have not written down yet?",
    "When did {name} last make you smile?",
)
_FIRST_PROMPT: Final[str] = "What is a favorite memory of {name} that you could write down today?"


@dataclass(frozen=True)
class InterviewState:
    """Caller-held position in one interview. Immutable; each step returns a new one.

    topic_index indexes the fixed topic list; depth counts follow-ups asked on that topic.
    """

    person_id: str
    topic_index: int
    depth: int
    done: bool


def _fail(step: str, message: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=message,
        retryable=False,
    )


def _question_response(state: InterviewState) -> InterviewStepResponse:
    topic, opening = _TOPICS[state.topic_index]
    question = opening if state.depth == 0 else _FOLLOW_UPS[state.depth - 1]
    return InterviewStepResponse(
        person_id=state.person_id,
        question=question,
        topic=topic,
        depth=state.depth,
        done=False,
    )


def _done_response(state: InterviewState) -> InterviewStepResponse:
    return InterviewStepResponse(
        person_id=state.person_id, question=None, topic=None, depth=0, done=True
    )


def start_interview(person_id: str) -> tuple[InterviewStepResponse, InterviewState]:
    """Begin an interview with the first topic's opening question.

    IN: person_id (non-empty str without whitespace, validated by the response contract).
    OUT: the first question response and the initial state.
    FAILS-WITH: AppError (C13, validate_person_id) if person_id is not a non-empty string.
    """
    if not isinstance(person_id, str) or person_id == "":
        raise _fail("validate_person_id", "person_id must be a non-empty string")
    state = InterviewState(person_id=person_id, topic_index=0, depth=0, done=False)
    return _question_response(state), state


def interview_step(
    request: InterviewStepRequest, state: InterviewState
) -> tuple[InterviewStepResponse, InterviewState]:
    """Apply one sender action and return the next question or the end.

    IN: request (InterviewStepRequest), state (InterviewState from the previous step).
    OUT: (response, new state). answer asks a follow-up until MAX_FOLLOW_UPS were asked on the
        topic, then moves to the next topic; skip moves to the next topic; stop ends.
        Running out of topics ends the interview.
    FAILS-WITH: AppError (C13) with step validate_request or validate_state if either argument
        has the wrong type, the person ids differ, the interview is already done, or an answer
        has no answer_text.
    """
    if not isinstance(request, InterviewStepRequest):
        raise _fail("validate_request", "request must be an InterviewStepRequest")
    if not isinstance(state, InterviewState):
        raise _fail("validate_state", "state must be an InterviewState")
    if request.person_id != state.person_id:
        raise _fail("validate_state", "request person_id does not match the interview state")
    if state.done:
        raise _fail("validate_state", "the interview is already finished")
    if not 0 <= state.topic_index < len(_TOPICS) or not 0 <= state.depth <= MAX_FOLLOW_UPS:
        raise _fail("validate_state", "state position is out of range")
    if request.action == "answer" and request.answer_text is None:
        raise _fail("validate_request", "an answer action requires answer_text")

    if request.action == "stop":
        finished = InterviewState(state.person_id, state.topic_index, state.depth, True)
        return _done_response(finished), finished

    if request.action == "answer" and state.depth < MAX_FOLLOW_UPS:
        deeper = InterviewState(state.person_id, state.topic_index, state.depth + 1, False)
        return _question_response(deeper), deeper

    # skip, or an answer at the depth cap: move on to the next topic
    next_index = state.topic_index + 1
    if next_index >= len(_TOPICS):
        finished = InterviewState(state.person_id, state.topic_index, 0, True)
        return _done_response(finished), finished
    moved = InterviewState(state.person_id, next_index, 0, False)
    return _question_response(moved), moved


def build_daily_prompt(
    sender_id: str,
    person: Person,
    contributions: list[Contribution],
    now: datetime,
) -> DailyPromptCard:
    """Build the sender-only daily prompt card for one person.

    IN: sender_id (str), person (the Person being remembered), contributions (any list; only
        those with sender_id == sender_id and recipient_id == person.id are read), now (aware
        datetime from the demo clock).
    OUT: DailyPromptCard. source_context_id is the id of one of the sender's own contributions,
        or None when the sender has written none for this person. The text never quotes a note.
    FAILS-WITH: AppError (C13) with step validate_now, validate_sender_id, validate_person or
        validate_contributions on bad input, or when sender_id equals person.id.
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise _fail("validate_now", "now must be a timezone-aware datetime")
    if not isinstance(sender_id, str) or sender_id == "":
        raise _fail("validate_sender_id", "sender_id must be a non-empty string")
    if not isinstance(person, Person) or person.id == sender_id:
        raise _fail("validate_person", "person must be a Person other than the sender")
    for i, item in enumerate(contributions):
        if not isinstance(item, Contribution):
            raise _fail("validate_contributions", f"contributions[{i}] is not a Contribution")

    own = sorted(
        (c for c in contributions if c.sender_id == sender_id and c.recipient_id == person.id),
        key=lambda c: c.id,
    )
    day = now.toordinal()
    if not own:
        return DailyPromptCard(
            person_id=person.id,
            person_name=person.name,
            prompt_text=_FIRST_PROMPT.format(name=person.name),
            source_context_id=None,
        )
    return DailyPromptCard(
        person_id=person.id,
        person_name=person.name,
        prompt_text=_DAILY_PROMPTS[day % len(_DAILY_PROMPTS)].format(name=person.name),
        source_context_id=own[day % len(own)].id,
    )
