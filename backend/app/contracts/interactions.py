"""
Purpose: Contracts for the sender interview, daily prompt, nudges, demo clock, and check-in chips.
Input: Dicts or JSON from the interview flow, the database layer, or the demo clock.
Output: Frozen InterviewStepRequest, InterviewStepResponse, DailyPromptCard, NudgeRecord,
    ClockState, and ChipDefinition models.
Called by: C3, C4, C11, C12, C13, C15.
Calls: _base (ContractModel, Id, Label, Text), intent (IntentAndDirection), vocab, pydantic.
If it breaks check: docs/build_guide.md section 1.10. Interview questions ask only; they never
    draft an answer, and nudge prompts never contain raw check-in text.
"""

from typing import Literal

from pydantic import AwareDatetime, StrictBool, StrictInt

from ._base import ContractModel, Id, Label, Text
from .intent import IntentAndDirection
from .vocab import EmotionalJob, SceneId


class InterviewStepRequest(ContractModel):
    """One sender action in the memory interview.

    IN: person_id, action (answer, skip, or stop), optional answer_text.
    OUT: frozen InterviewStepRequest. FAILS-WITH: ValidationError on any other action.
    """

    person_id: Id
    action: Literal["answer", "skip", "stop"]
    answer_text: Text | None


class InterviewStepResponse(ContractModel):
    """The next interview question, or the end of the interview.

    IN: person_id, question, topic, depth, done. OUT: frozen InterviewStepResponse.
    FAILS-WITH: ValidationError on a non-integer depth or a non-boolean done.
    """

    person_id: Id
    question: Label | None
    topic: Label | None
    depth: StrictInt
    done: StrictBool


class DailyPromptCard(ContractModel):
    """A daily prompt asking a sender to recall a memory.

    IN: person_id, person_name, prompt_text, source_context_id. OUT: frozen DailyPromptCard.
    FAILS-WITH: ValidationError on a missing or blank field.
    """

    person_id: Id
    person_name: Label
    prompt_text: Label
    source_context_id: Id | None


class NudgeRecord(ContractModel):
    """A topic-level nudge to a sender. It never contains raw check-in text.

    IN: id, sender_id, recipient_id, prompt_text. OUT: frozen NudgeRecord.
    FAILS-WITH: ValidationError on a missing or blank field.
    """

    id: Id
    sender_id: Id
    recipient_id: Id
    prompt_text: Label


class ClockState(ContractModel):
    """The demo clock reading, always passed in as `now`.

    IN: a timezone-aware datetime. OUT: frozen ClockState.
    FAILS-WITH: ValidationError on a naive datetime.
    """

    now: AwareDatetime


class ChipDefinition(ContractModel):
    """A fixed check-in chip with its pre-written intent and scene direction.

    IN: id, label, emotional_job, default_scene, preset_intent. OUT: frozen ChipDefinition.
    FAILS-WITH: ValidationError from any field, including the nested preset_intent.
    """

    id: Id
    label: Label
    emotional_job: EmotionalJob
    default_scene: SceneId
    preset_intent: IntentAndDirection
