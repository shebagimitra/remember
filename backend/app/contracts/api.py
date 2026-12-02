"""
Purpose: Request and response contracts for the HTTP API.
Input: JSON request bodies from the frontend and result objects built by the pipeline.
Output: Frozen SessionResponse, AppStateResponse, CheckinRequest, CheckinAcceptedResponse,
    and CheckinPollResponse models.
Called by: C11, C12, C15, C16.
Calls: _base, decision (CheckinResult), intent (RevealDirection), interactions, people, pydantic.
If it breaks check: docs/build_guide.md section 1.11. No model here may reach CandidateShortlist,
    Contribution, or IndexCard, and none may carry a count or a contribution list.
"""

from typing import Literal, Self

from pydantic import AwareDatetime, model_validator

from ._base import ContractModel, Id, Text
from .decision import CheckinResult
from .intent import RevealDirection
from .interactions import ChipDefinition
from .people import Person, Relationship


class SessionResponse(ContractModel):
    """The id of a new visitor sandbox.

    IN: session_id. OUT: frozen SessionResponse. FAILS-WITH: ValidationError on an empty id.
    """

    session_id: Id


class AppStateResponse(ContractModel):
    """Everything the frontend needs at start-up. It lists no contributions and no counts.

    IN: people, relationships, now, chips. OUT: frozen AppStateResponse.
    FAILS-WITH: ValidationError from any field, including a naive `now`.
    """

    people: list[Person]
    relationships: list[Relationship]
    now: AwareDatetime
    chips: list[ChipDefinition]


class CheckinRequest(ContractModel):
    """A recipient check-in: typed text or a chip, never both and never neither.

    IN: recipient_id, text, chip_id, person_filter_id. OUT: frozen CheckinRequest, with text
    stored exactly as typed. FAILS-WITH: ValidationError on blank text, an empty chip_id, or
    when both or neither of text and chip_id are set.
    """

    recipient_id: Id
    text: Text | None
    chip_id: Id | None
    person_filter_id: Id | None

    @model_validator(mode="after")
    def _exactly_one_input(self) -> Self:
        if (self.text is None) == (self.chip_id is None):
            raise ValueError("exactly one of text or chip_id is required")
        return self


class CheckinAcceptedResponse(ContractModel):
    """Acknowledgement that a check-in is being processed, with the scene to start loading.

    IN: result_id, direction. OUT: frozen CheckinAcceptedResponse.
    FAILS-WITH: ValidationError from either field.
    """

    result_id: Id
    direction: RevealDirection


class CheckinPollResponse(ContractModel):
    """Poll answer: pending with no result, or ready with exactly one result.

    IN: status, result. OUT: frozen CheckinPollResponse.
    FAILS-WITH: ValidationError when ready has no result or pending has one.
    """

    status: Literal["pending", "ready"]
    result: CheckinResult | None

    @model_validator(mode="after")
    def _status_matches_result(self) -> Self:
        if (self.status == "ready") != (self.result is not None):
            raise ValueError("status is ready if and only if a result is present")
        return self
