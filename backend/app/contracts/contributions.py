"""
Purpose: Contracts for index cards, stored contributions, and new contributions.
Input: Dicts or JSON from the database layer, the index-card writer, or the seed data.
Output: Frozen IndexCard, Contribution, and ContributionCreate models.
Called by: C2, C4, C6, C7, C9, C10, C12, C13, C14 and the CandidateShortlist contract.
Calls: _base (ContractModel, Id, Label, Locator, Text, require_distinct_parties), vocab, pydantic.
If it breaks check: docs/build_guide.md sections 1.4 and 1.5. Contribution text is verbatim
    sender words: it is never stripped or normalized, and no written_at field exists here.
"""

from typing import Self

from pydantic import AwareDatetime, StrictBool, model_validator

from ._base import ContractModel, Id, Label, Locator, Text, require_distinct_parties
from .vocab import ContributionType, EmotionalJob, Situation, Tone


class IndexCard(ContractModel):
    """Private tags and summary for one contribution. Never shown to a recipient.

    IN: contribution_id, non-blank summary, enum tag lists, reveal_safe, media_text.
    OUT: frozen IndexCard. FAILS-WITH: ValidationError on a blank summary or a tag that is
    not a vocabulary member.
    """

    contribution_id: Id
    summary: Label
    emotional_jobs: list[EmotionalJob]
    suits: list[Situation]
    avoid_when: list[Situation]
    tone: list[Tone]
    reveal_safe: StrictBool
    media_text: Label | None


class Contribution(ContractModel):
    """A stored note, photo, voice recording, or memory.

    IN: the stored fields, with text exactly as the sender wrote it.
    OUT: frozen Contribution. FAILS-WITH: ValidationError on blank or NUL text, a naive
    unlock_at, or sender_id equal to recipient_id.
    """

    id: Id
    sender_id: Id
    recipient_id: Id
    type: ContributionType
    text: Text
    media_path: Locator | None
    caption: Label | None
    event_id: Id | None
    unlock_at: AwareDatetime | None
    index_card: IndexCard | None
    reveal_safe: StrictBool

    @model_validator(mode="after")
    def _parties_differ(self) -> Self:
        require_distinct_parties(self.sender_id, self.recipient_id)
        return self


class ContributionCreate(ContractModel):
    """A contribution before it is stored.

    IN: the writable fields, with text exactly as the sender wrote it.
    OUT: frozen ContributionCreate. FAILS-WITH: same rules as Contribution.
    """

    sender_id: Id
    recipient_id: Id
    type: ContributionType
    text: Text
    media_path: Locator | None
    caption: Label | None
    event_id: Id | None
    unlock_at: AwareDatetime | None

    @model_validator(mode="after")
    def _parties_differ(self) -> Self:
        require_distinct_parties(self.sender_id, self.recipient_id)
        return self
