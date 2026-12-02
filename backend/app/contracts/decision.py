"""
Purpose: Contracts for the fit decision and for every possible check-in result.
Input: Model output JSON (Decision) or trust-layer results (RevealPayload and the others).
Output: Frozen Decision, RevealPayload, NonePayload, CrisisPayload, ErrorPayload, the
    CheckinResult union, CHECKIN_RESULT_ADAPTER, and error_payload_from.
Called by: C5, C6, C10, C11, C12, C15, C16, C17, C18.
Calls: _base, errors (AppError, RESTING_MESSAGE, RestingMessage), vocab, pydantic.
If it breaks check: docs/build_guide.md sections 1.8 and 1.9. No field here may hold a count,
    a written_at, an index card, or check-in text; RevealPayload.text is verbatim sender words.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, TypeAdapter, model_validator

from ._base import ContractModel, Id, Label, Locator, Text
from .errors import RESTING_MESSAGE, AppError, RestingMessage
from .vocab import ContributionType, DecisionTier, ErrorCode


class Decision(ContractModel):
    """The fit step's choice. It proposes; the trust layer verifies.

    IN: decision tier, contribution_id, reason, tone_ok.
    OUT: frozen Decision. FAILS-WITH: ValidationError when a none decision carries an id, or a
    strong or near decision has no valid id.
    """

    decision: DecisionTier
    contribution_id: Id | None
    reason: Label
    tone_ok: StrictBool

    @model_validator(mode="after")
    def _tier_matches_id(self) -> Self:
        if self.decision is DecisionTier.NONE:
            if self.contribution_id is not None:
                raise ValueError("a none decision must not carry a contribution_id")
        elif self.contribution_id is None:
            raise ValueError("a strong or near decision requires a contribution_id")
        return self


class RevealPayload(ContractModel):
    """Words revealed to the recipient, exactly as stored.

    IN: tier, optional framing, sender_name, type, verbatim text, media_url, caption.
    OUT: frozen RevealPayload. FAILS-WITH: ValidationError when a strong reveal carries framing,
    or on any field outside the documented set (including written_at).
    """

    kind: Literal["reveal"]
    tier: Literal["strong", "near"]
    framing: Label | None
    sender_name: Label
    type: ContributionType
    text: Text
    media_url: Locator | None
    caption: Label | None

    @model_validator(mode="after")
    def _strong_has_no_framing(self) -> Self:
        if self.tier == "strong" and self.framing is not None:
            raise ValueError("a strong reveal must not carry framing")
        return self


class NonePayload(ContractModel):
    """A valid decision not to reveal anything. The message depends only on the intent.

    IN: message, nudge_eligible. OUT: frozen NonePayload.
    FAILS-WITH: ValidationError on a blank message or a non-boolean flag.
    """

    kind: Literal["none"]
    message: Label
    nudge_eligible: StrictBool


class CrisisPayload(ContractModel):
    """The fixed human-support message shown when a crisis is flagged.

    IN: message. OUT: frozen CrisisPayload. FAILS-WITH: ValidationError on a blank message.
    """

    kind: Literal["crisis"]
    message: Label


class ErrorPayload(ContractModel):
    """A typed failure shown as the fixed resting message. Never a none decision.

    IN: code, message (only RESTING_MESSAGE), retryable.
    OUT: frozen ErrorPayload. FAILS-WITH: ValidationError on any other message.
    """

    kind: Literal["error"]
    code: ErrorCode
    message: RestingMessage
    retryable: StrictBool


CheckinResult = Annotated[
    RevealPayload | NonePayload | CrisisPayload | ErrorPayload,
    Field(discriminator="kind"),
]

CHECKIN_RESULT_ADAPTER: TypeAdapter[
    RevealPayload | NonePayload | CrisisPayload | ErrorPayload
] = TypeAdapter(CheckinResult)


def error_payload_from(err: AppError) -> ErrorPayload:
    """IN: an AppError. OUT: an ErrorPayload with only code, retryable, and the resting message.

    message_dev, component, and step are never copied. FAILS-WITH: nothing for a valid AppError.
    """
    return ErrorPayload.model_validate(
        {
            "kind": "error",
            "code": err.code,
            "message": RESTING_MESSAGE,
            "retryable": err.retryable,
        }
    )
