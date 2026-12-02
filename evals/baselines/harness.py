"""
Purpose: Full-harness approach for the C18 eval. Runs the real C11 pipeline for one check-in and
    identifies which stored note it revealed, without changing anything C11 produced.
Input: scenario (EvalScenario), pool (Sequence[Contribution]), people (Sequence[Person]), now (aware
    datetime), client (ModelClient), resources (PipelineResources), optional chip_id.
Output: HarnessOutcome with the chosen contribution id, or an error marker for error/crisis results.
Called by: evals/run_eval.py.
Calls: backend.app.harness.pipeline (start_checkin, PipelineResources), backend.app.contracts,
    backend.app.models.adapter (ModelClient only).
If it breaks check: .kiro/specs/eval-harness-c18/requirements.md Requirement 6. C11 applies C2 to the
    pool itself. A reveal that matches zero or several pool notes raises, it is never guessed.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Final, Literal

from backend.app.contracts._base import ContractModel, Id
from backend.app.contracts.api import CheckinRequest
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import NonePayload, RevealPayload
from backend.app.contracts.errors import AppError
from backend.app.contracts.evals import EvalScenario
from backend.app.contracts.people import Person
from backend.app.contracts.vocab import ErrorCode
from backend.app.harness.pipeline import PipelineResources, start_checkin
from backend.app.models.adapter import ModelClient

__all__ = ["COMPONENT", "HarnessOutcome", "choose"]

COMPONENT: Final[str] = "C18"


class HarnessOutcome(ContractModel):
    """What the harness approach produced for one run.

    IN: chosen_id (id or null), verdict_override ("error" for an error or crisis result, else null).
    OUT: frozen HarnessOutcome. FAILS-WITH: ValidationError on any other override value.
    """

    chosen_id: Id | None
    verdict_override: Literal["error"] | None


class _MemoryStore:
    """In-memory CheckinStore over the pool handed to every approach."""

    def __init__(self, people: Sequence[Person], pool: Sequence[Contribution]) -> None:
        self._people = list(people)
        self._pool = list(pool)

    def list_people(self) -> list[Person]:
        return list(self._people)

    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]:
        return [c for c in self._pool if c.recipient_id == recipient_id]


def _identify(
    payload: RevealPayload, pool: Sequence[Contribution], people: Sequence[Person]
) -> str:
    names = {person.id: person.name for person in people}
    matches = [
        c
        for c in pool
        if names.get(c.sender_id) == payload.sender_name
        and c.text == payload.text
        and c.caption == payload.caption
        and c.media_path == payload.media_url
        and c.type == payload.type
    ]
    if len(matches) != 1:
        raise AppError(
            component=COMPONENT,
            step="harness_identify_choice",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="the revealed words do not match exactly one stored note",
            retryable=False,
        )
    return matches[0].id


async def choose(
    *,
    scenario: EvalScenario,
    pool: Sequence[Contribution],
    people: Sequence[Person],
    now: datetime,
    client: ModelClient,
    resources: PipelineResources,
    chip_id: str | None = None,
) -> HarnessOutcome:
    """Run C11 for the scenario and identify the revealed note.

    IN: scenario (check_in, recipient_id, person_filter_id are used), pool, people, now (aware),
        client, resources, chip_id (when set, the check-in is the chip and text is unset).
    OUT: HarnessOutcome. chosen_id is the revealed note, or None for a none result. An error or
        crisis result gives chosen_id None and verdict_override "error".
    FAILS-WITH: AppError with component C18 and step harness_identify_choice when a reveal matches
        zero or several pool notes; AppError from C11 argument validation is raised unchanged.
    """
    request = CheckinRequest.model_validate(
        {
            "recipient_id": scenario.recipient_id,
            "text": scenario.check_in if chip_id is None else None,
            "chip_id": chip_id,
            "person_filter_id": scenario.person_filter_id,
        }
    )
    started = await start_checkin(
        request, now, _MemoryStore(people, pool), client, resources, scenario.id
    )
    result = await started.result
    if isinstance(result, RevealPayload):
        return HarnessOutcome(chosen_id=_identify(result, pool, people), verdict_override=None)
    if isinstance(result, NonePayload):
        return HarnessOutcome(chosen_id=None, verdict_override=None)
    return HarnessOutcome(chosen_id=None, verdict_override="error")