"""C5 test support: a scripted fake transport, fake provider SDK modules, and capture helpers.
Purpose: Give every C5 test file one way to build an adapter over a fake transport, install fake
    `google.genai` and `anthropic` modules, and capture log records, so no test touches the network.
Input: Scripts of replies and failures, plus a pytest `MonkeyPatch`.
Output: Adapters, fake transports, fake SDK modules, and captured log text.
Called by: The C5 unit, property, and adversarial tests.
Calls: `backend.app.models.adapter`, `backend.app.config`, `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c5-model-adapter/design.md` (transport seam, error mapping table).
    Every synthetic text starts with `FIXTURE:`.
"""
# ruff: noqa: I001  (import order of backend.app.models flips once C5 exists; keep lint stable)
from __future__ import annotations

import asyncio
import logging
import sys
import types
from types import SimpleNamespace
from typing import Any, Literal

import pytest
from pydantic import SecretStr

from backend.app.config import ModelConfig
from backend.app.contracts._base import ContractModel
from backend.app.models.adapter import FailureKind, ModelAdapter, TransportFailure

KEY = "FIXTURE:key-9f3a7c1d5b2e"
PROMPT = "FIXTURE: private prompt about grandma's recipe"
VALID = '{"note": "FIXTURE: remembered", "pick": "alpha"}'
HANG = object()


class Reply(ContractModel):
    note: str
    pick: Literal["alpha", "beta"]


def failure(kind: FailureKind, status: int | None = None) -> TransportFailure:
    return TransportFailure(kind=kind, status=status)


RATE = failure(FailureKind.RATE_LIMIT, 429)
SERVER = failure(FailureKind.SERVER, 503)
TIMEOUT = failure(FailureKind.TIMEOUT)
REJECTED = failure(FailureKind.REJECTED, 401)


class FakeTransport:
    """Plays a script: str is a reply, an exception is raised, HANG sleeps past any timeout."""

    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)
        self.calls = 0
        self.closed = False

    async def complete(self, *, prompt: str, timeout_s: float) -> str:
        item = self.script[self.calls]
        self.calls += 1
        if item is HANG:
            await asyncio.sleep(60)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, str)
        return item

    async def aclose(self) -> None:
        self.closed = True


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(f"{record.getMessage()} {record.__dict__}")

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def make_config(provider: str = "FIXTURE-provider", key: str = KEY) -> ModelConfig:
    return ModelConfig(provider=provider, name="FIXTURE-model", api_key=SecretStr(key))


def make_adapter(
    script: list[Any], *, timeout_s: float = 1.0
) -> tuple[ModelAdapter, FakeTransport, ListHandler]:
    transport = FakeTransport(script)
    handler = ListHandler()
    logger = logging.getLogger(f"FIXTURE.c05.{id(transport)}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    logger.addHandler(handler)
    adapter = ModelAdapter(
        transport=transport, logger=logger, timeout_s=timeout_s, retry_delay_s=0.0
    )
    return adapter, transport, handler


def install_fake_genai(mp: pytest.MonkeyPatch) -> dict[str, Any]:
    box: dict[str, Any] = {"raises": None, "text": "FIXTURE: reply", "api_key": None}

    class APIError(Exception):
        def __init__(self, code: int) -> None:
            super().__init__(f"FIXTURE: status {code}")
            self.code = code

    class _Models:
        async def generate_content(self, *, model: str, contents: str) -> Any:
            if box["raises"] is not None:
                raise box["raises"]
            return SimpleNamespace(text=box["text"])

    class Client:
        def __init__(self, *, api_key: str | None = None, **_: Any) -> None:
            box["api_key"] = api_key
            self.aio = SimpleNamespace(models=_Models())

    google = types.ModuleType("google")
    genai = types.ModuleType("google.genai")
    errors = types.ModuleType("google.genai.errors")
    genai.Client = Client  # type: ignore[attr-defined]
    genai.errors = errors  # type: ignore[attr-defined]
    errors.APIError = APIError  # type: ignore[attr-defined]
    google.genai = genai  # type: ignore[attr-defined]
    mp.setitem(sys.modules, "google", google)
    mp.setitem(sys.modules, "google.genai", genai)
    mp.setitem(sys.modules, "google.genai.errors", errors)
    box["APIError"] = APIError
    return box


def install_fake_anthropic(mp: pytest.MonkeyPatch) -> dict[str, Any]:
    box: dict[str, Any] = {"raises": None, "api_key": None, "max_retries": None}

    class APIConnectionError(Exception):
        pass

    class APITimeoutError(APIConnectionError):
        pass

    class APIStatusError(Exception):
        def __init__(self, status_code: int) -> None:
            super().__init__(f"FIXTURE: status {status_code}")
            self.status_code = status_code

    class RateLimitError(APIStatusError):
        def __init__(self) -> None:
            super().__init__(429)

    class _Messages:
        async def create(self, **_: Any) -> Any:
            if box["raises"] is not None:
                raise box["raises"]
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="FIXTURE: reply")])

    class AsyncAnthropic:
        def __init__(self, *, api_key: str | None = None, max_retries: int | None = None, **_: Any) -> None:
            box["api_key"] = api_key
            box["max_retries"] = max_retries
            self.messages = _Messages()

    mod = types.ModuleType("anthropic")
    for cls in (APIConnectionError, APITimeoutError, APIStatusError, RateLimitError, AsyncAnthropic):
        setattr(mod, cls.__name__, cls)
    mp.setitem(sys.modules, "anthropic", mod)
    box["mod"] = mod
    return box
