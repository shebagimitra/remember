"""
Purpose: Contracts for people and the sender-to-recipient relationships between them.
Input: Dicts or JSON from the database layer, the seed data, or an API request.
Output: Frozen Person and Relationship models.
Called by: C2, C4, C11, C12, C13, C14 and the AppStateResponse contract.
Calls: _base (ContractModel, Id, Label, Text, require_distinct_parties), pydantic.
If it breaks check: docs/build_guide.md section 1.3 and tests in backend/tests/unit/test_c01.py.
"""

from typing import Self

from pydantic import model_validator

from ._base import ContractModel, Id, Label, Text, require_distinct_parties


class Person(ContractModel):
    """A person in the demo.

    IN: id, non-blank name, optional avatar_key. OUT: frozen Person.
    FAILS-WITH: ValidationError on a blank name or a malformed id.
    """

    id: Id
    name: Text
    avatar_key: Id | None


class Relationship(ContractModel):
    """A directed sender-to-recipient link.

    IN: sender_id, recipient_id, label. OUT: frozen Relationship.
    FAILS-WITH: ValidationError when sender_id equals recipient_id.
    """

    sender_id: Id
    recipient_id: Id
    label: Label

    @model_validator(mode="after")
    def _parties_differ(self) -> Self:
        require_distinct_parties(self.sender_id, self.recipient_id)
        return self
