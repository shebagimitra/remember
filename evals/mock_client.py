"""
Purpose: Deterministic offline stand-in for the C5 ModelClient, used by `run_eval.py --dry-run`.
Input: generate(task, prompt, response_model) calls from the C18 approaches and from C11.
Output: Scripted replies. Every seventh direct-choice call (index 3, 10, ...) fails as invalid model
    output so the verdict `error` path is exercised; the fit step always answers none.
Called by: evals/run_eval.py.
Calls: backend.app.contracts (AppError, ErrorCode, fixtures builders), the standard library.
If it breaks check: .kiro/specs/eval-harness-c18/requirements.md Requirement 15. No network, no key,
    no randomness. Replies depend only on the call order and the prompt.
"""

from __future__ import annotations

import re
from typing import Any, Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_decision, make_intent_and_direction
from backend.app.contracts.vocab import DecisionTier, ErrorCode

__all__ = ["COMPONENT", "MockModelClient"]

COMPONENT: Final[str] = "C18"

_CANDIDATE_ID: Final[re.Pattern[str]] = re.compile(r"^\[(\S+)\] ", re.MULTILINE)


class MockModelClient:
    """Scripted ModelClient. Answers by task name and call order."""

    def __init__(self) -> None:
        self._direct_calls = 0

    async def generate(self, *, task: str, prompt: str, response_model: type[Any]) -> Any:
        """Return the scripted reply for `task`.

        IN: task (str), prompt (str), response_model (the contract class to build).
        OUT: an instance of response_model.
        FAILS-WITH: AppError with component C5 and code MODEL_INVALID_OUTPUT on the scripted invalid
            direct-choice call; AppError with component C18 and step mock_generate for an unknown task.
        """
        if task == "c18_direct_choice":
            index = self._direct_calls
            self._direct_calls += 1
            if index % 7 == 3:
                raise AppError(
                    component="C5",
                    step="call_model",
                    code=ErrorCode.MODEL_INVALID_OUTPUT,
                    message_dev="scripted invalid reply",
                    retryable=False,
                )
            ids = _CANDIDATE_ID.findall(prompt)
            chosen = ids[0] if ids and index % 2 == 0 else None
            return response_model.model_validate({"chosen_id": chosen})
        if task == "intent_direction":
            return make_intent_and_direction()
        if task == "fit_decide":
            return make_decision(decision=DecisionTier.NONE, contribution_id=None)
        raise AppError(
            component=COMPONENT,
            step="mock_generate",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="the mock client has no script for this task",
            retryable=False,
        )

    async def aclose(self) -> None:
        """Nothing to close."""