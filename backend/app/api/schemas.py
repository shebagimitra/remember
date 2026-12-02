"""
Purpose: C12-local request and response models and constants that C1 does not provide.
Input: JSON bodies of POST /api/nudges and the values the handlers build.
Output: Frozen contract models (no count field, no reason field) and the API constants.
Called by: backend.app.api.routes and the C12 tests.
Calls: backend.app.contracts (ContractModel, Id, ContributionType).
If it breaks check: .kiro/specs/c12-api-layer/design.md (Data Models). No model here may carry a
    count, a contribution, an index card, or free text from a model.
"""

from __future__ import annotations

from typing import Final, Literal

from backend.app.contracts._base import ContractModel, Id
from backend.app.contracts.vocab import ContributionType

__all__ = [
    "ALLOWED_CONTRIBUTION_TYPES",
    "CHIP_CHECKIN_UNITS",
    "COMPONENT",
    "NUDGE_PROMPT",
    "SESSION_HEADER",
    "TEXT_CHECKIN_UNITS",
    "ContributionAcceptedResponse",
    "NudgeAcceptedResponse",
    "NudgeRequest",
    "ResetResponse",
]

COMPONENT: Final[str] = "C12"
SESSION_HEADER: Final[str] = "X-Session-Id"
ALLOWED_CONTRIBUTION_TYPES: Final[frozenset[ContributionType]] = frozenset(
    {ContributionType.NOTE, ContributionType.MEMORY, ContributionType.EVENT_NOTE}
)
NUDGE_PROMPT: Final[str] = (
    "What would you say to {recipient_name} on a day when a few kind words would help?"
)
TEXT_CHECKIN_UNITS: Final[int] = 2
CHIP_CHECKIN_UNITS: Final[int] = 1


class ContributionAcceptedResponse(ContractModel):
    """Acknowledgement of a stored contribution.

    IN: contribution_id. OUT: frozen ContributionAcceptedResponse. FAILS-WITH: ValidationError.
    """

    contribution_id: Id


class NudgeRequest(ContractModel):
    """A recipient's request to nudge a sender about a finished, empty-handed check-in.

    IN: result_id, sender_id. OUT: frozen NudgeRequest. FAILS-WITH: ValidationError on a bad id
    or an unknown key.
    """

    result_id: Id
    sender_id: Id


class NudgeAcceptedResponse(ContractModel):
    """Acknowledgement of a stored nudge.

    IN: nudge_id. OUT: frozen NudgeAcceptedResponse. FAILS-WITH: ValidationError.
    """

    nudge_id: Id


class ResetResponse(ContractModel):
    """Acknowledgement that a sandbox went back to the seed state.

    IN: status "reset". OUT: frozen ResetResponse. FAILS-WITH: ValidationError on any other value.
    """

    status: Literal["reset"]
