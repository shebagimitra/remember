"""C11 test support: fake store and model client, valid C1 builders, run helpers, output capture.
Purpose: Give every C11 test file one way to run `start_checkin` without a network or a database,
    build valid pools, chips and replies, and capture log, print, and warning output.
Input: C1 fixture builders, scripted replies or errors, and `FIXTURE:` check-in text.
Output: `FakeStore`, `FakeClient`, builders, `run_checkin`, `Outcome`, and `capture_output`.
Called by: The C11 unit, property, and adversarial tests.
Calls: `backend.app.harness.pipeline`, `backend.app.contracts.*`, and the standard library.
If it breaks check: `.kiro/specs/c11-pipeline-orchestrator/requirements.md` (Requirements 1 to 8).
    Every synthetic text starts with `FIXTURE:`. Ids contain no whitespace so C1 accepts them.
    Task names sent to the client are `intent_direction` and `fit_decide` (spec, Requirement 3.2).
"""
# ruff: noqa: I001  (import order of backend.app.harness flips once C11 exists; keep lint stable)
from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from backend.app.contracts.api import CheckinRequest
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import Decision
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import (
    FIXTURE_NOW,
    make_contribution,
    make_decision,
    make_index_card,
    make_intent_and_direction,
    make_intent_card,
    make_person,
    make_reveal_direction,
    make_scene_manifest,
)
from backend.app.contracts.intent import IntentAndDirection
from backend.app.contracts.interactions import ChipDefinition
from backend.app.contracts.people import Person
from backend.app.contracts.vocab import DecisionTier, ErrorCode
from backend.app.harness.pipeline import CheckinStart, PipelineResources, start_checkin

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_SRC = ROOT / "backend" / "app" / "harness" / "pipeline.py"

NOW = FIXTURE_NOW
RECIPIENT = "p_maya"
SENDER = "p_sam"
OTHER_SENDER = "p_ann"
STRANGER = "p_lee"
SENDER_NAME = "FIXTURE: Sam"
CHIP_ID = "chip_fix_1"
CHIP_LABEL = "FIXTURE: chip rough day"
CHECKIN_ID = "chk_fix_1"
TEXT = "FIXTURE: I slipped in front of everyone today"
RESTING = "The demo is resting right now. Please try again in a moment."
VALIDATION = ErrorCode.VALIDATION_ERROR

INTENT_TEMPLATE = "FIXTURE-TEMPLATE checkin=<<{checkin_text}>> PEOPLE[{people_section}] MENU[{scene_menu}] END"
FIT_TEMPLATE = (
    "FIXTURE-TEMPLATE checkin=<<{checkin_text}>> INTENT[{intent_section}] NOTES[{candidates_section}] END"
)


class FakeClient:
    """Records `(task, prompt)` and returns or raises a scripted value per task name."""

    def __init__(
        self,
        intent: Any = None,
        fit: Any = None,
        events: list[str] | None = None,
        intent_gate: asyncio.Event | None = None,
    ) -> None:
        self.intent = intent_reply() if intent is None else intent
        self.fit = verdict() if fit is None else fit
        self.events = [] if events is None else events
        self.intent_gate = intent_gate
        self.calls: list[tuple[str, str]] = []

    @property
    def tasks(self) -> list[str]:
        return [task for task, _ in self.calls]

    def prompts(self, task: str | None = None) -> list[str]:
        return [p for t, p in self.calls if task is None or t == task]

    async def generate(self, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls.append((task, prompt))
        if task == "intent_direction":
            self.events.append("intent_start")
            if self.intent_gate is not None:
                await asyncio.wait_for(self.intent_gate.wait(), timeout=2)
            self.events.append("intent_end")
            reply = self.intent
        elif task == "fit_decide":
            reply = self.fit
        else:
            raise AssertionError(f"unexpected model task {task!r}")
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeStore:
    """Implements the `CheckinStore` protocol and records every call, in order."""

    def __init__(
        self,
        people: list[Person] | None = None,
        pool: list[Contribution] | None = None,
        *,
        events: list[str] | None = None,
        gate: asyncio.Event | None = None,
        people_error: Exception | None = None,
        pool_error: Exception | None = None,
    ) -> None:
        self.people = people_list() if people is None else people
        self.pool = [note("c_a")] if pool is None else pool
        self.events = [] if events is None else events
        self.gate = gate
        self.people_error = people_error
        self.pool_error = pool_error
        self.calls: list[str] = []

    def list_people(self) -> list[Person]:
        self.calls.append("list_people")
        if self.people_error is not None:
            raise self.people_error
        return list(self.people)

    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]:
        self.calls.append("list_contributions_for_recipient")
        self.events.append("store_read")
        if self.gate is not None:
            self.gate.set()
        if self.pool_error is not None:
            raise self.pool_error
        return [c for c in self.pool if c.recipient_id == recipient_id]


def people_list() -> list[Person]:
    return [
        make_person(id=RECIPIENT, name="FIXTURE: Maya"),
        make_person(id=SENDER, name=SENDER_NAME),
        make_person(id=OTHER_SENDER, name="FIXTURE: Ann"),
        make_person(id=STRANGER, name="FIXTURE: Lee"),
    ]


def note(
    cid: str,
    *,
    text: str | None = None,
    summary: str | None = None,
    safe: bool = True,
    locked: bool = False,
    recipient: str = RECIPIENT,
    sender: str = SENDER,
    unlock_at: Any = None,
) -> Contribution:
    """A valid contribution. Text is unique per id unless given; `locked` unlocks a day after NOW."""
    card = make_index_card(contribution_id=cid, reveal_safe=safe, **({"summary": summary} if summary else {}))
    return make_contribution(
        id=cid,
        sender_id=sender,
        recipient_id=recipient,
        text=text if text is not None else f"FIXTURE: words of {cid}",
        index_card=card,
        reveal_safe=safe,
        unlock_at=NOW + timedelta(days=1) if locked else unlock_at,
    )


def intent_reply(*, crisis: bool = False, direction: Any = None, **intent: Any) -> IntentAndDirection:
    return make_intent_and_direction(
        intent=make_intent_card(crisis_flag=crisis, **intent),
        direction=make_reveal_direction() if direction is None else direction,
    )


def verdict(tier: DecisionTier = DecisionTier.STRONG, cid: str | None = "c_a", **overrides: Any) -> Decision:
    base: dict[str, Any] = {"decision": tier, "contribution_id": None if tier is DecisionTier.NONE else cid}
    return make_decision(**{**base, **overrides})


def chip(chip_id: str = CHIP_ID, *, crisis: bool = False, label: str = CHIP_LABEL) -> ChipDefinition:
    return ChipDefinition.model_validate(
        {
            "id": chip_id,
            "label": label,
            "emotional_job": "comfort",
            "default_scene": "lantern",
            "preset_intent": intent_reply(crisis=crisis, direction=make_reveal_direction(caption_id=3)),
        }
    )


def request_for(
    text: str | None = TEXT, chip_id: str | None = None, recipient: str = RECIPIENT, person_filter_id: str | None = None
) -> CheckinRequest:
    return CheckinRequest.model_validate(
        {
            "recipient_id": recipient,
            "text": None if chip_id else text,
            "chip_id": chip_id,
            "person_filter_id": person_filter_id,
        }
    )


def resources(*chips: ChipDefinition) -> PipelineResources:
    return PipelineResources(
        manifest=make_scene_manifest(),
        chips=tuple(chips) if chips else (chip(),),
        intent_prompt=INTENT_TEMPLATE,
        fit_prompt=FIT_TEMPLATE,
    )


def error(code: ErrorCode, component: str = "C5", step: str = "call_model") -> AppError:
    return AppError(
        component=component,
        step=step,
        code=code,
        message_dev="FIXTURE: provider said no",
        retryable=code is ErrorCode.MODEL_TIMEOUT,
    )


def defaults() -> dict[str, Any]:
    return {
        "request": request_for(),
        "now": NOW,
        "store": FakeStore(),
        "client": FakeClient(),
        "resources": resources(),
        "checkin_id": CHECKIN_ID,
    }


@dataclass
class Outcome:
    start: CheckinStart
    result: Any
    store_calls_at_return: list[str]
    args: dict[str, Any]

    @property
    def store(self) -> FakeStore:
        return self.args["store"]  # type: ignore[no-any-return]

    @property
    def client(self) -> FakeClient:
        return self.args["client"]  # type: ignore[no-any-return]


async def run_args(args: dict[str, Any]) -> Outcome:
    start = await start_checkin(**args)
    snapshot = list(getattr(args["store"], "calls", []))
    return Outcome(start, await start.result, snapshot, args)


def run_checkin(**overrides: Any) -> Outcome:
    """Run one check-in to its result. Keyword overrides replace the default arguments."""
    return asyncio.run(run_args({**defaults(), **overrides}))


def fail_validation(step: str, **overrides: Any) -> AppError:
    """Expect an immediate C11 AppError at `step` with zero store and client calls."""
    args = {**defaults(), **overrides}
    try:
        asyncio.run(run_args(args))
    except AppError as err:
        assert (err.component, err.step, err.code, err.retryable) == ("C11", step, VALIDATION, False)
        for fake in ("store", "client"):
            assert not getattr(args[fake], "calls", []), f"{fake} was called before validation failed"
        return err
    raise AssertionError(f"expected AppError at step {step}, but start_checkin returned")


@dataclass
class Captured:
    logs: list[str] = field(default_factory=list)
    printed: str = ""
    warned: list[str] = field(default_factory=list)

    def everything(self) -> str:
        return "\n".join([*self.logs, self.printed, *self.warned])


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
