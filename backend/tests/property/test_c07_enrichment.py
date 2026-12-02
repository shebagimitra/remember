"""C7 property tests: the writer's always/never rules over generated flags, vocabularies, and texts.
Purpose: Check reveal_safe is never raised, the prompt template lists every enum member, and no
    error or log line ever contains private text or caption.
Input: Hypothesis-generated booleans, enum members, and FIXTURE-prefixed strings. No network.
Output: pytest pass/fail results with shrunk counterexamples.
Called by: `python scripts/verify.py --component c07`, `python scripts/verify.py`.
Calls: `backend.app.harness.enrichment`, `backend.app.contracts.*`, `backend.tests.c07_helpers`.
If it breaks check: `.kiro/specs/c7-index-card-writer/requirements.md` requirements 2.5, 4.5, 8.3.
"""
# ruff: noqa: I001  (import order of backend.app.harness flips once C7 exists; keep lint stable)
from __future__ import annotations

import asyncio
import re

from hypothesis import given
from hypothesis import strategies as st

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_index_card
from backend.app.contracts.vocab import ContributionType, EmotionalJob, Situation, Tone
from backend.app.harness.enrichment import load_index_card_prompt, write_index_card
from backend.tests.c07_helpers import (
    REAL_TEMPLATE,
    TEMPLATE,
    FakeClient,
    capture_output,
    card_for,
    contribution,
)

MEMBERS = [*EmotionalJob, *Situation, *Tone]
PRIVATE = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=8, max_size=40
).map(lambda s: "FIXTURE: " + s)


@given(model_flag=st.booleans(), contribution_flag=st.booleans())
def test_prop_reveal_safe_never_raised(model_flag: bool, contribution_flag: bool) -> None:
    c = contribution(reveal_safe=contribution_flag)
    card = asyncio.run(
        write_index_card(c, FakeClient(card_for(c, reveal_safe=model_flag)), TEMPLATE)
    )
    assert card.reveal_safe is (model_flag and contribution_flag)


@given(member=st.sampled_from(MEMBERS))
def test_prop_schema_block_lists_every_enum_member(member: EmotionalJob | Situation | Tone) -> None:
    text = load_index_card_prompt(REAL_TEMPLATE)
    value = member.value
    assert re.search(rf"(?<![a-z_]){re.escape(value)}(?![a-z_])", text)


@given(text=PRIVATE, caption=PRIVATE, ctype=st.sampled_from(list(ContributionType)))
def test_prop_errors_and_logs_never_contain_private_content(
    text: str, caption: str, ctype: ContributionType
) -> None:
    c = contribution(text=text, caption=caption, type=ctype)
    wrong = make_index_card(contribution_id="c_fix_OTHER")
    runs = [
        (c, FakeClient(wrong), TEMPLATE),
        (c, FakeClient(["not a card"]), TEMPLATE),
        (c, FakeClient(card_for(c)), "FIXTURE: no placeholders"),
        (c, FakeClient(card_for(c)), TEMPLATE),
    ]
    for args in runs:
        with capture_output() as (lines, _):
            try:
                asyncio.run(write_index_card(*args))
            except AppError as err:
                assert text not in str(err) and caption not in str(err)
        assert all(text not in line and caption not in line for line in lines)
