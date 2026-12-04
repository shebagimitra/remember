# Design Document: C3 Config, Typed Errors, Logging & Demo Clock

## Overview

C3 is the shared-wrapper layer of Remember. It is the only place in the backend that reads environment variables, the only place that builds the developer log, and the home of the small helpers that every other component uses to raise typed errors and to validate the injected demo-clock time. It lives in four modules under `backend/app/`: `config.py`, `devlog.py`, `clock.py`, and `error_helpers.py`. It depends on the standard library, Pydantic, `python-dotenv` (in `config.py` only), and the C1 package `backend.app.contracts`.

C3 turns three product rules into code. Missing configuration fails loudly with `AppError(code=CONFIG_MISSING)` and never falls back to a default. A component receives only the config it needs, through its own accessor (`get_model_config()`, `get_limit_config()`, `get_db_config()`), and the model API key is held as a `SecretStr` and handed to C5 explicitly. The developer log redacts every registered secret and every sensitive field name before a line is written, so `MODEL_API_KEY` never appears in output. The demo clock helpers are pure: `now` always arrives as an argument, and no C3 module reads the system clock.

**Tier:** MEDIUM | **Rigor:** STANDARD | **Language:** Python 3.11+ (detected from the FastAPI and Pydantic stack in the workspace rules). Source of record: `docs/build_guide.md` section C3, `docs/blueprint.md` sections 12.6 and 12.9, and `.env.example`. C3 follows the structure of C2 (`backend/app/harness/eligibility.py` and `.kiro/specs/c2-eligibility/requirements.md`): six-field module header, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, and the `unit + adversarial + property` test layout. C3 does not use mutation testing (STANDARD rigor).

## Repository findings (alignment with existing conventions)

- `backend/app/contracts/errors.py` already defines `AppError`, `ErrorInfo`, and `RESTING_MESSAGE`. `backend/app/contracts/vocab.py` already defines `ErrorCode`, including `CONFIG_MISSING` and `VALIDATION_ERROR`. C3 reuses both. It defines no new error class and no new error code.
- `backend/app/contracts/interactions.py` already defines `ClockState` (`now: AwareDatetime`) and lists C3 as a caller. The clock helpers return `ClockState`.
- `backend/app/contracts/_base.py` provides `ContractModel` (`extra="forbid"`, `frozen=True`) and the `Label` type. The config models reuse them.
- `pyproject.toml` bans `os.getenv` and `os.environ` with ruff `TID251` and exempts only `backend/app/config.py` (and `scripts/verify.py`). Env reads therefore live in the single module `config.py`. Tests and the other C3 modules must not reference `os.environ`.
- `pyproject.toml` declares no dependencies. `python-dotenv` 1.2.3, `pydantic` 2.13, `pytest`, and `hypothesis` are installed. `python-dotenv` is not declared (Open Item 1).
- `pyproject.toml` has an import-linter contract only for `backend.app.contracts`. The harness independence contract is commented out (Open Item 2). C3's import rules are therefore also enforced by an AST test.
- `.env.example` lists seven variables: `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_API_KEY`, `DEMO_MODE`, `DAILY_CALL_CAP`, `PER_SESSION_RATE`, `SANDBOX_TTL_HOURS`. These are the complete set of required variables. `.env` is read-denied to agents, so tests never read it.
- `scripts/check_headers.py` requires six fields in every module docstring: `Purpose:`, `Input:`, `Output:`, `Called by:`, `Calls:`, `If it breaks check:`.
- `scripts/verify.py --component c03` runs `pytest backend/tests -k c03`. Every C3 test file name must contain `c03`.
- `scripts/verify.py` scans `.py` files for hardcoded keys with three patterns, including `(api_key|secret_key)\s*=\s*["'][A-Za-z0-9\-_]{16,}["']`. C3 tests must therefore build the fake key without that assignment form (see Testing Strategy).
- `seed/seed.json` has no clock field. C3 therefore owns no initial `now` (Open Item 3).

## Architecture

```mermaid
graph TD
    subgraph c1["backend/app/contracts/ (C1)"]
        APPERR["errors.py<br/>AppError"]
        VOCAB["vocab.py<br/>ErrorCode"]
        INTER["interactions.py<br/>ClockState"]
        BASE["_base.py<br/>ContractModel, Label"]
    end

    subgraph c3["backend/app/ (C3)"]
        HELP["error_helpers.py<br/>validation_error, config_missing_error"]
        DEVLOG["devlog.py<br/>get_logger, register_secret,<br/>redact_text, log_app_error"]
        CLOCK["clock.py<br/>require_aware_now, clock_state_from,<br/>advance_clock"]
        CONFIG["config.py<br/>snapshot_env, get_model_config,<br/>get_limit_config, get_db_config"]
    end

    ENV[("OS environment<br/>and optional .env file")]

    APPERR --> HELP
    VOCAB --> HELP
    HELP --> DEVLOG & CLOCK & CONFIG
    APPERR --> DEVLOG
    INTER --> CLOCK
    BASE --> CONFIG
    DEVLOG -->|register_secret| CONFIG
    ENV -->|only read here| CONFIG

    C4["C4 Database"] -->|get_db_config, get_logger| c3
    C5["C5 Model adapter"] -->|get_model_config, get_logger| c3
    C12["C12 API / startup"] -->|snapshot_env, all accessors,<br/>advance_clock| c3
    OTHERS["C2, C6..C14, C18"] -->|get_logger, validation_error,<br/>require_aware_now| c3
```

Dependency rules:

- `error_helpers.py` imports only `backend.app.contracts`. `clock.py` imports `error_helpers`, `backend.app.contracts`, and the standard library. `devlog.py` imports `error_helpers`, `backend.app.contracts`, and the standard library. `config.py` imports `devlog`, `error_helpers`, `backend.app.contracts`, Pydantic, `python-dotenv`, and the standard library. There are no cycles.
- Only `config.py` references `os.environ`, `os.getenv`, or `dotenv`. No other C3 module imports `os`.
- C1 imports nothing from C3. Other components import C3 modules and `backend.app.contracts`, never each other.
- Importing `config.py` reads no environment variable. All reads happen inside accessor and `snapshot_env` calls.

### Where config flows

```mermaid
sequenceDiagram
    participant ST as C12 startup
    participant CF as config.py
    participant DL as devlog.py
    participant C5 as C5 Model adapter
    participant C4 as C4 Database

    ST->>CF: snapshot_env(env_file)
    CF-->>ST: read-only Mapping (OS env wins over .env)
    ST->>CF: get_model_config(env=snapshot)
    CF->>DL: register_secret(MODEL_API_KEY value)
    CF-->>ST: ModelConfig (api_key as SecretStr)
    ST->>CF: get_limit_config(env=snapshot)
    CF-->>ST: LimitConfig
    ST->>CF: get_db_config(env=snapshot)
    CF-->>ST: DbConfig
    ST->>C5: ModelConfig
    ST->>C4: DbConfig
    C5->>C5: config.api_key.get_secret_value() passed to the SDK client
```

Startup reads the environment once and hands each component its own config object. Components do not call the accessors on every request. The accessors still work with `env=None` (live process environment) for callers that have no snapshot.

### Failure and logging flow

```mermaid
sequenceDiagram
    participant X as Any component
    participant H as error_helpers.py
    participant L as devlog.py logger
    participant F as RedactingJsonFormatter
    participant E as sys.stderr

    X->>H: validation_error("C5", "fit_decide", "...")
    H-->>X: AppError (VALIDATION_ERROR, retryable False)
    X->>L: log_app_error(logger, err)
    L->>F: LogRecord(msg="app_error", fields={component, step, code, message_dev,...})
    F->>F: redact registered secrets and sensitive field names
    F->>F: json.dumps (one line, ASCII)
    F->>E: one JSON line
    X-->>X: raise err (user sees RESTING_MESSAGE only)
```

## Components and Interfaces

### Component 1: `error_helpers.py`

**Purpose:** Remove the repeated `AppError(...)` boilerplate in C2-style validation code and give every component one way to build the two most common errors. C3 adds no error class.

**Interface:**

```python
from backend.app.contracts.errors import AppError

def validation_error(component: str, step: str, message_dev: str) -> AppError:
    """VALIDATION_ERROR, retryable=False."""

def config_missing_error(component: str, step: str, message_dev: str) -> AppError:
    """CONFIG_MISSING, retryable=False."""
```

**Responsibilities:**

- Return (not raise) an `AppError`, so call sites write `raise validation_error(...)` and mypy sees the raise.
- Pass `component`, `step`, and `message_dev` through unchanged to the C1 `AppError` constructor, which validates them.
- Never add a value to `message_dev`. Callers are responsible for keeping secrets and note content out of it.

### Component 2: `config.py`

**Purpose:** The single module that reads environment variables. Exposes one accessor per concern, each returning a frozen config object that holds only that concern's fields.

**Interface:**

```python
COMPONENT: Final[str] = "C3"

MODEL_ENV_KEYS: Final[tuple[str, ...]] = ("MODEL_PROVIDER", "MODEL_NAME", "MODEL_API_KEY")
LIMIT_ENV_KEYS: Final[tuple[str, ...]] = ("DEMO_MODE", "DAILY_CALL_CAP", "PER_SESSION_RATE")
DB_ENV_KEYS: Final[tuple[str, ...]] = ("SANDBOX_TTL_HOURS",)

class ModelConfig(ContractModel):
    provider: Label
    name: Label
    api_key: SecretStr

class LimitConfig(ContractModel):
    demo_mode: StrictBool
    daily_call_cap: PositiveInt          # StrictInt, ge=1
    per_session_rate: PositiveInt

class DbConfig(ContractModel):
    sandbox_ttl_hours: PositiveInt

def snapshot_env(env_file: Path | None = None) -> Mapping[str, str]: ...
def get_model_config(env: Mapping[str, str] | None = None) -> ModelConfig: ...
def get_limit_config(env: Mapping[str, str] | None = None) -> LimitConfig: ...
def get_db_config(env: Mapping[str, str] | None = None) -> DbConfig: ...
```

**Responsibilities:**

- Read each variable by key lookup only. An accessor never iterates, copies, or lists the mapping, so it cannot see or depend on variables that belong to another concern.
- Treat an absent, `None`, empty, or whitespace-only value as missing and raise `CONFIG_MISSING`. Provide no default for any variable.
- Parse values strictly and raise `VALIDATION_ERROR` for a malformed value. Error messages name the variable and the expected format, never the value.
- Register the `MODEL_API_KEY` value with `devlog.register_secret` as soon as it is read and non-blank, before any later error can be raised.
- Return frozen objects. `ModelConfig.api_key` is a `SecretStr`, so `repr`, `str`, `model_dump()`, and `model_dump_json()` do not show it. Only C5 calls `get_secret_value()`.
- Keep no module-level cache and no module-level config object.

`snapshot_env(env_file)`:

- With `None`, returns a read-only copy of the process environment.
- With a `Path`, parses that file with `dotenv_values(..., interpolate=False)` and returns the file values overlaid beneath the process environment. The process environment wins, even when its value is blank, so a blank OS value fails loudly instead of being silently replaced.
- Has no default path. The caller names the file, or passes `None`.
- Does not modify `os.environ`.

### Component 3: `devlog.py`

**Purpose:** Structured, developer-only logging with key redaction. Logs go to `sys.stderr` and are never part of an API response.

**Interface:**

```python
REDACTED: Final[str] = "[REDACTED]"

def register_secret(value: str) -> None: ...
def redact_text(text: str) -> str: ...
def get_logger(component: str) -> logging.Logger: ...
def log_app_error(logger: logging.Logger, err: AppError) -> None: ...

class RedactingJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str: ...
```

**Responsibilities:**

- `register_secret` stores a non-blank value in a process-wide set. The matching pattern is rebuilt from the set, longest value first, and applied in a single pass so one secret cannot corrupt another or the `[REDACTED]` marker.
- `get_logger` validates the component name, installs exactly one stderr handler on the `remember` root logger (idempotent, lock-guarded, `propagate=False`, level `INFO`), and returns `remember.<component>`.
- `RedactingJsonFormatter` writes one compact JSON object per record with keys `ts`, `level`, `component`, `event`, and optionally `fields` and `exc`. It redacts every string (event text after `%` formatting, field keys, field values at any depth, and the formatted exception text) before serializing.
- A field whose name contains a sensitive word (`api_key`, `apikey`, `secret`, `password`, `authorization`, `credential`, `token`, case-insensitive) has its whole value replaced by `[REDACTED]`.
- A logging failure (for example `%` arguments that do not match the message) produces a fixed diagnostic line that contains no message text and no arguments. It is loud, and it cannot leak a secret through the standard-library traceback.
- `log_app_error` logs `component`, `step`, `code`, `retryable`, and `message_dev` at `ERROR` with event `app_error`. It never logs `user_message` and adds no traceback.

### Component 4: `clock.py`

**Purpose:** Pure helpers for the demo clock. They validate and move an injected `now`. They never read the system clock and hold no state.

**Interface:**

```python
def require_aware_now(now: object, *, component: str, step: str = "validate_now") -> datetime: ...
def clock_state_from(now: object) -> ClockState: ...
def advance_clock(state: ClockState, delta: timedelta) -> ClockState: ...
```

**Responsibilities:**

- `require_aware_now` is the shared form of the check C2 does inline. It raises `VALIDATION_ERROR` with the caller's component and step.
- `clock_state_from` builds the C1 `ClockState` from a timezone-aware `datetime`.
- `advance_clock` returns a new `ClockState` at `state.now + delta` for a non-negative `timedelta`. It preserves the UTC offset and never mutates its input.
- The first `now` and the per-visitor clock state belong to the caller (C4 sandbox, C12 `GET/POST /api/clock`, C14 seed). C3 supplies no default `now`.

## Data Models

### Environment variables

| Variable | Accessor | Parsed to | Rule |
|---|---|---|---|
| `MODEL_PROVIDER` | `get_model_config` | `ModelConfig.provider: str` | Non-blank, no NUL. Allowed provider names are C5's decision. |
| `MODEL_NAME` | `get_model_config` | `ModelConfig.name: str` | Non-blank, no NUL. |
| `MODEL_API_KEY` | `get_model_config` | `ModelConfig.api_key: SecretStr` | Non-blank, no NUL. Registered as a secret. Used verbatim, never stripped. |
| `MODEL_FALLBACK_NAME` (optional) | `get_model_fallback_name(env) -> str \| None` | `str \| None` | Absent or blank gives `None`. Otherwise stripped, no NUL, else `VALIDATION_ERROR` at step `get_model_fallback_name`. Not part of `MODEL_ENV_KEYS`, so `ModelConfig` and existing configs are unchanged. C5 retries on this model after a timeout or provider error. |
| `MODEL_FALLBACK_NAME` (optional) | `get_model_fallback_name` | `str | None` | Absent or blank gives `None`. Otherwise stripped, no NUL, else `VALIDATION_ERROR` at step `get_model_fallback_name`. Not part of `MODEL_ENV_KEYS`, so `ModelConfig` and existing configs are unchanged. C5 retries on this model after a timeout or provider error. |
| `DEMO_MODE` | `get_limit_config` | `LimitConfig.demo_mode: bool` | Exactly `true` or `false` (lower case). |
| `DAILY_CALL_CAP` | `get_limit_config` | `LimitConfig.daily_call_cap: int` | 1 to 9 ASCII digits `[0-9]`, value at least 1. |
| `PER_SESSION_RATE` | `get_limit_config` | `LimitConfig.per_session_rate: int` | Same as `DAILY_CALL_CAP`. |
| `SANDBOX_TTL_HOURS` | `get_db_config` | `DbConfig.sandbox_ttl_hours: int` | Same as `DAILY_CALL_CAP`. |

The nine-digit limit keeps `int()` away from Python's large-integer parsing limit and bounds the value. `[0-9]` is used instead of `\d` so that non-ASCII digits are rejected.

### Config models

```python
PositiveInt = Annotated[StrictInt, Field(ge=1)]

class ModelConfig(ContractModel):    # provider, name, api_key
class LimitConfig(ContractModel):    # demo_mode, daily_call_cap, per_session_rate
class DbConfig(ContractModel):       # sandbox_ttl_hours
```

**Validation rules:**

- All three inherit `ContractModel`: frozen, `extra="forbid"`.
- Each model has exactly the fields listed. No model has a field that belongs to another concern.
- `ModelConfig.api_key` is the only secret-bearing field.

### Log line

```json
{"ts":"2025-01-01T12:00:00.123456+00:00","level":"ERROR","component":"C5","event":"app_error",
 "fields":{"component":"C5","step":"fit_decide","code":"MODEL_TIMEOUT","retryable":true,
           "message_dev":"provider timeout"}}
```

- `ts` is derived from `LogRecord.created`, which the standard library sets. No C3 source line calls a clock function.
- The output is ASCII (`ensure_ascii=True`) on a single line. Control characters in any string are escaped by JSON, so a message cannot start a second log line.

## Algorithmic Pseudocode

### Reading and parsing one variable

```python
def _raw(env: Mapping[str, str], name: str, step: str) -> str:
    value = env.get(name)                       # key lookup only
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise config_missing_error(COMPONENT, step, f"{name} is missing or blank")
    if not isinstance(value, str):
        raise validation_error(COMPONENT, step, f"{name} must be a string")
    if "\x00" in value:
        raise validation_error(COMPONENT, step, f"{name} must not contain a NUL character")
    return value

def _positive_int(raw: str, name: str, step: str) -> int:
    if _DIGITS.fullmatch(raw) is None or int(raw) < 1:        # _DIGITS = re.compile("[0-9]{1,9}")
        raise validation_error(COMPONENT, step, f"{name} must be a whole number from 1 to 999999999")
    return int(raw)

def _flag(raw: str, name: str, step: str) -> bool:
    if raw not in ("true", "false"):
        raise validation_error(COMPONENT, step, f"{name} must be exactly 'true' or 'false'")
    return raw == "true"
```

**Preconditions:** `env` is a `Mapping`; `name` is one of the accessor's own keys.

**Postconditions:** Returns a parsed value, or raises exactly one `AppError`. The raised `message_dev` contains the variable name and never the value.

### Accessor

```python
def get_model_config(env: Mapping[str, str] | None = None) -> ModelConfig:
    source = _resolve(env, "get_model_config")          # None -> os.environ; non-Mapping -> VALIDATION_ERROR
    key = source.get("MODEL_API_KEY")
    if isinstance(key, str) and key.strip() != "":
        register_secret(key)                            # before any error below can be raised
    provider = _raw(source, "MODEL_PROVIDER", "get_model_config")
    name = _raw(source, "MODEL_NAME", "get_model_config")
    api_key = _raw(source, "MODEL_API_KEY", "get_model_config")
    return ModelConfig(provider=provider, name=name, api_key=SecretStr(api_key))
```

`get_limit_config` and `get_db_config` have the same shape with their own keys and parsers, in the order listed in the table. The first failing variable decides the error. No accessor reads a key that is not in its own key tuple.

**Loop invariants:** N/A (no loops).

### `snapshot_env`

```python
def snapshot_env(env_file: Path | None = None) -> Mapping[str, str]:
    if env_file is not None and not isinstance(env_file, Path):
        raise validation_error(COMPONENT, "snapshot_env", "env_file must be a Path or None")
    merged: dict[str, str] = {}
    if env_file is not None:
        if not env_file.is_file():
            raise config_missing_error(COMPONENT, "snapshot_env", f"env file not found: {env_file}")
        try:
            file_values = dotenv_values(env_file, interpolate=False)
        except (OSError, UnicodeDecodeError):
            raise config_missing_error(COMPONENT, "snapshot_env", f"env file unreadable: {env_file}") from None
        for key, value in file_values.items():
            merged[key] = "" if value is None else value       # "KEY" with no "=" is blank
    merged.update(os.environ)                                    # process environment wins
    return MappingProxyType(merged)
```

**Loop invariant:** every key already in `merged` holds a `str`.

### Redaction

```python
def redact_text(text: str) -> str:
    pattern = _current_pattern()            # None when no secret is registered
    return text if pattern is None else pattern.sub(REDACTED, text)

def _redact_value(value: object, depth: int = 0) -> object:
    if depth > _MAX_DEPTH:                  # _MAX_DEPTH = 8, also stops self-referencing containers
        return "[TRUNCATED]"
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        text = str(value)
        return value if redact_text(text) == text else REDACTED
    if isinstance(value, Mapping):
        return {redact_text(str(k)): (REDACTED if _is_sensitive_name(str(k))
                                      else _redact_value(v, depth + 1))
                for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_redact_value(v, depth + 1) for v in value]
    return redact_text(str(value))          # unknown objects are stringified, then redacted
```

`_current_pattern` compiles `"|".join(re.escape(s) for s in sorted(secrets, key=len, reverse=True))` once per registration and caches it.

**Preconditions:** `value` is any object.

**Postconditions:**

- The result contains only `str`, `int`, `float`, `bool`, `None`, `list`, and `dict[str, ...]`.
- No registered secret appears in any string of the result.
- Every value stored under a sensitive field name is `[REDACTED]`.

**Loop invariant (container branches):** every element already processed is redacted and contains only the types above.

### Formatter

```python
def format(self, record: logging.LogRecord) -> str:
    try:
        message = record.getMessage()
    except (TypeError, ValueError):
        message = "log message formatting failed"       # the raw msg and args are dropped on purpose
    payload: dict[str, object] = {
        "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
        "level": record.levelname,
        "component": record.name.removeprefix("remember."),
        "event": redact_text(message),
    }
    fields = getattr(record, "fields", None)
    if fields is not None:
        payload["fields"] = _redact_value(fields)
    if record.exc_info:
        payload["exc"] = redact_text(self.formatException(record.exc_info))
    return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
```

## Key Functions with Formal Specifications

### `get_model_config(env)`

```python
def get_model_config(env: Mapping[str, str] | None = None) -> ModelConfig
```

**Preconditions:**

- `env` is `None` (live process environment) or a `Mapping[str, str]`.

**Postconditions:**

- On success, `MODEL_PROVIDER`, `MODEL_NAME`, and `MODEL_API_KEY` were present and non-blank, and the result carries them verbatim.
- On success, the key value is registered with `devlog`.
- On a missing or blank variable, raises `AppError(component="C3", step="get_model_config", code=CONFIG_MISSING, retryable=False)` naming that variable.
- On a malformed value, raises the same with `code=VALIDATION_ERROR`.
- Only the keys in `MODEL_ENV_KEYS` are looked up. The mapping is never iterated.
- No value of any variable appears in the error.

### `get_limit_config(env)` and `get_db_config(env)`

**Preconditions:** same as `get_model_config`.

**Postconditions:** same shape. `step` is the accessor name. Only `LIMIT_ENV_KEYS` or `DB_ENV_KEYS` is looked up. Success returns `LimitConfig` or `DbConfig` with parsed integers at least 1 and a strict boolean.

### `snapshot_env(env_file)`

**Preconditions:** `env_file` is `None` or a `Path`.

**Postconditions:**

- Returns a read-only `Mapping[str, str]`.
- For every key in both sources, the process environment value is returned.
- `os.environ` is unchanged.
- A missing or unreadable file raises `AppError(C3, snapshot_env, CONFIG_MISSING, retryable=False)`. The message names the path, never file content.

### `register_secret(value)` and `redact_text(text)`

**Preconditions:** `value` and `text` are `str`.

**Postconditions:**

- `register_secret` raises `AppError(C3, register_secret, VALIDATION_ERROR)` for a non-`str` or blank value. It is idempotent.
- After `register_secret(v)`, `v not in redact_text(t)` for every `t`.
- `redact_text` is a pure function of `text` and the registered set. It never raises for a `str`.

### `get_logger(component)`

**Preconditions:** `component` matches `[A-Za-z][A-Za-z0-9_]{0,31}`.

**Postconditions:**

- Returns the logger `remember.<component>`.
- After any number of calls, the `remember` logger has exactly one handler of the C3 type.
- Records go to the `sys.stderr` that is current at emit time, one JSON line each.
- A name that does not match raises `AppError(C3, get_logger, VALIDATION_ERROR)`. The message does not echo the name.

### `log_app_error(logger, err)`

**Postconditions:** Emits one `ERROR` record with event `app_error` and fields `component`, `step`, `code` (the string value), `retryable`, and `message_dev`. Does not emit `user_message`. Returns `None`.

### `require_aware_now`, `clock_state_from`, `advance_clock`

**Postconditions:**

- `require_aware_now(now, component=c, step=s)` returns the same object when `now` is a timezone-aware `datetime`. Otherwise raises `AppError(c, s, VALIDATION_ERROR, retryable=False)`.
- `clock_state_from(now)` returns `ClockState(now=now)` for an aware `datetime`. Otherwise raises `AppError(C3, validate_now, VALIDATION_ERROR)`.
- `advance_clock(state, delta)` returns a `ClockState` whose `now` equals `state.now + delta` and has the same UTC offset. A non-`ClockState` raises step `validate_state`. A non-`timedelta` or negative delta raises step `validate_delta`. A result outside the `datetime` range raises step `advance_clock`. All three use `VALIDATION_ERROR` and `retryable=False`.

## Example Usage

```python
# Startup (C12): read once, hand each component its own config.
env = snapshot_env(env_file)                  # or snapshot_env(None) on a host that sets variables
model_cfg = get_model_config(env)
limit_cfg = get_limit_config(env)
db_cfg = get_db_config(env)

# C5: the key is passed to the SDK explicitly; it is never read from the environment.
client = make_sdk_client(api_key=model_cfg.api_key.get_secret_value())

# Any component: logging and typed errors.
log = get_logger("C5")
try:
    ...
except TimeoutError:
    err = AppError(component="C5", step="fit_decide", code=ErrorCode.MODEL_TIMEOUT,
                   message_dev="provider timeout", retryable=True)
    log_app_error(log, err)                   # one redacted JSON line on stderr
    raise err from None

# Validation with the shared helper (replaces inline AppError boilerplate).
now = require_aware_now(now, component="C2")

# Demo clock: C12 moves the visitor's clock forward by two days.
state = advance_clock(state, timedelta(days=2))

# Tests: inject a mapping, no monkeypatching of the process environment.
with pytest.raises(AppError) as exc:
    get_db_config({"SANDBOX_TTL_HOURS": ""})
assert exc.value.code is ErrorCode.CONFIG_MISSING
```

## Correctness Properties

For all values below, "env" means any `Mapping[str, str]`.

### Property 1: Loud missing config

For every accessor, every required variable of that accessor, and every value that is absent, empty, or whitespace-only, the accessor raises `AppError` with `component="C3"`, `step=<accessor name>`, `code=CONFIG_MISSING`, and `retryable=False`, and the message names that variable. No accessor returns a config built from a default. Test: `test_missing_env_raises_typed_error`, `prop_blank_or_missing_env_raises_config_missing`.

**Validates: Requirements 1.1, 1.2, 1.3, 1.4**

### Property 2: Strict parsing

For every malformed integer or flag value, the accessor raises `VALIDATION_ERROR`. For every valid value, the result field equals the parsed value.

**Validates: Requirements 2.1, 2.2**

### Property 3: No value in errors

For every env and every `AppError` raised by an accessor or `snapshot_env`, `message_dev` contains no value of any variable. Test: `test_error_messages_never_contain_env_values`.

**Validates: Requirements 1.3, 2.6, 4.4, 5.4**

### Property 4: Isolated accessors

Each accessor performs lookups only for keys in its own key tuple. It succeeds when the other concerns' variables are absent, blank, or malformed, and a fault in its own variables is reported without naming another concern's variable. Test: `test_isolated_config_accessors`.

**Validates: Requirements 3.3, 3.4**

### Property 5: Single env-read module

Only `config.py` references `os.environ`, `os.getenv`, or `dotenv`. Importing `config.py` with an empty environment raises nothing. Test: `test_env_reads_only_in_config`.

**Validates: Requirements 3.6, 11.1**

### Property 6: Secrets stay hidden in config

For every `ModelConfig`, the key value is absent from `repr`, `str`, `model_dump()`, and `model_dump_json()`.

**Validates: Requirements 5.1**

### Property 7: Redaction

For every registered secret and every placement (event text, `%` argument, field key, field value at any depth, exception text, `AppError.message_dev`), the emitted log line does not contain the secret. For every field whose name contains a sensitive word, the value is `[REDACTED]`. Test: `test_logger_redacts_api_key`, `prop_logs_never_contain_registered_secret`.

**Validates: Requirements 7.3, 7.5, 7.8, 7.9**

### Property 8: One line per record

For every message, including text with CR, LF, and control characters, the output is exactly one line that parses as a JSON object.

**Validates: Requirements 6.4, 7.7**

### Property 9: Idempotent logger setup

After `n >= 1` calls to `get_logger`, exactly one C3 handler is installed.

**Validates: Requirements 6.3**

### Property 10: Clock purity

`advance_clock(s, d).now == s.now + d` for every aware `s.now` and every `d >= 0` in range, the offset is preserved, and the input is unchanged. No C3 module calls a system clock function. Test: `prop_advance_clock_adds_exact_delta`, `test_clock_helpers_ignore_system_clock`.

**Validates: Requirements 9.4, 9.7, 10.1**

### Property 11: Typed errors only

Every rejected argument in C3 raises `AppError` and no other exception type. C3 defines no `except:` and no swallowed exception.

**Validates: Requirements 8.6, 11.6**

### Property 12: Env file contract

`.env.example` names exactly the seven variables used by the accessors and has no value for `MODEL_API_KEY`. Test: `test_env_example_matches_accessors`.

**Validates: Requirements 4.8**


## Error Handling

All errors are the C1 `AppError` with `component="C3"` unless a helper is called with another component. `retryable` is `False` for every C3 error.

| Condition | step | code |
|---|---|---|
| Required variable absent, `None`, empty, or whitespace-only | accessor name | `CONFIG_MISSING` |
| Env value is not a `str`, or contains NUL | accessor name | `VALIDATION_ERROR` |
| Integer not 1 to 9 ASCII digits, or below 1 | accessor name | `VALIDATION_ERROR` |
| `DEMO_MODE` not exactly `true` or `false` | `get_limit_config` | `VALIDATION_ERROR` |
| `env` argument is not a `Mapping` or `None` | accessor name | `VALIDATION_ERROR` |
| Env file missing, not a file, or unreadable | `snapshot_env` | `CONFIG_MISSING` |
| `env_file` is not a `Path` or `None` | `snapshot_env` | `VALIDATION_ERROR` |
| Component name does not match the pattern | `get_logger` | `VALIDATION_ERROR` |
| Secret is not a `str` or is blank | `register_secret` | `VALIDATION_ERROR` |
| `now` naive or not a `datetime` | `validate_now` (or the caller's step) | `VALIDATION_ERROR` |
| `state` is not a `ClockState` | `validate_state` | `VALIDATION_ERROR` |
| `delta` is not a `timedelta` or is negative | `validate_delta` | `VALIDATION_ERROR` |
| `advance_clock` result outside the `datetime` range | `advance_clock` | `VALIDATION_ERROR` |

**Recovery:** None inside C3. A startup failure stops startup with the typed error, and the developer fixes `.env` against `.env.example` (`python scripts/verify.py --doctor`). A logging emit failure prints one fixed diagnostic line to stderr and does not raise into the request path.

## Testing Strategy

### Unit testing approach

Files (all contain `c03`):

- `backend/tests/unit/test_c03_config.py`: each accessor with valid input; each variable missing; each variable blank; each malformed value; verbatim values (no stripping); `env=None` reads the live environment through `monkeypatch.setenv`; `snapshot_env` with `tmp_path` files (merge, OS wins, blank OS wins, missing file, bare `KEY` line, no interpolation, `os.environ` unchanged); `test_missing_env_raises_typed_error`; `test_isolated_config_accessors` (a recording `Mapping` proves each accessor looks up only its own keys and never iterates); config repr and dump hide the key; `test_env_example_matches_accessors`.
- `backend/tests/unit/test_c03_devlog.py`: `test_logger_redacts_api_key` (key from `get_model_config`, then logged through the real `get_logger` handler and captured with `capsys`); redaction in every placement; sensitive field names; non-string values; depth limit; one line per record; one handler after repeated `get_logger`; invalid component; `log_app_error` fields and absence of `user_message`; formatting-failure diagnostic line contains no argument text.
- `backend/tests/unit/test_c03_clock.py`: naive and non-datetime `now`; aware `now` in several offsets; `advance_clock` zero, positive, negative, overflow, wrong types; input not mutated; `test_clock_helpers_ignore_system_clock` (patches `datetime` and `time` functions).
- `backend/tests/unit/test_c03_error_helpers.py`: both helpers return (not raise) the right code, component, step, and `retryable=False`.
- `backend/tests/unit/test_c03_source_rules.py`: AST scans of the four modules. `test_env_reads_only_in_config`, no system-clock call, import allow-list, no bare `except`, public-name list, header fields present.

### Adversarial tests

`backend/tests/adversarial/test_c03_config_adversarial.py` holds exactly five tests:

1. `test_adv_empty_string_env_value`: every required variable set to `""` raises `CONFIG_MISSING` for its accessor, and `.env.example` loaded as-is fails on the empty `MODEL_API_KEY`.
2. `test_adv_blank_lookalikes`: whitespace-only, tab, newline, and Unicode-space values are missing, a value with NUL is `VALIDATION_ERROR`, and no value is stripped silently.
3. `test_adv_secret_in_wrong_variable`: the API key value placed in `DAILY_CALL_CAP` makes `get_limit_config` raise `VALIDATION_ERROR` and neither the message nor any log output contains the key.
4. `test_adv_key_leak_routes`: the key is pushed through every logging route (event text, `%` args, `extra` fields, nested dict, exception text, `AppError.message_dev`, a field named `api_key`, a failing `%` format) and never appears on stderr.
5. `test_adv_log_injection`: CR, LF, and a forged JSON line inside a message and a field stay on one line and parse as one JSON object.

### Property-based testing approach

`backend/tests/property/test_c03_props.py` (Hypothesis, library already in use for C2):

- `prop_blank_or_missing_env_raises_config_missing`: choose an accessor, one of its variables, and absent or a blank string; every other variable valid; expect `CONFIG_MISSING` naming that variable.
- `prop_logs_never_contain_registered_secret`: random secrets built as `"FIXTURE-SECRET-" + text` (no surrogates), placed at random positions in the event, args, and fields; the output never contains the secret and always parses as one JSON line.
- `prop_advance_clock_adds_exact_delta`: random aware datetimes in random fixed offsets and random non-negative deltas in range; result equals the sum and keeps the offset.

### Test-writing constraints

- Use `FIXTURE:` as the prefix of every synthetic text value that is not a variable value. The fake API key is a module constant that starts with `FIXTURE-NOT-A-REAL-KEY-`. It must not start with `AIza` or `sk-ant-`, and it must not be written as `api_key = "<16 or more characters>"`. It is passed through a mapping (`{"MODEL_API_KEY": FAKE_KEY}`), which the `verify.py` secret scan does not match.
- Tests do not reference `os.environ` or `os.getenv` (ruff `TID251`). They inject a `Mapping`, or use `monkeypatch.setenv` for the one `env=None` test.
- `get_logger` sets `propagate=False`, so tests capture output with `capsys` (the handler resolves `sys.stderr` at emit time), not with `caplog`.
- Builders must not edit these tests.

### Integration testing approach

None for C3. C5 and C12 test their own use of the accessors.

## Performance Considerations

Accessors do a handful of dictionary lookups and a regex match. The redaction pattern is compiled once per `register_secret` call and cached, so a log call costs one regex scan per string. `snapshot_env` runs once at startup. There is no I/O in the request path except the stderr write.

## Security Considerations

- **Key handling:** the key lives in the `.env` file or the host environment, enters the process through `config.py`, is held as `SecretStr`, and is passed to the SDK client only by C5. It never reaches the frontend or an API response.
- **Redaction defense in depth:** exact-value redaction (registered secrets) plus name-based redaction (sensitive field names) plus stringify-then-redact for unknown objects. Exception text and `%`-formatted text are redacted. A failing log format cannot reach the standard-library traceback dump, because the handler overrides `handleError`.
- **No values in errors:** error messages name variables, never values, so a key pasted into the wrong variable is not echoed.
- **No count or note leakage:** C3 has no access to contributions. `log_app_error` logs only error metadata. Components must not pass note text or pool sizes into log fields (C2 and later specs enforce this for themselves).
- **Log injection:** JSON encoding with `ensure_ascii=True` keeps each record on one line. Component names are validated against a fixed pattern, which stops logger-hierarchy tricks such as dots.
- **Process state:** `snapshot_env` never writes to `os.environ`, and `.env` interpolation is off, so a file cannot pull values from the process environment by reference.
- **Limits of redaction:** a secret that is transformed before logging (for example base64 or a substring) is not recognized. Components must not log derived key material.

## Dependencies

- Python standard library: `logging`, `json`, `re`, `os` (in `config.py` only), `sys`, `threading`, `datetime`, `types.MappingProxyType`, `pathlib`, `typing`.
- `pydantic` 2.x (`SecretStr`, `Field`, via `ContractModel`).
- `python-dotenv` (`dotenv_values`, in `config.py` only). Installed (1.2.3), not declared in `pyproject.toml` (Open Item 1).
- `backend.app.contracts`: `AppError`, `ErrorCode`, `ClockState`, `ContractModel`, `Label`.
- Dev tooling already present: `pytest`, `hypothesis`, `ruff`, `mypy`, `import-linter`.

## Design decisions beyond the build guide

1. **Four modules, one env-read module.** The guide names `backend/app/config.py` plus "shared wrappers". Only `config.py` is exempt from ruff `TID251`, so logging, clock, and error helpers live in separate modules that cannot read the environment.
2. **All seven variables are required, with no defaults.** This follows "never silent defaults". `.env.example` already supplies every value for local use.
3. **Blank counts as missing.** An empty or whitespace-only value, and a `.env` line with no value, raise `CONFIG_MISSING`. This makes a copied `.env.example` fail loudly on the empty `MODEL_API_KEY`.
4. **`CONFIG_MISSING` for missing, `VALIDATION_ERROR` for malformed.** Both codes exist in C1.
5. **Optional `env` mapping on every accessor.** It makes the isolation invariant testable without touching the process environment, and lets C12 read once and inject config.
6. **`snapshot_env` instead of loading `.env` into `os.environ`.** No global mutation, no default path, and OS values win over file values.
7. **Registered-secret redaction.** Redacting by exact value is the only way to guarantee that `MODEL_API_KEY` never prints, whatever name a caller gives a field.
8. **`DbConfig` holds only `SANDBOX_TTL_HOURS`.** No database or sandbox paths exist as variables in `.env.example`, and the build rules ban default paths (Open Item 4).
9. **`DEMO_MODE` is in `LimitConfig`.** It sits under "Demo & safety limits" in `.env.example`.

## Open Items

1. **`python-dotenv` is not declared** in `pyproject.toml`, which declares no dependencies. Declaring it is a C0 change. The preflight task stops and reports if the package is missing.
2. **Import-linter coverage.** The harness independence contract is commented out, so the C3 import rules are enforced by `test_c03_source_rules.py`. Enabling a contract is a C0 change.
3. **Initial `now`.** `seed/seed.json` has no clock value, and C3 provides no default. C14 or C4 must supply the first `ClockState`.
4. **Database paths.** `seed.db` and the sandbox directory are not environment variables. C4 or C14 must receive them explicitly from the composition root. Adding variables would change `.env.example`.
5. **Provider allow-list.** `get_model_config` accepts any non-blank `MODEL_PROVIDER`. C5 rejects unknown providers. C5 supports `google`, `anthropic` and `openrouter`, so selecting OpenRouter needs no C3 change: `MODEL_PROVIDER=openrouter`, `MODEL_NAME`, optional `MODEL_FALLBACK_NAME` and `MODEL_API_KEY` already pass `get_model_config` and `get_model_fallback_name` unchanged.
6. **C2 inline check.** C2 still validates `now` inline. Moving it to `require_aware_now` is a separate, scoped change to a golden component and is not part of C3.
7. **`verify.py --doctor`** parses `.env` with its own code (C0). C3 does not change it.
