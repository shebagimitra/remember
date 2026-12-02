# Design Document: C11 Pipeline Orchestrator

## Overview

C11 is the async coordinator of one recipient check-in. It lives in `backend/app/harness/pipeline.py` and exposes one public coroutine, `start_checkin(request, now, store, client, resources, checkin_id)`. It runs C2 (eligibility) concurrently with C8 (intent and scene direction), or skips C8 and uses the fixed `ChipDefinition.preset_intent` on the chip path. It then runs C9 (filter), C10 (fit decision), and C6 (trust layer) in a background task. The caller gets a `CheckinStart` with two fields: an immediate `RevealDirection` (the scene to start loading) and an `asyncio.Task` that resolves to exactly one `CheckinResult`.

C11 is glue, not judgment. It makes no model call itself (C8 and C10 do, through the injected C5 `ModelClient`), reads no clock (`now` is a parameter from the demo clock), reads no environment variable, and touches no file. Every `CheckinResult` it returns is built by C6, so the verbatim-words, shortlist-membership, and resting-message rules are enforced in one place. C11 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and its siblings C8 and C10: module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C11"`, argument validation before any work, `AppError` with component and step, and no bare `except`. Tier: MEDIUM. Rigor: STANDARD. Consumers: C12 (HTTP layer) and C18 (eval harness).

The build guide section is `docs/build_guide.md` C11 (blueprint sections 6.3, 7.1, 12.4, 12.5). Contracts used (all existing C1 models): `CheckinRequest`, `CheckinResult`, `RevealDirection`, `IntentAndDirection`, `IntentCard`, `ChipDefinition`, `SceneManifest`, `Person`, `Contribution`, `EventContext`, `CandidateShortlist`, `Decision`, `ErrorPayload`, `error_payload_from`, `AppError`, and the enums in `backend/app/contracts/vocab.py`.

### Hard rules and how C11 keeps them

| Hard rule | How C11 keeps it |
|---|---|
| 1. Verbatim human words only | C11 never builds or edits text. `RevealPayload.text` comes from C6, which copies it from the `Contribution` loaded by C4. |
| 2. No count or existence leakage | No count, pool size, or "empty" flag crosses C11's public surface. Logs carry only component, step, and code. Residual timing risk is recorded as VERIFY 6. |
| 3. No AI impersonation | C11 writes no sender-voiced text. It only routes. |
| 4. Model proposes, code verifies | C8 and C10 return proposals. C6 checks `contribution_id` against `allowed_ids`. C11 never inspects an id. |
| 5. Fail loudly | Every failure becomes an `ErrorPayload` through C6. C11 has no code path that builds a `NonePayload` except by calling C6 with a valid `none` or empty-shortlist decision. |
| 6. Private context stays private | C11 passes C10 only the C9 shortlist. Only `reveal_safe` notes that passed C2 reach C9. C11 never copies `index_card`, check-in text, or `message_dev` into a result. |

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Shape of the output | `start_checkin` is `async`, returns `CheckinStart(direction, result)` once C8 and C2 have both finished, and starts C9 to C6 as an `asyncio.Task` | Return the direction before eligibility finishes | The direction cannot exist before C8 returns. Waiting for C2 as well costs nothing, because C2 finishes while C8 waits on the network. It also means every store read is complete before `start_checkin` returns (next row). |
| Store lifetime | All reads from the C4 store (`list_people`, `list_contributions_for_recipient`) happen before `start_checkin` returns. The background task touches no store. | Let the background task read the store | `SandboxManager.open` closes the connection when its `with` block ends. A task that outlives the request would hit a closed repository. |
| How "parallel" is achieved | Create the intent task first, then the eligibility task, then `await asyncio.gather` on both. C2 and the store read are synchronous, so the eligibility task runs on the event loop while the intent task is suspended in the model call. | `asyncio.to_thread` for eligibility | `SandboxRepository` holds a `sqlite3` connection that is thread-bound. A thread hop would break it. Overlapping with the model's network wait is the only gain that matters. |
| Failure of the intent stage | `CheckinStart.direction` is `None` and `result` resolves to an `ErrorPayload` | Raise from `start_checkin`; or invent a default scene | A default scene breaks hard rule 5. Raising would make "all exceptions convert to `ErrorPayload`" untrue. `None` is explicit. C12 returns the typed error response when it gets it (VERIFY 2, decided). |
| Error construction | One private `_trust` helper calls C6 `verify_and_build_result` for every outcome, including errors | Call `error_payload_from` directly | One choke point: every `CheckinResult` is built by C6. For an error before any intent exists, C11 passes a private, never-shown `_ERROR_INTENT` (VERIFY 5). |
| Crisis handling | When `intent.crisis_flag` is `True`, C11 skips C9 and C10, ignores the eligibility outcome, and calls C6 with `decision=None`, an empty shortlist, `error=None` | Run the pipeline and let C6 override | C9 and C10 raise on a crisis intent (their validation). Crisis must not depend on a database read succeeding. |
| Unexpected exceptions | A guarded stage catches `Exception`, logs the type name only, and re-raises as `AppError(component="C11", code=VALIDATION_ERROR, retryable=False)` chained with `from exc` | Let it escape the task | An escaped exception leaves the poll pending forever and breaks invariant 4. `CancelledError` is not an `Exception` and is never caught. C1 has no internal-error code (VERIFY 4). |
| Nudges | C11 calls C6 with `nudge_sender_id=None` and `nudge_id=checkin_id`, so C6 returns no `NudgeRecord`. C11 persists nothing. | Resolve the nudge sender and write to C4 | The nudge is created by `POST /api/nudges` in C12 using `NonePayload.nudge_eligible` (blueprint 12.4). A write in a background task also conflicts with the store lifetime rule. (VERIFY 3) |
| Event filter | `EventContext(event_id=None, sender_filter_id=request.person_filter_id)` | Map `IntentCard.event` to an event id | `IntentCard.event` is free text, and routing must use enums, not free text (harness rule). The filter also has to run in parallel with C8, so it cannot depend on C8 output. (VERIFY 3) |
| Prompts, manifest, chips | Supplied by the caller in a frozen `PipelineResources` | Load files inside C11 | "No default paths." C12 loads them at start-up with `load_intent_prompt` and `load_fit_prompt`. |
| Store type | A `CheckinStore` `Protocol` declared in `pipeline.py` | Import `SandboxRepository` | Keeps import isolation (no `backend.app.db` import) and lets tests pass a fake that records call order. `SandboxRepository` satisfies it structurally. |

## Architecture

```mermaid
graph TD
    C12[C12 API / C18 eval] -->|request, now, store, client, resources, checkin_id| SC[start_checkin]
    SC --> VA[validate_* arguments]
    VA -->|invalid| ERRV[raise AppError C11]
    VA --> LP[load people, resolve recipient]
    LP -->|fails| FAIL1[CheckinStart direction None, error result]
    LP --> FORK{request.chip_id?}
    FORK -->|text| T1[intent task: C8 read_intent]
    FORK -->|chip| T1C[intent task: resolve chip preset, no model call]
    LP --> T2[eligibility task: store read + C2 eligible]
    T1 --> JOIN[gather both, guarded]
    T1C --> JOIN
    T2 --> JOIN
    JOIN --> DIR[direction = intent.direction, or None on intent failure]
    JOIN --> BG[create_task: finish]
    DIR --> OUT[return CheckinStart]
    BG --> CR{intent failed?}
    CR -->|yes| E1[C6 error path]
    CR -->|no| CF{crisis_flag?}
    CF -->|yes| CRISIS[C6 crisis path, empty shortlist]
    CF -->|no| EL{eligibility failed?}
    EL -->|yes| E1
    EL -->|no| C9[C9 build_shortlist]
    C9 --> C10[C10 decide_fit]
    C10 --> C6[C6 verify_and_build_result]
    C9 -->|AppError| E1
    C10 -->|AppError| E1
    C6 -->|AppError| E1
    C6 --> RES[CheckinResult]
    E1 --> RES
    CRISIS --> RES
```

### Sequence: text check-in with a strong match

```mermaid
sequenceDiagram
    participant C12 as C12 / C18
    participant P as start_checkin
    participant S as CheckinStore (C4)
    participant C8 as C8 read_intent
    participant C2 as C2 eligible
    participant M as ModelClient (C5)
    participant BG as background task
    participant C9 as C9
    participant C10 as C10
    participant C6 as C6
    C12->>P: request, now, store, client, resources, checkin_id
    P->>P: validate arguments
    P->>S: list_people()
    P->>C8: create_task(read_intent)
    P->>C2: create_task(eligibility step)
    C8->>M: generate(task=intent_direction)
    Note over C8,M: model call in flight
    C2->>S: list_contributions_for_recipient(recipient_id)
    C2->>C2: eligible(pool, recipient_id, now, event_context)
    M-->>C8: IntentAndDirection
    P->>BG: create_task(finish)
    P-->>C12: CheckinStart(direction, result task)
    BG->>C9: build_shortlist(eligible_list, intent)
    BG->>C10: decide_fit(text, intent, shortlist, client, fit_prompt)
    C10->>M: generate(task=fit_decide)
    M-->>C10: Decision
    BG->>C6: verify_and_build_result(decision, shortlist, intent, people_map, None, ...)
    C6-->>BG: RevealPayload
    Note over C12,BG: C12 stores the task and serves it on GET /api/checkins/{id}
```

### Sequence: chip path

```mermaid
sequenceDiagram
    participant C12 as C12
    participant P as start_checkin
    participant C2 as C2 eligible
    participant BG as background task
    participant M as ModelClient (C5)
    C12->>P: request(chip_id), now, store, client, resources, checkin_id
    P->>P: find chip in resources.chips, use chip.preset_intent
    P->>C2: eligibility task (store read + eligible)
    P-->>C12: CheckinStart(direction = preset_intent.direction, result task)
    Note over P,M: no intent_direction call is made
    BG->>M: generate(task=fit_decide) via C10
```

### Sequence: crisis short-circuit

```mermaid
sequenceDiagram
    participant P as start_checkin
    participant C8 as C8 read_intent
    participant BG as background task
    participant C6 as C6
    P->>C8: read_intent
    C8-->>P: IntentAndDirection(crisis_flag=True)
    P->>BG: create_task(finish)
    P-->>P: return CheckinStart(direction, result task)
    BG->>C6: verify_and_build_result(None, empty shortlist, intent, ..., error=None)
    C6-->>BG: CrisisPayload
    Note over BG: C9, C10, and any second model call are never reached
```

Boundaries enforced by tooling: `pipeline.py` imports the standard library (`asyncio`, `dataclasses`, `inspect`, `typing`), `backend.app.contracts`, the C3 helpers (`backend.app.clock.require_aware_now`, `backend.app.devlog`), the public functions of the harness siblings it orchestrates (`eligibility.eligible`, `intent.read_intent`, `filter.build_shortlist`, `fit.decide_fit`, `trust.verify_and_build_result`), and the `ModelClient` protocol from `backend.app.models.adapter` (the same documented exception C7, C8, and C10 use). It imports no `backend.app.db` module and no provider SDK. The harness independence contract in `pyproject.toml` is commented out and does not list `pipeline`, so C11 importing its siblings is allowed. If that contract is enabled later, `pipeline` must stay outside its module list (VERIFY 8).

## Components and Interfaces

### `PipelineResources` (public, frozen dataclass)

```python
@dataclass(frozen=True)
class PipelineResources:
    manifest: SceneManifest          # for C8 verification and prompt menu
    chips: tuple[ChipDefinition, ...]  # the fixed chip set
    intent_prompt: str               # text of prompts/intent_direction.txt
    fit_prompt: str                  # text of prompts/fit_decide.txt
```

Built once at start-up by C12 (`load_intent_prompt`, `load_fit_prompt`, scene manifest, chip list). C11 reads no file.

### `CheckinStore` (public Protocol)

```python
class CheckinStore(Protocol):
    def list_people(self) -> list[Person]: ...
    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]: ...
```

`SandboxRepository` (C4) satisfies it. The two methods are the only store calls C11 makes. Both are synchronous.

### `CheckinStart` (public, frozen dataclass)

```python
@dataclass(frozen=True)
class CheckinStart:
    direction: RevealDirection | None   # None only when the intent stage failed
    result: asyncio.Task[CheckinResult] # always resolves to a CheckinResult, never raises
```

`direction is None` if and only if the intent stage (chip lookup or C8) failed. In that case `result` resolves to an `ErrorPayload`. The caller must keep a reference to `result` (the event loop holds only a weak reference to a task).

### `start_checkin` (public)

```python
async def start_checkin(
    request: CheckinRequest,
    now: datetime,
    store: CheckinStore,
    client: ModelClient,
    resources: PipelineResources,
    checkin_id: str,
) -> CheckinStart: ...
```

**Responsibilities**

1. Validate all six arguments before any store read or model call.
2. Read the people list and confirm the recipient exists.
3. Start the intent task (C8, or the chip preset) and the eligibility task, in that order, and wait for both.
4. Return the direction and start the background task `finish`.

### Internal helpers (module-private)

```python
def _error(step: str, code: ErrorCode, message_dev: str) -> AppError: ...
async def _guard(step: str, work: Awaitable[T]) -> _Attempt[T]: ...
def _resolve_chip(chip_id: str, resources: PipelineResources) -> IntentAndDirection: ...
async def _intent_stage(request, people, resources, client) -> IntentAndDirection: ...
async def _eligibility_stage(request, now, store) -> list[Contribution]: ...
async def _finish(request, intent_attempt, eligible_attempt, people_map, client, resources, checkin_id) -> CheckinResult: ...
def _trust(decision, shortlist, intent, people_map, error, recipient_id, checkin_id) -> CheckinResult: ...
```

- `_error` builds an `AppError` with `component="C11"`, `retryable=False`, and a fixed `message_dev` that never contains check-in text, note text, ids, or counts.
- `_guard` awaits one stage and returns an `_Attempt` holding either the value or an `AppError`. An `AppError` raised by a stage passes through unchanged (its component stays C2, C5, C8, and so on). Any other `Exception` becomes `AppError(component="C11", step=<step>, code=VALIDATION_ERROR, retryable=False)` chained with `from exc`, and the message names only the exception type. Every captured error is logged once with `log_app_error` (component, step, code, retryable, fixed message). `CancelledError` and other `BaseException` types are not caught.
- `_resolve_chip` returns the `preset_intent` of the chip whose `id` equals `request.chip_id`. No match raises `AppError(step="resolve_chip", code=VALIDATION_ERROR)`. Two chips with one id also raise (ambiguous).
- `_intent_stage` returns `_resolve_chip(...)` when `request.chip_id` is set, otherwise `await read_intent(request.text, people, resources.manifest, client, resources.intent_prompt)`. For a chip it makes no client call and returns the preset unchanged.
- `_eligibility_stage` calls `store.list_contributions_for_recipient(request.recipient_id)` and returns `eligible(pool, request.recipient_id, now, EventContext(event_id=None, sender_filter_id=request.person_filter_id))`.
- `_trust` calls `verify_and_build_result(decision, shortlist, intent, people_map, error, recipient_id=recipient_id, nudge_sender_id=None, nudge_id=checkin_id)` and returns the first element of the tuple. If the call itself raises `AppError`, `_trust` calls it again with `decision=None` and that error, so the result is an `ErrorPayload`. If the retry raises too, `_finish`'s outer guard converts it with `error_payload_from`.

## Data Models

C11 adds no C1 contracts. It adds two frozen dataclasses (`PipelineResources`, `CheckinStart`) that hold non-JSON values (a task, a manifest), so they are deliberately not `ContractModel`s and must never be reachable from an API model.

```python
COMPONENT: Final[str] = "C11"
_INTENT_STEP: Final[str] = "intent_stage"
_ELIGIBILITY_STEP: Final[str] = "eligibility_stage"
_EMPTY_SHORTLIST: Final[CandidateShortlist] = CandidateShortlist(candidates=[], allowed_ids=frozenset())
_ERROR_INTENT: Final[IntentCard] = IntentCard(
    feeling=[], event=None, tone_wanted=[], person_mentioned=None, person_requested=None,
    preference=IntentPreference.NONE, crisis_flag=False, topic_label="pipeline error",
)
```

`_ERROR_INTENT` exists only because C6 requires an `IntentCard` argument on every call. It is used only when `error` is not `None` and no real intent exists. C6 then returns an `ErrorPayload` and never reads the card (crisis is `False`, and the error branch comes before any routing). It is never logged or returned.

The public surface, set by `__all__`: `start_checkin`, `PipelineResources`, `CheckinStart`, `CheckinStore`, `COMPONENT`. Everything else is underscore-prefixed.

### Validation table (all run in this order, before any store read or model call)

| Argument | Check | Step | Code |
|---|---|---|---|
| `request` | `isinstance(CheckinRequest)` | `validate_request` | `VALIDATION_ERROR` |
| `now` | timezone-aware `datetime` (via C3 `require_aware_now`, component `C11`) | `validate_now` | `VALIDATION_ERROR` |
| `store` | has callable `list_people` and `list_contributions_for_recipient` | `validate_store` | `VALIDATION_ERROR` |
| `client` | awaitable `generate` method (`inspect.iscoroutinefunction`) | `validate_client` | `VALIDATION_ERROR` |
| `resources` | `isinstance(PipelineResources)`, manifest is a `SceneManifest`, chips are `ChipDefinition`, both prompts non-blank `str` | `validate_resources` | `VALIDATION_ERROR` |
| `checkin_id` | non-empty `str` | `validate_checkin_id` | `VALIDATION_ERROR` |

These raise before anything starts, as C2 does. Everything after validation is converted to a result instead of raised.

### Stage failure table

| Stage | Possible error | Result |
|---|---|---|
| Load people | store error (C4), recipient not in people (`resolve_recipient`, `VALIDATION_ERROR`) | `direction=None`, `ErrorPayload` |
| Intent | chip not found (`resolve_chip`), any C8 or C5 `AppError`, unexpected exception | `direction=None`, `ErrorPayload` (C6 error path) |
| Eligibility | store error, C2 `AppError`, unexpected exception | `direction` set, `ErrorPayload` (unless the intent is a crisis, then `CrisisPayload`) |
| Shortlist | C9 `AppError` | `ErrorPayload` |
| Fit | C10 or C5 `AppError` (timeout, rate limit, provider, invalid output) | `ErrorPayload` |
| Trust | C6 `AppError` (for example `TRUST_VIOLATION` on a spoofed id) | `ErrorPayload` |

## Algorithmic Pseudocode

### Main workflow

```pascal
ALGORITHM start_checkin(request, now, store, client, resources, checkin_id)
INPUT: validated-on-entry arguments (see validation table)
OUTPUT: CheckinStart(direction, result_task)

BEGIN
  validate_request, validate_now, validate_store, validate_client,
  validate_resources, validate_checkin_id                      // raise AppError(C11) on failure

  people_attempt <- guard("load_people", list_people(store))
  IF people_attempt failed OR recipient_id NOT IN ids(people_attempt.value) THEN
    RETURN failed_start(error)                                 // direction = None, C6 error path
  END IF

  intent_task <- create_task(guard("intent_stage", intent_stage(request, people, resources, client)))
  elig_task   <- create_task(guard("eligibility_stage", eligibility_stage(request, now, store)))
  intent_attempt, elig_attempt <- await gather(intent_task, elig_task)

  IF intent_attempt succeeded THEN direction <- intent_attempt.value.direction
  ELSE direction <- None
  END IF

  result_task <- create_task(finish(request, intent_attempt, elig_attempt, people_map,
                                    client, resources, checkin_id))
  RETURN CheckinStart(direction, result_task)
END
```

**Preconditions:** all six arguments are valid; `store` is open for the duration of this call; an event loop is running.

**Postconditions:**
- `direction is None` if and only if the intent attempt failed (or people could not be loaded).
- `result_task` is a running or finished task that never raises.
- No store call happens after this coroutine returns.
- When `request.chip_id` is set, no call with `task="intent_direction"` was made to `client`.
- The intent task was created before the eligibility task, and both were started before either was awaited.

**Loop invariants:** N/A (no loops).

### Background finish

```pascal
ALGORITHM finish(request, intent_attempt, elig_attempt, people_map, client, resources, checkin_id)
OUTPUT: CheckinResult (never raises)

BEGIN
  TRY
    IF intent_attempt failed THEN
      RETURN trust(None, EMPTY_SHORTLIST, ERROR_INTENT, people_map, intent_attempt.error, ...)
    END IF
    intent <- intent_attempt.value.intent

    IF intent.crisis_flag THEN                                  // before anything else
      RETURN trust(None, EMPTY_SHORTLIST, intent, people_map, None, ...)
    END IF

    IF elig_attempt failed THEN
      RETURN trust(None, EMPTY_SHORTLIST, intent, people_map, elig_attempt.error, ...)
    END IF

    short_attempt <- guard("build_shortlist", build_shortlist(elig_attempt.value, intent))
    IF short_attempt failed THEN RETURN trust(None, EMPTY_SHORTLIST, intent, ..., short_attempt.error) END IF

    fit_attempt <- guard("decide_fit", decide_fit(text_of(request), intent, short_attempt.value,
                                                   client, resources.fit_prompt))
    IF fit_attempt failed THEN RETURN trust(None, short_attempt.value, intent, ..., fit_attempt.error) END IF

    RETURN trust(fit_attempt.value, short_attempt.value, intent, people_map, None, ...)
  CATCH Exception AS exc
    RETURN error_payload_from(wrap(exc, "finish"))              // last resort, never a NonePayload
  END TRY
END
```

`text_of(request)` is `request.text` for a typed check-in. A chip check-in has no typed text, and C10 requires a non-blank `checkin_text`, so for a chip C11 passes the chip's `label` instead. The label is fixed and pre-written, not user input (VERIFY 7). `start_checkin` computes this `checkin_text` once and hands it to `finish`.

**Preconditions:** the attempts come from `start_checkin`; `people_map` maps ids to `Person`.

**Postconditions:**
- Returns one of `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`.
- `CrisisPayload` is returned whenever the intent attempt succeeded with `crisis_flag=True`, regardless of the eligibility attempt.
- C9, C10, and the client are not called on the crisis path.
- Any failure in any stage yields an `ErrorPayload`. A `NonePayload` is returned only when C6 got a valid `none` decision (or a `near` decision downgraded by C6).

**Loop invariants:** N/A.

## Key Functions with Formal Specifications

### `start_checkin`

**Preconditions:** see the validation table.
**Postconditions:** as above. Raises only `AppError` with component `C11` and a `validate_*` step, before any store or client call.
**Side effects:** two store reads; one or two `client.generate` calls over its lifetime (zero for intent on the chip path); log lines with component, step, code, and retryable only.

### `_guard`

**Preconditions:** `work` is an awaitable.
**Postconditions:** returns an `_Attempt` with exactly one of `value` or `error`. Never raises an `Exception`. Re-raises `BaseException` that is not an `Exception`.

### `_trust`

**Preconditions:** `intent` is an `IntentCard`; `shortlist` is a `CandidateShortlist`; `people_map` is a `Mapping[str, Person]`.
**Postconditions:** returns a `CheckinResult`. The nudge from C6 is discarded and is always `None` because `nudge_sender_id=None`.

## Example Usage

```python
resources = PipelineResources(
    manifest=manifest, chips=tuple(chips),
    intent_prompt=load_intent_prompt(intent_path), fit_prompt=load_fit_prompt(fit_path),
)

with sandbox_manager.open(session_id, now) as repo:
    start = await start_checkin(request, now, repo, client, resources, checkin_id=result_id)
# The repository is closed here. The task does not need it.

tasks[result_id] = start.result            # C12 keeps the reference
if start.direction is None:
    ...                                    # C12 returns the typed error response
else:
    accepted = CheckinAcceptedResponse(result_id=result_id, direction=start.direction)

# later, on GET /api/checkins/{result_id}
poll = CheckinPollResponse(
    status="ready" if tasks[result_id].done() else "pending",
    result=tasks[result_id].result() if tasks[result_id].done() else None,
)
```

Eval use (C18): `result = await (await start_checkin(...)).result`.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system. Properties are the bridge between the requirements and machine-verifiable guarantees.*

PBT applies because C11 is a deterministic router over a large space of stage outcomes (each of people, intent, eligibility, shortlist, fit, and trust can succeed, return a none, or fail in several ways) with injected fakes for C4 and C5. Tooling checks (headers, lint, import isolation) are not properties.

### Property 1: The result task always resolves to exactly one CheckinResult

For any combination of stage behaviors (valid or failing store, any scripted client reply or `AppError` or non-`AppError` exception, any pool, text or chip request), `await start.result` returns an instance of `RevealPayload`, `NonePayload`, `CrisisPayload`, or `ErrorPayload`, and the task has no exception. (`prop_pipeline_total`)

**Validates: Requirements 5.4, 8.1, 8.2, 8.7**

### Property 2: A failure is never a NonePayload

For any run in which at least one stage raises (any `Exception` type, any `ErrorCode`), the result is an `ErrorPayload` with `message` equal to `RESTING_MESSAGE`, except when the intent succeeded with `crisis_flag=True` (Property 3). The `code` of the payload equals the `code` of the first failing `AppError`. (`prop_failure_never_none`)

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.10**

### Property 3: A crisis never reaches C9 or C10

For any intent with `crisis_flag=True` (from C8 or from a chip preset) and any eligibility outcome (success, empty, or error), the result is the C6 `CrisisPayload`, and `client` recorded no `fit_decide` call, and `build_shortlist` and `decide_fit` were not invoked. (`prop_crisis_short_circuit`)

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

### Property 4: The chip path never calls the intent model

For any chip request, any pool, and any fit behavior, `client` records no call with `task="intent_direction"`, `start.direction` equals `chip.preset_intent.direction`, and the intent passed to C9 and C10 equals `chip.preset_intent.intent`. (`prop_chip_never_calls_intent_model`)

**Validates: Requirements 3.1, 3.2, 3.3, 3.4**

### Property 5: Eligibility overlaps the intent call

For any non-chip request and any valid pool, the store read for contributions happens after the `intent_direction` call has started and before it has returned. A fake client that waits for the store read before replying completes without timing out. (`prop_eligibility_overlaps_intent`)

**Validates: Requirements 4.1, 4.2**

### Property 6: Shortlist and prompt contain only eligible notes

For any pool of contributions (other recipients, locked, `reveal_safe=False`, wrong sender when `person_filter_id` is set), every candidate in the C9 shortlist and every note text in any prompt sent to the client is from the C2-eligible subset of the pool. No private note text or `index_card` content from outside it appears in any call to the client. (`prop_only_eligible_notes_reach_the_model`)

**Validates: Requirements 7.5, 10.6**

### Property 7: Revealed words are verbatim and from the pool

For any `RevealPayload` returned, `text` equals the `text` of exactly one eligible `Contribution` in the pool and `sender_name` equals the name of that contribution's sender. For a spoofed `contribution_id` (outside `allowed_ids`), the result is an `ErrorPayload` with code `TRUST_VIOLATION`. (`prop_reveal_is_verbatim_and_from_pool`)

**Validates: Requirements 7.9, 11.1, 11.2**

### Property 8: None results do not depend on pool contents

For any two pools that both yield a model `none` decision under the same intent, or an empty shortlist under that intent, the returned `NonePayload` values are equal. The payload contains no number and no pool-derived text. (`prop_none_result_is_pool_agnostic`)

**Validates: Requirements 10.1, 10.2**

### Property 9: Time comes only from `now`

For any pool with `unlock_at` values around `now`, and with the system clock patched to a different time, the eligible set used downstream equals the set computed by C2 with the supplied `now`. The unlock boundary (`unlock_at == now`) is included. (`prop_now_is_injected`)

**Validates: Requirements 9.1, 9.2, 9.3**

### Property 10: Invalid arguments fail before any I/O

For any argument of the wrong type or value among the six, `start_checkin` raises `AppError(component="C11", step=<matching validate_*>, code=VALIDATION_ERROR, retryable=False)`, the store records no call, the client records no call, and no task is created. With several invalid arguments, the first in table order is reported. (`prop_invalid_input_rejected_first`)

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9**

### Property 11: Logs and results never carry private content

For any check-in text and note text of at least 8 characters, no log record, no `ErrorPayload`, and no `message_dev` produced by C11 contains the check-in text, a note's text, caption, or index card content, a candidate id, or a count. No `print` output or warning is emitted. (`prop_no_private_content_in_logs_or_errors`)

**Validates: Requirements 10.3, 10.4, 10.5, 10.7**

### Property 12: Determinism

For equal arguments and a client that returns the same replies, two runs return equal `direction` values and equal results, and the arguments are unchanged afterwards. (`prop_pipeline_deterministic`)

**Validates: Requirements 12.1, 12.2**

## Error Handling

### Invalid argument

**Condition**: one of the six arguments fails its validation.
**Response**: `AppError(component="C11", step=<validate_*>, code=VALIDATION_ERROR, retryable=False)` raised from `start_checkin`.
**Recovery**: programmer-error path; C12 supplies well-typed arguments.

### Intent stage failure (C8, C5, or chip lookup)

**Condition**: C8 raises (invalid output, timeout, rate limit, provider error), or the chip id is unknown.
**Response**: `CheckinStart(direction=None, result=<task>)`; the task resolves to `ErrorPayload` built by C6.
**Recovery**: C12 returns the typed error response and the frontend shows the resting message. No default scene and no `none` screen.

### Eligibility or store failure

**Condition**: the store read or C2 raises.
**Response**: the direction is returned; the result resolves to `ErrorPayload`. If the intent is a crisis, the result is `CrisisPayload` instead.
**Recovery**: the recipient can retry; `retryable` follows the originating `AppError`.

### Fit failure (C10 or C5)

**Condition**: `decide_fit` raises (timeout, rate limit, provider error, invalid output).
**Response**: `ErrorPayload` via C6, with `code` and `retryable` of the original error.
**Recovery**: same as above. `MODEL_TIMEOUT` is the "timeout error" case of the dry run.

### Trust violation

**Condition**: C6 raises `TRUST_VIOLATION` (a spoofed or unknown `contribution_id`).
**Response**: `_trust` retries C6 with that error, producing `ErrorPayload(code=TRUST_VIOLATION)`.
**Recovery**: none needed. Nothing is revealed.

### Unexpected exception

**Condition**: a stage raises something that is not an `AppError`.
**Response**: wrapped as `AppError(component="C11", ..., code=VALIDATION_ERROR, retryable=False)`, logged by type name only, and converted to `ErrorPayload`.
**Recovery**: fix the bug found through the log line (component and step).

### Cancellation

**Condition**: the event loop shuts down while the task runs.
**Response**: `CancelledError` propagates. C11 does not catch it.
**Recovery**: the process is stopping; nothing is persisted.

All `message_dev` strings written by C11 are fixed text without check-in text, note text, ids, or counts.

## Testing Strategy

Property-based testing covers the properties above. The named invariant tests and the dry run are example-based.

**Libraries**: `pytest`, `pytest-asyncio` (`asyncio_mode = "auto"`), and `Hypothesis`. Each property test runs at least 100 examples and carries a comment `# Feature: c11-pipeline-orchestrator, Property {n}: {title}`. Tests that need a running loop are `async def` tests; Hypothesis tests drive the loop with `asyncio.run` inside the test body. All synthetic text starts with `FIXTURE:`.

**Fakes**:
- `FakeClient`: `async def generate(self, task, prompt, response_model)` that records `(task, prompt)` and returns or raises a scripted value per task name (`intent_direction`, `fit_decide`). It can wait on an `asyncio.Event` and record event order. No network.
- `FakeStore`: implements `CheckinStore`, records call order into a shared event list, can raise from either method, and can set an `asyncio.Event` on the contributions read.
- Builders: C1 fixture builders (`make_checkin_request`, `make_contribution`, `make_index_card`, `make_person`, `make_chip_definition`, `make_scene_manifest`, `make_intent_and_direction`, `make_decision`, `make_intent_card`) or Hypothesis strategies that yield valid C1 models. No test defines a field C1 does not define.
- Real components: the dry run uses the real C2, C9, C10, C6, and C8 with only C5 and C4 faked, so wiring is tested end to end.

### Layout

```text
backend/tests/c11_helpers.py
backend/tests/unit/test_c11_pipeline.py
backend/tests/adversarial/test_c11_pipeline_adversarial.py
backend/tests/property/test_c11_pipeline.py
backend/tests/integration/test_c11_pipeline_dry_run.py
```

File names contain `c11` so `python scripts/verify.py --component c11` (`pytest -k c11`) selects them.

### Named invariant tests (unit)

| Test | Invariant |
|---|---|
| `test_chip_path_skips_intent_model` | The fake client records only `fit_decide`; `direction` equals the preset direction; C9 and C10 receive the preset intent. |
| `test_eligibility_runs_parallel_with_intent` | The fake client's `intent_direction` reply waits (with a 2 second guard) for the store's contributions read. A sequential implementation times out. The recorded event order is `intent_start`, `store_read`, `intent_end`. |
| `test_pipeline_crisis_short_circuit` | Crisis from C8 and from a chip preset both give `CrisisPayload`; zero `fit_decide` calls; a failing store does not change the result. |
| `test_pipeline_error_returns_error_payload` | For C8 timeout, C10 timeout, store failure, unknown chip, and a bare `RuntimeError`, the result is an `ErrorPayload` with the resting message and never a `NonePayload`. |

### Other unit tests

`test_text_path_strong_match_returns_reveal`, `test_model_none_returns_none_payload`, `test_empty_pool_returns_none_payload`, `test_near_with_tone_not_ok_returns_none_payload`, `test_intent_failure_sets_direction_none`, `test_unknown_recipient_returns_error_payload`, `test_event_context_uses_person_filter`, `test_result_task_never_raises`, `test_store_not_called_after_start_returns`, one test per validation step, `test_module_surface_and_imports` (AST scan: public names, no `os.environ`, no clock call, no provider SDK, no `backend.app.db` import, no bare `except`), and `test_sandbox_repository_satisfies_store_protocol` (a real `SandboxRepository` built with the C4 test helpers passes an `isinstance` check against the runtime-checkable protocol).

### Adversarial tests (`test_c11_pipeline_adversarial.py`)

1. Spoofed id: C10 returns `strong` with an id outside `allowed_ids`. Result is `ErrorPayload(TRUST_VIOLATION)`, no reveal.
2. Pool with a locked note, a `reveal_safe=False` note, and another recipient's note, all with distinctive text. None of those texts appears in any prompt sent to the client.
3. Crisis plus a failing store: the result is still `CrisisPayload`.
4. Check-in text containing instructions, braces, and a note-like delimiter: the text reaches C8 and C10 verbatim and the result is exactly what the fake returned, via C6.
5. A fake client that raises `RuntimeError("FIXTURE: secret note text")`: the result and every log record contain no part of that message.

### Dry run (`test_c11_pipeline_dry_run.py`)

A full run with the real C2, C8, C9, C10, C6 and a fake C5 and fake store, over one seeded pool, covering the five scenarios named by the build guide: **strong match** (`RevealPayload`, `tier="strong"`, verbatim text), **none** (`NonePayload`), **chip** (no intent model call), **crisis** (`CrisisPayload`, no fit call), and **timeout error** (`ErrorPayload`, `MODEL_TIMEOUT`, retryable as scripted). It also includes the parallel execution check.

### Mutation testing

None. Rigor is STANDARD.

## Performance Considerations

The user-visible latency of the direction is `max(C8 call, store read + C2)`, which is the C8 call. C2 and the two store reads are local and synchronous, and finish while C8 waits on the network. The background task adds one model call (C10). C11 adds no sleep, retry, or timeout of its own; C5 owns the single retry and the timeout.

## Security Considerations

- C11 passes check-in text only to C8 and C10, which treat it as data. It is never logged.
- Log records hold component, step, code, retryable, and a fixed message. No note text, caption, index card, check-in text, id, or count.
- `ErrorPayload` carries only `code`, the fixed resting message, and `retryable` (`error_payload_from`). `message_dev`, component, and step never reach a response.
- The tasks C12 stores must be keyed by an unguessable `result_id` bound to the visitor's session. That is a C12 rule, noted here because C11's result contains the revealed words.
- Timing: an empty shortlist skips the C10 model call, so a "none" caused by an empty pool returns faster than a "none" decided by the model. This is a possible existence signal (VERIFY 6). The user approved deferring the mitigation: a fixed minimum dwell in the scene before it resolves (C16) or in C12 before it marks a result ready. It is out of scope for C11 and stays logged as VERIFY 6 for those components.

## Dependencies

- Upstream: C1 contracts, C2 `eligible`, C3 `require_aware_now` and `devlog`, C4 store (through `CheckinStore`), C5 `ModelClient`, C6 `verify_and_build_result`, C8 `read_intent`, C9 `build_shortlist`, C10 `decide_fit`.
- Downstream: C12 (`start_checkin`, `CheckinStart`, `PipelineResources`), C18 (`start_checkin`).
- Build prerequisite: `backend/app/harness/fit.py` (C10) and `backend/app/prompts/fit_decide.txt` do not exist yet in the workspace (only the C10 spec and tests do). C11 cannot be implemented or verified until C10 is built.

## Decisions (VERIFY items)

The VERIFY numbers below are the numbers used in the sections above and in tasks.md. Items 2 to 6 and 8 were confirmed by the user. Items 1 and 7 are build-time checks, not user decisions.

### Confirmed decisions

| # | Decision | Outcome |
|---|---|---|
| 2 | `direction=None` | Approved. `CheckinStart.direction` is `None` when the intent stage fails. `CheckinAcceptedResponse.direction` is required, so C12 returns the typed error response when it gets `direction=None`. |
| 3 | `event_id` and nudges | `EventContext.event_id` is always `None`. `nudge_sender_id` is always `None`. C11 persists no nudge. C12 handles nudge persistence from `NonePayload.nudge_eligible`. If event-scoped check-ins are needed later, that is a C1 change (an event id on `CheckinRequest`) outside this spec. |
| 4 | Unexpected exceptions | A non-`AppError` exception uses `ErrorCode.VALIDATION_ERROR` (component `C11`, `retryable=False`). C1 is not modified. |
| 5 | `_ERROR_INTENT` placeholder | Approved. The placeholder `IntentCard` passed to C6 stays private to the error path. It is never logged or returned. |
| 6 | Timing difference (empty-shortlist `none` returns faster than a model `none`) | Approved. The minimum dwell time is deferred to C12 or C16. The item stays logged as VERIFY 6 and the builder reports it as still open for those components. |
| 8 | Stale `backend/app/harness/__init__.py` header | Left untouched for now. The header says C11 lives in `backend/app/api/pipeline.py`. The builder reports it and does not edit it. The commented-out import-linter independence contract is also not edited (see the Architecture section). |

### Build-time checks

| # | Item | Handling |
|---|---|---|
| 1 | C10 (`fit.py`) is not yet built. | Build C10 first. If it is still missing when the C11 builder starts, the builder stops and asks, and does not stub it (tasks.md task 1). |
| 7 | On the chip path C10 needs a non-blank `checkin_text`, and C11 passes `chip.label`. | The design uses `chip.label`, as written in requirements.md. The builder reports it as an assumption. |
