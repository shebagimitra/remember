"""
Purpose: Contracts for eval scenarios, single eval runs, and the summary report.
Input: JSON from evals/scenarios.json and the eval runner.
Output: Frozen EvalScenario, EvalRunResult, and EvalSummaryReport models.
Called by: C18 and the eval crew.
Calls: _base (ContractModel, Id, Label, Text), pydantic.
If it breaks check: docs/build_guide.md section 1.12. Reports hold raw counts only.
"""

from typing import Literal

from pydantic import Field, StrictInt

from ._base import ContractModel, Id, Label, Text


class EvalScenario(ContractModel):
    """One check-in scenario with the answers a reviewer accepts and forbids.

    IN: id, split, check_in, recipient_id, filters, acceptable, must_not_show.
    OUT: frozen EvalScenario. FAILS-WITH: ValidationError on a split other than dev or heldout.
    """

    id: Id
    split: Literal["dev", "heldout"]
    check_in: Text
    recipient_id: Id
    person_filter_id: Id | None
    event_id: Id | None
    acceptable: list[Id]
    must_not_show: list[Id]


class EvalRunResult(ContractModel):
    """The outcome of one approach on one scenario in one repeat.

    IN: scenario_id, approach, repeat_index, chosen_id, verdict, latency_ms.
    OUT: frozen EvalRunResult. FAILS-WITH: ValidationError on an unknown approach or verdict,
    or on a negative or non-integer repeat_index or latency_ms.
    """

    scenario_id: Id
    approach: Literal["similarity", "direct_small", "harness", "direct_large"]
    repeat_index: StrictInt = Field(ge=0)
    chosen_id: Id | None
    verdict: Literal["acceptable", "unsuitable", "pass_correct", "error"]
    latency_ms: StrictInt = Field(ge=0)


class EvalSummaryReport(ContractModel):
    """Raw tallies for one eval run. No rates or rankings are stored.

    IN: run_id, split, model_name, repeats, raw_counts, consistency_counts.
    OUT: frozen EvalSummaryReport. FAILS-WITH: ValidationError on a non-integer tally.
    """

    run_id: Id
    split: Id
    model_name: Label
    repeats: StrictInt
    raw_counts: dict[str, dict[str, StrictInt]]
    consistency_counts: dict[str, StrictInt]
