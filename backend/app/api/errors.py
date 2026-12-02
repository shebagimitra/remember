"""
Purpose: The one error envelope of the HTTP layer. Maps every failure to an ErrorPayload with the
    resting message and a status from a single table, and logs typed errors without private fields.
Input: AppError, ErrorPayload, FastAPI validation errors, Starlette HTTP errors, other exceptions.
Output: JSON responses whose body parses as ErrorPayload, plus the handlers that produce them.
Called by: backend.app.main, backend.app.api.guards, limits, media, middleware, registry, routes.
Calls: backend.app.contracts (AppError, ErrorPayload, error_payload_from), backend.app.devlog,
    fastapi, starlette.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Error status table). A body never carries
    message_dev, a component, a step, an input value, or a stack trace. Logs carry only component,
    step, code, retryable, and exception type names.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import Response

from backend.app.contracts.decision import ErrorPayload, error_payload_from
from backend.app.contracts.errors import RESTING_MESSAGE, AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.devlog import get_logger

__all__ = [
    "COMPONENT",
    "STATUS_BY_CODE",
    "ApiAppError",
    "BodyTooLarge",
    "api_error",
    "app_error_handler",
    "error_response",
    "generic_payload",
    "http_exception_handler",
    "log_exception_type",
    "log_typed_error",
    "status_for_code",
    "validation_exception_handler",
]

COMPONENT: Final[str] = "C12"

STATUS_BY_CODE: Final[Mapping[ErrorCode, int]] = MappingProxyType(
    {
        ErrorCode.RATE_LIMIT_EXCEEDED: 429,
        ErrorCode.DAILY_CAP_EXCEEDED: 503,
        ErrorCode.SANDBOX_NOT_FOUND: 404,
        ErrorCode.VALIDATION_ERROR: 400,
        ErrorCode.MODEL_INVALID_OUTPUT: 503,
        ErrorCode.MODEL_TIMEOUT: 503,
        ErrorCode.MODEL_RATE_LIMIT: 503,
        ErrorCode.MODEL_PROVIDER_ERROR: 503,
        ErrorCode.TRUST_VIOLATION: 500,
        ErrorCode.CONFIG_MISSING: 500,
    }
)

_NO_STORE: Final[str] = "no-store"
_LOGGER = get_logger(COMPONENT)


class ApiAppError(AppError):
    """An AppError of component C12 that may fix its own HTTP status and Retry-After value.

    IN: keyword-only step, code, message_dev, retryable, optional http_status and retry_after.
    OUT: an AppError with component C12.
    FAILS-WITH: pydantic.ValidationError at construction (a programmer error).
    """

    def __init__(
        self,
        *,
        step: str,
        code: ErrorCode,
        message_dev: str,
        retryable: bool,
        http_status: int | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(
            component=COMPONENT,
            step=step,
            code=code,
            message_dev=message_dev,
            retryable=retryable,
        )
        self.http_status = http_status
        self.retry_after = retry_after


class BodyTooLarge(HTTPException):
    """Raised while a request body is being read and has crossed the size limit (status 413)."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


def api_error(
    step: str,
    code: ErrorCode,
    message_dev: str,
    *,
    retryable: bool = False,
    http_status: int | None = None,
    retry_after: int | None = None,
) -> ApiAppError:
    """Build (never raise) an AppError with component C12.

    IN: step, code, message_dev, and optional retryable, http_status, retry_after.
    OUT: ApiAppError. FAILS-WITH: pydantic.ValidationError on a blank step or message (a bug).
    """
    return ApiAppError(
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=retryable,
        http_status=http_status,
        retry_after=retry_after,
    )


def status_for_code(code: ErrorCode) -> int:
    """Return the HTTP status of an error code from the status table.

    IN: code (ErrorCode). OUT: int status. FAILS-WITH: KeyError never, the table covers every code.
    """
    return STATUS_BY_CODE[code]


def generic_payload() -> ErrorPayload:
    """The non-retryable VALIDATION_ERROR payload used for errors that are not AppErrors.

    IN: nothing. OUT: ErrorPayload with the resting message. FAILS-WITH: nothing.
    """
    return ErrorPayload(
        kind="error", code=ErrorCode.VALIDATION_ERROR, message=RESTING_MESSAGE, retryable=False
    )


def error_response(
    source: AppError | ErrorPayload,
    status: int | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the JSON error response for an AppError or an ErrorPayload.

    IN: source, optional status (otherwise the table or the error's own status), extra headers.
    OUT: JSONResponse whose body equals the ErrorPayload and which carries Cache-Control no-store.
    FAILS-WITH: nothing for a valid source.
    """
    payload = error_payload_from(source) if isinstance(source, AppError) else source
    chosen = status if status is not None else status_for_code(payload.code)
    merged: dict[str, str] = {"Cache-Control": _NO_STORE}
    if isinstance(source, ApiAppError):
        if status is None and source.http_status is not None:
            chosen = source.http_status
        if source.retry_after is not None:
            merged["Retry-After"] = str(source.retry_after)
    if headers is not None:
        merged.update(headers)
    return JSONResponse(payload.model_dump(mode="json"), status_code=chosen, headers=merged)


def log_typed_error(err: AppError) -> None:
    """Log one typed error with component, step, code, and retryable only.

    IN: err (AppError). OUT: None. FAILS-WITH: nothing. message_dev is deliberately not logged.
    """
    _LOGGER.error(
        "app_error",
        extra={
            "fields": {
                "component": err.component,
                "step": err.step,
                "code": err.code.value,
                "retryable": err.retryable,
            }
        },
    )


def log_exception_type(exc: BaseException) -> None:
    """Log only the type name of an unexpected exception.

    IN: exc (BaseException). OUT: None. FAILS-WITH: nothing.
    """
    _LOGGER.error(
        "unexpected_exception",
        extra={"fields": {"component": COMPONENT, "exception_type": type(exc).__name__}},
    )


async def app_error_handler(request: Request, exc: Exception) -> Response:
    """Answer an AppError with the resting envelope and the status from the table.

    IN: request, exc (an AppError). OUT: JSONResponse. FAILS-WITH: re-raises a non-AppError exc.
    """
    if not isinstance(exc, AppError):
        raise exc
    log_typed_error(exc)
    return error_response(exc)


async def validation_exception_handler(request: Request, exc: Exception) -> Response:
    """Answer a request validation failure with 422 and no echo of any submitted value.

    IN: request, exc (FastAPI RequestValidationError). OUT: JSONResponse 422. FAILS-WITH: nothing.
    """
    return error_response(generic_payload(), status=422)


async def http_exception_handler(request: Request, exc: Exception) -> Response:
    """Answer a Starlette HTTPException (404, 405, 413, ...) with the resting envelope.

    IN: request, exc (a Starlette HTTPException). OUT: JSONResponse with the exception's status.
    FAILS-WITH: re-raises any other exception type.
    """
    if not isinstance(exc, StarletteHTTPException):
        raise exc
    status = exc.status_code if 400 <= exc.status_code < 600 else 500
    return error_response(generic_payload(), status=status)
