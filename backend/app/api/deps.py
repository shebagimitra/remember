"""
Purpose: The fixed inputs of the HTTP layer: settings, injected dependencies, the C13 sender-flow
    port, and the start-up validation of both. Nothing here reads the environment or a default path.
Input: ApiSettings and ApiDependencies built by main.py (production) or the tests.
Output: Frozen dataclasses, the SenderFlow protocol, and validate_api_dependencies.
Called by: backend.app.main, backend.app.api.routes, guards, media, registry.
Calls: backend.app.config (LimitConfig), backend.app.db (SandboxManager, SandboxRepository),
    backend.app.harness.pipeline (PipelineResources), backend.app.models.adapter (ModelClient
    protocol only), backend.app.contracts.interactions, backend.app.api.errors.
If it breaks check: .kiro/specs/c12-api-layer/design.md (ApiSettings, ApiDependencies, SenderFlow).
    C12 imports no C13 module; the sender flow arrives only through the SenderFlow port.
"""

from __future__ import annotations

import inspect
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, Protocol

from backend.app.config import LimitConfig
from backend.app.contracts.interactions import (
    DailyPromptCard,
    InterviewStepRequest,
    InterviewStepResponse,
)
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import SandboxManager, SandboxRepository
from backend.app.harness.pipeline import PipelineResources
from backend.app.models.adapter import ModelClient

from .errors import ApiAppError, api_error

__all__ = [
    "COMPONENT",
    "ApiDependencies",
    "ApiSettings",
    "SenderFlow",
    "validate_api_dependencies",
]

COMPONENT: Final[str] = "C12"


class SenderFlow(Protocol):
    """The C13 port: the sender interview step and the daily prompt card.

    IN (next_step): request, session_id, store, now (demo clock), client.
    OUT (next_step): InterviewStepResponse. IN (daily_prompt): sender_id, store, now.
    OUT (daily_prompt): DailyPromptCard. FAILS-WITH: AppError from the implementation.
    """

    async def next_step(
        self,
        request: InterviewStepRequest,
        *,
        session_id: str,
        store: SandboxRepository,
        now: datetime,
        client: ModelClient,
    ) -> InterviewStepResponse: ...

    def daily_prompt(
        self, sender_id: str, *, store: SandboxRepository, now: datetime
    ) -> DailyPromptCard: ...


@dataclass(frozen=True)
class ApiSettings:
    """Fixed settings of the HTTP layer. There are no default values.

    IN: media_dir, frontend_dir, limits, rate_window_s, min_dwell_s, max_body_bytes,
        max_results_per_session.
    OUT: a frozen ApiSettings. FAILS-WITH: nothing here; create_app validates it.
    """

    media_dir: Path
    frontend_dir: Path
    limits: LimitConfig
    rate_window_s: float
    min_dwell_s: float
    max_body_bytes: int
    max_results_per_session: int


@dataclass(frozen=True)
class ApiDependencies:
    """Everything create_app needs, injected by the caller.

    IN: settings, manager (C4), client (C5), resources (C11), index_card_prompt (C7), sender_flow
        (C13 port), wall_clock, ticker, sleeper.
    OUT: a frozen ApiDependencies. FAILS-WITH: nothing here; create_app validates it.
    """

    settings: ApiSettings
    manager: SandboxManager
    client: ModelClient
    resources: PipelineResources
    index_card_prompt: str
    sender_flow: SenderFlow
    wall_clock: Callable[[], datetime]
    ticker: Callable[[], float]
    sleeper: Callable[[float], Awaitable[None]]


def _invalid(step: str, message_dev: str) -> ApiAppError:
    return api_error(step, ErrorCode.VALIDATION_ERROR, message_dev)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_dependencies(deps: object) -> ApiDependencies:
    step = "validate_dependencies"
    if not isinstance(deps, ApiDependencies):
        raise _invalid(step, "deps must be an ApiDependencies")
    if not isinstance(deps.settings, ApiSettings):
        raise _invalid(step, "settings must be an ApiSettings")
    if not isinstance(deps.manager, SandboxManager):
        raise _invalid(step, "manager must be a SandboxManager")
    if not isinstance(deps.resources, PipelineResources):
        raise _invalid(step, "resources must be a PipelineResources")
    if not isinstance(deps.index_card_prompt, str) or deps.index_card_prompt.strip() == "":
        raise _invalid(step, "index_card_prompt must be a non-blank string")
    if not inspect.iscoroutinefunction(getattr(deps.client, "generate", None)):
        raise _invalid(step, "client must provide an awaitable generate method")
    if not callable(getattr(deps.sender_flow, "next_step", None)) or not callable(
        getattr(deps.sender_flow, "daily_prompt", None)
    ):
        raise _invalid(step, "sender_flow must provide next_step and daily_prompt")
    if not callable(deps.wall_clock) or not callable(deps.ticker) or not callable(deps.sleeper):
        raise _invalid(step, "wall_clock, ticker, and sleeper must be callable")
    return deps


def _validate_settings(settings: ApiSettings) -> None:
    step = "validate_settings"
    if not isinstance(settings.limits, LimitConfig):
        raise _invalid(step, "limits must be a LimitConfig")
    if not isinstance(settings.media_dir, Path) or not isinstance(settings.frontend_dir, Path):
        raise _invalid(step, "media_dir and frontend_dir must be Path values")
    if not _is_number(settings.rate_window_s) or settings.rate_window_s <= 0:
        raise _invalid(step, "rate_window_s must be a number greater than zero")
    if not _is_number(settings.min_dwell_s) or settings.min_dwell_s < 0:
        raise _invalid(step, "min_dwell_s must be a number that is not negative")
    if not _is_int(settings.max_body_bytes) or settings.max_body_bytes < 1:
        raise _invalid(step, "max_body_bytes must be an integer of at least 1")
    if not _is_int(settings.max_results_per_session) or settings.max_results_per_session < 1:
        raise _invalid(step, "max_results_per_session must be an integer of at least 1")


def validate_api_dependencies(deps: object) -> ApiDependencies:
    """Validate the dependencies in the order dependencies, settings, media dir, frontend dir.

    IN: deps (any object). OUT: the same object as a checked ApiDependencies.
    FAILS-WITH: AppError(component C12, code VALIDATION_ERROR, retryable False) at step
        validate_dependencies or validate_settings; AppError(code CONFIG_MISSING) at step
        validate_media_dir or validate_frontend_dir. The first failing group is reported.
        Creates no file and reads no environment variable.
    """
    checked = _validate_dependencies(deps)
    _validate_settings(checked.settings)
    if not checked.settings.media_dir.is_dir():
        raise api_error(
            "validate_media_dir", ErrorCode.CONFIG_MISSING, "media_dir is not an existing directory"
        )
    frontend = checked.settings.frontend_dir
    if not frontend.is_dir() or not (frontend / "index.html").is_file():
        raise api_error(
            "validate_frontend_dir",
            ErrorCode.CONFIG_MISSING,
            "frontend_dir is not a directory that contains index.html",
        )
    return checked
