"""
Purpose: Shared strict base model and string types for every C1 contract.
Input: Untrusted dicts or JSON validated by the subclasses of ContractModel.
Output: Frozen, strict Pydantic models; the Id, Text, Label, and Locator field types.
Called by: Every other module in backend/app/contracts/.
Calls: pydantic and the standard library only.
If it breaks check: ContractModel.model_config, then _non_blank_no_nul and _no_nul, then the
    design section "Base class and shared types" in .kiro/specs/c1-contracts-and-fixtures/design.md.
"""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StrictStr, StringConstraints

NUL = "\x00"


def _no_nul(value: str) -> str:
    """IN: any str. OUT: the same str. FAILS-WITH: ValueError (a ValidationError) on NUL."""
    if NUL in value:
        raise ValueError("value must not contain a NUL character")
    return value


def _non_blank_no_nul(value: str) -> str:
    """IN: any str. OUT: the same str, never stripped or normalized.

    FAILS-WITH: ValueError (a ValidationError) when the value has no non-whitespace
    character or contains a NUL character.
    """
    if not value.strip():
        raise ValueError("value must contain a non-whitespace character")
    return _no_nul(value)


def require_distinct_parties(sender_id: str, recipient_id: str) -> None:
    """IN: two ids. OUT: None. FAILS-WITH: ValueError (a ValidationError) when they are equal."""
    if sender_id == recipient_id:
        raise ValueError("sender_id and recipient_id must differ")


class ContractModel(BaseModel):
    """Base for every contract: unknown keys fail, instances are frozen and re-validated.

    IN: a mapping, JSON, or model instance. OUT: a frozen instance.
    FAILS-WITH: pydantic.ValidationError only.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
        validate_default=True,
        str_strip_whitespace=False,
    )


Id = Annotated[
    StrictStr,
    StringConstraints(min_length=1, pattern=r"^\S+$"),
    AfterValidator(_no_nul),
]
Text = Annotated[StrictStr, AfterValidator(_non_blank_no_nul)]
Label = Text
Locator = Annotated[StrictStr, StringConstraints(min_length=1), AfterValidator(_no_nul)]
