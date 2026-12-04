"""
Purpose: The session guard of every guarded /api route: read X-Session-Id, check it, confirm the
    sandbox exists, then apply the per-session rate limit. Identity checks run before the limiter.
Input: The incoming request.
Output: The validated session id, or a typed AppError.
Called by: backend.app.api.routes (as a FastAPI dependency).
Calls: backend.app.db (validate_session_id), backend.app.api.registry (ApiRuntime), deps, errors.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Session guard). A malformed or unknown id
    must open no sandbox, touch no file path, and create no limiter state.
"""

from __future__ import annotations

from typing import Final

from starlette.requests import Request

from backend.app.contracts.vocab import ErrorCode
from backend.app.db import validate_session_id

from .deps import ApiDependencies
from .errors import api_error
from .registry import ApiRuntime
from .schemas import SESSION_HEADER

__all__ = ["COMPONENT", "get_deps", "get_runtime", "require_poll_session", "require_session"]

COMPONENT: Final[str] = "C12"
_STEP: Final[str] = "guard_session"


def get_runtime(request: Request) -> ApiRuntime:
    """Return the ApiRuntime stored on the app.

    IN: request. OUT: ApiRuntime. FAILS-WITH: AppError(C12, step get_runtime, VALIDATION_ERROR)
        if the app was not built by create_app.
    """
    runtime = getattr(request.app.state, "runtime", None)
    if not isinstance(runtime, ApiRuntime):
        raise api_error("get_runtime", ErrorCode.VALIDATION_ERROR, "the app has no ApiRuntime")
    return runtime


def get_deps(request: Request) -> ApiDependencies:
    """Return the ApiDependencies stored on the app.

    IN: request. OUT: ApiDependencies. FAILS-WITH: AppError(C12, step get_deps, VALIDATION_ERROR)
        if the app was not built by create_app.
    """
    deps = getattr(request.app.state, "deps", None)
    if not isinstance(deps, ApiDependencies):
        raise api_error("get_deps", ErrorCode.VALIDATION_ERROR, "the app has no ApiDependencies")
    return deps


def _identify(request: Request, deps: ApiDependencies) -> str:
    """Return the validated session id of a request whose sandbox exists (no limiter is touched)."""
    raw = request.headers.get(SESSION_HEADER)
    if raw is None:
        raise api_error(_STEP, ErrorCode.VALIDATION_ERROR, "the session header is missing")
    session_id = validate_session_id(raw, step=_STEP)
    if not deps.manager.exists(session_id):
        raise api_error(_STEP, ErrorCode.SANDBOX_NOT_FOUND, "no sandbox exists for the session")
    return session_id


async def require_session(request: Request) -> str:
    """Validate the session header, confirm the sandbox, and apply the rate limit.

    IN: request with an X-Session-Id header.
    OUT: the 32-character session id.
    FAILS-WITH: AppError(C12) VALIDATION_ERROR when the header is missing or malformed (400);
        SANDBOX_NOT_FOUND when no sandbox exists (404); RATE_LIMIT_EXCEEDED when the window is
        full (429, with Retry-After). Nothing is opened and no limiter entry exists for a bad id.
    """
    deps = get_deps(request)
    runtime = get_runtime(request)
    session_id = _identify(request, deps)
    runtime.limiter.hit(session_id, deps.ticker())
    return session_id


async def require_poll_session(request: Request) -> str:
    """Like require_session, but charge the separate, larger poll budget.

    IN: request with an X-Session-Id header. OUT: the 32-character session id.
    FAILS-WITH: the same errors as require_session; RATE_LIMIT_EXCEEDED applies to the poll
        limiter only, so polling never consumes the budget of the other endpoints.
    """
    deps = get_deps(request)
    runtime = get_runtime(request)
    session_id = _identify(request, deps)
    runtime.poll_limiter.hit(session_id, deps.ticker())
    return session_id
