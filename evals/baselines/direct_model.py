"""
Purpose: Direct-choice baseline for the C18 eval. The same small model sees the check-in and the
    eligible notes and names one note id or none, with no harness around it.
Input: check_in (str), candidates (Sequence[Contribution], already C2-eligible), client
    (ModelClient), prompt (the template text from prompt.load_prompt).
Output: The chosen contribution id, or None.
Called by: evals/run_eval.py (for direct_small and direct_large).
Calls: evals.baselines.prompt, backend.app.contracts, backend.app.models.adapter (ModelClient only).
If it breaks check: .kiro/specs/eval-harness-c18/requirements.md Requirement 5. The model reply is
    parsed once into DirectChoice by C5. An id outside `candidates` raises, it is never replaced.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from backend.app.contracts._base import ContractModel, Id
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.models.adapter import ModelClient
from evals.baselines.prompt import render_prompt

__all__ = ["COMPONENT", "TASK", "DirectChoice", "choose"]

COMPONENT: Final[str] = "C18"
TASK: Final[str] = "c18_direct_choice"


class DirectChoice(ContractModel):
    """The one reply shape the direct baseline accepts.

    IN: chosen_id (a contribution id or null).
    OUT: frozen DirectChoice. FAILS-WITH: ValidationError on a blank id or any extra field.
    """

    chosen_id: Id | None


async def choose(
    *,
    check_in: str,
    candidates: Sequence[Contribution],
    client: ModelClient,
    prompt: str,
) -> str | None:
    """Ask the model to choose one candidate or none.

    IN: check_in (non-empty str), candidates (Sequence of Contribution), client (ModelClient),
        prompt (template text).
    OUT: a candidate id, or None for a none choice.
    FAILS-WITH: AppError with component C18 and step direct_small_verify_choice when the reply
        names an id outside candidates; step validate_arguments for a bad argument; any AppError
        from the client is raised unchanged.
    """
    if not isinstance(check_in, str) or check_in == "":
        raise AppError(
            component=COMPONENT,
            step="validate_arguments",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="check_in must be a non-empty string",
            retryable=False,
        )
    rendered = render_prompt(prompt, check_in, candidates)
    reply = await client.generate(task=TASK, prompt=rendered, response_model=DirectChoice)
    if reply.chosen_id is not None and all(c.id != reply.chosen_id for c in candidates):
        raise AppError(
            component=COMPONENT,
            step="direct_small_verify_choice",
            code=ErrorCode.TRUST_VIOLATION,
            message_dev="the model named a note outside the eligible set",
            retryable=False,
        )
    return reply.chosen_id