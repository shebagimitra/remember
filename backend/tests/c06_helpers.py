"""C6 test support: fixture builders and the exact message texts the spec fixes.
Purpose: Give every C6 test file one way to build contributions, shortlists (valid and forged past
    the C1 validators), people maps, and a default call to `verify_and_build_result`.
Input: Keyword overrides. Every synthetic text field starts with `FIXTURE:`.
Output: Valid C1 models, forged `CandidateShortlist` instances, and expected message strings.
Called by: The C6 unit, property, and adversarial tests.
Calls: `backend.app.harness.trust.verify_and_build_result`, `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c6-trust-layer/requirements.md` (message texts in requirements
    3, 4, 5 and 6). The literals here are copied from the spec on purpose: tests must not import
    them from the module under test.
"""

# ruff: noqa: I001  (import order of backend.app.harness flips once C6 exists; keep lint stable)
from __future__ import annotations

from typing import Any

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import CrisisPayload
from backend.app.contracts.fixtures import (
    make_candidate_shortlist,
    make_contribution,
    make_decision,
    make_index_card,
    make_intent_card,
    make_person,
)
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.pipeline import CandidateShortlist
from backend.app.contracts.people import Person
from backend.app.contracts.vocab import ContributionType, DecisionTier, IntentPreference
from backend.app.harness.trust import verify_and_build_result

SENDER = "p_sam"
OTHER_SENDER = "p_ann"
RECIPIENT = "p_maya"
SENDER_NAME = "FIXTURE: Sam"
OTHER_SENDER_NAME = "FIXTURE: Ann"
RECIPIENT_NAME = "FIXTURE: Maya"
CHOSEN_ID = "c_fix_1"
CHOSEN_TEXT = "FIXTURE: You did great today."
PRIVATE_SUMMARY = "FIXTURE: PRIVATE-SUMMARY-9Q"

NONE_SPACE = "Take all the space you need. We'll be here whenever you want to come back."
NONE_CROSS = "Nothing to show for this today. Try again tomorrow, or ask in a different way."
CRISIS = (
    "It sounds like you are carrying something very heavy. Please reach out to someone you "
    "trust or a local crisis line right now. You deserve support from a real person."
)
CRISIS_RESULT = CrisisPayload.model_validate({"kind": "crisis", "message": CRISIS})


def none_named(person: str) -> str:
    return f"{person} hasn't written something about this yet, but they might soon. Try again tomorrow."


def near_framing(sender_name: str) -> str:
    return f"This wasn't written for today, but {sender_name} left it for you."


def nudge_prompt(recipient_name: str, topic_label: str) -> str:
    return f"What would you say to {recipient_name} on a day when {topic_label}?"


def expected_none_message(intent: IntentCard) -> str:
    if intent.preference is IntentPreference.SPACE:
        return NONE_SPACE
    if intent.person_requested is not None:
        return none_named(intent.person_requested)
    return NONE_CROSS


def contribution(cid: str = CHOSEN_ID, **overrides: Any) -> Contribution:
    base: dict[str, Any] = {
        "id": cid,
        "sender_id": SENDER,
        "recipient_id": RECIPIENT,
        "text": CHOSEN_TEXT if cid == CHOSEN_ID else f"FIXTURE: words of {cid}",
        "index_card": make_index_card(contribution_id=cid, summary=PRIVATE_SUMMARY),
    }
    return make_contribution(**{**base, **overrides})


def pool(*items: Contribution) -> CandidateShortlist:
    """A valid shortlist (at most eight, all reveal_safe)."""
    return make_candidate_shortlist(
        candidates=list(items), allowed_ids=frozenset(c.id for c in items)
    )


def forged_pool(
    items: list[Contribution], allowed_ids: frozenset[str] | None = None
) -> CandidateShortlist:
    """A shortlist built past the C1 validators: unsafe notes, more than eight, or bad ids."""
    ids = frozenset(c.id for c in items) if allowed_ids is None else allowed_ids
    return CandidateShortlist.model_construct(candidates=items, allowed_ids=ids)


def big_pool(size: int) -> CandidateShortlist:
    items = [contribution(f"c_pool_{i}") for i in range(size)]
    return forged_pool(items)


def people(extra: int = 0) -> dict[str, Person]:
    """Sender, other sender, recipient, plus `extra` unrelated people."""
    result = {
        SENDER: make_person(id=SENDER, name=SENDER_NAME),
        OTHER_SENDER: make_person(id=OTHER_SENDER, name=OTHER_SENDER_NAME),
        RECIPIENT: make_person(id=RECIPIENT, name=RECIPIENT_NAME),
    }
    for i in range(extra):
        pid = f"p_extra_{i}"
        result[pid] = make_person(id=pid, name=f"FIXTURE: Extra {i}")
    return result


def intent(**overrides: Any) -> IntentCard:
    return make_intent_card(**overrides)


def decision(tier: DecisionTier = DecisionTier.STRONG, **overrides: Any) -> Any:
    base: dict[str, Any] = {"decision": tier}
    if tier is DecisionTier.NONE:
        base["contribution_id"] = None
    return make_decision(**{**base, **overrides})


def defaults() -> dict[str, Any]:
    return {
        "decision": decision(),
        "shortlist": pool(contribution()),
        "intent": intent(),
        "people_map": people(),
        "error": None,
        "recipient_id": RECIPIENT,
        "nudge_sender_id": SENDER,
        "nudge_id": "n_fix_1",
    }


def call(**overrides: Any) -> Any:
    return verify_and_build_result(**{**defaults(), **overrides})


__all__ = [
    "CHOSEN_ID",
    "CHOSEN_TEXT",
    "ContributionType",
    "CRISIS",
    "CRISIS_RESULT",
    "NONE_CROSS",
    "NONE_SPACE",
    "OTHER_SENDER",
    "OTHER_SENDER_NAME",
    "PRIVATE_SUMMARY",
    "RECIPIENT",
    "RECIPIENT_NAME",
    "SENDER",
    "SENDER_NAME",
    "big_pool",
    "call",
    "contribution",
    "decision",
    "defaults",
    "expected_none_message",
    "forged_pool",
    "intent",
    "near_framing",
    "none_named",
    "nudge_prompt",
    "people",
    "pool",
]
