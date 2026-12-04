"""
Purpose: The only module that talks to a product-model SDK. Sends one prompt, parses the reply once
    into a caller-supplied Pydantic contract, retries once on transient failure, and raises a typed
    AppError otherwise. Never returns a default or fallback value.
Input: task (str), prompt (str), response_model (type[BaseModel] with extra="forbid"), and a
    ModelConfig from C3 carrying the API key as a SecretStr.
Output: A validated response_model instance, or AppError with component C5.
Called by: C7, C8, C10, C13, C18 through ModelClient; C12 for aclose(); developers through
    `python -m backend.app.models.adapter --doctor`.
Calls: backend.app.contracts (AppError, ErrorCode, ContractModel, Id, Text, Label),
    backend.app.config (ModelConfig, get_model_config, snapshot_env), backend.app.devlog
    (get_logger, redact_text), backend.app.error_helpers, google.genai, anthropic and httpx
    (imported lazily inside the three transports only).
If it breaks check: .kiro/specs/c5-model-adapter/design.md (error mapping table, properties 1 to 10).
    Errors and logs must never carry the key, the prompt, or the raw reply.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib
import logging
import math
import sys
import time
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, Protocol, TypeVar

from pydantic import BaseModel, NonNegativeInt, StrictBool, TypeAdapter, ValidationError

from backend.app.config import ModelConfig, get_model_config, snapshot_env
from backend.app.contracts._base import ContractModel, Id, Label, Text
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.devlog import get_logger, redact_text
from backend.app.error_helpers import config_missing_error, validation_error

COMPONENT: Final[str] = "C5"
MAX_ATTEMPTS: Final[int] = 2
DEFAULT_TIMEOUT_S: Final[float] = 5.75
DEFAULT_RETRY_DELAY_S: Final[float] = 0.25
ANTHROPIC_MAX_TOKENS: Final[int] = 1024
GEMMA4_PREFIX: Final[str] = "gemma-4-"
GEMMA4_MARKER: Final[str] = "gemma-4"
OPENROUTER_URL: Final[str] = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_REFERER: Final[str] = "http://localhost:8080"
OPENROUTER_TITLE: Final[str] = "Remember"
OPENROUTER_RETRYABLE_STATUSES: Final[frozenset[int]] = frozenset({408, 429, 500, 502, 503, 504})
FALLBACK_CODES: Final[frozenset[ErrorCode]] = frozenset(
    {ErrorCode.MODEL_TIMEOUT, ErrorCode.MODEL_PROVIDER_ERROR, ErrorCode.MODEL_INVALID_OUTPUT}
)
DOCTOR_TASK: Final[str] = "doctor_ping"
DOCTOR_PROMPT: Final[str] = (
    "Reply with only a JSON object that matches this schema: "
    '{"ok": <true or false>}. '
    'Example reply: {"ok": true}'
)

T = TypeVar("T", bound=BaseModel)

_TASK_ADAPTER: Final[TypeAdapter[str]] = TypeAdapter(Id)
_PROMPT_ADAPTER: Final[TypeAdapter[str]] = TypeAdapter(Text)


class FailureKind(StrEnum):
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    SERVER = "server"
    REJECTED = "rejected"


class TransportFailure(Exception):
    """A provider failure already classified by a transport. Carries no response body.

    IN: kind (FailureKind), status (HTTP status or None).
    OUT: an exception with `kind` and `status`.
    FAILS-WITH: nothing.
    """

    def __init__(self, *, kind: FailureKind, status: int | None = None) -> None:
        super().__init__(f"{kind.value} status={status}")
        self.kind = kind
        self.status = status


class ProviderTransport(Protocol):
    async def complete(self, *, prompt: str, timeout_s: float) -> str: ...

    async def aclose(self) -> None: ...


class ModelClient(Protocol):
    async def generate(self, *, task: str, prompt: str, response_model: type[T]) -> T: ...

    async def aclose(self) -> None: ...


def _kind_for_status(status: int | None) -> FailureKind:
    if status == 429:
        return FailureKind.RATE_LIMIT
    if status is None or status >= 500:
        return FailureKind.SERVER
    return FailureKind.REJECTED


def _import_sdk(module_name: str) -> Any:
    try:
        return importlib.import_module(module_name)
    except ImportError:
        raise config_missing_error(
            COMPONENT, "resolve_provider", f"provider SDK {module_name} is not installed"
        ) from None


async def _maybe_close(resource: Any) -> None:
    close = getattr(resource, "aclose", None) or getattr(resource, "close", None)
    if close is None:
        return
    result = close()
    if asyncio.iscoroutine(result):
        await result


class GeminiTransport:
    """Transport for Gemma through google-genai.

    IN: api_key (str), model (str).
    OUT: a ProviderTransport.
    FAILS-WITH: AppError(C5, resolve_provider, CONFIG_MISSING) if google-genai is not installed.
    """

    def __init__(self, *, api_key: str, model: str) -> None:
        genai = _import_sdk("google.genai")
        errors = _import_sdk("google.genai.errors")
        self._api_error: type[Exception] = errors.APIError
        self._client: Any = genai.Client(api_key=api_key)
        self._model = model
        # Gemma 4 thinks by default, which adds hidden thought tokens to every call. Ask for the
        # minimum. Other models get no config, so their behavior is unchanged.
        self._config: Any = None
        if model.startswith(GEMMA4_PREFIX):
            types = _import_sdk("google.genai.types")
            self._config = types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
            )

    async def complete(self, *, prompt: str, timeout_s: float) -> str:
        """Send one prompt and return the reply text.

        IN: prompt (str), timeout_s (float, enforced by the adapter).
        OUT: non-empty reply text.
        FAILS-WITH: TransportFailure with the kind for the HTTP status; SERVER on an empty reply.
        """
        extra: dict[str, Any] = {} if self._config is None else {"config": self._config}
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model, contents=prompt, **extra
            )
        except self._api_error as exc:
            code = getattr(exc, "code", None)
            status = code if isinstance(code, int) else None
            raise TransportFailure(kind=_kind_for_status(status), status=status) from None
        except TimeoutError:
            raise TransportFailure(kind=FailureKind.TIMEOUT) from None
        except OSError:
            raise TransportFailure(kind=FailureKind.SERVER) from None
        text = getattr(response, "text", None)
        if not isinstance(text, str) or not text.strip():
            raise TransportFailure(kind=FailureKind.SERVER)
        return text

    async def aclose(self) -> None:
        await _maybe_close(self._client.aio)


class AnthropicTransport:
    """Transport for Claude through the anthropic SDK, with SDK retries off.

    IN: api_key (str), model (str).
    OUT: a ProviderTransport.
    FAILS-WITH: AppError(C5, resolve_provider, CONFIG_MISSING) if anthropic is not installed.
    """

    def __init__(self, *, api_key: str, model: str) -> None:
        sdk = _import_sdk("anthropic")
        self._sdk = sdk
        self._client: Any = sdk.AsyncAnthropic(api_key=api_key, max_retries=0)
        self._model = model

    async def complete(self, *, prompt: str, timeout_s: float) -> str:
        """Send one prompt and return the reply text.

        IN: prompt (str), timeout_s (float, enforced by the adapter).
        OUT: non-empty reply text.
        FAILS-WITH: TransportFailure with the kind for the SDK error; SERVER on an empty reply.
        """
        sdk = self._sdk
        try:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=ANTHROPIC_MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
            )
        except sdk.RateLimitError:
            raise TransportFailure(kind=FailureKind.RATE_LIMIT, status=429) from None
        except sdk.APITimeoutError:
            raise TransportFailure(kind=FailureKind.TIMEOUT) from None
        except sdk.APIConnectionError:
            raise TransportFailure(kind=FailureKind.SERVER) from None
        except sdk.APIStatusError as exc:
            status = getattr(exc, "status_code", None)
            status = status if isinstance(status, int) else None
            raise TransportFailure(kind=_kind_for_status(status), status=status) from None
        parts = [
            block.text
            for block in getattr(response, "content", [])
            if getattr(block, "type", None) == "text" and isinstance(getattr(block, "text", None), str)
        ]
        text = "".join(parts)
        if not text.strip():
            raise TransportFailure(kind=FailureKind.SERVER)
        return text

    async def aclose(self) -> None:
        await _maybe_close(self._client)


class OpenRouterTransport:
    """Transport for OpenRouter's chat completions endpoint through httpx, non-streaming.

    IN: api_key (str), model (str).
    OUT: a ProviderTransport.
    FAILS-WITH: AppError(C5, resolve_provider, CONFIG_MISSING) if httpx is not installed.
    """

    def __init__(self, *, api_key: str, model: str) -> None:
        self._httpx = _import_sdk("httpx")
        self._client: Any = self._httpx.AsyncClient()
        self._model = model
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": OPENROUTER_REFERER,
            "X-OpenRouter-Title": OPENROUTER_TITLE,
        }

    def _body(self, prompt: str) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            # Every C5 prompt asks for one JSON object. JSON mode plus response healing makes
            # OpenRouter return bare JSON, and require_parameters routes only to hosts that
            # honor response_format. C5 still parses the reply once against the contract.
            "response_format": {"type": "json_object"},
            "plugins": [{"id": "response-healing"}],
            "provider": {"require_parameters": True},
        }
        if GEMMA4_MARKER in self._model:
            # Gemma 4 thinks by default, which adds hidden thought tokens to every call.
            body["reasoning"] = {"effort": "none"}
        return body

    async def complete(self, *, prompt: str, timeout_s: float) -> str:
        """Send one prompt and return the reply text.

        IN: prompt (str), timeout_s (float, applied to the HTTP request).
        OUT: non-empty text from choices[0].message.content.
        FAILS-WITH: TransportFailure. TIMEOUT on an httpx timeout; SERVER on a network error, on
            HTTP 408/429/5xx, and on an empty or malformed reply; REJECTED on other HTTP errors.
        """
        httpx = self._httpx
        try:
            response = await self._client.post(
                OPENROUTER_URL, headers=self._headers, json=self._body(prompt), timeout=timeout_s
            )
        except httpx.TimeoutException:
            raise TransportFailure(kind=FailureKind.TIMEOUT) from None
        except httpx.TransportError:
            raise TransportFailure(kind=FailureKind.SERVER) from None
        status = response.status_code
        if status in OPENROUTER_RETRYABLE_STATUSES or status >= 500:
            raise TransportFailure(kind=FailureKind.SERVER, status=status)
        if status >= 400:
            raise TransportFailure(kind=FailureKind.REJECTED, status=status)
        try:
            payload = response.json()
        except ValueError:
            raise TransportFailure(kind=FailureKind.SERVER, status=status) from None
        choices = payload.get("choices") if isinstance(payload, dict) else None
        first = choices[0] if isinstance(choices, list) and choices else None
        message = first.get("message") if isinstance(first, dict) else None
        text = message.get("content") if isinstance(message, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise TransportFailure(kind=FailureKind.SERVER, status=status)
        return text

    async def aclose(self) -> None:
        await _maybe_close(self._client)


SUPPORTED_PROVIDERS: Final[
    Mapping[str, type[GeminiTransport] | type[AnthropicTransport] | type[OpenRouterTransport]]
] = {
    "google": GeminiTransport,
    "anthropic": AnthropicTransport,
    "openrouter": OpenRouterTransport,
}


class DoctorReport(ContractModel):
    provider: Label
    model: Label
    ok: StrictBool
    latency_ms: NonNegativeInt


class _Pong(ContractModel):
    ok: StrictBool


def _error(code: ErrorCode, step: str, message_dev: str, *, retryable: bool) -> AppError:
    return AppError(
        component=COMPONENT, step=step, code=code, message_dev=message_dev, retryable=retryable
    )


def _validate_timeouts(timeout_s: float, retry_delay_s: float) -> None:
    for name, value, minimum_exclusive in (
        ("timeout_s", timeout_s, True),
        ("retry_delay_s", retry_delay_s, False),
    ):
        valid = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and (value > 0 if minimum_exclusive else value >= 0)
        )
        if not valid:
            raise validation_error(
                COMPONENT,
                "validate_timeouts",
                f"{name} must be a finite number "
                f"{'> 0' if minimum_exclusive else '>= 0'}",
            )


def _validate_arguments(task: str, prompt: str, response_model: type[BaseModel]) -> None:
    try:
        _TASK_ADAPTER.validate_python(task)
    except ValidationError:
        raise validation_error(
            COMPONENT, "validate_task", "task must be a non-empty string without whitespace"
        ) from None
    try:
        _PROMPT_ADAPTER.validate_python(prompt)
    except ValidationError:
        raise validation_error(
            COMPONENT, "validate_prompt", "prompt must be a non-blank string without NUL"
        ) from None
    if not (
        isinstance(response_model, type)
        and issubclass(response_model, BaseModel)
        and response_model.model_config.get("extra") == "forbid"
    ):
        raise validation_error(
            COMPONENT,
            "validate_response_model",
            "response_model must be a pydantic BaseModel subclass with extra='forbid'",
        )


def _failure_error(failure: TransportFailure, task: str, attempt: int) -> AppError:
    base = f"task={task} attempt={attempt}/{MAX_ATTEMPTS}"
    status = f" status={failure.status}" if failure.status is not None else ""
    if failure.kind is FailureKind.TIMEOUT:
        return _error(
            ErrorCode.MODEL_TIMEOUT, "call_provider", f"{base} provider timeout", retryable=True
        )
    if failure.kind is FailureKind.RATE_LIMIT:
        return _error(
            ErrorCode.MODEL_RATE_LIMIT, "call_provider", f"{base} rate limited{status}", retryable=True
        )
    if failure.kind is FailureKind.SERVER:
        return _error(
            ErrorCode.MODEL_PROVIDER_ERROR,
            "call_provider",
            f"{base} provider failure{status}",
            retryable=True,
        )
    return _error(
        ErrorCode.MODEL_PROVIDER_ERROR,
        "call_provider",
        f"{base} provider rejected the request{status}",
        retryable=False,
    )


def _parse_error(exc: ValidationError, task: str, attempt: int) -> AppError:
    kinds = sorted({str(item["type"]) for item in exc.errors(include_input=False, include_url=False)})
    return _error(
        ErrorCode.MODEL_INVALID_OUTPUT,
        "parse_output",
        f"task={task} attempt={attempt}/{MAX_ATTEMPTS} reply did not match the contract: "
        f"{','.join(kinds)}",
        retryable=True,
    )


class ModelAdapter:
    """Validation, timeout, one retry, parse-once and error mapping over a ProviderTransport.

    IN: transport (ProviderTransport), logger (logging.Logger), timeout_s (float > 0),
        retry_delay_s (float >= 0).
    OUT: a ModelClient.
    FAILS-WITH: AppError(C5, validate_timeouts, VALIDATION_ERROR) on bad timeouts.
    """

    def __init__(
        self,
        *,
        transport: ProviderTransport,
        logger: logging.Logger,
        timeout_s: float,
        retry_delay_s: float,
        fallback_transport: ProviderTransport | None = None,
        fallback_model: str | None = None,
        model: str | None = None,
    ) -> None:
        _validate_timeouts(timeout_s, retry_delay_s)
        if (fallback_transport is None) != (fallback_model is None):
            raise validation_error(
                COMPONENT,
                "validate_fallback",
                "fallback_transport and fallback_model must be given together",
            )
        self._transport = transport
        self._fallback_transport = fallback_transport
        self._fallback_model = fallback_model
        self._model = model
        self._logger = logger
        self._timeout_s = timeout_s
        self._retry_delay_s = retry_delay_s

    async def generate(self, *, task: str, prompt: str, response_model: type[T]) -> T:
        """Send the prompt and return the reply parsed once into response_model.

        IN: task (Id), prompt (non-blank str), response_model (BaseModel subclass, extra="forbid").
        OUT: an instance of response_model validated from the exact reply text.
        FAILS-WITH: AppError with component C5. Steps validate_task, validate_prompt,
            validate_response_model (VALIDATION_ERROR); call_provider (MODEL_TIMEOUT,
            MODEL_RATE_LIMIT, MODEL_PROVIDER_ERROR); parse_output (MODEL_INVALID_OUTPUT).
            At most 2 provider calls; a rejected request is not retried.
        """
        _validate_arguments(task, prompt, response_model)
        prompt_sha12 = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
        attempt = 0
        transport = self._transport
        model = self._model
        while True:
            attempt += 1
            started = time.monotonic()
            err: AppError
            try:
                async with asyncio.timeout(self._timeout_s):
                    text = await transport.complete(prompt=prompt, timeout_s=self._timeout_s)
                result = response_model.model_validate_json(text)
            except TimeoutError:
                err = _error(
                    ErrorCode.MODEL_TIMEOUT,
                    "call_provider",
                    f"task={task} attempt={attempt}/{MAX_ATTEMPTS} provider timeout",
                    retryable=True,
                )
            except TransportFailure as failure:
                err = _failure_error(failure, task, attempt)
            except ValidationError as exc:
                err = _parse_error(exc, task, attempt)
            else:
                self._log(task, attempt, "ok", started, prompt_sha12, model)
                return result
            self._log(task, attempt, err.code.value, started, prompt_sha12, model)
            if not err.retryable or attempt >= MAX_ATTEMPTS:
                raise err
            if (
                err.code in FALLBACK_CODES
                and self._fallback_transport is not None
                and transport is not self._fallback_transport
            ):
                # The primary model is slow, overloaded or answered off-contract: spend the retry
                # on the fallback model.
                transport = self._fallback_transport
                model = self._fallback_model
                self._logger.info(
                    "model_fallback",
                    extra={
                        "fields": {
                            "task": task,
                            "attempt": attempt + 1,
                            "after": err.code.value,
                            "fallback_model": self._fallback_model,
                        }
                    },
                )
            await asyncio.sleep(self._retry_delay_s)

    def _log(
        self,
        task: str,
        attempt: int,
        outcome: str,
        started: float,
        prompt_sha12: str,
        model: str | None,
    ) -> None:
        self._logger.info(
            "model_call",
            extra={
                "fields": {
                    "task": task,
                    "attempt": attempt,
                    "model": model,
                    "outcome": outcome,
                    "latency_ms": int((time.monotonic() - started) * 1000),
                    "prompt_sha12": prompt_sha12,
                }
            },
        )

    async def aclose(self) -> None:
        try:
            await self._transport.aclose()
        finally:
            if self._fallback_transport is not None:
                await self._fallback_transport.aclose()


def create_model_client(
    config: ModelConfig,
    *,
    transport: ProviderTransport | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    retry_delay_s: float = DEFAULT_RETRY_DELAY_S,
    fallback_name: str | None = None,
    fallback_transport: ProviderTransport | None = None,
) -> ModelAdapter:
    """Build a ModelAdapter from a C3 ModelConfig.

    IN: config (ModelConfig), optional transport and fallback_transport (test seams), timeout_s,
        retry_delay_s, fallback_name (the C3 MODEL_FALLBACK_NAME value, or None for no fallback).
    OUT: a ModelAdapter. The real transports receive config.api_key's value and nothing from the
        process environment. With a fallback, the second attempt after a MODEL_TIMEOUT,
        MODEL_PROVIDER_ERROR or MODEL_INVALID_OUTPUT runs on the fallback model of the same
        provider.
    FAILS-WITH: AppError(C5, validate_config, VALIDATION_ERROR) if config is not a ModelConfig;
        validate_timeouts (VALIDATION_ERROR) on bad timeouts; resolve_provider (CONFIG_MISSING)
        for an unsupported provider or a missing SDK.
    """
    if not isinstance(config, ModelConfig):
        raise validation_error(COMPONENT, "validate_config", "config must be a ModelConfig")
    _validate_timeouts(timeout_s, retry_delay_s)
    if fallback_name is not None and fallback_name == config.name:
        fallback_name = None  # retrying the same congested model is what the fallback avoids
    if transport is None:
        transport_cls = SUPPORTED_PROVIDERS.get(config.provider)
        if transport_cls is None:
            raise config_missing_error(
                COMPONENT, "resolve_provider", "model provider is not supported"
            )
        transport = transport_cls(api_key=config.api_key.get_secret_value(), model=config.name)
        if fallback_name is not None and fallback_transport is None:
            fallback_transport = transport_cls(
                api_key=config.api_key.get_secret_value(), model=fallback_name
            )
    elif fallback_name is not None and fallback_transport is None:
        raise validation_error(
            COMPONENT,
            "validate_fallback",
            "fallback_name with an injected transport needs a fallback_transport",
        )
    return ModelAdapter(
        transport=transport,
        logger=get_logger(COMPONENT),
        timeout_s=timeout_s,
        retry_delay_s=retry_delay_s,
        fallback_transport=fallback_transport,
        fallback_model=fallback_name if fallback_transport is not None else None,
        model=config.name,
    )


async def doctor_ping(
    config: ModelConfig, *, transport: ProviderTransport | None = None
) -> DoctorReport:
    """Send one fixed ping to the provider and report the result.

    IN: config (ModelConfig), optional transport (test seam).
    OUT: DoctorReport with provider, model, ok and latency_ms. It holds no key and no reply text.
    FAILS-WITH: the AppError from create_model_client or generate.
    """
    client = create_model_client(config, transport=transport)
    started = time.monotonic()
    try:
        pong = await client.generate(task=DOCTOR_TASK, prompt=DOCTOR_PROMPT, response_model=_Pong)
    finally:
        await client.aclose()
    return DoctorReport(
        provider=config.provider,
        model=config.name,
        ok=pong.ok,
        latency_ms=int((time.monotonic() - started) * 1000),
    )


def main(argv: Sequence[str]) -> int:
    """Run the live provider check: `python -m backend.app.models.adapter --doctor`.

    IN: argv with --doctor (required) and --env-file PATH (optional).
    OUT: exit code 0 and one status line on success; exit code 1 and one failure line on AppError.
        The line holds provider, model, step and code only, passed through redact_text.
    FAILS-WITH: SystemExit from argparse on bad flags.
    """
    parser = argparse.ArgumentParser(prog="python -m backend.app.models.adapter")
    parser.add_argument("--doctor", action="store_true", required=True)
    parser.add_argument("--env-file", type=Path, default=None)
    args = parser.parse_args(list(argv))
    try:
        config = get_model_config(snapshot_env(args.env_file))
        report = asyncio.run(doctor_ping(config))
    except AppError as err:
        print(redact_text(f"C5 doctor: FAIL step={err.step} code={err.code.value}"))
        return 1
    print(
        redact_text(
            f"C5 doctor: {'ok' if report.ok else 'FAIL'} provider={report.provider} "
            f"model={report.model} latency_ms={report.latency_ms}"
        )
    )
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
