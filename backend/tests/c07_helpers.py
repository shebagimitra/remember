"""C7 test support: a fake model client, a C5-like raw-reply client, and capture helpers.
Purpose: Give every C7 test file one way to call `write_index_card` without a network, record
    what the writer sent, and capture log, print, and warning output.
Input: Contributions built with the C1 fixture builders and scripted replies or errors.
Output: Fake clients, a fixed prompt template, log capture, and source-file paths.
Called by: The C7 unit, property, and adversarial tests.
Calls: `backend.app.contracts.*`, and the standard library.
If it breaks check: `.kiro/specs/c7-index-card-writer/requirements.md` (requirements 1, 2, 8).
    Every synthetic text starts with `FIXTURE:`. The placeholder names {id}, {type}, {text},
    {caption} are an assumption (VERIFY item): the spec names the four inserted fields only.
"""
# ruff: noqa: I001  (import order of backend.app.harness flips once C7 exists; keep lint stable)
from __future__ import annotations

import logging
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.app.contracts.contributions import Contribution, IndexCard
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_contribution, make_index_card
from backend.app.contracts.vocab import ErrorCode

ROOT = Path(__file__).resolve().parents[2]
ENRICHMENT_SRC = ROOT / "backend" / "app" / "harness" / "enrichment.py"
REAL_TEMPLATE = ROOT / "backend" / "app" / "prompts" / "index_card.txt"

TEMPLATE = "FIXTURE-TEMPLATE id={id} | type={type} | text={text} | caption={caption} | END"


class FakeClient:
    """Records every call and returns a scripted card, or raises a scripted error."""

    def __init__(self, reply: Any = None, error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def generate(self, *, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls.append({"task": task, "prompt": prompt, "response_model": response_model})
        if self.error is not None:
            raise self.error
        return self.reply


class RawClient:
    """Mimics C5: parses a raw JSON reply once into `response_model`, else raises an AppError."""

    def __init__(self, raw: str) -> None:
        self.raw = raw
        self.calls = 0

    async def generate(self, *, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls += 1
        try:
            return response_model.model_validate_json(self.raw)
        except ValidationError as exc:
            raise AppError(
                component="C5",
                step="parse_output",
                code=ErrorCode.MODEL_INVALID_OUTPUT,
                message_dev="FIXTURE: reply did not match the response model",
                retryable=False,
            ) from exc


def card_for(contribution: Contribution, **overrides: Any) -> IndexCard:
    return make_index_card(contribution_id=contribution.id, **overrides)


def contribution(cid: str = "c_fix_1", **overrides: Any) -> Contribution:
    return make_contribution(id=cid, **overrides)


@contextmanager
def capture_output() -> Iterator[tuple[list[str], list[warnings.WarningMessage]]]:
    """Collect formatted log records and warnings raised inside the block."""
    lines: list[str] = []
    caught: list[warnings.WarningMessage] = []

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage() + " " + repr(record.__dict__.get("args")))

    handler = _Handler(level=1)
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(1)
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            yield lines, caught
            caught.extend(seen)
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
