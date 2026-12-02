"""
Purpose: ASGI middleware of the HTTP layer: refuse oversized request bodies, mark every /api
    response as uncacheable, and turn an unexpected exception into the resting envelope.
Input: ASGI scope, receive, and send callables.
Output: The wrapped application's response, or an error envelope (413 or 500).
Called by: backend.app.main (create_app registers all three).
Calls: backend.app.api.errors, starlette. No clock, no environment, no logging of request data.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Request size, response headers, error table).
    The 500 path logs only the exception type name and never lets a stack trace reach a response.
"""

from __future__ import annotations

from typing import Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import BodyTooLarge, error_response, generic_payload, log_exception_type

__all__ = [
    "COMPONENT",
    "BodyLimitMiddleware",
    "ErrorBoundaryMiddleware",
    "NoStoreMiddleware",
]

COMPONENT: Final[str] = "C12"
_API_PREFIX: Final[str] = "/api"


def _is_api(scope: Scope) -> bool:
    path = str(scope.get("path", ""))
    return path == _API_PREFIX or path.startswith(_API_PREFIX + "/")


def _declared_length(scope: Scope) -> int | None:
    """Return the declared Content-Length of a request, or None if absent or not a number."""
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            text = value.decode("latin-1")
            return int(text) if text.isascii() and text.isdigit() else None
    return None

class NoStoreMiddleware:
    """Set Cache-Control: no-store on every response under /api.

    IN: app (ASGI). OUT: the app's response with the header. FAILS-WITH: nothing.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _is_api(scope):
            await self.app(scope, receive, send)
            return

        async def send_no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_no_store)


class BodyLimitMiddleware:
    """Refuse request bodies above a byte limit, by Content-Length or by the bytes received.

    IN: app (ASGI), max_bytes (int >= 1). OUT: a 413 error envelope, or the app's response.
    FAILS-WITH: BodyTooLarge (status 413) raised into the app while the body is read.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = _declared_length(scope)
        if declared is not None and declared > self._max_bytes:
            await error_response(generic_payload(), status=413)(scope, receive, send)
            return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self._max_bytes:
                    raise BodyTooLarge()
            return message

        await self.app(scope, limited_receive, send)


class ErrorBoundaryMiddleware:
    """Answer an unexpected exception with a 500 envelope and log only its type name.

    IN: app (ASGI). OUT: the app's response, or a 500 ErrorPayload when it raises an Exception
        before the response started. FAILS-WITH: re-raises when the response already started.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            log_exception_type(exc)
            if started:
                raise
            await error_response(generic_payload(), status=500)(scope, receive, send)
