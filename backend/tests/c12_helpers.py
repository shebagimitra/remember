"""C12 test support: fakes, a seeded sandbox builder, and a running `TestClient` environment.
Purpose: Give every C12 test file one way to build the API over a real C4 sandbox, the real C11
    pipeline, and fake model, sender flow, clocks, and sleeper, with no network and no real sleep.
Input: A temporary directory plus keyword overrides (pool size, limits, dwell, scripted replies).
Output: `Env` (client, deps, manager, fakes), error-envelope assertions, and polling helpers.
Called by: The C12 unit, property, adversarial, and integration tests.
Calls: `backend.app.main.create_app`, `backend.app.api.deps`, `backend.app.db`, `backend.tests.c04_helpers`,
    `backend.tests.c07_helpers`, `backend.tests.c11_helpers`, and `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c12-api-layer/design.md` (ApiSettings, ApiDependencies, SenderFlow).
    Every synthetic text starts with `FIXTURE:`. Ids contain no whitespace so C1 accepts them.
"""

# ruff: noqa: I001  (import order of backend.app.api flips once C12 exists; keep lint stable)
from __future__ import annotations

import asyncio
import itertools
import logging
import re
import threading
import time
from urllib.parse import unquote
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import ApiDependencies, ApiSettings
from backend.app.config import DbConfig, LimitConfig
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.decision import ErrorPayload
from backend.app.contracts.errors import RESTING_MESSAGE
from backend.app.contracts.fixtures import (
    FIXTURE_NOW,
    make_contribution,
    make_daily_prompt_card,
    make_index_card,
    make_interview_step_response,
    make_person,
)
from backend.app.contracts.vocab import IntentPreference
from backend.app.db import SandboxManager, build_seed_db
from backend.app.main import create_app
from backend.tests.c04_helpers import seed_people, seed_relationships
from backend.tests.c07_helpers import TEMPLATE as INDEX_CARD_TEMPLATE
from backend.tests.c11_helpers import (
    RECIPIENT,
    SENDER,
    TEXT,
    intent_reply,
    resources,
    verdict,
)

NOW = FIXTURE_NOW
HEADER = "X-Session-Id"
STRANGER = "p_zed"
RECIPIENT_NAME = "FIXTURE: p_maya"
SENDER_NAME = "FIXTURE: p_sam"
SECRET_TEXT = "FIXTURE: secret note text"
AUDIO_BYTES = b"FIXTURE: audio bytes"
OUTSIDE_TEXT = "FIXTURE: SECRET-OUTSIDE-MEDIA-DIR"
INDEX_HTML = "<html><body>FIXTURE: frontend index</body></html>"
ENVELOPE_KEYS = {"kind", "code", "message", "retryable"}
COUNT_TOKENS = (
    "count",
    "total",
    "size",
    "length",
    "number",
    "num",
    "pool",
    "remaining",
    "quantity",
)


def pool_notes(n: int) -> list[Contribution]:
    """`n` safe, unlocked notes from SENDER to RECIPIENT with unique FIXTURE text."""
    return [
        make_contribution(
            id=f"c_pool_{i}",
            sender_id=SENDER,
            recipient_id=RECIPIENT,
            text=f"FIXTURE: pool words {i}",
            index_card=make_index_card(contribution_id=f"c_pool_{i}", reveal_safe=True),
            reveal_safe=True,
        )
        for i in range(n)
    ]


def comfort_intent() -> Any:
    """An intent reply whose preference is not `space`, so a `none` result is nudge-eligible."""
    return intent_reply(preference=IntentPreference.COMFORT)


def space_intent() -> Any:
    return intent_reply(preference=IntentPreference.SPACE)


class FakeModel:
    """Scripted C5 client. A reply may be a value, an Exception, or a callable of the prompt."""

    def __init__(self, intent: Any = None, fit: Any = None, card: Any = None) -> None:
        self.intent = comfort_intent() if intent is None else intent
        self.fit = verdict(cid="c_pool_0") if fit is None else fit
        self.card = card
        self.calls: list[tuple[str, str]] = []
        self.entered: dict[str, threading.Event] = {}
        self.release: dict[str, threading.Event] = {}
        self.closed = False

    def tasks(self) -> list[str]:
        return [t for t, _ in self.calls]

    def gate(self, task: str) -> None:
        self.entered[task] = threading.Event()
        self.release[task] = threading.Event()

    def open_gates(self) -> None:
        for event in self.release.values():
            event.set()

    async def generate(self, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls.append((task, prompt))
        if task in self.release:
            self.entered[task].set()
            await asyncio.get_running_loop().run_in_executor(None, self.release[task].wait, 10)
        reply = {"intent_direction": self.intent, "fit_decide": self.fit, "index_card": self.card}[
            task
        ]
        if task == "index_card" and reply is None:
            found = re.search(r"id=(\S+) \|", prompt)
            assert found, "index card prompt must carry the contribution id"
            reply = make_index_card(contribution_id=found.group(1), reveal_safe=True)
        if callable(reply):
            reply = reply(prompt)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def aclose(self) -> None:
        self.closed = True


class FakeSenderFlow:
    """Records port calls and returns scripted values (or raises scripted errors)."""

    def __init__(self) -> None:
        self.step_result: Any = make_interview_step_response()
        self.prompt_result: Any = make_daily_prompt_card()
        self.step_calls: list[dict[str, Any]] = []
        self.prompt_calls: list[dict[str, Any]] = []

    async def next_step(
        self, request: Any, *, session_id: str, store: Any, now: datetime, client: Any
    ) -> Any:
        self.step_calls.append(
            {"request": request, "session_id": session_id, "now": now, "client": client}
        )
        if isinstance(self.step_result, Exception):
            raise self.step_result
        return self.step_result

    def daily_prompt(self, sender_id: str, *, store: Any, now: datetime) -> Any:
        self.prompt_calls.append({"sender_id": sender_id, "now": now})
        if isinstance(self.prompt_result, Exception):
            raise self.prompt_result
        return self.prompt_result


class ManualClocks:
    """Settable wall clock and monotonic ticker."""

    def __init__(self) -> None:
        self.wall = NOW
        self.tick = 1000.0

    def wall_clock(self) -> datetime:
        return self.wall

    def ticker(self) -> float:
        return self.tick

    def advance(self, seconds: float) -> None:
        self.tick += seconds
        self.wall += timedelta(seconds=seconds)


class FakeSleeper:
    """Advances the fake ticker, or (gated) waits until the test releases it."""

    def __init__(self, clocks: ManualClocks, gated: bool = False) -> None:
        self.clocks = clocks
        self.gated = gated
        self.calls: list[float] = []
        self.entered = threading.Event()
        self.release = threading.Event()

    def rearm(self) -> None:
        self.entered.clear()
        self.release.clear()

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        self.entered.set()
        if self.gated:
            await asyncio.get_running_loop().run_in_executor(None, self.release.wait, 10)
        self.clocks.tick += seconds


@dataclass
class Env:
    client: TestClient
    app: Any
    deps: ApiDependencies
    manager: SandboxManager
    model: FakeModel
    flow: FakeSenderFlow
    clocks: ManualClocks
    sleeper: FakeSleeper
    root: Path
    media_dir: Path
    frontend_dir: Path
    outside_file: Path
    sandboxes: list[str] = field(default_factory=list)
    memo: dict[str, Any] = field(default_factory=dict)

    def session(self) -> dict[str, str]:
        """Create a sandbox through the API and return the headers that address it."""
        resp = self.client.post("/api/session")
        assert resp.status_code == 201, resp.text
        sid = resp.json()["session_id"]
        self.sandboxes.append(sid)
        return {HEADER: sid}

    def checkin(
        self, headers: dict[str, str], text: str | None = TEXT, chip_id: str | None = None
    ) -> Any:
        body = {
            "recipient_id": RECIPIENT,
            "text": None if chip_id else text,
            "chip_id": chip_id,
            "person_filter_id": None,
        }
        return self.client.post("/api/checkins", headers=headers, json=body)

    def poll(self, headers: dict[str, str], result_id: str) -> Any:
        return self.client.get(f"/api/checkins/{result_id}", headers=headers)

    def ready(self, headers: dict[str, str], result_id: str) -> dict[str, Any]:
        """Poll until `ready` and return the poll body."""
        box: dict[str, Any] = {}

        def done() -> bool:
            resp = self.poll(headers, result_id)
            assert resp.status_code == 200, resp.text
            box["body"] = resp.json()
            return bool(box["body"]["status"] == "ready")

        wait_for(done)
        return box["body"]  # type: ignore[no-any-return]

    def run_checkin(self, headers: dict[str, str], **kw: Any) -> dict[str, Any]:
        accepted = self.checkin(headers, **kw)
        assert accepted.status_code == 200, accepted.text
        return self.ready(headers, accepted.json()["result_id"])

    @contextmanager
    def store(self, headers: dict[str, str]) -> Iterator[Any]:
        with self.manager.open(headers[HEADER], self.clocks.wall) as repo:
            yield repo

    def nudge_rows(self, headers: dict[str, str]) -> int:
        with self.store(headers) as repo:
            return sum(len(repo.list_nudges_for_sender(p.id)) for p in repo.list_people())


def wait_for(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    """Poll `predicate` until true. Real waiting here is scheduler settling only, never dwell."""
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition not reached in time"
        time.sleep(0.01)


def bounded(call: Callable[[], Any], timeout: float = 5.0) -> Any:
    """Run `call` on a daemon thread and fail (not hang) when it does not finish in time."""
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["value"] = call()
        except BaseException as exc:  # noqa: BLE001  (surface any failure to the asserting thread)
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    assert not thread.is_alive(), "request did not finish in time (deadlock?)"
    if "error" in box:
        raise box["error"]
    return box.get("value")


def build_seed(directory: Path, contributions: list[Contribution]) -> Path:
    path = directory / "seed.db"
    build_seed_db(
        path,
        people=[*seed_people(), make_person(id=STRANGER, name="FIXTURE: p_zed")],
        relationships=seed_relationships(),
        contributions=contributions,
        initial_now=NOW,
    )
    return path


def make_deps(
    root: Path,
    *,
    pool: int | list[Contribution] = 1,
    model: FakeModel | None = None,
    dwell: float = 0.0,
    gated: bool = False,
    daily_cap: int = 10_000,
    per_session_rate: int = 10_000,
    rate_window_s: float = 60.0,
    max_body_bytes: int = 16_384,
    max_results: int = 16,
    ttl_hours: int = 24 * 30,
) -> tuple[ApiDependencies, FakeModel, FakeSenderFlow, ManualClocks, FakeSleeper, SandboxManager]:
    """Build dependencies over temporary directories. Nothing is started."""
    root.mkdir(parents=True, exist_ok=True)
    contributions = pool_notes(pool) if isinstance(pool, int) else pool
    boxes = root / "sandboxes"
    boxes.mkdir()
    manager = SandboxManager(
        seed_path=build_seed(root, contributions),
        sandboxes_dir=boxes,
        config=DbConfig(sandbox_ttl_hours=ttl_hours),
    )
    media = root / "media"
    media.mkdir()
    (media / "voice_fix.mp3").write_bytes(AUDIO_BYTES)
    outside = root / "secret_outside.mp3"
    outside.write_bytes(OUTSIDE_TEXT.encode())
    (root / "secret.txt").write_text(OUTSIDE_TEXT)
    dist = root / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(INDEX_HTML)
    clocks = ManualClocks()
    sleeper = FakeSleeper(clocks, gated)
    model = FakeModel() if model is None else model
    flow = FakeSenderFlow()
    settings = ApiSettings(
        media_dir=media,
        frontend_dir=dist,
        limits=LimitConfig(
            demo_mode=False, daily_call_cap=daily_cap, per_session_rate=per_session_rate
        ),
        rate_window_s=rate_window_s,
        min_dwell_s=dwell,
        max_body_bytes=max_body_bytes,
        max_results_per_session=max_results,
    )
    deps = ApiDependencies(
        settings=settings,
        manager=manager,
        client=model,  # type: ignore[arg-type]
        resources=resources(),
        index_card_prompt=INDEX_CARD_TEMPLATE,
        sender_flow=flow,  # type: ignore[arg-type]
        wall_clock=clocks.wall_clock,
        ticker=clocks.ticker,
        sleeper=sleeper,
    )
    return deps, model, flow, clocks, sleeper, manager


@contextmanager
def running(root: Path, deps_parts: Any = None, **kw: Any) -> Iterator[Env]:
    """A started app (lifespan on, one event loop) behind a `TestClient`."""
    deps, model, flow, clocks, sleeper, manager = deps_parts or make_deps(root, **kw)
    app = create_app(deps)
    with TestClient(app, raise_server_exceptions=False) as client:
        env = Env(
            client, app, deps, manager, model, flow, clocks, sleeper, root,
            deps.settings.media_dir, deps.settings.frontend_dir, root / "secret_outside.mp3",
        )  # fmt: skip
        try:
            yield env
        finally:
            model.open_gates()
            sleeper.release.set()


def with_settings(deps: ApiDependencies, **changes: Any) -> ApiDependencies:
    return replace(deps, settings=replace(deps.settings, **changes))


def assert_resting(resp: Any, status: int | None = None, code: str | None = None) -> dict[str, Any]:
    """The response is the C1 `ErrorPayload` with the resting message and no extra key."""
    assert resp.status_code >= 400, f"expected an error, got {resp.status_code}: {resp.text}"
    if status is not None:
        assert resp.status_code == status, resp.text
    body = resp.json()
    ErrorPayload.model_validate(body)
    assert set(body) == ENVELOPE_KEYS
    assert body["message"] == RESTING_MESSAGE
    if code is not None:
        assert body["code"] == code
    return body  # type: ignore[no-any-return]


def all_keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from all_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from all_keys(item)


def response_dump(resp: Any) -> str:
    """Body text plus every header, for substring leak checks."""
    return resp.text + "\n" + "\n".join(f"{k}: {v}" for k, v in resp.headers.items())


def schema_property_names(schema: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for component in schema.get("components", {}).get("schemas", {}).values():
        names.update(component.get("properties", {}))
    return names


@pytest.fixture
def make_env(tmp_path: Path) -> Iterator[Callable[..., Env]]:
    """Factory fixture: each call starts one app under its own temporary directory."""
    stack = ExitStack()
    counter = itertools.count()

    def make(**kw: Any) -> Env:
        return stack.enter_context(running(tmp_path / f"env{next(counter)}", **kw))

    yield make
    stack.close()


def spy_open(manager: SandboxManager) -> list[str]:
    """Record every `manager.open` call (session id) while still delegating to it."""
    opened: list[str] = []
    original = manager.open

    def spy(session_id: str, now: datetime) -> Any:
        opened.append(session_id)
        return original(session_id, now)

    manager.open = spy  # type: ignore[method-assign]
    return opened


@contextmanager
def capture_logs() -> Iterator[list[str]]:
    """Every log record from every logger (all fields, formatted message, exception text)."""
    lines: list[str] = []

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(repr(record.__dict__) + record.getMessage() + str(record.exc_text))

    handler = _Handler(level=1)
    loggers = [logging.getLogger()]
    loggers += [
        lg for lg in logging.Logger.manager.loggerDict.values() if isinstance(lg, logging.Logger)
    ]
    root_level = loggers[0].level
    for lg in loggers:
        lg.addHandler(handler)
    loggers[0].setLevel(1)
    try:
        yield lines
    finally:
        for lg in loggers:
            lg.removeHandler(handler)
        loggers[0].setLevel(root_level)


def assert_media_blocked(resp: Any, name: str, reference: dict[str, Any]) -> None:
    """A media request that must fail: 404, no outside bytes, and the one shared envelope.

    A name that decodes to contain a slash is not a single path segment, so the router may answer it
    before the media route; for those only the status and the absence of a leak are required.
    """
    assert resp.status_code == 404, name
    assert OUTSIDE_TEXT not in response_dump(resp), name
    if "/" not in unquote(name) and resp.request.method != "HEAD":
        assert assert_resting(resp, 404) == reference, name
