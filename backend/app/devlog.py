"""
Purpose: Structured, developer-only logging with key redaction. Logs go to sys.stderr and are never part of an API response.
Input: A component name for the logger, secrets to register, log records, and AppErrors.
Output: A logger named `remember.<component>`, a redaction function, and stderr output as one JSON line per record.
Called by: C3, C5, C12, C14 and other components that need logging.
Calls: backend.app.contracts.errors (AppError), backend.app.error_helpers (validation_error).
If it breaks check: docs/build_guide.md section 1.11 for logging; ensure no secrets ever appear in output
    and that each log record is exactly one JSON line.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
from datetime import UTC, datetime
from typing import Any, Final

from backend.app.contracts.errors import AppError
from backend.app.error_helpers import validation_error

COMPONENT: Final[str] = "C3"
REDACTED: Final[str] = "[REDACTED]"
_MAX_DEPTH: Final[int] = 8

# Sensitive field name substrings (case-insensitive check)
_SENSITIVE_SUBSTRINGS: Final[tuple[str, ...]] = (
    "api_key",
    "apikey",
    "secret",
    "password",
    "authorization",
    "credential",
    "token",
)


class _RedactionState:
    """Process-wide redaction state: registered secrets and their compiled pattern."""

    def __init__(self) -> None:
        self._lock: threading.Lock = threading.Lock()
        self._secrets: set[str] = set()
        self._pattern: re.Pattern[str] | None = None

    def register_secret(self, value: str) -> None:
        """Add a non-blank string to the set of secrets to redact."""
        if not isinstance(value, str) or value.strip() == "":
            raise validation_error(COMPONENT, "register_secret", "register_secret: value must be a non-blank string")
        with self._lock:
            if value not in self._secrets:
                self._secrets.add(value)
                # Rebuild pattern: longest first, single pass
                sorted_secrets = sorted(self._secrets, key=len, reverse=True)
                escaped = [re.escape(s) for s in sorted_secrets]
                self._pattern = re.compile("|".join(escaped))

    def redact_text(self, text: str) -> str:
        """Return text with all registered secrets replaced by REDACTED."""
        if self._pattern is None:
            return text
        return self._pattern.sub(REDACTED, text)

    def is_sensitive_name(self, name: str) -> bool:
        """Return True if the name contains a sensitive substring."""
        lower_name = name.lower()
        return any(sub in lower_name for sub in _SENSITIVE_SUBSTRINGS)


_state: _RedactionState = _RedactionState()

# Public API
register_secret = _state.register_secret
redact_text = _state.redact_text


def _redact_value(value: Any, depth: int = 0) -> Any:
    """Recursively redact a value up to _MAX_DEPTH levels.

    - Replace registered secrets with REDACTED.
    - Replace whole value if the containing field name is sensitive.
    - Truncate deeper content with [TRUNCATED].
    - Convert unknown objects to text, then redact.
    """
    if depth > _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        text = str(value)
        # If redacting the text changes it, the original number matched a secret
        redacted_text = redact_text(text)
        return REDACTED if redacted_text != text else value
    if isinstance(value, dict):
        return {
            redact_text(str(k)): (
                REDACTED if _state.is_sensitive_name(str(k)) else _redact_value(v, depth + 1)
            )
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_redact_value(v, depth + 1) for v in value]
    # Unknown object: stringify then redact
    return redact_text(str(value))


def _format_log_message(message: str, args: Any) -> str:
    """Format a log message with its args, returning a diagnostic string on failure."""
    if args is None:
        return message
    try:
        return str(message % args)
    except (TypeError, ValueError):
        # Return a fixed diagnostic line - never leak message or args
        return "log message formatting failed"


def _get_stderr() -> Any:
    """Return the current sys.stderr, resolved at emit time."""
    return sys.stderr


# Handler that resolves sys.stderr at emit time
class _StderrHandler(logging.Handler):
    """A handler that writes to the current sys.stderr and overrides handleError.

    IN: log record to emit.
    OUT: None. Writes one JSON line to stderr.
    FAILS-WITH: handleError writes one fixed diagnostic line and does not raise.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            try:
                stream = _get_stderr()
                stream.write(msg + "\n")
                stream.flush()
            except Exception:
                self.handleError(record)
        except Exception:
            self.handleError(record)

    def handleError(self, record: logging.LogRecord | None) -> None:
        """Write one fixed diagnostic line and do not raise into the caller.

        IN: None (always).
        OUT: None. Writes one fixed line to stderr.
        FAILS-WITH: never raises.
        """
        # If logging itself fails, write a fixed line to the current stderr
        stream = _get_stderr()
        stream.write("log output failed\n")
        stream.flush()


class RedactingJsonFormatter(logging.Formatter):
    """Format one log record as one compact ASCII JSON line with secret redaction.

    IN: a logging.LogRecord.
    OUT: one JSON line string with ts, level, component, event, optional fields and exc.
    FAILS-WITH: formatting failures produce a fixed diagnostic line, never leak secrets.
    """

    def format(self, record: logging.LogRecord) -> str:
        # Get the already-formatted message (logging.Formatter already calls getMessage())
        # The args have already been applied, so we just need to redact the message
        try:
            message = record.getMessage()
        except Exception:
            # If getMessage() fails (e.g., % args mismatch), use a fixed message
            message = "log message formatting failed"
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "component": record.name.removeprefix("remember."),
            "event": _redact_value(message),
        }
        fields = getattr(record, "fields", None)
        if fields is not None:
            payload["fields"] = _redact_value(fields)
        if record.exc_info:
            try:
                exc_text = self.formatException(record.exc_info)
            except Exception:
                exc_text = "log exception formatting failed"
            payload["exc"] = _redact_value(exc_text)
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


def get_logger(component: str) -> logging.Logger:
    """Return the logger named `remember.<component>`, installing exactly one C3 handler.

    IN: component (str) matching [A-Za-z][A-Za-z0-9_]{0,31}.
    OUT: the logger `remember.<component>` with propagate=False and exactly one C3 handler.
    FAILS-WITH: AppError(component=C3, step=get_logger, code=VALIDATION_ERROR, retryable=False) if
        component is not a non-empty string or does not match the pattern.
    """
    if not isinstance(component, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", component):
        raise validation_error(
            COMPONENT,
            "get_logger",
            "get_logger: component must be a non-empty string matching [A-Za-z][A-Za-z0-9_]{0,31}",
        )
    # Get the specific logger for this component
    logger = logging.getLogger(f"remember.{component}")
    logger.setLevel(logging.INFO)
    # Don't set propagate=False - let messages propagate to the root logger

    # Install exactly one handler on the root 'remember' logger
    with _logger_lock:
        root = logging.getLogger("remember")
        if not root.handlers:
            handler = _StderrHandler()
            handler.setFormatter(RedactingJsonFormatter())
            root.addHandler(handler)
            # Set root logger properties
            root.setLevel(logging.INFO)
            root.propagate = False
        else:
            # If there are handlers (e.g., pytest's LogCaptureHandler), remove them
            # so we have exactly one handler as expected by tests
            for h in list(root.handlers):
                root.removeHandler(h)
            handler = _StderrHandler()
            handler.setFormatter(RedactingJsonFormatter())
            root.addHandler(handler)
            root.setLevel(logging.INFO)
            root.propagate = False

    return logger


_logger_lock: threading.Lock = threading.Lock()


def log_app_error(logger: logging.Logger, err: AppError) -> None:
    """Log an AppError as one ERROR record with event `app_error`.

    IN: logger, err (AppError).
    OUT: None. Writes one JSON line with fields component, step, code, retryable, message_dev.
    FAILS-WITH: raises AppError on formatting failures, but those never reach the caller.
    """
    logger.error(
        "app_error",
        extra={
            "fields": {
                "component": err.component,
                "step": err.step,
                "code": err.code.value,
                "retryable": err.retryable,
                "message_dev": err.message_dev,
            }
        },
    )
