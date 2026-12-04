"""
Purpose: The eleven /api endpoints and the JSON fallback for unknown /api paths. Every handler is
    async, takes the per-session lock before opening the sandbox, reads `now` from the demo clock,
    and closes the sandbox before the response is built. No handler calls a model itself.
Input: Validated request bodies and the session id from the guard.
Output: C1 contract responses (or the typed error envelope through the app's handlers).
Called by: backend.app.main (create_app).
Calls: backend.app.harness.pipeline (start_checkin), backend.app.harness.enrichment
    (write_index_card), backend.app.db (new_session_id), backend.app.api.* siblings,
    deps.sender_flow (the C13 port), deps.manager (C4).
If it breaks check: .kiro/specs/c12-api-layer/design.md (Endpoints, Invariants I-1 to I-4). Nudge rows
    are written only by POST /api/nudges. Decision.reason is never read here. Nothing here logs
    check-in text, note text, ids, or counts.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import PurePosixPath
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Match

from backend.app.contracts._base import Id
from backend.app.contracts.api import (
    AppStateResponse,
    CheckinAcceptedResponse,
    CheckinPollResponse,
    CheckinRequest,
    SessionResponse,
)
from backend.app.contracts.contributions import Contribution, ContributionCreate
from backend.app.contracts.decision import CheckinResult, ErrorPayload, NonePayload, RevealPayload
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import (
    ClockState,
    DailyPromptCard,
    InterviewStepRequest,
    InterviewStepResponse,
)
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import SandboxRepository, new_session_id
from backend.app.harness.enrichment import write_index_card
from backend.app.harness.pipeline import start_checkin

from .deps import ApiDependencies
from .dwell import with_dwell
from .errors import api_error, error_response, log_typed_error
from .guards import require_poll_session, require_session
from .media import MEDIA_URL_PREFIX
from .registry import ApiRuntime
from .schemas import (
    ALLOWED_CONTRIBUTION_TYPES,
    CHIP_CHECKIN_UNITS,
    NUDGE_PROMPT,
    TEXT_CHECKIN_UNITS,
    ContributionAcceptedResponse,
    NudgeAcceptedResponse,
    NudgeRequest,
    ResetResponse,
)

__all__ = ["COMPONENT", "API_METHODS", "api_fallback", "build_api_router"]

COMPONENT: Final[str] = "C12"
API_METHODS: Final[list[str]] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]

SessionId = Annotated[str, Depends(require_session)]
PollSessionId = Annotated[str, Depends(require_poll_session)]
SenderIdQuery = Annotated[Id, Query()]


def _public_result(result: CheckinResult) -> CheckinResult:
    """Return the result unchanged, except that a stored media path becomes a /media/ locator."""
    if not isinstance(result, RevealPayload) or result.media_url is None:
        return result
    name = PurePosixPath(result.media_url.replace("\\", "/")).name
    if name == "":
        raise api_error(
            "poll_media_url", ErrorCode.VALIDATION_ERROR, "the stored media path has no file name"
        )
    return RevealPayload(
        kind=result.kind,
        tier=result.tier,
        framing=result.framing,
        sender_name=result.sender_name,
        type=result.type,
        text=result.text,
        media_url=f"{MEDIA_URL_PREFIX}{name}",
        caption=result.caption,
    )


def _nudge_rejection() -> AppError:
    """The one error every nudge refusal returns, whatever the reason."""
    return api_error("nudge_rejected", ErrorCode.VALIDATION_ERROR, "the nudge request is not valid")


def build_api_router(deps: ApiDependencies, runtime: ApiRuntime) -> APIRouter:
    """Build the /api router over validated dependencies and the app's runtime objects.

    IN: deps (validated ApiDependencies), runtime (ApiRuntime).
    OUT: APIRouter with prefix /api and the eleven endpoints.
    FAILS-WITH: nothing at build time. Handlers raise AppError (component C12 or a callee's), which
        the app's handlers turn into the resting ErrorPayload.
    """
    router = APIRouter(prefix="/api")

    @asynccontextmanager
    async def sandbox(session_id: str) -> AsyncIterator[SandboxRepository]:
        async with runtime.gate.lock(session_id):
            with deps.manager.open(session_id, deps.wall_clock()) as repo:
                yield repo

    async def enrich(session_id: str, contribution: Contribution) -> None:
        try:
            # The stored False of a new note means "not indexed yet", not "blocked". The model value
            # alone decides; C7 can still only lower it, and any failure persists nothing.
            pending = Contribution.model_validate({**contribution.model_dump(), "reveal_safe": True})
            card = await write_index_card(pending, deps.client, deps.index_card_prompt)
            async with sandbox(session_id) as repo:
                repo.set_index_card(contribution.id, card)
        except AppError as err:
            log_typed_error(err)

    @router.post("/session", status_code=201, response_model=SessionResponse)
    async def create_session() -> SessionResponse:
        session_id = new_session_id()
        await asyncio.to_thread(deps.manager.create, session_id, deps.wall_clock())
        try:
            await asyncio.to_thread(deps.manager.cleanup_expired, deps.wall_clock())
        except AppError as err:
            log_typed_error(err)
        return SessionResponse(session_id=session_id)

    @router.get("/state", response_model=AppStateResponse)
    async def get_state(session_id: SessionId) -> AppStateResponse:
        async with sandbox(session_id) as repo:
            people = repo.list_people()
            relationships = repo.list_relationships()
            now = repo.get_clock().now
        return AppStateResponse(
            people=people,
            relationships=relationships,
            now=now,
            chips=list(deps.resources.chips),
        )

    @router.post("/checkins", response_model=CheckinAcceptedResponse)
    async def post_checkin(body: CheckinRequest, session_id: SessionId) -> JSONResponse:
        runtime.cap.acquire(CHIP_CHECKIN_UNITS if body.chip_id is not None else TEXT_CHECKIN_UNITS)
        result_id = uuid.uuid4().hex
        async with sandbox(session_id) as repo:
            now = repo.get_clock().now
            start = await start_checkin(body, now, repo, deps.client, deps.resources, result_id)
        if start.direction is None:
            failed = await start.result
            if not isinstance(failed, ErrorPayload):
                raise api_error(
                    "checkin_direction_missing",
                    ErrorCode.VALIDATION_ERROR,
                    "the check-in has no direction and no error result",
                )
            return error_response(failed)
        dwell = asyncio.create_task(
            with_dwell(start.result, deps.ticker, deps.sleeper, deps.settings.min_dwell_s)
        )
        runtime.dwell_tasks.track(dwell)
        runtime.registry.register(session_id, result_id, dwell, start.result, body.recipient_id)
        accepted = CheckinAcceptedResponse(result_id=result_id, direction=start.direction)
        return JSONResponse(accepted.model_dump(mode="json"))

    @router.get("/checkins/{result_id}", response_model=CheckinPollResponse)
    async def get_checkin(result_id: str, session_id: PollSessionId) -> CheckinPollResponse:
        entry = runtime.registry.get(session_id, result_id)
        if entry is None:
            raise api_error(
                "poll_lookup",
                ErrorCode.VALIDATION_ERROR,
                "the result id is not registered for the session",
                http_status=404,
            )
        if not entry.task.done():
            return CheckinPollResponse(status="pending", result=None)
        return CheckinPollResponse(status="ready", result=_public_result(entry.task.result()))

    @router.post("/contributions", status_code=202, response_model=ContributionAcceptedResponse)
    async def post_contribution(
        body: ContributionCreate, session_id: SessionId
    ) -> ContributionAcceptedResponse:
        if body.type not in ALLOWED_CONTRIBUTION_TYPES or body.media_path is not None:
            raise api_error(
                "validate_contribution",
                ErrorCode.VALIDATION_ERROR,
                "only text contributions without media are accepted",
            )
        runtime.cap.acquire(1)
        async with sandbox(session_id) as repo:
            stored = repo.add_contribution(body, now=repo.get_clock().now)
        runtime.background_tasks.track(asyncio.create_task(enrich(session_id, stored)))
        return ContributionAcceptedResponse(contribution_id=stored.id)

    @router.post("/interview/next", response_model=InterviewStepResponse)
    async def post_interview(
        body: InterviewStepRequest, session_id: SessionId
    ) -> InterviewStepResponse:
        runtime.cap.acquire(1)
        async with sandbox(session_id) as repo:
            step = await deps.sender_flow.next_step(
                body,
                session_id=session_id,
                store=repo,
                now=repo.get_clock().now,
                client=deps.client,
            )
        if not isinstance(step, InterviewStepResponse):
            raise api_error(
                "verify_sender_flow_result",
                ErrorCode.VALIDATION_ERROR,
                "the sender flow did not return an InterviewStepResponse",
            )
        return step

    @router.get("/prompts/today", response_model=DailyPromptCard)
    async def get_daily_prompt(sender_id: SenderIdQuery, session_id: SessionId) -> DailyPromptCard:
        async with sandbox(session_id) as repo:
            card = deps.sender_flow.daily_prompt(sender_id, store=repo, now=repo.get_clock().now)
        if not isinstance(card, DailyPromptCard):
            raise api_error(
                "verify_sender_flow_result",
                ErrorCode.VALIDATION_ERROR,
                "the sender flow did not return a DailyPromptCard",
            )
        return card

    @router.post("/nudges", response_model=NudgeAcceptedResponse)
    async def post_nudge(body: NudgeRequest, session_id: SessionId) -> NudgeAcceptedResponse:
        entry = runtime.registry.get(session_id, body.result_id)
        if entry is None or not entry.task.done() or entry.task.cancelled():
            raise _nudge_rejection()
        result = entry.task.result()
        if not isinstance(result, NonePayload) or not result.nudge_eligible:
            raise _nudge_rejection()
        async with sandbox(session_id) as repo:
            if entry.nudge_id is not None:
                return NudgeAcceptedResponse(nudge_id=entry.nudge_id)
            if not any(
                rel.sender_id == body.sender_id and rel.recipient_id == entry.recipient_id
                for rel in repo.list_relationships()
            ):
                raise _nudge_rejection()
            recipient = repo.get_person(entry.recipient_id)
            nudge = repo.add_nudge(
                body.sender_id,
                entry.recipient_id,
                NUDGE_PROMPT.format(recipient_name=recipient.name),
            )
            entry.nudge_id = nudge.id
        return NudgeAcceptedResponse(nudge_id=nudge.id)

    @router.get("/clock", response_model=ClockState)
    async def get_clock(session_id: SessionId) -> ClockState:
        async with sandbox(session_id) as repo:
            return repo.get_clock()

    @router.post("/clock", response_model=ClockState)
    async def post_clock(body: ClockState, session_id: SessionId) -> ClockState:
        async with sandbox(session_id) as repo:
            return repo.set_clock(body)

    @router.post("/sandbox/reset", response_model=ResetResponse)
    async def post_reset(session_id: SessionId) -> ResetResponse:
        async with runtime.gate.lock(session_id):
            deps.manager.reset(session_id, deps.wall_clock())
        for entry in runtime.registry.drop_session(session_id):
            entry.cancel()
        return ResetResponse(status="reset")

    return router


async def api_fallback(request: Request) -> Response:
    """Answer any /api request that matched no endpoint: 405 for a known path, else 404.

    IN: request. OUT: never returns. FAILS-WITH: Starlette HTTPException 405 when another route
        matches the path with a different method, otherwise 404; the app's handler turns either
        into the resting ErrorPayload.
    """
    for route in request.app.router.routes:
        match, _ = route.matches(request.scope)
        if match == Match.PARTIAL:
            raise StarletteHTTPException(status_code=405)
    raise StarletteHTTPException(status_code=404)

