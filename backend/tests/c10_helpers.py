"""C10 test support: a fake model client, valid C1 builders, call helpers, and output capture.
Purpose: Give every C10 test file one way to call `decide_fit` without a network, build valid
    contributions, shortlists, intents and decisions, and capture log, print, and warning output.
Input: C1 fixture builders, scripted replies or errors, and `FIXTURE:` check-in text.
Output: `FakeClient`, `note`, `shortlist`, `intent`, `verdict`, `invoke`, `fail`, `capture_output`.
Called by: The C10 unit, property, and adversarial tests.
Calls: `backend.app.harness.fit`, `backend.app.contracts.*`, and the standard library.
If it breaks check: `.kiro/specs/c10-fit-decision/requirements.md` (Requirements 3, 6, 7).
    Every synthetic text starts with `FIXTURE:`. Ids contain no whitespace so C1 accepts them.
    The template placeholders are {checkin_text}, {intent_section}, {candidates_section}.
"""
# ruff: noqa: I001  (import order of backend.app.harness flips once C10 exists; keep lint stable)
from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import Decision
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import (
    make_candidate_shortlist,
    make_contribution,
    make_decision,
    make_index_card,
    make_intent_card,
)
from backend.app.contracts.intent import IntentCard
from backend.app.contracts.pipeline import CandidateShortlist
from backend.app.contracts.vocab import DecisionTier, ErrorCode
from backend.app.harness.fit import decide_fit

ROOT = Path(__file__).resolve().parents[2]
FIT_SRC = ROOT / "backend" / "app" / "harness" / "fit.py"
REAL_TEMPLATE = ROOT / "backend" / "app" / "prompts" / "fit_decide.txt"

TEMPLATE = (
    "FIXTURE-TEMPLATE checkin=<<{checkin_text}>> INTENT[{intent_section}] "
    "NOTES[{candidates_section}] END"
)
CHECKIN = "FIXTURE: I slipped in front of everyone today"
VALIDATION = ErrorCode.VALIDATION_ERROR
INVALID = ErrorCode.MODEL_INVALID_OUTPUT
MODEL_ERRORS = [
    ErrorCode.MODEL_INVALID_OUTPUT,
    ErrorCode.MODEL_TIMEOUT,
    ErrorCode.MODEL_RATE_LIMIT,
    ErrorCode.MODEL_PROVIDER_ERROR,
]


class FakeClient:
    """Records every call and returns a scripted reply, or raises a scripted error."""

    def __init__(self, reply: Any = None, error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def generate(self, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls.append({"task": task, "prompt": prompt, "response_model": response_model})
        if self.error is not None:
            raise self.error
        return self.reply


def note(cid: str, **overrides: Any) -> Contribution:
    """A valid contribution. The text is unique per id unless overridden."""
    base: dict[str, Any] = {
        "id": cid,
        "text": f"FIXTURE: words of {cid}",
        "index_card": make_index_card(contribution_id=cid),
    }
    return make_contribution(**{**base, **overrides})


def shortlist(*items: Contribution) -> CandidateShortlist:
    return make_candidate_shortlist(
        candidates=list(items), allowed_ids=frozenset(c.id for c in items)
    )


def intent(**overrides: Any) -> IntentCard:
    return make_intent_card(**overrides)


def verdict(tier: DecisionTier = DecisionTier.STRONG, cid: str | None = "c_a", **overrides: Any) -> Decision:
    """A valid Decision; a `none` tier carries no id."""
    base: dict[str, Any] = {"decision": tier, "contribution_id": None if tier is DecisionTier.NONE else cid}
    return make_decision(**{**base, **overrides})


def error(code: ErrorCode, component: str = "C5", step: str = "call_model") -> AppError:
    return AppError(
        component=component, step=step, code=code, message_dev="FIXTURE: provider said no", retryable=code is ErrorCode.MODEL_TIMEOUT
    )


def invoke(
    client: Any,
    *,
    checkin: Any = CHECKIN,
    card: Any = None,
    candidates: Any = None,
    template: Any = TEMPLATE,
) -> Decision:
    chosen_card = intent() if card is None else card
    chosen = shortlist(note("c_a")) if candidates is None else candidates
    return asyncio.run(decide_fit(checkin, chosen_card, chosen, client, template))


def fail(client: Any, step: str, code: ErrorCode, **kwargs: Any) -> AppError:
    """Call `decide_fit`, expect a C10 AppError with this step and code, and return it."""
    try:
        invoke(client, **kwargs)
    except AppError as err:
        assert (err.component, err.step, err.code, err.retryable) == ("C10", step, code, False)
        return err
    raise AssertionError(f"expected AppError at step {step}, but decide_fit returned a value")


@dataclass
class Captured:
    logs: list[str] = field(default_factory=list)
    printed: str = ""
    warned: list[str] = field(default_factory=list)


@contextmanager
def capture_output() -> Iterator[Captured]:
    """Collect every log record (all fields), stdout, stderr, and warnings from the block."""
    cap = Captured()

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            cap.logs.append(repr(record.__dict__) + record.getMessage())

    handler = _Handler(level=1)
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(1)
    out, err = io.StringIO(), io.StringIO()
    try:
        with warnings.catch_warnings(record=True) as seen, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            warnings.simplefilter("always")
            yield cap
            cap.warned.extend(str(w.message) for w in seen)
    finally:
        cap.printed = out.getvalue() + err.getvalue()
        root.removeHandler(handler)
        root.setLevel(old_level)
