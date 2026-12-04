# Design Document: C5 Model Adapter

## Overview

C5 is the only module that talks to a product-model SDK (`google-genai` for Gemma 4, `anthropic` for Claude Haiku, and `httpx` for OpenRouter). It exposes one async method, `ModelClient.generate(task, prompt, response_model)`, that sends a prompt, parses the reply once into a caller-supplied Pydantic contract, and returns the validated instance. Any failure becomes an `AppError` with component `C5` and a step that names where it failed. There is no fallback value, no default scene and no fake `none` decision (hard rule 5).

The API key arrives only as the `SecretStr` inside the C3 `ModelConfig`. C5 reads no environment variable. Each call makes at most 2 attempts (1 retry) with a per-attempt timeout. Timeouts, HTTP 429, 5xx and connection errors, invalid JSON and schema mismatches are retried once. Authentication and bad-request errors are not retried. When the retry also fails, the last failure is raised.

C5 follows the C2 pattern: file header docstring, `IN / OUT / FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C5"`, validation before work, and the tests split into `unit/`, `adversarial/` and `property/`. C5 differs from C2 in that it performs I/O, so the provider call sits behind a small `ProviderTransport` protocol that tests replace with a fake. No test touches the network.

Tier MEDIUM, rigor STANDARD. The build guide section is `docs/build_guide.md` "C5: Model Adapter". Consumers are C7, C8, C10, C13 and C18.

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Provider seam | `ProviderTransport` protocol, one class per SDK | One class with `if provider ==` branches | Swappable, and tests inject a fake without patching SDKs |
| Where SDK errors are classified | Inside each transport, into `TransportFailure(kind)` | Adapter catches SDK exception types | The adapter stays SDK-free and unit-testable, and only transports import SDKs |
| Parsing | `response_model.model_validate_json(text)` exactly once, no repair, no code-fence stripping | Lenient extraction of JSON from prose | Harness rule "parse once at the boundary". Malformed output is a loud error |
| Native JSON mode | The prompt always carries the schema (harness prompt rule). `GeminiTransport` and `AnthropicTransport` send no JSON mode. `OpenRouterTransport` also sends `response_format: {"type": "json_object"}`, `plugins: [{"id": "response-healing"}]` and `provider: {"require_parameters": true}` | Same prompt-only request on OpenRouter | OpenRouter hosts of Gemma 4 can wrap JSON in Markdown fences, which C5 rejects. JSON mode plus response healing makes OpenRouter return bare JSON, and `require_parameters` routes only to hosts that honor `response_format`. C5 parsing is unchanged (VERIFY 1) |
| Timeout enforcement | `asyncio.timeout` in the adapter, plus the SDK's own timeout where one exists | SDK timeout only | One timeout behaviour for every provider and every fake |
| Retry scope | All transient classes plus invalid output, once | Retry only transport errors | Matches "malformed JSON retry-then-fail" in the build guide |
| Gemma 4 thinking | `GeminiTransport` passes `GenerateContentConfig(thinking_config=ThinkingConfig(thinking_level=ThinkingLevel.MINIMAL))` only when the model name starts with `gemma-4-` | Same config for every Gemini-family model | Gemma 4 thinks by default, which adds hidden latency. Other models were not verified to accept `thinking_level` and could fail with INVALID_ARGUMENT. Temperature is not set, so provider defaults stay |
| Retry routing | With `MODEL_FALLBACK_NAME` set, the retry after `MODEL_TIMEOUT`, `MODEL_PROVIDER_ERROR` or `MODEL_INVALID_OUTPUT` runs on the fallback model | Retry the failing primary | A timeout, 5xx or off-contract reply on the primary is likely to repeat. Rate limits still retry the primary, and rejections are not retried |
| Doctor | `doctor_ping()` plus a `--doctor` flag on `python -m backend.app.models.adapter` | Edit `scripts/verify.py` | `verify.py` is outside this spec's file list (see Dependencies) |

## Architecture

```mermaid
graph TD
    C3[C3 config.get_model_config] -->|ModelConfig with SecretStr| F[create_model_client]
    F --> A[ModelAdapter]
    A -->|ProviderTransport.complete| G[GeminiTransport<br/>google-genai]
    A -->|ProviderTransport.complete| N[AnthropicTransport<br/>anthropic]
    A -->|AppError| E[contracts.errors]
    A -->|task, attempt, outcome only| L[devlog logger C5]
    C7[C7 / C8 / C10 / C13 / C18] -->|generate| A
    D[--doctor CLI] --> P[doctor_ping]
    P --> A
```

Boundaries enforced by tooling:

- `backend.app.models.adapter` may import only the standard library, `pydantic`, `google.genai`, `anthropic`, `httpx` (OpenRouter transport only), `backend.app.contracts`, `backend.app.config` (types only), `backend.app.devlog` and `backend.app.error_helpers`.
- No other module may import `google.genai` or `anthropic` (ruff `TID251` banned-api, with a per-file ignore for `adapter.py`, plus an import-linter `forbidden` contract).

## Sequence Diagrams

### generate(): success on the retry

```mermaid
sequenceDiagram
    participant C as Caller (C8)
    participant A as ModelAdapter
    participant T as ProviderTransport
    C->>A: generate(task, prompt, response_model)
    A->>A: validate task, prompt, response_model
    A->>T: complete(prompt, timeout_s) [attempt 1]
    T-->>A: TransportFailure(RATE_LIMIT)
    A->>A: log attempt 1 outcome, sleep retry_delay_s
    A->>T: complete(prompt, timeout_s) [attempt 2]
    T-->>A: raw text
    A->>A: response_model.model_validate_json(text) once
    A-->>C: validated instance
```

### generate(): both attempts fail

```mermaid
sequenceDiagram
    participant C as Caller
    participant A as ModelAdapter
    participant T as ProviderTransport
    C->>A: generate(...)
    A->>T: complete [attempt 1]
    T-->>A: text "not json"
    A->>A: model_validate_json fails (MODEL_INVALID_OUTPUT)
    A->>T: complete [attempt 2]
    T-->>A: text "not json"
    A->>A: model_validate_json fails
    A-->>C: raise AppError(C5, parse_output, MODEL_INVALID_OUTPUT, retryable=True)
```

### --doctor

```mermaid
sequenceDiagram
    participant U as Developer
    participant M as main(--doctor)
    participant C3 as C3 config
    participant A as ModelAdapter
    U->>M: python -m backend.app.models.adapter --doctor
    M->>C3: get_model_config(snapshot_env(env_file))
    M->>A: doctor_ping(config)
    A->>A: generate("doctor_ping", fixed prompt, _Pong)
    A-->>M: DoctorReport(provider, model, ok, latency_ms)
    M-->>U: one line, passed through redact_text, no key
```

## Components and Interfaces

All code is Python 3.11 with strict typing.

### Component 1: `ModelClient` (the interface C7, C8, C10, C13 and C18 depend on)

**Purpose**: One swappable async seam. Callers hold a `ModelClient` and never see a provider.

```python
from typing import Protocol, TypeVar
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

class ModelClient(Protocol):
    async def generate(self, *, task: str, prompt: str, response_model: type[T]) -> T: ...
    async def aclose(self) -> None: ...
```

**Responsibilities**:
- Return a validated `response_model` instance or raise `AppError`.
- Be fakeable: C7 to C18 tests pass a fake `ModelClient` and need no SDK.

### Component 2: `ProviderTransport` (internal seam, one class per SDK)

**Purpose**: Send one prompt, return the raw reply text. Translate every SDK failure into `TransportFailure`. No parsing and no retry here.

```python
class FailureKind(StrEnum):
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"      # HTTP 429
    SERVER = "server"              # 5xx, connection reset
    REJECTED = "rejected"          # 400, 401, 403, 404: do not retry

class TransportFailure(Exception):
    kind: FailureKind
    status: int | None             # HTTP status only; never a response body

class ProviderTransport(Protocol):
    async def complete(self, *, prompt: str, timeout_s: float) -> str: ...
    async def aclose(self) -> None: ...
```

**Concrete transports**:
- `GeminiTransport(api_key: str, model: str)` builds `genai.Client(api_key=api_key)` and calls `client.aio.models.generate_content(model=model, contents=prompt)`. It maps `google.genai.errors.APIError.code` (429, 5xx, 4xx) to `FailureKind`. It returns `response.text`. When `model` starts with `gemma-4-` it also passes `config=GenerateContentConfig(thinking_config=ThinkingConfig(thinking_level=ThinkingLevel.MINIMAL))`; other models get no `config`. A missing or empty `text` raises `TransportFailure(SERVER)`, because the provider produced no usable reply.
- `AnthropicTransport(api_key: str, model: str)` builds `anthropic.AsyncAnthropic(api_key=api_key, max_retries=0)` (SDK retries off, so the adapter owns the single retry) and calls `messages.create(model=model, max_tokens=..., messages=[...])`. It maps `RateLimitError`, `APITimeoutError`, `APIConnectionError` and `APIStatusError.status_code`.
- `OpenRouterTransport(api_key: str, model: str)` selects `MODEL_PROVIDER=openrouter`. It uses one `httpx.AsyncClient` and sends a non-streaming `POST https://openrouter.ai/api/v1/chat/completions` with headers `Authorization: Bearer <MODEL_API_KEY>`, `Content-Type: application/json`, `HTTP-Referer: http://localhost:8080`, `X-OpenRouter-Title: Remember`. The body is `{"model": <active model>, "messages": [{"role": "user", "content": prompt}]}`, plus `"response_format": {"type": "json_object"}`, `"plugins": [{"id": "response-healing"}]`, `"provider": {"require_parameters": true}`, and `"reasoning": {"effort": "none"}` when the model name contains `gemma-4`. The messages stay a single user message, as in `GeminiTransport`, which sends no system instruction. The active model is the primary or, on the retry, `MODEL_FALLBACK_NAME`, so the fallback builds a second transport on the same provider and key. The request timeout is the adapter's `DEFAULT_TIMEOUT_S` (5.75 s), and the adapter's `asyncio.timeout` and 12 s worst-case ceiling apply unchanged. Reply text comes from `choices[0].message.content`. Mapping: `httpx.TimeoutException` gives `TIMEOUT` (`MODEL_TIMEOUT`); HTTP 408, 429, 500, 502, 503, 504, other 5xx, network errors, non-JSON bodies, and empty or missing `choices` or content give `SERVER` (retryable `MODEL_PROVIDER_ERROR`, so the fallback model takes attempt 2); other 4xx (400, 401, 402, 403, 404) give `REJECTED` (non-retryable `MODEL_PROVIDER_ERROR`). Exceptions are re-raised `from None` and carry only a kind and status, so neither the key nor the Authorization header reaches errors or logs. Setup needs only `MODEL_PROVIDER=openrouter`, `MODEL_NAME`, optional `MODEL_FALLBACK_NAME` and `MODEL_API_KEY`.
- If the SDK package is not installed, the constructor raises `AppError(C5, resolve_provider, CONFIG_MISSING)`.

### Component 3: `ModelAdapter`

**Purpose**: Validation, timeout, one retry, parse-once, error mapping, and redacted logging, over any `ProviderTransport`.

```python
class ModelAdapter:
    def __init__(
        self,
        *,
        transport: ProviderTransport,
        logger: logging.Logger,
        timeout_s: float,
        retry_delay_s: float,
    ) -> None: ...

    async def generate(self, *, task: str, prompt: str, response_model: type[T]) -> T: ...
    async def aclose(self) -> None: ...
```

**Responsibilities**:
- Validate arguments before any provider call.
- Run at most `MAX_ATTEMPTS = 2` attempts.
- Classify each failure as retryable or not, and map it to an `ErrorCode`.
- Log one record per attempt with `task`, `attempt`, `outcome`, `latency_ms`, `prompt_sha12`. Never log the prompt, the raw reply, parsed content or the key.

### Component 4: factory and doctor

```python
def create_model_client(
    config: ModelConfig,
    *,
    transport: ProviderTransport | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    retry_delay_s: float = DEFAULT_RETRY_DELAY_S,
    fallback_name: str | None = None,
    fallback_transport: ProviderTransport | None = None,
) -> ModelAdapter: ...

async def doctor_ping(config: ModelConfig, *, transport: ProviderTransport | None = None) -> DoctorReport: ...

def main(argv: Sequence[str]) -> int: ...
```

`transport=None` means build the real transport from `config.provider` and `config.api_key.get_secret_value()`. A transport passed by the caller is used as is (the test seam).

`fallback_name` is the C3 `get_model_fallback_name()` value (`MODEL_FALLBACK_NAME`, optional, `None` when absent or blank). A value equal to `config.name` is ignored. With `transport=None` the factory builds a second transport of the same provider and key for the fallback model. With an injected `transport`, a `fallback_name` needs an injected `fallback_transport` too, else `VALIDATION_ERROR` at `validate_fallback`. `ModelAdapter` takes `fallback_transport` and `fallback_model` together (or neither) and an optional `model` name used only for logs.

## Data Models

```python
COMPONENT: Final[str] = "C5"
MAX_ATTEMPTS: Final[int] = 2                 # 1 call + 1 retry
DEFAULT_TIMEOUT_S: Final[float] = 5.75       # per attempt; 2 x 5.75 + delay stays under the 12 s pipeline cap
DEFAULT_RETRY_DELAY_S: Final[float] = 0.25
SUPPORTED_PROVIDERS: Final[Mapping[str, type]] = {"google": GeminiTransport, "anthropic": AnthropicTransport, "openrouter": OpenRouterTransport}

class DoctorReport(ContractModel):
    provider: Label
    model: Label
    ok: StrictBool
    latency_ms: NonNegativeInt

class _Pong(ContractModel):     # private response contract for the doctor ping
    ok: StrictBool
```

`DoctorReport` has no key field, no key fragment, and no response text.

**Validation rules**:
- `task`: `str`, matches `Id` (non-empty, no whitespace). It is used only for logs and error messages.
- `prompt`: `str`, non-blank, no NUL.
- `response_model`: a `pydantic.BaseModel` subclass whose `model_config["extra"] == "forbid"`. Every C1 `ContractModel` qualifies.
- `config.provider` must be a key of `SUPPORTED_PROVIDERS` (assumption, see VERIFY 2).
- `timeout_s > 0` and `retry_delay_s >= 0`, both finite.

### Error mapping

| Failure | Retried | Code | Step | `retryable` |
|---|---|---|---|---|
| Bad `task`, `prompt`, `response_model` | no | `VALIDATION_ERROR` | `validate_task`, `validate_prompt`, `validate_response_model` | False |
| Unsupported provider or missing SDK | no | `CONFIG_MISSING` | `resolve_provider` | False |
| `asyncio.timeout` fires or `TransportFailure(TIMEOUT)` | yes | `MODEL_TIMEOUT` | `call_provider` | True |
| HTTP 429 | yes | `MODEL_RATE_LIMIT` | `call_provider` | True |
| 5xx, connection error, empty reply | yes | `MODEL_PROVIDER_ERROR` | `call_provider` | True |
| 400, 401, 403, 404 | no | `MODEL_PROVIDER_ERROR` | `call_provider` | False |
| Reply is not valid JSON, or does not match the model | yes | `MODEL_INVALID_OUTPUT` | `parse_output` | True |

`message_dev` carries the task, attempt count and, for HTTP failures, the status code. For parse failures it carries only pydantic `loc` and `type` pairs, taken from `exc.errors(include_input=False, include_url=False)`. It never carries the prompt, the raw reply, an `input_value`, or the key (hard rule 6: private notes and check-ins can appear in prompts and replies).

## Algorithmic Pseudocode

### generate

```pascal
ALGORITHM generate(task, prompt, response_model)
INPUT: task: str, prompt: str, response_model: type[BaseModel]
OUTPUT: instance of response_model, or raises AppError

BEGIN
  validate_task(task); validate_prompt(prompt); validate_response_model(response_model)

  last_error ← NULL
  FOR attempt FROM 1 TO MAX_ATTEMPTS DO
    ASSERT attempt ≤ 2
    started ← monotonic()          // latency for logs only, never an eligibility or business input
    TRY
      WITH asyncio.timeout(timeout_s):
        text ← AWAIT transport.complete(prompt, timeout_s)
      result ← response_model.model_validate_json(text)      // the single parse
      log(task, attempt, "ok", elapsed(started))
      RETURN result
    CATCH TimeoutError          → err ← app_error(MODEL_TIMEOUT, call_provider, retryable=TRUE)
    CATCH TransportFailure f    → err ← map_failure(f)       // table above
    CATCH ValidationError v     → err ← app_error(MODEL_INVALID_OUTPUT, parse_output, retryable=TRUE,
                                                   detail = loc/type pairs of v)
    END TRY

    log(task, attempt, err.code, elapsed(started))
    last_error ← err
    IF NOT err.retryable OR attempt = MAX_ATTEMPTS THEN
      RAISE last_error
    END IF
    AWAIT sleep(retry_delay_s)
  END FOR
END
```

**Preconditions**:
- `transport` is a live `ProviderTransport`; `timeout_s > 0`.

**Postconditions**:
- Returns an instance that `response_model` validated from the exact reply text, or raises `AppError` with `component == "C5"`.
- `transport.complete` is called at most `MAX_ATTEMPTS` times, and only once when the failure is not retryable.
- No exception other than `AppError` leaves `generate` (cancellation excepted: `asyncio.CancelledError` propagates untouched).
- The returned value is never constructed by C5 itself, so there is no default result.

**Loop invariants**:
- At the start of iteration `n`, `n - 1` attempts have failed, and each failure was classified retryable.
- The key and the prompt text have not been written to any log or error.

The `CATCH` clauses name exact types (`TimeoutError`, `TransportFailure`, `pydantic.ValidationError`). There is no bare `except` and no `except Exception`. Any other exception propagates as a programmer error and is not hidden.

### create_model_client

```pascal
ALGORITHM create_model_client(config, transport, timeout_s, retry_delay_s)
BEGIN
  validate_config(config)                          // ModelConfig instance, else VALIDATION_ERROR at validate_config
  validate_timeouts(timeout_s, retry_delay_s)
  IF transport IS NULL THEN
    cls ← SUPPORTED_PROVIDERS[config.provider]     // missing key → CONFIG_MISSING at resolve_provider
    transport ← cls(api_key = config.api_key.get_secret_value(), model = config.name)
  END IF
  RETURN ModelAdapter(transport, get_logger("C5"), timeout_s, retry_delay_s)
END
```

`get_secret_value()` is called at exactly this site and the result goes only to the SDK constructor. C3 already registered the key with `register_secret`, so any stray appearance in a log line is redacted.

### doctor_ping and main

```pascal
ALGORITHM doctor_ping(config, transport)
BEGIN
  client ← create_model_client(config, transport)
  started ← monotonic()
  pong ← AWAIT client.generate("doctor_ping", DOCTOR_PROMPT, _Pong)
  RETURN DoctorReport(config.provider, config.name, pong.ok, elapsed_ms(started))
END

ALGORITHM main(argv)
BEGIN
  args ← parse(argv)                  // --doctor (required), --env-file PATH (optional, no default)
  config ← get_model_config(snapshot_env(args.env_file))
  TRY
    report ← asyncio.run(doctor_ping(config))
    print(redact_text("C5 doctor: ok provider=… model=… latency_ms=…"))
    RETURN 0
  CATCH AppError e
    print(redact_text("C5 doctor: FAIL step=… code=…"))      // no message_dev, no key
    RETURN 1
END
```

`DOCTOR_PROMPT` is a fixed constant that shows the `_Pong` schema and an example reply (`{"ok": true}`). It contains no user content.

## Key Functions with Formal Specifications

### ModelAdapter.generate

```python
async def generate(self, *, task: str, prompt: str, response_model: type[T]) -> T
```

**Preconditions**:
- `task` matches `Id`, `prompt` is non-blank, `response_model` is a `BaseModel` subclass with `extra="forbid"`.

**Postconditions**:
- Success: `type(result) is response_model` and `result == response_model.model_validate_json(raw_reply)`.
- Failure: raises `AppError` with `component == "C5"`, and `str(err)` and `err.message_dev` contain neither the key, the prompt, nor the raw reply.
- `transport.complete` call count is in `{1, 2}`.

**Loop invariants**: see `generate` above.

### create_model_client

```python
def create_model_client(config: ModelConfig, *, transport: ProviderTransport | None = None,
                        timeout_s: float = DEFAULT_TIMEOUT_S,
                        retry_delay_s: float = DEFAULT_RETRY_DELAY_S) -> ModelAdapter
```

**Preconditions**: `config` is a `ModelConfig`; `timeout_s` is finite and `> 0`; `retry_delay_s` is finite and `>= 0`.

**Postconditions**:
- The real transport (when built) holds the key from `config.api_key` and nothing from the process environment.
- Raises `AppError(C5, resolve_provider, CONFIG_MISSING)` for an unknown provider or a missing SDK.
- Reads no environment variable and opens no file.

### doctor_ping

```python
async def doctor_ping(config: ModelConfig, *, transport: ProviderTransport | None = None) -> DoctorReport
```

**Preconditions**: as `create_model_client`.

**Postconditions**:
- Returns a `DoctorReport` whose serialized form (`model_dump_json()`) does not contain `config.api_key.get_secret_value()`.
- On failure raises the `AppError` from `generate`.

## Example Usage

```python
from backend.app.config import get_model_config
from backend.app.models.adapter import create_model_client
from backend.app.contracts.intent import IntentResult   # a C1 contract, used by C8

config = get_model_config()                       # C3 reads the environment, not C5
client = create_model_client(config)

result: IntentResult = await client.generate(
    task="intent_direction",
    prompt=PROMPT_V3_TEXT,                        # versioned text loaded by the caller
    response_model=IntentResult,
)

# Failure is always typed; the caller (C11/C12) shows RESTING_MESSAGE and never substitutes a result.
try:
    await client.generate(task="fit_decide", prompt=p, response_model=Decision)
except AppError as err:
    assert err.component == "C5"
```

```python
# Test: fake transport, no network (golden-component style)
class FakeTransport:
    def __init__(self, script: list[str | TransportFailure]) -> None:
        self.script, self.calls = script, 0
    async def complete(self, *, prompt: str, timeout_s: float) -> str:
        item = self.script[self.calls]; self.calls += 1
        if isinstance(item, TransportFailure):
            raise item
        return item
    async def aclose(self) -> None: ...

client = create_model_client(FAKE_CONFIG, transport=FakeTransport(["not json", '{"ok": true}']),
                             retry_delay_s=0.0)
assert (await client.generate(task="t", prompt="p", response_model=_Pong)).ok is True
```

CLI: `python -m backend.app.models.adapter --doctor [--env-file PATH]`.

## Correctness Properties

For all valid inputs:

### Property 1: Explicit key

for any `ModelConfig`, the real transport receives `config.api_key.get_secret_value()` as its `api_key` argument, and no environment variable is read, even when `MODEL_API_KEY` in the environment holds a different value (`test_adapter_uses_explicit_key`).
### Property 2: Bounded attempts

`1 <= transport.calls <= 2` for every script of outcomes (`prop_attempts_never_exceed_two`).
### Property 3: One retry, then loud

if both attempts fail, `generate` raises `AppError` with `component == "C5"`, and never returns a value (`test_adapter_raises_typed_error_on_invalid_json`, `test_adapter_raises_typed_error_on_timeout`, `test_rate_limit_after_retry_raises`).
### Property 4: Recovery

if attempt 1 fails retryably and attempt 2 returns valid JSON, the result equals the validated attempt-2 reply (`test_retry_then_success`).
### Property 5: Non-retryable stops

`REJECTED` failures cause exactly 1 call (`test_rejected_not_retried`).
### Property 6: Parse once, no repair

a reply that is valid JSON for the model returns an equal instance. Any other reply, including one in a code fence or with extra keys, raises `MODEL_INVALID_OUTPUT` (`test_schema_mismatch_adversarial`, `prop_non_conforming_output_always_raises`).
### Property 7: Error shape

every raised error satisfies `err.component == "C5"`, `err.user_message == RESTING_MESSAGE`, and the (code, step) pair is a row of the error-mapping table (`prop_error_code_step_in_table`).
### Property 8: No leakage

for any key, prompt and reply, none of them appear in `str(err)`, `err.message_dev`, or captured log output (`prop_errors_and_logs_never_contain_key_prompt_or_reply`, `test_doctor_ping_redacts_key`).
### Property 9: Doctor

`DoctorReport.model_dump_json()` and the CLI output never contain the key (`test_doctor_ping_redacts_key`).
### Property 10: No provider SDK outside C5

no other module imports `google.genai` or `anthropic` (`test_no_provider_sdk_outside_adapter`, import-linter, ruff).

## Error Handling

### Fallback model routing
**Condition**: attempt 1 fails with `MODEL_TIMEOUT`, `MODEL_PROVIDER_ERROR` or `MODEL_INVALID_OUTPUT` (retryable) and a fallback model is configured.
**Response**: after `retry_delay_s`, attempt 2 runs on the fallback model instead of the primary. The adapter logs `model_fallback` with the task, attempt, triggering code and fallback model name. Every `model_call` log record carries the `model` used. No key, prompt or reply is logged. The other retryable failure (`MODEL_RATE_LIMIT`) retries the primary, and a rejected request is not retried.
**Recovery**: the call count stays at most 2, so the worst case stays `2 * timeout_s + retry_delay_s` (11.75 s with defaults), inside the 12 s ceiling. Without a fallback model, behaviour is unchanged.

### Timeout
**Condition**: `asyncio.timeout(timeout_s)` fires or the transport reports `TIMEOUT`.
**Response**: attempt 2 after `retry_delay_s`; then `AppError(C5, call_provider, MODEL_TIMEOUT, retryable=True)`.
**Recovery**: the caller (C11/C12) shows `RESTING_MESSAGE`. Worst case time is `2 * timeout_s + retry_delay_s`, which is 11.75 s with defaults and under the 12 s hard timeout.

### Rate limit (429)
**Condition**: HTTP 429 from the provider.
**Response**: retried once after `retry_delay_s`; then `MODEL_RATE_LIMIT`, `retryable=True`.
**Recovery**: shown as `RESTING_MESSAGE`. The user text never mentions the limit.

### Invalid JSON or schema mismatch
**Condition**: `model_validate_json` raises `ValidationError`: not JSON, wrong types, unknown enum value, or an extra key.
**Response**: retried once; then `MODEL_INVALID_OUTPUT` at step `parse_output`. The failing content is not placed in the error.
**Recovery**: none in C5. An unknown enum never maps to a default (harness "no silent fallbacks").

### Provider rejection (400, 401, 403, 404)
**Condition**: bad key, bad model name, bad request.
**Response**: no retry; `MODEL_PROVIDER_ERROR`, `retryable=False`, with only the HTTP status in `message_dev`.
**Recovery**: operator runs `--doctor`.

### Caller or config error
**Condition**: bad argument, unsupported provider, SDK not installed.
**Response**: `VALIDATION_ERROR` or `CONFIG_MISSING`, before any provider call.

## Testing Strategy

Test files follow the C2 layout:
`backend/tests/unit/test_c05_adapter.py`, `backend/tests/adversarial/test_c05_adapter_adversarial.py`, `backend/tests/property/test_c05_adapter.py`.

### Unit tests (fake transport, mocked SDK clients, no network)

| Test | Covers |
|---|---|
| `test_generate_success_mocked_provider` | Valid reply returns the model instance, 1 call |
| `test_adapter_uses_explicit_key` | Patch `genai.Client` and `anthropic.AsyncAnthropic`. Set `MODEL_API_KEY` in the environment to a different value. Assert the constructor got `config.api_key`'s value |
| `test_adapter_raises_typed_error_on_invalid_json` | `["not json", "not json"]` gives 2 calls and `MODEL_INVALID_OUTPUT` |
| `test_adapter_raises_typed_error_on_timeout` | Transport sleeps past `timeout_s` on both attempts, gives `MODEL_TIMEOUT` |
| `test_rate_limit_after_retry_raises` | Two 429s give `MODEL_RATE_LIMIT` |
| `test_retry_then_success` | 429 then valid reply returns the instance |
| `test_rejected_not_retried` | 401 gives 1 call and `retryable=False` |
| `test_validation_errors` | Bad task, prompt, response_model, provider each give the right step |
| `test_gemini_transport_maps_errors`, `test_anthropic_transport_maps_errors` | SDK error types map to `FailureKind` |
| `test_fallback_*`, `test_each_attempt_logs_the_model_it_used`, `test_other_failures_still_retry_the_primary_model` | Fallback takes the retry only after timeout or provider error, logs the model per attempt, stays at 2 calls, and closes both transports |
| `test_factory_*` | Fallback transport built with the same provider and key, equal-to-primary ignored, injected transport needs an injected fallback |
| `test_gemma4_gets_minimal_thinking_and_other_models_get_no_config` | `thinking_level=MINIMAL` only for `gemma-4-` models, no temperature |
| `test_doctor_ping_redacts_key` | Report and CLI stdout and stderr do not contain the key, including on failure |

### Adversarial tests (exactly as the build guide lists, kept small)

- `test_schema_mismatch_adversarial`: extra key, wrong enum, code-fenced JSON, and JSON with `contribution_id` of the wrong type each raise `MODEL_INVALID_OUTPUT` and are never repaired.
- `test_error_text_never_echoes_reply_or_prompt`: a reply containing a private note string never appears in `message_dev`, `str(err)` or the logs.
- `test_cancellation_propagates`: `asyncio.CancelledError` is not converted to `AppError`.

### Property-based tests (Hypothesis)

**Property Test Library**: Hypothesis (with `pytest-asyncio`; strategies drive a scripted `FakeTransport`).

- `prop_attempts_never_exceed_two`: random scripts of outcomes keep calls in `{1, 2}`.
- `prop_non_conforming_output_always_raises`: arbitrary text that is not valid for the model always raises `AppError` and never returns.
- `prop_error_code_step_in_table`: every raised error's (code, step) is in the mapping table.
- `prop_errors_and_logs_never_contain_key_prompt_or_reply`: random key, prompt and reply strings (min length 8) never appear in errors or captured logs.

### Static checks

- `test_no_provider_sdk_outside_adapter`: scans `backend/app` for `google.genai` and `anthropic` imports outside `models/adapter.py`.
- `test_adapter_has_no_env_reads`: the module has no `os.environ` or `os.getenv`.

### Integration

None against live providers in the default suite. A live smoke check is `python -m backend.app.models.adapter --doctor`, run by the developer with a real key.

## Performance Considerations

- Worst-case latency per `generate` is `2 * timeout_s + retry_delay_s` (11.75 s by default), inside the 12 s pipeline cap. A caller with a tighter budget can pass a smaller `timeout_s`.
- One SDK client per `ModelAdapter`, reused across calls. It is closed in `aclose()` (called from the FastAPI lifespan in C12).
- The adapter holds no mutable shared state, so concurrent `generate` calls (C8 and C10 in parallel) are safe.
- The adapter does not count daily or per-session calls. Those limits (C3 `LimitConfig`) are enforced by C12.

## Security Considerations

- The key lives only in `SecretStr` until the single `get_secret_value()` call in `create_model_client`. It is not stored on the adapter, only in the SDK client.
- Logs and errors carry no key, prompt, reply or parsed content. The prompt appears only as a 12-character SHA-256 prefix. `devlog` redaction is a second layer, not the first.
- Prompts and replies can contain private notes and check-ins, so they are treated as sensitive in every log and error.
- Model output is untrusted data. It is parsed once into an `extra="forbid"` contract and never evaluated or used to build paths or SQL.
- `--doctor` prints one status line through `redact_text` and never prints config values other than provider and model name.
- Reading the environment stays in C3. `ruff` `TID251` already bans `os.environ` and `os.getenv`. This spec adds bans on `google.genai` and `anthropic` outside `adapter.py`.

## Dependencies

- Internal (allowed imports): `backend.app.contracts` (`AppError`, `ErrorCode`, `ContractModel`, `Id`, `Label`), `backend.app.config` (`ModelConfig`, `get_model_config`, `get_model_fallback_name`, `snapshot_env`), `backend.app.devlog` (`get_logger`, `redact_text`), `backend.app.error_helpers` (`validation_error`, `config_missing_error`).
- External: `google-genai`, `anthropic`, `pydantic>=2`. For tests: `pytest`, `pytest-asyncio`, `hypothesis`. `google-genai` and `anthropic` are **not installed** in the current environment (VERIFY 3).
- Files this spec will create or edit: `backend/app/models/__init__.py`, `backend/app/models/adapter.py`, the three test files above, and `pyproject.toml` (ruff banned-api entries with a per-file ignore for `adapter.py`, plus an import-linter `forbidden` contract for the SDKs). Dependency declaration for the two SDKs goes where the project keeps its dependencies.

## VERIFY items (facts I could not confirm from the repo)

1. **Gemma 4 and native JSON mode.** I did not confirm that the Gemma 4 model name served through `google-genai` supports `response_mime_type="application/json"`. The design avoids it and relies on the prompt schema for both providers.
2. **Provider strings.** `ModelConfig.provider` is a free `Label`, and `.env.example` and C3 do not fix its values. The design assumes `"google"` and `"anthropic"`. Please confirm or give the real values.
3. **SDK packages.** Neither `google-genai` nor `anthropic` is installed, and I found no requirements file. Please confirm how dependencies are declared and the exact package names and versions.
4. **Claude and code fences.** Claude Haiku may wrap JSON in a code fence. The design forbids repair, so a fenced reply is retried and then fails. If that happens in practice, the fix belongs in the prompt (or an assistant prefill if the chosen model supports it), not in C5 parsing.
5. **`verify.py --doctor`.** `scripts/verify.py` has its own `run_doctor` that checks repo health and does not call C5. This spec ships the C5 ping as `python -m backend.app.models.adapter --doctor`. Wiring it into `verify.py --doctor` needs an edit to a file outside this spec's list.
