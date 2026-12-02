"""C8 test support: a fake model client, reply builders, call helpers, and output capture.
Purpose: Give every C8 test file one way to call `read_intent` without a network, build valid and
    deliberately off-menu replies, and capture log, print, and warning output.
Input: C1 fixture builders, scripted replies or errors, and `FIXTURE:` check-in text.
Output: A fake client, reply and manifest builders, `invoke` and `fail` helpers, `capture_output`.
Called by: The C8 unit, property, and adversarial tests.
Calls: `backend.app.harness.intent`, `backend.app.contracts.*`, and the standard library.
If it breaks check: `.kiro/specs/c8-intent-reader-scene-director/requirements.md`.
    Every synthetic text starts with `FIXTURE:`. The template placeholders are {checkin_text},
    {people_section}, {scene_menu} (design.md). An empty people section renders as "" (design.md).
"""
# ruff: noqa: I001  (import order of backend.app.harness flips once C8 exists; keep lint stable)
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

from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import (
    make_intent_and_direction,
    make_intent_card,
    make_person,
    make_reveal_direction,
    make_scene_entry,
    make_scene_manifest,
)
from backend.app.contracts.intent import IntentAndDirection, RevealDirection
from backend.app.contracts.people import Person
from backend.app.contracts.scenes import SceneManifest
from backend.app.contracts.vocab import ErrorCode, SceneId
from backend.app.harness.intent import read_intent

ROOT = Path(__file__).resolve().parents[2]
INTENT_SRC = ROOT / "backend" / "app" / "harness" / "intent.py"
REAL_TEMPLATE = ROOT / "backend" / "app" / "prompts" / "intent_direction.txt"

TEMPLATE = "FIXTURE-TEMPLATE checkin=<<{checkin_text}>> PEOPLE[{people_section}] MENU[{scene_menu}] END"
CHECKIN = "FIXTURE: I slipped in front of everyone today"
UNKNOWN_SCENE = "FIXTURE-unknown-scene"

PEOPLE: list[Person] = [
    make_person(id="p_maya", name="FIXTURE: Maya"),
    make_person(id="p_sam", name="FIXTURE: Sam", avatar_key="sam"),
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


def reply(*, intent: dict[str, Any] | None = None, direction: dict[str, Any] | None = None) -> IntentAndDirection:
    """A valid reply (C1-validated); keyword overrides go to the intent or direction builder."""
    return make_intent_and_direction(
        intent=make_intent_card(**(intent or {})),
        direction=make_reveal_direction(**(direction or {})),
    )


def off_menu_reply(**direction_fields: Any) -> IntentAndDirection:
    """A reply whose direction skips C1 validation, standing in for a value outside the menu."""
    fields = {**make_reveal_direction().model_dump(), **direction_fields}
    direction = RevealDirection.model_construct(**fields)
    return IntentAndDirection.model_construct(intent=make_intent_card(), direction=direction)


def manifest_with_captions(tag: str) -> SceneManifest:
    """A valid manifest whose captions are unique per scene and index, so they can be located."""
    return make_scene_manifest(
        scenes=[
            make_scene_entry(id=s, captions=[f"FIXTURE: {tag} {s.value} line {i}" for i in range(6)])
            for s in SceneId
        ]
    )


def invoke(
    client: Any,
    *,
    checkin: Any = CHECKIN,
    people: Any = None,
    manifest: Any = None,
    template: Any = TEMPLATE,
) -> IntentAndDirection:
    chosen = make_scene_manifest() if manifest is None else manifest
    return asyncio.run(read_intent(checkin, people, chosen, client, template))


def fail(client: Any, step: str, code: ErrorCode, **kwargs: Any) -> AppError:
    """Call `read_intent`, expect a C8 AppError with this step and code, and return it."""
    try:
        invoke(client, **kwargs)
    except AppError as err:
        assert (err.component, err.step, err.code, err.retryable) == ("C8", step, code, False)
        return err
    raise AssertionError(f"expected AppError at step {step}, but read_intent returned a value")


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
