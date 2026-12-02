"""
Purpose: Contracts for the event context and the deterministic candidate shortlist.
Input: Contributions chosen by the eligibility and filter steps.
Output: Frozen EventContext and CandidateShortlist models.
Called by: C2, C6, C9, C10, C11.
Calls: _base (ContractModel, Id), contributions (Contribution), pydantic.
If it breaks check: docs/build_guide.md section 1.7. CandidateShortlist must never be reachable
    from an API model, because its size would reveal how many notes exist.
"""

from typing import Self

from pydantic import Field, model_validator

from ._base import ContractModel, Id
from .contributions import Contribution

MAX_CANDIDATES = 8


class EventContext(ContractModel):
    """Optional narrowing of a check-in to one event or one sender.

    IN: event_id, sender_filter_id. OUT: frozen EventContext.
    FAILS-WITH: ValidationError on a malformed id.
    """

    event_id: Id | None
    sender_filter_id: Id | None


class CandidateShortlist(ContractModel):
    """The only notes a fit decision may choose from.

    IN: candidates and the allowed_ids derived from them.
    OUT: frozen CandidateShortlist. FAILS-WITH: ValidationError when there are more than 8
    candidates, ids repeat, a candidate is not reveal_safe, or allowed_ids differs from the
    candidate ids.
    """

    candidates: list[Contribution] = Field(max_length=MAX_CANDIDATES)
    allowed_ids: frozenset[Id]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        ids = [candidate.id for candidate in self.candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("candidate ids must be unique")
        if not all(candidate.reveal_safe for candidate in self.candidates):
            raise ValueError("every candidate must have reveal_safe true")
        if self.allowed_ids != frozenset(ids):
            raise ValueError("allowed_ids must equal the set of candidate ids")
        return self
