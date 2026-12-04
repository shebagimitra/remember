"""
Purpose: Build the FastAPI application of Remember from validated, injected dependencies, and
    start it as a process. create_app wires the middleware, the error envelope, the /api and /media
    routes, and the static frontend. build_dependencies and main assemble the production objects
    (C3 config, C4 sandboxes, C5 client, C11 resources, C13 sender flow, C14 seed) from one explicit
    repository root.
Input: create_app takes an ApiDependencies value. build_dependencies takes the repository root
    (Path) and an optional env file (Path). main takes argv: --root, optional --env-file, --host,
    --port.
Output: A FastAPI app with docs and OpenAPI URLs disabled, an ApiDependencies value, or an exit
    code from main. Failures are AppError values of component C12 (or the component that raised).
Called by: python -m backend.app.main, and the C12, C18 tests.
Calls: backend.app.api.* (deps, errors, guards, media, middleware, registry, routes), backend.app.config
    (the only environment access), backend.app.db, backend.app.models.adapter, backend.app.harness
    (prompt loaders, pipeline resources), backend.app.demo (C13 interview, C14 seed), fastapi,
    starlette, uvicorn. The layout paths derive from the explicit root; there is no default path.
If it breaks check: .kiro/specs/c12-api-layer/design.md (create_app, build_dependencies, Architecture).
    The frontend mount must stay last so unknown /api paths answer in JSON and never with HTML.
    No log line carries note text, answers, check-in text, or Decision.reason; startup failures
    log typed fields only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from collections import OrderedDict
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from backend.app.api.deps import (
    ApiDependencies,
    ApiSettings,
    SenderFlow,
    validate_api_dependencies,
)
from backend.app.api.errors import (
    api_error,
    app_error_handler,
    http_exception_handler,
    validation_exception_handler,
)
from backend.app.api.media import build_media_router
from backend.app.api.middleware import (
    BodyLimitMiddleware,
    ErrorBoundaryMiddleware,
    NoStoreMiddleware,
)
from backend.app.api.registry import SHUTDOWN_GRACE_S, build_runtime
from backend.app.api.routes import API_METHODS, api_fallback, build_api_router
from backend.app.config import (
    get_db_config,
    get_limit_config,
    get_model_config,
    get_model_fallback_name,
    snapshot_env,
)
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import (
    DailyPromptCard,
    InterviewStepRequest,
    InterviewStepResponse,
)
from backend.app.contracts.scenes import SceneManifest
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import SandboxManager, SandboxRepository
from backend.app.demo.interview import (
    InterviewState,
    build_daily_prompt,
    interview_step,
    start_interview,
)
from backend.app.demo.seed_loader import build_seed_template
from backend.app.devlog import get_logger, log_app_error
from backend.app.harness.enrichment import load_index_card_prompt
from backend.app.harness.fit import load_fit_prompt
from backend.app.harness.intent import load_intent_prompt
from backend.app.harness.pipeline import PipelineResources
from backend.app.models.adapter import DEFAULT_TIMEOUT_S, ModelClient, create_model_client

__all__ = [
    "COMPONENT",
    "DemoSenderFlow",
    "build_dependencies",
    "create_app",
    "main",
]

COMPONENT: Final[str] = "C12"
_RESERVED_PREFIXES: Final[tuple[str, ...]] = ("api", "media")

# Production values. Layout paths are relative to the explicit repository root.
RATE_WINDOW_S: Final[float] = 60.0
MAX_BODY_BYTES: Final[int] = 16_384
MAX_RESULTS_PER_SESSION: Final[int] = 16
MODEL_TIMEOUT_S: Final[float] = DEFAULT_TIMEOUT_S
BASE_DWELL_S: Final[float] = 2.0
MAX_INTERVIEW_STATES: Final[int] = 1024
DEFAULT_HOST: Final[str] = "127.0.0.1"
DEFAULT_PORT: Final[int] = 8000
_SEED_JSON: Final[tuple[str, ...]] = ("seed", "seed.json")
_SEED_DB: Final[tuple[str, ...]] = ("seed", "seed.db")
_SANDBOXES: Final[tuple[str, ...]] = ("sandboxes",)
_MEDIA: Final[tuple[str, ...]] = ("assets", "audio")
_FRONTEND: Final[tuple[str, ...]] = ("frontend", "dist")
_SCENES: Final[tuple[str, ...]] = ("assets", "scenes", "scenes.json")
_PROMPTS: Final[tuple[str, ...]] = ("backend", "app", "prompts")
_LOGGER = get_logger(COMPONENT)


class _FrontendFiles(StaticFiles):
    """Static frontend files that never answer for a path under /api or /media.

    Starlette joins the URL path with the OS separator, so both separators count when the first
    segment is read, and a name the OS rejects (such as ":" on Windows) is a 404, never a 500.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        if scope["method"] not in ("GET", "HEAD"):
            return await super().get_response(path, scope)  # raises the 405 of Requirement 14.6
        head = re.split(r"[\\/]", path, maxsplit=1)[0]
        if head in _RESERVED_PREFIXES:
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except OSError as exc:
            raise StarletteHTTPException(status_code=404) from exc


def create_app(deps: ApiDependencies) -> FastAPI:
    """Create the Remember application.

    IN: deps (ApiDependencies) with an existing media directory and a frontend directory holding
        index.html.
    OUT: a FastAPI app. On shutdown it cancels unfinished check-in tasks, waits a bounded time for
        enrichment tasks, cancels the rest, and closes the model client.
    FAILS-WITH: AppError(component C12, VALIDATION_ERROR, retryable False) at step
        validate_dependencies or validate_settings; AppError(code CONFIG_MISSING) at step
        validate_media_dir or validate_frontend_dir. It raises before any application object,
        thread, file, or task exists.
    """
    checked = validate_api_dependencies(deps)
    runtime = build_runtime(checked)
    settings = checked.settings

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await runtime.dwell_tasks.shutdown(0.0)
            await runtime.background_tasks.shutdown(SHUTDOWN_GRACE_S)
            await checked.client.aclose()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.deps = checked
    app.state.runtime = runtime

    app.add_middleware(ErrorBoundaryMiddleware)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(NoStoreMiddleware)

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)

    app.include_router(build_api_router(checked, runtime))
    app.include_router(build_media_router(settings.media_dir))
    app.add_route("/api/{path:path}", api_fallback, methods=API_METHODS, include_in_schema=False)
    app.mount("/", _FrontendFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app


class DemoSenderFlow:
    """The C13 SenderFlow: interview progression held per session, and the daily prompt card.

    IN: max_states (int, at least 1), the most interview states kept in memory.
    OUT: an object with next_step and daily_prompt. State is an immutable C13 InterviewState per
        (session id, person id). The oldest state is dropped when the bound is reached, and a
        finished interview drops its state so the next call starts again.
    FAILS-WITH: AppError(C12, init_sender_flow, VALIDATION_ERROR) for a bad bound; AppError from
        C13 (validate_state, validate_request) or C4 (unknown person) on a bad step. A failed step
        leaves the stored state unchanged. Answer text is never stored, logged, or echoed.
    """

    def __init__(self, max_states: int = MAX_INTERVIEW_STATES) -> None:
        if isinstance(max_states, bool) or not isinstance(max_states, int) or max_states < 1:
            raise api_error(
                "init_sender_flow", ErrorCode.VALIDATION_ERROR, "max_states must be at least 1"
            )
        self._max_states = max_states
        self._states: OrderedDict[tuple[str, str], InterviewState] = OrderedDict()

    async def next_step(
        self,
        request: InterviewStepRequest,
        *,
        session_id: str,
        store: SandboxRepository,
        now: datetime,
        client: ModelClient,
    ) -> InterviewStepResponse:
        """Advance one sender interview. The first call for a person opens the interview.

        IN: request, session_id, store (to confirm the person exists), now and client (unused: the
            interview is deterministic and asks fixed questions).
        OUT: the next InterviewStepResponse. A first call returns the opening question, whatever
            its action, except stop, which ends at once.
        FAILS-WITH: see the class docstring.
        """
        del now, client
        store.get_person(request.person_id)
        key = (session_id, request.person_id)
        state = self._states.get(key)
        if state is None:
            response, state = start_interview(request.person_id)
            if request.action == "stop":
                response, state = interview_step(request, state)
        else:
            response, state = interview_step(request, state)
        if state.done:
            self._states.pop(key, None)
        else:
            self._states[key] = state
            self._states.move_to_end(key)
            while len(self._states) > self._max_states:
                self._states.popitem(last=False)
        return response

    def daily_prompt(
        self, sender_id: str, *, store: SandboxRepository, now: datetime
    ) -> DailyPromptCard:
        """Build the sender-only daily prompt for the first person the sender writes to.

        IN: sender_id, store, now (demo clock). OUT: DailyPromptCard from C13.
        FAILS-WITH: AppError(C12, daily_prompt_sender, VALIDATION_ERROR) when the sender has no
            relationship; AppError from C4 or C13 otherwise. Only the sender's own contributions
            are read; no recipient check-in exists in the store.
        """
        recipients = [
            r.recipient_id for r in store.list_relationships() if r.sender_id == sender_id
        ]
        if not recipients:
            raise api_error(
                "daily_prompt_sender", ErrorCode.VALIDATION_ERROR, "the sender has no relationship"
            )
        return build_daily_prompt(
            sender_id,
            store.get_person(recipients[0]),
            store.list_contributions_by_sender(sender_id),
            now,
        )


def _load_manifest(path: Path) -> SceneManifest:
    step = "load_scene_manifest"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        raise api_error(step, ErrorCode.CONFIG_MISSING, "scene manifest not readable") from None
    except json.JSONDecodeError:
        raise api_error(step, ErrorCode.VALIDATION_ERROR, "scene manifest is not JSON") from None
    if not isinstance(raw, dict) or "scenes" not in raw:
        raise api_error(step, ErrorCode.VALIDATION_ERROR, "scene manifest has no scenes list")
    try:
        return SceneManifest.model_validate({"scenes": raw["scenes"]})
    except ValidationError:
        raise api_error(
            step, ErrorCode.VALIDATION_ERROR, "scene manifest failed contract validation"
        ) from None


def build_dependencies(root: Path, env_file: Path | None = None) -> ApiDependencies:
    """Assemble the production dependencies from one explicit repository root.

    IN: root (existing directory Path), env_file (Path or None). Configuration comes only from the
        C3 accessors. Layout: seed/seed.json (read), seed/seed.db (rebuilt), sandboxes/ (created if
        absent), assets/audio, assets/scenes/scenes.json, backend/app/prompts/*.txt, frontend/dist.
    OUT: ApiDependencies with a C4 manager, a C5 client (per-call timeout MODEL_TIMEOUT_S), C11
        resources (shipped prompts, manifest, the C14 chips), the C7 prompt, a DemoSenderFlow, and
        the real wall clock, monotonic ticker, and asyncio sleeper. min_dwell_s is the larger of
        BASE_DWELL_S and the C5 timeout, so a model-evaluated none finishes inside the dwell.
    FAILS-WITH: AppError(C12, validate_root, VALIDATION_ERROR or CONFIG_MISSING) for a bad root;
        any AppError from C3, C14, C4, C5, C8, C10, C7 (missing or invalid input); C12
        load_scene_manifest for a missing or invalid manifest. The directories media_dir and
        frontend_dir are validated later by create_app.
    """
    step = "validate_root"
    if not isinstance(root, Path):
        raise api_error(step, ErrorCode.VALIDATION_ERROR, "root must be a Path")
    if not root.is_dir():
        raise api_error(step, ErrorCode.CONFIG_MISSING, "root is not an existing directory")

    env = snapshot_env(env_file)
    limits = get_limit_config(env)
    db_config = get_db_config(env)
    model_config = get_model_config(env)

    seed = build_seed_template(root.joinpath(*_SEED_JSON), root.joinpath(*_SEED_DB))
    sandboxes = root.joinpath(*_SANDBOXES)
    sandboxes.mkdir(exist_ok=True)
    manager = SandboxManager(
        seed_path=root.joinpath(*_SEED_DB), sandboxes_dir=sandboxes, config=db_config
    )

    prompts = root.joinpath(*_PROMPTS)
    resources = PipelineResources(
        manifest=_load_manifest(root.joinpath(*_SCENES)),
        chips=seed.chips,
        intent_prompt=load_intent_prompt(prompts / "intent_direction.txt"),
        fit_prompt=load_fit_prompt(prompts / "fit_decide.txt"),
    )
    index_card_prompt = load_index_card_prompt(prompts / "index_card.txt")
    fallback_name = get_model_fallback_name(env)
    client = (
        create_model_client(model_config, timeout_s=MODEL_TIMEOUT_S)
        if fallback_name is None
        else create_model_client(
            model_config, timeout_s=MODEL_TIMEOUT_S, fallback_name=fallback_name
        )
    )

    sender_flow: SenderFlow = DemoSenderFlow()
    return ApiDependencies(
        settings=ApiSettings(
            media_dir=root.joinpath(*_MEDIA),
            frontend_dir=root.joinpath(*_FRONTEND),
            limits=limits,
            rate_window_s=RATE_WINDOW_S,
            min_dwell_s=max(BASE_DWELL_S, MODEL_TIMEOUT_S),
            max_body_bytes=MAX_BODY_BYTES,
            max_results_per_session=MAX_RESULTS_PER_SESSION,
        ),
        manager=manager,
        client=client,
        resources=resources,
        index_card_prompt=index_card_prompt,
        sender_flow=sender_flow,
        wall_clock=lambda: datetime.now(UTC),
        ticker=time.monotonic,
        sleeper=asyncio.sleep,
    )


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m backend.app.main")
    parser.add_argument("--root", type=Path, required=True, help="repository root")
    parser.add_argument("--env-file", type=Path, default=None, help="optional env file")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Build the application from the repository root and serve it with uvicorn.

    IN: argv (None means sys.argv[1:]): --root <repo root>, optional --env-file, --host, --port.
    OUT: 0 after the server stops; 1 after a typed startup failure.
    FAILS-WITH: argparse exits with status 2 on bad arguments. An AppError raised while building
        the dependencies or the app is logged once with typed fields only, a one-line summary
        (component, step, code) goes to the standard error stream, and 1 is returned. The model
        client is closed when the app cannot be created. Other exceptions propagate.
    """
    args = _parse_args(argv)
    try:
        deps = build_dependencies(args.root, args.env_file)
    except AppError as err:
        return _fail_start(err)
    try:
        app = create_app(deps)
    except AppError as err:
        asyncio.run(deps.client.aclose())
        return _fail_start(err)
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def _fail_start(err: AppError) -> int:
    log_app_error(_LOGGER, err)
    print(
        f"startup failed: component={err.component} step={err.step} code={err.code.value}",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
