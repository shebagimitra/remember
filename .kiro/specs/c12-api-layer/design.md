# Design Document: C12 FastAPI API Layer

## Overview

C12 is the HTTP surface of Remember. It lives in `backend/app/api/` (routes, guards, limits, media, error handling) and `backend/app/main.py` (the `create_app` factory and the process entry point). It exposes the eleven endpoints named in `docs/build_guide.md` section C12, routes every request to the caller's own SQLite sandbox, enforces a per-session rate limit and a global daily call cap, serves `/media/{file}` safely, and mounts the built frontend as static files.

C12 is glue and a guard, not judgment. It makes no product-model call itself. The check-in flow is `start_checkin` (C11), write-time enrichment is `write_index_card` (C7), and sandbox access is `SandboxManager` (C4), all passed in through one frozen `ApiDependencies` object. The sender interview and the daily prompt card belong to C13, which is not built yet. C12 reaches C13 only through a `SenderFlow` protocol that `create_app` receives, so C12 imports no C13 module. C12 reads no environment variable and no default path. The only code that touches the process environment is C3 (`snapshot_env`, `get_limit_config`, `get_db_config`, `get_model_config`), and `main.py` calls those accessors when it starts the process. The demo clock supplies every `now` that product logic uses. The real clock is used only for sandbox lifecycle stamps, rate-limit windows, the daily cap day, and the check-in dwell, and only through three injected callables (`wall_clock`, `ticker`, `sleeper`) that `main.py` alone supplies.

C12 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and its siblings: module header docstring with the six required fields, `IN` / `OUT` / `FAILS-WITH` docstrings, `COMPONENT: Final[str] = "C12"`, argument validation before any work, `AppError` with component and step, no bare `except`, and the unit / adversarial / property test layout. Tier: MEDIUM. Rigor: STANDARD. Consumers: C15 to C17 (frontend) and C18 (eval harness, through `create_app` in tests only).

Contracts used (all existing C1 models): `SessionResponse`, `AppStateResponse`, `CheckinRequest`, `CheckinAcceptedResponse`, `CheckinPollResponse`, `CheckinResult` and its four payloads, `ContributionCreate`, `Contribution`, `InterviewStepRequest`, `InterviewStepResponse`, `DailyPromptCard`, `NudgeRecord`, `ClockState`, `ChipDefinition`, `Person`, `Relationship`, `ErrorPayload`, `error_payload_from`, `RESTING_MESSAGE`, `AppError`, and `ErrorCode`. C12 adds a few small C12-local response and request models (see Data Models) because C1 has none for them and C12 may not edit C1.

### Hard rules and how C12 keeps them

| Hard rule | How C12 keeps it |
|---|---|
| 1. Verbatim human words only | C12 never builds or edits note text. A poll returns the `CheckinResult` that C11 and C6 built from the database. The one field C12 changes is `RevealPayload.media_url`, rewritten to `/media/<basename>` (a locator, not words; VERIFY 3). |
| 2. Zero count or existence leakage | No C12 model, field, header, or log entry carries a count or pool size. `AppStateResponse` lists no contributions. Error bodies are the fixed `ErrorPayload`. A schema scan test walks every response model. A minimum dwell that C12 applies to every check-in outcome hides the timing difference between an empty-pool `none` and a model-evaluated `none` (Invariant I-3, VERIFY 6 resolved). |
| 3. No AI impersonation | C12 writes no sender-voiced text. The nudge prompt is a fixed question template (VERIFY 2). Interview text comes from C13 and is passed through unchanged. |
| 4. Model proposes, code verifies | Every model output is parsed in C5 and verified in C6 and C11. C12 type-checks what the `SenderFlow` port returns before sending it. |
| 5. Fail loudly, never silently | Every failure is an `ErrorPayload` with the fixed resting message and a status from one table. C12 has no code path that returns a `NonePayload` for an error. The one deliberate non-fatal path (expired-sandbox cleanup at session creation) is logged as a typed error. |
| 6. Private context stays private | Responses contain only revealed payloads, people, relationships, chips, the clock, and ids. `index_card`, `reveal_safe`, `written_at`, check-in text, and `message_dev` never appear in any response. |

### Invariants carried from earlier components

These four invariants replace any earlier, weaker wording in this document.

- **I-1: A missing direction is a typed error, never a scene.** `start_checkin` returns `CheckinStart(direction, result)`, and `direction` is `None` when the intent stage failed. In that case C12 awaits the already-finished `result`, answers with the resting `ErrorPayload` and the status from the error table, registers nothing, and never returns a `NonePayload`, a default scene, or a result id. If the finished result is not an `ErrorPayload`, C12 raises `AppError(C12, "checkin_direction_missing")`. Property 13 checks it.
- **I-2: C11 persists no nudges, so C12 creates them.** C11 only sets `NonePayload.nudge_eligible`. C12 writes the nudge row, through `repo.add_nudge` on the C4 sandbox, in exactly one place: the `POST /api/nudges` handler, after it has verified the registered result is a finished `NonePayload` with `nudge_eligible` equal to `True`. Polls, check-in starts, the dwell wrapper, and C11 never write a nudge. Property 15 checks it.
- **I-3: Result timing must not reveal whether eligible notes exist.** C11 resolves a `none` faster on an empty or locked pool (no fit call) than on a model-evaluated pool. C12 enforces a minimum dwell, applied uniformly to every check-in outcome (reveal, none, and error), using only the injected `ticker` and `sleeper`. C12 owns the dwell. C16 may animate the wait but carries no part of the guarantee. Property 14 checks it with a fake clock and sleeper.
- **I-4: `Decision.reason` never leaves the pipeline.** C12 never reads, copies, or forwards `Decision.reason` (the model's free text explaining its choice) into any response body, header, payload, or log record, and defines no response field named `reason`. Property 16 checks it by scanning responses and captured logs.

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Session identity | Header `X-Session-Id` carrying the C4 session id (32 lowercase hex) | Cookie | No cookie means no CSRF surface, and the frontend keeps the id from `POST /api/session` anyway (blueprint 12.3). The build guide allows "cookie/header". |
| Endpoint style | Every handler is `async def`. A store-touching handler opens the sandbox on the event-loop thread. | Sync `def` handlers on the thread pool | `SandboxRepository` wraps a `sqlite3` connection that is bound to the thread that created it. `start_checkin` awaits inside the `with` block, so the whole request must stay on one thread. |
| Concurrency inside one session | A per-session `asyncio.Lock` is taken before `SandboxManager.open` and held for the whole `with` block | Rely on C4's session lock alone | The C4 lock is a non-reentrant `threading.Lock`. Request A holds it while it awaits the model. If request B for the same session called `open` on the same thread, B would block the whole event loop and A could never resume (deadlock). B must wait on an `asyncio.Lock` instead, which yields the loop. |
| Cleanup of expired sandboxes | `await asyncio.to_thread(manager.cleanup_expired, wall_now)` at session creation | Call it on the loop thread | `cleanup_expired` takes each session's C4 lock. A session mid-check-in holds that lock while suspended, so a call on the loop thread would block the loop. A worker thread blocks harmlessly until the lock is free. |
| Wall clock versus demo clock | Sandbox lifecycle calls (`create`, `open`, `reset`, `cleanup_expired`) get `wall_clock()`. Product logic and `add_contribution(now=)` get `repo.get_clock().now`. | Use the demo clock for `last_seen` | `last_seen` and the TTL compare instants, so they must advance in real time. If a visitor fast-forwards the demo clock a year, the sandbox must not look expired. |
| Where "now" is read | The sandbox is opened with `wall_clock()`, then `repo.get_clock().now` is the `now` for C11 and C4 writes | Pass the wall clock to C11 | Hard rule: `now` always comes from the demo clock. |
| Rate limit scope | A sliding window per session (`per_session_rate` requests per `rate_window_s`) on every `/api/*` request that has a valid, existing session, except `GET /api/checkins/{result_id}`. The poll has its own window of `per_session_rate * POLL_BUDGET_FACTOR` (10) requests per `rate_window_s`, so polling never consumes the main budget. | Count only model endpoints; one shared bucket for every route (the earlier rule) | One simple rule that also protects reads, but the frontend polls every 500 ms for the whole minimum dwell (2 s to the C5 timeout), which drained a 20-per-minute shared bucket after two check-ins and returned 429 on the poll. Polls stay limited, in their own bucket. `POST /api/session` has no session yet and is not limited. Unknown ids are rejected before either limiter, so garbage ids create no limiter state. |
| Daily cap unit | One unit per model call a request may start: text check-in 2 (intent, fit), chip check-in 1 (fit), contribution 1 (index card), interview step 1. Acquired all-or-nothing after the body validates. | One unit per request | `DAILY_CALL_CAP` exists to bound provider spend, and a text check-in makes two calls. |
| Rate-limit and cap status codes | Rate limit: 429 with `ErrorCode.RATE_LIMIT_EXCEEDED`, `retryable=True`, `Retry-After`. Daily cap: 503 with `ErrorCode.DAILY_CAP_EXCEEDED`, `retryable=False`. Both bodies are the resting `ErrorPayload`. | A new response shape | Invariant: the user sees the resting message and the server never crashes. |
| Error envelope | One `ErrorPayload` JSON shape for every non-2xx `/api` and `/media` response, including FastAPI's own 404, 405, and 422 | FastAPI default `{"detail": ...}` | The default 422 body echoes the submitted input, which can contain private check-in text. One envelope also makes the "no leak" tests simple. |
| Check-in result storage | An in-process `ResultRegistry` keyed by `(session_id, result_id)` holding the dwell-wrapped C11 task, the recipient id, and the nudge id. Capacity per session is fixed and the oldest entry is evicted. | Persist results in SQLite | C11 returns an `asyncio.Task`. Results are disposable demo state, and nothing may be persisted about a recipient's check-in (hard rule 6). |
| Strong task references | A module-level `set` of background tasks with `add_done_callback(set.discard)` | Rely on the registry only | The event loop holds only a weak reference to a task. Eviction or reset must not let a running task be garbage-collected mid-run. |
| Minimum dwell (replaces the earlier ready-delay) | C12 wraps every accepted check-in's C11 result task in `with_dwell(inner, ticker, sleeper, min_dwell_s)`. The wrapper awaits the C11 result, then awaits `sleeper(min_dwell_s - elapsed)` when that value is positive. The registry stores the wrapper, so a poll reports `pending` until the dwell has elapsed, whatever the outcome. | Poll-side check of `ticker() - created_tick`; deferring the dwell to C16 | A poll-side check leaks through poll granularity and lets a client that polls at the right moment see the fast path. Frontend dwell (C16) is bypassed by any direct API caller. The wrapper makes the completion time of the task itself uniform, with real time reached only through the injected `ticker` and `sleeper`, so tests need no real sleep (VERIFY 6 resolved, VERIFY 10). |
| Nudge content | `POST /api/nudges` stores a fixed generic prompt for the sender, without a topic label | Build the C6 topic prompt | C11 does not expose the `IntentCard.topic_label`, and C12 may not change C11. A generic prompt cannot leak check-in content (VERIFY 2). |
| Nudge creation | C12 writes the nudge row in `POST /api/nudges` only, under the session lock, with C4 `add_nudge`, after it verifies `nudge_eligible` on the finished, dwelled result held in the registry | Write a row whenever a `none` is polled; have C11 write it | C11 persists nothing. A write at poll time would make a `GET` change state and would store a trace of every silent search. The recipient's explicit nudge request is the only trigger (Invariant I-2). |
| `Decision.reason` | C12 never touches it. No response model has a `reason` field, and no log call receives it. | Forward it for debugging | The reason is model free text that can quote private notes or check-ins (Invariant I-4). |
| Contribution types | The API accepts `note`, `memory`, and `event_note` with `media_path=None` | Accept photos and voice with client paths | There is no upload endpoint. A client-chosen `media_path` would point the media route at arbitrary file names. Photo and voice come from the seed only (VERIFY 4). |
| Frontend mount | `StaticFiles(directory=frontend_dir, html=True)` mounted at `/` after every other route, with an explicit JSON 404 for unknown `/api/*` paths | Mount first | A mount at `/` swallows unknown API paths and would answer with HTML. |
| OpenAPI docs | `docs_url`, `redoc_url`, and `openapi_url` set to `None` | Leave them on | The demo is public. `app.openapi()` still works for the schema scan test. |
| Ports for C13 | `SenderFlow` protocol declared in `backend/app/api/deps.py` | Import C13 | C13 does not exist yet, and component import isolation applies. Tests use a fake. |
| Production entry | `python -m backend.app.main --root <repo root> [--env-file <path>]` | A zero-argument `uvicorn --factory` function | There are no default paths. The caller names the repository root explicitly and `main.py` derives the layout paths from it. |

## Architecture

```mermaid
graph TD
    FE[C15-C17 frontend] -->|HTTP| MW[BodyLimit + NoStore middleware]
    MW --> R{route}
    R -->|POST /api/session| S1[create_session]
    R -->|/api/* with session| G[guard: header, sandbox exists, rate limit]
    G --> H[handler]
    R -->|GET /media/file| M[media: allow-list, resolve, serve]
    R -->|any other path| ST[StaticFiles frontend_dir]
    H --> CAP[DailyCallCap.acquire units]
    CAP --> LK[per-session asyncio.Lock]
    LK --> OPEN[SandboxManager.open session, wall_clock]
    OPEN --> NOW[repo.get_clock.now]
    NOW --> C11[C11 start_checkin]
    NOW --> C4W[C4 add_contribution / add_nudge / set_clock]
    NOW --> C13[SenderFlow port C13]
    H --> DW[with_dwell: minimum dwell via ticker and sleeper]
    DW --> RES[ResultRegistry]
    C4W --> ENR[background enrichment C7 write_index_card]
    ENR -->|re-open under lock| C4C[C4 set_index_card]
    H -->|AppError, validation, HTTPException, Exception| EH[error handlers]
    EH --> EP[ErrorPayload JSON]
    G -->|reject| EH
```

### Sequence: text check-in and poll

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant G as guard
    participant H as POST /api/checkins
    participant L as session lock
    participant S as SandboxManager (C4)
    participant P as start_checkin (C11)
    participant RG as ResultRegistry
    FE->>G: POST + X-Session-Id
    G->>G: validate id, manager.exists, rate limiter
    G->>H: body validated as CheckinRequest
    H->>H: cap.acquire(2)
    H->>L: acquire
    H->>S: open(session, wall_clock())
    H->>S: get_clock().now
    H->>P: start_checkin(request, now, repo, client, resources, result_id)
    P-->>H: CheckinStart(direction, result task)
    H->>S: close sandbox (leave with block)
    H->>L: release
    H->>RG: register(with_dwell(result task))
    H-->>FE: 200 CheckinAcceptedResponse(result_id, direction)
    loop every few hundred ms
        FE->>G: GET /api/checkins/{result_id}
        G->>RG: lookup(session, result_id)
        RG-->>FE: pending, or ready with CheckinResult
    end
```

### Sequence: write-time enrichment

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant H as POST /api/contributions
    participant S as SandboxManager
    participant BG as enrichment task
    participant C7 as write_index_card
    FE->>H: ContributionCreate
    H->>H: validate type, media_path None; cap.acquire(1)
    H->>S: open under session lock, add_contribution(now=sandbox clock)
    H-->>FE: 202 ContributionAcceptedResponse(contribution_id)
    H->>BG: create_task(enrich)
    BG->>C7: write_index_card(contribution, client, prompt) [no lock held]
    C7-->>BG: IndexCard
    BG->>S: open under session lock, set_index_card
    Note over BG: on any AppError: log typed error, note stays reveal_safe False
```

### Module boundaries

```text
backend/app/main.py            create_app(deps), build_dependencies(...), main(argv)
backend/app/api/__init__.py    package header only
backend/app/api/deps.py        ApiSettings, ApiDependencies, SenderFlow
backend/app/api/schemas.py     C12-local request and response models
backend/app/api/errors.py      status table, error_response, exception handlers
backend/app/api/limits.py      SlidingWindowLimiter, DailyCallCap
backend/app/api/registry.py    SessionGate (asyncio locks), ResultRegistry, background task set
backend/app/api/dwell.py       with_dwell (minimum check-in dwell, injected ticker and sleeper)
backend/app/api/guards.py      session guard dependency
backend/app/api/media.py       resolve_media_path, media router
backend/app/api/middleware.py  BodyLimitMiddleware, NoStoreMiddleware
backend/app/api/routes.py      build_api_router(deps)
```

Boundaries enforced by tooling: C12 modules import the standard library, `fastapi` and `starlette`, `pydantic`, `backend.app.contracts`, the C3 modules (`config`, `clock`, `devlog`, `error_helpers`), C4 (`backend.app.db`), C5 (`ModelClient` protocol only), C7 (`write_index_card`), and C11 (`start_checkin`, `PipelineResources`). They import no C13 or C14 module and no provider SDK. `backend/app/main.py` is the only place that imports `time` and `datetime.now` (to build `wall_clock` and `ticker`) and `asyncio.sleep` (to supply `sleeper`), the only place that imports `uvicorn`, and, in `build_dependencies`, the only place that imports C5 `create_model_client`, C8 and C10 prompt loaders, and the C13 and C14 factories.

## Components and Interfaces

### `ApiSettings` (frozen dataclass)

```python
@dataclass(frozen=True)
class ApiSettings:
    media_dir: Path                 # directory served at /media/
    frontend_dir: Path              # built Vite bundle, must contain index.html
    limits: LimitConfig             # C3: demo_mode, daily_call_cap, per_session_rate
    rate_window_s: float            # sliding window length, > 0
    min_dwell_s: float              # >= 0; minimum seconds before any check-in result is done
    max_body_bytes: int             # >= 1
    max_results_per_session: int    # >= 1
```

There are no default values. `main.py` fixes production values (window 60 s, body limit 16 KiB, 16 results per session) next to the explicit layout constants, and sets `min_dwell_s` to at least the C5 per-call timeout from the C3 model config, so a model-evaluated `none` always finishes inside the dwell (VERIFY 10). Tests set `min_dwell_s` to a fake-clock value and inject a fake `sleeper`. The earlier name `min_ready_delay_s` and the glossary term Ready_Delay in requirements.md denote this setting and are reconciled in the requirements step. `limits.demo_mode` is carried but not read by C12 (VERIFY 7).

### `SenderFlow` (protocol)

```python
class SenderFlow(Protocol):
    async def next_step(
        self, request: InterviewStepRequest, *, session_id: str,
        store: SandboxRepository, now: datetime, client: ModelClient,
    ) -> InterviewStepResponse: ...

    def daily_prompt(
        self, sender_id: str, *, store: SandboxRepository, now: datetime,
    ) -> DailyPromptCard: ...
```

C13 provides the implementation. The port receives only the interview request, the session id (to key in-memory interview state), the store, `now`, and the client. It never receives a check-in, a result, or a recipient's text (so the daily prompt cannot read recipient check-ins). The exact C13 signature is VERIFY 1.

### `ApiDependencies` (frozen dataclass)

```python
@dataclass(frozen=True)
class ApiDependencies:
    settings: ApiSettings
    manager: SandboxManager            # C4
    client: ModelClient                # C5 (closed by the app on shutdown)
    resources: PipelineResources       # C11: manifest, chips, intent_prompt, fit_prompt
    index_card_prompt: str             # C7 template text
    sender_flow: SenderFlow            # C13 port
    wall_clock: Callable[[], datetime] # aware instant; lifecycle, daily-cap day
    ticker: Callable[[], float]        # monotonic seconds; rate window, dwell
    sleeper: Callable[[float], Awaitable[None]]  # real-time sleep; dwell only
```

### `create_app` (public)

```python
def create_app(deps: ApiDependencies) -> FastAPI: ...
```

Validates `deps` (types, directories, positive numbers, callables including `wall_clock`, `ticker`, and `sleeper`; `min_dwell_s` must be non-negative), builds the limiter, cap, registry, and session gate, registers the middleware, error handlers, the API router, the media router, the JSON 404 fallback for `/api/{path:path}`, and finally mounts the static frontend. The app stores `deps` and its runtime objects on `app.state` so tests can reach them. A `lifespan` handler waits for background tasks (bounded) and awaits `deps.client.aclose()` on shutdown.

### Endpoints

| Method and path | Body or query | Success | Counts toward cap | Notes |
|---|---|---|---|---|
| `POST /api/session` | none | 201 `SessionResponse` | no | `new_session_id()`, `manager.create`, then `cleanup_expired` off-loop. Not session-guarded. |
| `GET /api/state` | none | 200 `AppStateResponse` | no | people, relationships, sandbox clock, `resources.chips` |
| `POST /api/checkins` | `CheckinRequest` | 200 `CheckinAcceptedResponse` | 2 (text), 1 (chip) | direction `None` becomes the typed resting error response (Invariant I-1); an accepted result is wrapped in the minimum dwell (I-3) |
| `GET /api/checkins/{result_id}` | none | 200 `CheckinPollResponse` | no | unknown or foreign id gives 404 `ErrorPayload`; `pending` until the dwell-wrapped task is done; writes nothing |
| `POST /api/contributions` | `ContributionCreate` | 202 `ContributionAcceptedResponse` | 1 | starts enrichment task |
| `POST /api/interview/next` | `InterviewStepRequest` | 200 `InterviewStepResponse` | 1 | delegates to `SenderFlow` |
| `GET /api/prompts/today?sender_id=` | query `sender_id` | 200 `DailyPromptCard` | no | delegates to `SenderFlow` |
| `POST /api/nudges` | `NudgeRequest` | 200 `NudgeAcceptedResponse` | no | the only writer of nudge rows (Invariant I-2); needs a finished `NonePayload` with `nudge_eligible`; idempotent per `result_id` |
| `GET /api/clock` | none | 200 `ClockState` | no | sandbox clock |
| `POST /api/clock` | `ClockState` | 200 `ClockState` | no | sets the sandbox clock |
| `POST /api/sandbox/reset` | none | 200 `ResetResponse` | no | `manager.reset`, drops results |
| `GET /media/{file}` | path segment | 200 file | no | no session needed, no rate limit (an `<audio>` element cannot send headers) |

### Error status table

| Source | Status | `ErrorPayload.code` | `retryable` |
|---|---|---|---|
| `AppError(RATE_LIMIT_EXCEEDED)` | 429 | `RATE_LIMIT_EXCEEDED` | as raised (`True` by the limiter) |
| `AppError(DAILY_CAP_EXCEEDED)` | 503 | `DAILY_CAP_EXCEEDED` | as raised (`False` by the cap) |
| `AppError(SANDBOX_NOT_FOUND)` | 404 | `SANDBOX_NOT_FOUND` | as raised |
| `AppError(VALIDATION_ERROR)` | 400 | `VALIDATION_ERROR` | as raised |
| `AppError(MODEL_*)` | 503 | the model code | as raised |
| `AppError(TRUST_VIOLATION)` | 500 | `TRUST_VIOLATION` | as raised |
| `AppError(CONFIG_MISSING)` | 500 | `CONFIG_MISSING` | as raised |
| FastAPI `RequestValidationError` | 422 | `VALIDATION_ERROR` | `False` |
| Request body above the limit | 413 | `VALIDATION_ERROR` | `False` |
| Starlette `HTTPException` 404 or 405 | same status | `VALIDATION_ERROR` | `False` |
| Any other `Exception` | 500 | `VALIDATION_ERROR` | `False` |
| Check-in start with `direction` `None` and the finished C11 result an `ErrorPayload` | the status of that payload's code in the rows above (503 for `MODEL_*`, 400 for `VALIDATION_ERROR`) | the payload's own code | the payload's own value |
| Check-in start with `direction` `None` and the finished result not an `ErrorPayload` | 400 (the `AppError(VALIDATION_ERROR)` row; step `checkin_direction_missing`) | `VALIDATION_ERROR` | `False` |
| Poll with a ready C11 `ErrorPayload` | 200 | the payload's own code | the payload's own value |

A ready check-in result that is an `ErrorPayload` is returned inside a 200 `CheckinPollResponse`, because C1 defines that shape. The same codes returned directly (not inside a poll) use the status above.

## Data Models

C12-local models subclass `ContractModel` from `backend/app/contracts/_base.py` (frozen, `extra="forbid"`, strict). They live in `backend/app/api/schemas.py`.

```python
class ContributionAcceptedResponse(ContractModel):
    contribution_id: Id

class NudgeRequest(ContractModel):
    result_id: Id
    sender_id: Id

class NudgeAcceptedResponse(ContractModel):
    nudge_id: Id

class ResetResponse(ContractModel):
    status: Literal["reset"]
```

Constants and runtime types:

```python
COMPONENT: Final[str] = "C12"
SESSION_HEADER: Final[str] = "X-Session-Id"
MEDIA_NAME: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
MEDIA_TYPES: Final[Mapping[str, str]] = {   # extension (lower case) -> content type
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif",
}
ALLOWED_CONTRIBUTION_TYPES: Final[frozenset[ContributionType]] = frozenset(
    {ContributionType.NOTE, ContributionType.MEMORY, ContributionType.EVENT_NOTE})
NUDGE_PROMPT: Final[str] = "What would you say to {recipient_name} on a day when a few kind words would help?"
TEXT_CHECKIN_UNITS: Final[int] = 2
CHIP_CHECKIN_UNITS: Final[int] = 1

@dataclass
class _Entry:
    task: asyncio.Task[CheckinResult]   # the with_dwell wrapper around the C11 result task
    recipient_id: str
    nudge_id: str | None
```

`ResultRegistry` holds `dict[str, OrderedDict[str, _Entry]]` (session id to ordered entries). It is in-memory, never serialized, and never reachable from an API model.

## Algorithmic Pseudocode

### Session guard

```pascal
ALGORITHM guard(request)
INPUT: an /api request other than POST /api/session
OUTPUT: session_id (str) or raises AppError

BEGIN
  raw <- request.headers.get(SESSION_HEADER)
  IF raw IS NULL THEN RAISE AppError(C12, "guard_session", VALIDATION_ERROR) END IF
  session_id <- validate_session_id(raw, step="guard_session")      // C4, raises VALIDATION_ERROR
  IF NOT manager.exists(session_id) THEN RAISE AppError(C12, "guard_session", SANDBOX_NOT_FOUND) END IF
  limiter.hit(session_id, ticker())                                  // raises RATE_LIMIT_EXCEEDED
  RETURN session_id
END
```

**Preconditions:** `deps` validated by `create_app`.
**Postconditions:** on return the session id is valid, its sandbox file exists, and one hit is recorded in the window. On any raise, no store was opened and no model call started. An unknown id adds no limiter entry.
**Loop invariants:** N/A.

### Sliding-window limiter

```pascal
ALGORITHM hit(session_id, tick)
INPUT: session_id, tick (monotonic seconds)
OUTPUT: none, or raises AppError(RATE_LIMIT_EXCEEDED)

BEGIN
  window <- hits[session_id] (deque of ticks, default empty)
  WHILE window NOT EMPTY AND window.first <= tick - window_s DO
    window.popleft()
  END WHILE
  IF length(window) >= limit THEN
    retry_after <- ceil(window.first + window_s - tick)              // at least 1
    RAISE AppError(C12, "rate_limit", RATE_LIMIT_EXCEEDED, retryable=True) WITH retry_after
  END IF
  window.append(tick)
  IF window EMPTY after pruning other sessions' stale entries THEN delete key END IF
END
```

**Preconditions:** `tick` is non-decreasing across calls (monotonic ticker).
**Postconditions:** for every session, the number of accepted hits in any interval of length `window_s` is at most `limit`; sessions are independent; a rejected hit is not recorded.
**Loop invariants:** after each pop, every remaining tick is within the window and the deque stays ordered.

### Daily cap

```pascal
ALGORITHM acquire(units)
INPUT: units (int >= 1)
OUTPUT: none, or raises AppError(DAILY_CAP_EXCEEDED)

BEGIN
  today <- wall_clock().date()                                       // UTC date of an aware datetime
  IF today != self.day THEN self.day <- today; self.used <- 0 END IF
  IF self.used + units > cap THEN
    RAISE AppError(C12, "daily_cap", DAILY_CAP_EXCEEDED, retryable=False)
  END IF
  self.used <- self.used + units
END
```

**Postconditions:** `used` never exceeds `cap` within a day; the check and the increment have no `await` between them, so concurrent requests on the loop cannot interleave; a rejected call changes nothing.

### Check-in start

```pascal
ALGORITHM post_checkin(request: CheckinRequest, session_id)
BEGIN
  units <- CHIP_CHECKIN_UNITS IF request.chip_id IS NOT NULL ELSE TEXT_CHECKIN_UNITS
  cap.acquire(units)
  result_id <- uuid4().hex
  ASYNC WITH gate.lock(session_id)
    WITH manager.open(session_id, wall_clock()) AS repo
      now <- repo.get_clock().now
      start <- AWAIT start_checkin(request, now, repo, client, resources, result_id)
    END WITH                                                          // repo closed here
  END ASYNC WITH
  IF start.direction IS NULL THEN
    result <- AWAIT start.result                                      // finished: C11 resolved it with an error
    IF result IS NOT ErrorPayload THEN RAISE AppError(C12, "checkin_direction_missing", VALIDATION_ERROR) END IF
    RETURN error_response(result)                                     // status from the table by result.code; never a NonePayload or a scene; nothing registered; no dwell (the intent stage runs before the pool is read)
  END IF
  dwell_task <- create_task(with_dwell(start.result, ticker, sleeper, min_dwell_s))   // t0 read here, right after start_checkin returns
  registry.register(session_id, result_id, dwell_task, request.recipient_id)
  RETURN CheckinAcceptedResponse(result_id, start.direction)
END
```

**Preconditions:** the body validated as a `CheckinRequest` (exactly one of `text` and `chip_id`); the guard passed.
**Postconditions:** the repository is closed before the response is built; the dwell-wrapped result task is registered only when a direction exists, and a `None` direction always yields a typed error response and never a `NonePayload`, a scene, or a result id; `now` came from the sandbox clock; exactly one `start_checkin` call per accepted request.

### Poll

```pascal
ALGORITHM get_checkin(session_id, result_id)
BEGIN
  entry <- registry.get(session_id, result_id)                        // NULL for unknown or foreign id
  IF entry IS NULL THEN RAISE AppError(C12, "poll_lookup", VALIDATION_ERROR) WITH status 404 END IF
  IF NOT entry.task.done() THEN                                       // the task is the dwell wrapper, done only after the dwell
    RETURN CheckinPollResponse(status="pending", result=NULL)
  END IF
  result <- entry.task.result()                                       // C11 guarantees no exception
  IF result IS RevealPayload AND result.media_url IS NOT NULL THEN
    result <- result.model_copy(update={"media_url": "/media/" + basename(result.media_url)})
  END IF
  RETURN CheckinPollResponse(status="ready", result=result)
END
```

**Postconditions:** repeated polls of a ready result return equal bodies; a poll never starts work; `entry.task.result()` raising is a bug and surfaces as the generic 500 `ErrorPayload`, never as a `none`.

### Minimum dwell

```pascal
ALGORITHM with_dwell(inner, ticker, sleeper, min_dwell_s)
INPUT: inner (the C11 result task), ticker, sleeper, min_dwell_s >= 0
OUTPUT: the CheckinResult that inner produced, unchanged

BEGIN
  t0 <- ticker()
  result <- AWAIT inner                       // reveal, none, or ErrorPayload; C11 never raises
  remaining <- min_dwell_s - (ticker() - t0)
  IF remaining > 0 THEN
    AWAIT sleeper(remaining)                  // injected; main.py supplies asyncio.sleep
  END IF
  RETURN result
END
```

**Preconditions:** `ticker` is monotonic; `sleeper(x)` suspends for about `x` seconds.
**Postconditions:** the wrapper finishes no earlier than `t0 + min_dwell_s` by `ticker`, whatever kind of result `inner` produced. When `inner` finishes within the dwell, the finish time is the same for a `none` on an empty pool, a model-evaluated `none`, a reveal, and an error. `sleeper` is called at most once, with a positive value of at most `min_dwell_s`. The result is returned unchanged. The wrapper holds no session lock and opens no sandbox.
**Limits:** a result whose `inner` takes longer than `min_dwell_s` finishes late and is distinguishable by that lateness. `main.py` therefore sets `min_dwell_s` to at least the C5 per-call timeout (VERIFY 10). A timeout is an `ErrorPayload`, not a `none`, so a model call cannot outlast the dwell and still produce a `none`.
**Cancellation:** a reset cancels the wrapper, which cancels the awaited `inner` task. The task set keeps a strong reference until the wrapper finishes (Requirement 7.7).

### Enrichment task

```pascal
ALGORITHM enrich(session_id, contribution)
BEGIN
  TRY
    // The stored reveal_safe=False of a new note means "not indexed yet", not "blocked". C7 computes
    // model AND contribution, so the task passes a copy with reveal_safe=True; the model value alone
    // decides, and C7 can still only lower it.
    pending <- copy of contribution with reveal_safe=True
    card <- AWAIT write_index_card(pending, client, index_card_prompt)   // no lock held
    ASYNC WITH gate.lock(session_id)
      WITH manager.open(session_id, wall_clock()) AS repo
        repo.set_index_card(contribution.id, card)
      END WITH
    END ASYNC WITH
  CATCH AppError AS err
    log_app_error(logger, err)       // contribution stays reveal_safe=False and is never revealed
  END TRY
END
```

`CancelledError` and non-`AppError` exceptions are not caught here. A non-`AppError` exception is wrapped by the task's done-callback, which logs the exception type name and re-raises nothing (the callback is the one place a background exception is observed, so it is never silently dropped).

### Media path resolution

```pascal
ALGORITHM resolve_media_path(file, media_dir)
INPUT: file (str from the URL), media_dir (resolved Path)
OUTPUT: Path of a regular file inside media_dir, or NULL

BEGIN
  IF NOT fullmatch(MEDIA_NAME, file) THEN RETURN NULL END IF          // no slash, backslash, colon, NUL, dot-start
  suffix <- lower(extension(file))
  IF suffix NOT IN MEDIA_TYPES THEN RETURN NULL END IF
  candidate <- media_dir / file
  IF candidate.is_symlink() THEN RETURN NULL END IF
  resolved <- candidate.resolve()
  IF resolved.parent != media_dir OR NOT resolved.is_file() THEN RETURN NULL END IF
  RETURN resolved
END
```

**Postconditions:** a non-NULL result is always a regular, non-symlink file whose parent is exactly `media_dir`. The caller maps `NULL` to one 404 `ErrorPayload` regardless of the reason, so the response does not reveal which names exist.

### Nudge

C11 persists no nudge. It only reports `nudge_eligible` on a `NonePayload`. C12 creates the row in exactly one place, the `POST /api/nudges` handler, and only after the handler has verified that the registry holds a finished (dwelled) `NonePayload` with `nudge_eligible` equal to `True` for that session, and that a relationship from the chosen sender to the recorded recipient exists. The write is `repo.add_nudge(...)` on the caller's C4 sandbox, under the session lock, with the fixed `NUDGE_PROMPT`. The eligibility flag is therefore a precondition, and the POST is the only trigger. A poll, a check-in start, the dwell wrapper, and C11 never write a nudge, and a request before the dwell has elapsed is rejected like any ineligible request, so the endpoint cannot be used to learn a result early. C12 relies on C11 setting `nudge_eligible` the same way for an empty-pool `none` and a model-evaluated `none` (VERIFY 11).

```pascal
ALGORITHM post_nudge(body: NudgeRequest, session_id)
BEGIN
  entry <- registry.get(session_id, body.result_id)
  reject (VALIDATION_ERROR, 400, one fixed message) UNLESS entry exists AND entry.task.done()
  result <- entry.task.result()
  reject UNLESS result IS NonePayload AND result.nudge_eligible
  IF entry.nudge_id IS NOT NULL THEN RETURN NudgeAcceptedResponse(entry.nudge_id) END IF   // idempotent
  ASYNC WITH gate.lock(session_id)
    WITH manager.open(session_id, wall_clock()) AS repo
      reject UNLESS relationship(sender=body.sender_id, recipient=entry.recipient_id) IN repo.list_relationships()
      recipient <- repo.get_person(entry.recipient_id)
      nudge <- repo.add_nudge(body.sender_id, entry.recipient_id, NUDGE_PROMPT.format(recipient_name=recipient.name))
    END WITH
  END ASYNC WITH
  entry.nudge_id <- nudge.id
  RETURN NudgeAcceptedResponse(nudge.id)
END
```

All rejection reasons return the same body so the endpoint cannot be used to probe who has written to whom.

## Key Functions with Formal Specifications

### `create_app(deps)`

**Preconditions:** none beyond a callable argument.
**Postconditions:** returns a `FastAPI` app, or raises `AppError(component="C12")` before any app object exists, with step `validate_dependencies`, `validate_settings`, `validate_media_dir`, or `validate_frontend_dir`. No file is created, no environment variable is read, no thread starts.

### `resolve_media_path(file, media_dir)`

**Preconditions:** `media_dir` is an existing resolved directory.
**Postconditions:** as in the algorithm; pure apart from file-system stat calls; never raises for any `str`.

### `SlidingWindowLimiter.hit(session_id, tick)` and `DailyCallCap.acquire(units)`

**Preconditions:** `tick` non-decreasing; `units >= 1`.
**Postconditions:** as in the algorithms; raise only `AppError(component="C12")` with `RATE_LIMIT_EXCEEDED` or `DAILY_CAP_EXCEEDED`.

### `with_dwell(inner, ticker, sleeper, min_dwell_s)`

**Preconditions:** `inner` is an awaitable C11 result task; `min_dwell_s >= 0`; `ticker` is monotonic.
**Postconditions:** as in the algorithm; the returned result is the object `inner` produced; real time is reached only through `ticker` and `sleeper`.

### `error_response(err_or_payload, status)`

**Postconditions:** the JSON body equals `error_payload_from(err).model_dump(mode="json")`; `message` equals `RESTING_MESSAGE`; no `message_dev`, component, step, or input value appears; the response carries `Cache-Control: no-store`.

## Example Usage

```python
deps = ApiDependencies(
    settings=ApiSettings(
        media_dir=root / "assets" / "audio", frontend_dir=root / "frontend" / "dist",
        limits=get_limit_config(env), rate_window_s=60.0, min_dwell_s=dwell_s,  # dwell_s >= C5 call timeout
        max_body_bytes=16_384, max_results_per_session=16,
    ),
    manager=SandboxManager(seed_path=seed_db, sandboxes_dir=sandboxes, config=get_db_config(env)),
    client=create_model_client(get_model_config(env)),
    resources=PipelineResources(manifest=manifest, chips=chips,
                                intent_prompt=load_intent_prompt(p1), fit_prompt=load_fit_prompt(p2)),
    index_card_prompt=load_index_card_prompt(p3),
    sender_flow=sender_flow, wall_clock=lambda: datetime.now(UTC), ticker=time.monotonic,
    sleeper=asyncio.sleep,
)
app = create_app(deps)

# tests
client = TestClient(app, raise_server_exceptions=False)
sid = client.post("/api/session").json()["session_id"]
h = {"X-Session-Id": sid}
accepted = client.post("/api/checkins", headers=h,
    json={"recipient_id": maya, "text": "FIXTURE: rough day", "chip_id": None, "person_filter_id": None}).json()
poll = client.get(f"/api/checkins/{accepted['result_id']}", headers=h).json()
assert client.post("/api/checkins", headers=h,
    json={"recipient_id": maya, "text": "", "chip_id": None, "person_filter_id": None}).status_code == 422
assert client.get("/media/..%2f..%2fsecret.txt").status_code == 404
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system. Properties are the bridge between the requirements and machine-verifiable guarantees.*

PBT applies because C12 has pure, input-heavy logic with a large input space (the limiter, the cap, the media name check, the status table, the registry) and cross-cutting invariants (error envelope, no count leakage, isolation). The HTTP wiring is checked with example tests through `TestClient`. Tooling checks (headers, lint, import isolation) are not properties.

### Property 1: Every failure is the resting ErrorPayload

For any endpoint and any injected failure (an `AppError` with any `ErrorCode`, a non-`AppError` exception from a stage, a malformed body, a wrong method, an unknown path under `/api`), the response is non-2xx, its JSON parses as `ErrorPayload` with `message` equal to `RESTING_MESSAGE`, and the body contains no `message_dev`, component, step, submitted input, or stack trace. The status equals the table entry for the code. No error response is a `NonePayload`. (`prop_error_envelope_total`)

**Validates: Requirements 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7**

### Property 2: No count or existence leakage

For any two sandboxes whose pools differ in size (including empty), the same check-in over the same fake model replies produces equal `none` poll bodies, and `GET /api/state` is independent of the pool. A schema scan of every response model finds no property whose name contains a count-like token (`count`, `total`, `size`, `length`, `number`, `num`, `pool`, `remaining`, `quantity`). No response header carries a pool-derived or limiter-remaining value. (`prop_no_count_or_existence_leak`)

**Validates: Requirements 17.1, 17.2, 17.3, 17.4, 17.5, 4.7**

### Property 3: The rate limiter never admits more than the limit per window

For any non-decreasing sequence of `(session_id, tick)` events and any `limit >= 1` and `window_s > 0`, the number of admitted hits for one session in any half-open interval of length `window_s` is at most `limit`; sessions are independent; a rejected hit is not recorded; the retry-after is at least 1 and a hit at `tick + retry_after` is admitted. (`prop_rate_limit_window`)

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6**

### Property 4: The daily cap is never exceeded and is all-or-nothing

For any sequence of `(unit_count, day)` acquisitions, the units admitted within one day never exceed `cap`; a rejected acquisition leaves the counter unchanged; a new day resets the counter; the rejection is `AppError(DAILY_CAP_EXCEEDED, retryable=False)`. (`prop_daily_cap_bound`)

**Validates: Requirements 5.1, 5.2, 5.4, 5.6, 5.7**

### Property 5: Media serving stays inside the media directory

For any string `file` (including `..`, encoded dots and slashes, backslashes, absolute paths, drive letters, NUL, alternate data stream names, very long names, and unicode), `GET /media/{file}` returns 200 only when `file` is a name in the allow-list pattern, has an allowed extension, and is a regular non-symlink file whose parent is the media directory. Otherwise it returns one identical 404 `ErrorPayload`. A sentinel file placed outside the directory is never served. (`prop_media_confined`)

**Validates: Requirements 14.1, 14.2, 14.3, 14.4, 14.8**

### Property 6: Sessions are isolated

For any interleaving of requests from two sessions, a result id issued to one session returns the same 404 `ErrorPayload` for the other; a contribution or clock change in one sandbox is never visible in the other; resetting one session leaves the other unchanged. (`prop_session_isolation`)

**Validates: Requirements 3.4, 8.2, 12.4, 13.2, 13.4**

### Property 7: Invalid session identities never reach the store

For any header value that is not 32 lowercase hexadecimal characters, or is absent, every guarded endpoint returns 400 and `SandboxManager.open` is never called. For a valid id with no sandbox, the response is 404 `SANDBOX_NOT_FOUND` and the limiter holds no entry for it. (`prop_session_header_validated`)

**Validates: Requirements 3.1, 3.2, 3.3, 3.6**

### Property 8: Invalid bodies are rejected before any work

For any check-in body that is blank or whitespace-only text, has both or neither of `text` and `chip_id`, has an unknown key, or has a wrong type, the response is 422, the fake model records no call, the daily cap is unchanged, and no sandbox was opened. The same holds for contribution bodies with a disallowed type or a non-null `media_path` (400). (`prop_invalid_body_rejected_first`)

**Validates: Requirements 7.1, 7.2, 9.2, 5.5, 16.3**

### Property 9: Product logic uses the demo clock only

For any aware datetime set through `POST /api/clock` and any wall clock value, `GET /api/clock` returns the set instant, the `now` passed to `start_checkin` and to `add_contribution` equals the sandbox clock, and a note whose `unlock_at` equals the clock is eligible while one a second later is not. Changing the injected wall clock changes none of these. (`prop_demo_clock_is_now`)

**Validates: Requirements 12.1, 12.2, 12.3, 20.1, 20.2**

### Property 10: Revealed words are returned verbatim and polls are stable

For any seeded pool and any strong decision from the fake model, the polled `RevealPayload.text`, `sender_name`, `type`, and `caption` equal the stored contribution's, `written_at` is absent from the JSON, and repeated polls return equal bodies. `media_url`, when present, equals `/media/` plus the basename of the stored path. (`prop_reveal_verbatim_and_stable`)

**Validates: Requirements 8.4, 8.5, 8.6, 20.4, 21.2, 21.3**

### Property 11: Concurrent requests never deadlock and never share a store

For any set of concurrent requests (same session or different sessions, any mix of endpoints, a fake model that waits), all requests complete within a bounded time, none uses a repository after its `with` block ended, and requests for different sessions overlap in time. (`prop_concurrent_requests_complete`)

**Validates: Requirements 19.1, 19.2, 19.3, 19.5, 7.9**

### Property 12: Results registry is bounded and ordered

For any sequence of registrations for one session, the registry holds at most `max_results_per_session` entries, the newest entries are kept, an evicted id returns 404, and a running task is never garbage-collected before it finishes. (`prop_registry_bounded`)

**Validates: Requirements 8.8, 8.9, 7.7**

### Property 13: A missing direction is always the typed resting error

For any check-in request and any intent-stage failure that makes `CheckinStart.direction` `None` (an `AppError` with any `MODEL_*` code, a timeout, an unknown chip, an unknown recipient), `POST /api/checkins` returns a non-2xx response whose body parses as `ErrorPayload` with `message` equal to `RESTING_MESSAGE` and the status from the table for its code. The body has no `result_id`, no `direction`, and no `NonePayload` field. The registry is unchanged, no nudge row exists, and no later poll can obtain a result for that request. If the finished result is not an `ErrorPayload`, the response is the `checkin_direction_missing` error and never a success. (`prop_direction_none_is_typed_error`)

**Validates: Requirements 7.6, 7.8, 16.7**

### Property 14: Every check-in outcome is held for the minimum dwell

For any `min_dwell_s >= 0`, any inner duration `d >= 0` on a fake ticker, and any result kind (reveal, empty-pool `none`, model-evaluated `none`, `ErrorPayload`), `with_dwell` finishes at fake time `t0 + max(d, min_dwell_s)`, calls the fake sleeper at most once with exactly `min_dwell_s - d` and only when that value is positive, returns the same result object, and never calls real `time` or `asyncio.sleep`. For two results with `d1, d2 <= min_dwell_s`, the finish times are equal whatever their kinds, so an empty-pool `none` and a model-evaluated `none` cannot be told apart by completion time. Over HTTP with a gated fake sleeper, a poll returns `pending` until the sleeper is released and `ready` afterwards, for every outcome kind. (`prop_min_dwell_uniform`)

**Validates: Requirements 8.3, 8.4, 17.2, 20.2**

### Property 15: Nudge rows are written only by an eligible `POST /api/nudges`

For any sequence of check-ins with any outcomes, polls, and nudge requests, the number of nudge rows in the sandbox (read through C4 in the test, not through the API) equals the number of distinct result ids for which a nudge request was accepted, each counted once. Check-in starts, polls, and the dwell wrapper add no row. A request for a pending, reveal, error, unknown, or foreign result, or one with `nudge_eligible` false, adds no row and returns the same 400 body. A repeated accepted request returns the same `nudge_id`. (`prop_nudge_written_only_by_post`)

**Validates: Requirements 11.2, 11.3, 11.4, 11.5**

### Property 16: `Decision.reason` never appears in a response or a log

For any outcome (strong match, `none`, error) and any reason text `R` that the fake fit model places in `Decision.reason` (generated as `FIXTURE-REASON-` plus a unique hex token, optionally with braces, newlines, and note-like delimiters), no response body, header, or error body from any endpoint contains `R`, and no captured log record (formatted message, arguments, `exc_text`, and extra fields) contains `R`. No C12 response model defines a field named `reason`, and no C12 source module accesses an attribute named `reason`. (`prop_decision_reason_not_exposed`)

**Validates: Requirements 16.6, 21.1, 21.3**

## Error Handling

### Missing or invalid session
**Condition**: no header, a malformed id, or an id with no sandbox.
**Response**: 400 or 404 `ErrorPayload`; no store access; no limiter state for unknown ids.
**Recovery**: the frontend calls `POST /api/session` and keeps the new id.

### Rate limit or daily cap
**Condition**: window full, or the day's unit budget would be exceeded.
**Response**: 429 (with `Retry-After`) or 503 `ErrorPayload`; the handler does not run.
**Recovery**: the frontend shows the resting message. The window slides. The cap resets when the UTC date changes.

### Intent stage failure (direction `None`)
**Condition**: C11 could not produce a direction (model error, unknown chip, unknown recipient).
**Response**: the resting `ErrorPayload` from the finished C11 task, with the status from the table (Invariant I-1). The result is not registered, no result id is issued, and the response is never a `NonePayload` or a scene. If the finished result is not an `ErrorPayload`, C12 raises `AppError(C12, "checkin_direction_missing")` and answers with that typed error.
**Recovery**: the frontend shows the resting message, never a default scene and never the `none` screen.

### Failed check-in result (after the direction)
**Condition**: C11 resolved the task to an `ErrorPayload`.
**Response**: a 200 poll with `status="ready"` and that `ErrorPayload`.
**Recovery**: same as above.

### Dwell interrupted by a reset
**Condition**: `POST /api/sandbox/reset` runs while a dwell-wrapped result is pending.
**Response**: the wrapper and its inner task are cancelled and the registry entries of that session are removed; a later poll returns the 404 `ErrorPayload` for an unknown id.
**Recovery**: the frontend starts a new check-in.

### Enrichment failure
**Condition**: C7 or C4 raises while storing the index card (model error, sandbox reset, expired sandbox).
**Response**: none to the client; a typed error is logged (component, step, code, retryable). The contribution stays `reveal_safe=False` and is never revealed.
**Recovery**: the sender can add the note again.

### Media rejection
**Condition**: the name fails the allow-list, the extension is not allowed, the file is missing, a symlink, or outside the directory.
**Response**: one identical 404 `ErrorPayload`.

### Oversized body
**Condition**: `Content-Length` above `max_body_bytes`, or a streamed body that crosses it.
**Response**: 413 `ErrorPayload`; the handler does not run.

### Unexpected exception
**Condition**: any non-`AppError` exception in a handler.
**Response**: 500 `ErrorPayload(VALIDATION_ERROR, retryable=False)`; the log line holds the exception type name only.
**Recovery**: fix the bug found through the log line.

### Startup configuration problem
**Condition**: `deps` invalid, or `media_dir` or `frontend_dir` missing.
**Response**: `create_app` raises `AppError(C12, step=validate_*)`; the process does not start.

## Testing Strategy

### Unit tests (`backend/tests/unit/test_c12_api.py`)

A FastAPI `TestClient(app, raise_server_exceptions=False)` suite over a real C4 sandbox built with `build_seed_db` from C1 fixtures, a `FakeClient` (scripted per task name, no network), a `FakeSenderFlow`, a controllable `wall_clock`, `ticker`, and `sleeper` (a fake sleeper that advances the fake ticker, or that waits on an event the test releases, so no test sleeps in real time), and a temporary media directory and frontend directory. Every text starts with `FIXTURE:`.

Named invariant tests:

| Test | Invariant |
|---|---|
| `test_no_count_fields_in_api_responses` | Schema scan of `app.openapi()` component schemas for count-like property names, plus a runtime scan of the JSON of every endpoint response for pools of 0, 1, and many notes. |
| `test_rate_limit_returns_demo_resting` | The request after the limit gets 429 with the resting `ErrorPayload`, a `Retry-After` header, and no crash. |
| `test_empty_checkin_rejected` | Blank, whitespace, both-set, and neither-set bodies return 422, no model call. |
| `test_media_blocks_path_traversal` | `..`, `%2e%2e`, `%2f`, backslash, absolute, drive-letter, NUL, and ADS names return 404 and never serve a sentinel file outside the directory. |

Additional named invariant tests:

| Test | Invariant |
|---|---|
| `test_checkin_direction_none_returns_typed_error` | Intent failure returns the resting `ErrorPayload` with the table status, issues no result id, registers nothing, and is never a `none` or a scene. |
| `test_dwell_applied_to_none_reveal_and_error` | With a fake ticker and gated fake sleeper, empty-pool `none`, model-evaluated `none`, reveal, and error results all stay `pending` until the sleeper is released. |
| `test_nudge_created_only_by_post` | A `none` with `nudge_eligible` and any number of polls leave zero nudge rows. One accepted `POST /api/nudges` leaves one row, read through C4. |
| `test_decision_reason_not_in_responses_or_logs` | A reason sentinel returned by the fake fit model appears in no response body or header and in no record captured with `caplog` (message, args, `exc_text`, extras). |
| `test_no_reason_field_in_api_schemas` | No schema in `app.openapi()` has a property named `reason`. |

Other cases: `test_daily_cap_returns_demo_resting`, `test_daily_cap_resets_next_day`, `test_session_create_and_state`, `test_missing_session_header`, `test_malformed_session_header`, `test_unknown_session_404`, `test_checkin_text_returns_direction_and_poll_ready`, `test_checkin_chip_skips_intent_model`, `test_checkin_direction_none_returns_error`, `test_poll_unknown_result_404`, `test_poll_pending_until_dwell_elapsed`, `test_poll_rewrites_media_url`, `test_contribution_stored_fail_closed_then_enriched`, `test_contribution_enrichment_failure_stays_hidden`, `test_contribution_rejects_photo_type_and_media_path`, `test_interview_next_delegates_to_port`, `test_daily_prompt_delegates_to_port`, `test_nudge_idempotent_and_generic_text`, `test_nudge_rejects_ineligible_result`, `test_clock_get_set_roundtrip`, `test_clock_rejects_naive_datetime`, `test_reset_restores_seed_and_drops_results`, `test_c12_sandbox_isolation_via_api`, `test_unknown_api_path_json_404`, `test_wrong_method_json_405`, `test_static_frontend_served`, `test_oversized_body_413`, `test_api_responses_no_store`, `test_create_app_validation` (one case per `validate_*` step), `test_concurrent_same_session_no_deadlock`, and `test_module_surface_and_imports` (AST scan: public names, no `os.environ`, no `datetime.now`, `time.*`, or `asyncio.sleep` call outside `main.py`, no attribute access named `reason`, no C13 or C14 import, no provider SDK import, no bare `except`).

### Adversarial tests (`backend/tests/adversarial/test_c12_api_adversarial.py`)

1. Check-in text with instructions, braces, and a note-like delimiter reaches C11 unchanged and no error body echoes it.
2. Request with a 422-causing body that contains private-looking text: the 422 body contains none of it.
3. A fake model raising `RuntimeError("FIXTURE: secret note text")`: no response body and no log record contains the message.
4. A result id from session A used with session B's header returns the same 404 body as an unknown id.
5. Session id strings with path separators, NUL, uppercase hex, and 33 characters never reach the file system.
6. Flooding one session does not change another session's limit.
7. A symlink inside the media directory pointing outside it returns 404 (skipped with a clear reason if the platform cannot create symlinks).
8. Nudge attempts on a pending result, a `reveal` result, a foreign sender, and an unknown result id all return the same 400 body.
9. A fake fit model returns `Decision.reason` values containing instructions, braces, newlines, and note-like delimiters, for strong, none, and error outcomes: no response and no captured log record contains them.

### Property tests (`backend/tests/property/test_c12_api.py`)

Hypothesis, at least 100 examples each, with a `# Feature: c12-api-layer, Property {n}: {title}` comment. Pure targets (`SlidingWindowLimiter`, `DailyCallCap`, `resolve_media_path`, the status table, `ResultRegistry`, `with_dwell`) are called directly. HTTP-level properties build the app once per test module and create a fresh session per example. Tests that need a running loop use `asyncio.run` inside the test body.

### Integration dry run (`backend/tests/integration/test_c12_api_dry_run.py`)

The full stack with the real C4, C11, C8, C10, C6, C7, and C2, a fake C5 client, and a fake C13 port: create a session, read state, run a strong-match check-in and poll to ready, run a none check-in and nudge it, add a contribution and wait for enrichment, advance the clock, reset, and confirm the seed state returns.

### Layout

```text
backend/tests/c12_helpers.py
backend/tests/unit/test_c12_api.py
backend/tests/adversarial/test_c12_api_adversarial.py
backend/tests/property/test_c12_api.py
backend/tests/integration/test_c12_api_dry_run.py
```

File names contain `c12` so `python scripts/verify.py --component c12` (`pytest -k c12`) selects them.

## Performance Considerations

The limiter and cap are in-memory O(1) per request (the limiter prunes its own deque). The per-session lock serializes requests of one session only for the time the sandbox is open, which includes the intent model call on a text check-in (about one model round trip). Different sessions run in parallel. The poll endpoint does no I/O. The dwell costs one sleeping task per pending check-in, holds no lock and no sandbox, and adds at most `min_dwell_s` of latency to a result that the model finished sooner. Media files are streamed by `FileResponse`.

## Security Considerations

- **No authentication, by design.** The session id is an unguessable capability (128 bits from `new_session_id`), so each visitor reaches only their own sandbox. Result ids are 128-bit random and bound to the session.
- **Path traversal.** The media route takes one path segment, applies an allow-list pattern and extension list, rejects symlinks, and checks the resolved parent. `session_id` goes through `validate_session_id` before any path is built.
- **Information leakage.** One error envelope, fixed message, no echo of input, no stack traces, no limiter counters in headers, no docs or OpenAPI endpoint.
- **Spend and abuse.** Per-session rate limit, global daily unit cap, request body limit, fixed contribution types, no uploads. Session creation is not limited, so a client can create many sandboxes. The TTL cleanup at creation bounds disk use over time, but a flood within one TTL is not stopped (VERIFY 5).
- **Secrets.** C12 never reads `MODEL_API_KEY`. `main.py` passes the `ModelConfig` to C5, and C3 registers the key for redaction.
- **Logs.** Only component, step, code, retryable, and exception type names. No session id, no check-in text, no note text, and never `Decision.reason`.
- **Same-origin.** No CORS middleware. In development, the Vite dev server proxies `/api` and `/media`.

## Dependencies

- Upstream: C1 contracts, C3 (`config`, `clock`, `devlog`, `error_helpers`), C4 (`SandboxManager`, `SandboxRepository`, `new_session_id`, `validate_session_id`), C5 (`ModelClient` protocol; `create_model_client` in `main.py` only), C7 (`write_index_card`), C11 (`start_checkin`, `PipelineResources`).
- Injected at start-up: C13 `SenderFlow` implementation, C14 data (seed database, chips, scene manifest), C8 and C10 prompt loaders.
- Downstream: C15 to C17 (HTTP), C18 (builds the app in tests).
- Libraries: `fastapi`, `starlette`, `uvicorn` (entry point only), `httpx` (TestClient). `fastapi` and `httpx` are installed in the environment; adding `uvicorn` and any missing dev dependency to `pyproject.toml` is a VERIFY item for the user, since C12 may not edit it.
- Build prerequisite: C13 and C14 do not exist yet. C12's tests need neither (they use a fake `SenderFlow` and fixture data). `build_dependencies` in `main.py` needs both, so the builder must stop and ask at that task if they are still missing (VERIFY 1).

## Decisions (VERIFY items)

| # | Item | Handling |
|---|---|---|
| 1 | C13 (`SenderFlow` signature) and C14 (seed database, chips, manifest loaders) are not built. | C12 defines the port and builds against fakes. Wiring them in `main.build_dependencies` waits for C13 and C14. If they are missing at that task, the builder stops and asks. The builder reports the port signature as an assumption. |
| 2 | Nudge prompt is generic (`NUDGE_PROMPT`), not topic-level as blueprint 7.5 describes, because C11 returns only the `CheckinResult` and not the `IntentCard.topic_label`. | Needs a user decision: keep generic, or extend C11 later to expose the topic label (a C11 change outside this spec). |
| 3 | `media_url` is rewritten to `/media/<basename>`, and `/media/` serves by file name without a per-reveal grant. A visitor who knows a seed file name (it is in the public `seed.json`) can fetch an unrevealed audio file. | Needs a user decision: accept for a fictional demo, or add per-reveal media grants in a follow-up. |
| 4 | Contribution types limited to `note`, `memory`, `event_note` with `media_path=None`. | Confirm. Photo and voice creation need an upload design first. |
| 5 | Session creation is not rate limited; expired-sandbox cleanup at creation is logged and non-fatal. | Confirm, or add a global sandbox cap. |
| 6 | Timing gap between an empty-pool `none` and a model-evaluated `none` (carried from C11 VERIFY 6). | Resolved. C12 enforces a minimum dwell on every check-in outcome through `with_dwell`, with injected `ticker` and `sleeper`, and does not defer it to C16 (Invariant I-3, Property 14). The remaining condition is the dwell value (VERIFY 10). |
| 7 | `LimitConfig.demo_mode` is not read by C12. Limits are always enforced. | Confirm. |
| 8 | `pyproject.toml` has no `uvicorn` entry and the harness import-linter contract is commented out. | Reported, not edited. If a C12 import-linter contract is added later, it must allow C4, C7, C11, and C5 (protocol) imports. |
| 9 | Production values (window 60 s, body limit 16 KiB, 16 results per session) and the layout constants in `main.py` (`seed/seed.json`, `assets/audio`, `frontend/dist`, `backend/app/prompts`) are assumptions. | Confirm or adjust. |
| 10 | The dwell hides the gap only when the model-evaluated path finishes within `min_dwell_s`. A slower result is distinguishable by its lateness. The production value must be at least the C5 per-call timeout, and the config field that carries that timeout is assumed. | Confirm the value and the C3 field name. The cost is that every check-in waits at least the timeout. |
| 11 | C12 relies on C11 and C6 setting `nudge_eligible` identically for empty-pool and model-evaluated `none` results. | Confirm with C11. If they differ, poll bodies differ and Property 2 fails. |
