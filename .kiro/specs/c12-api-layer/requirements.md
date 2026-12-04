# Requirements Document

## Introduction

C12 (FastAPI API Layer) is the HTTP surface of Remember, in `backend/app/api/` and `backend/app/main.py`. It exposes the eleven endpoints of `docs/build_guide.md` section C12, routes every request to the caller's own SQLite sandbox, enforces a per-session rate limit and a global daily call cap, serves `/media/{file}` safely, and mounts the built frontend as static files. Tier: MEDIUM. Rigor: STANDARD.

C12 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and its siblings: module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C12"`, argument validation before any work, `AppError` with component and step, no bare `except`, and the unit / adversarial / property test layout. The requirements derive from `docs/build_guide.md` section C12, blueprint sections 7.7, 12.1, 12.4, and 12.6, `.kiro/specs/c12-api-layer/design.md`, and the product and harness hard rules.

Semantics fixed by these requirements:

- Every handler is `async def`. A handler that touches the store opens the sandbox on the event-loop thread, after taking a per-session `asyncio.Lock`, and closes it before the response is built.
- The session is identified by the `X-Session-Id` header. `POST /api/session` is the only `/api` route without it.
- Product logic gets `now` from the sandbox's demo clock. The real clock appears only through three injected callables (`wall_clock`, `ticker`, `sleeper`) and is used only for sandbox lifecycle stamps, the rate-limit window, the daily-cap day, and the minimum dwell.
- Every non-2xx response from `/api` and `/media` is an `ErrorPayload` with the resting message. Errors never become a `NonePayload` and never select a default scene.
- Four invariants carried from earlier components bind C12 (design.md I-1 to I-4). I-1: a check-in whose `CheckinStart.direction` is `None` is a typed resting error, never a scene. I-2: C11 persists no nudge, so C12 creates nudges only in `POST /api/nudges`. I-3: every check-in outcome, including `none`, is held for the same minimum dwell so that result timing does not reveal whether eligible notes exist. I-4: `Decision.reason` never leaves the pipeline.
- C12 makes no product-model call itself. The check-in flow is C11, write-time enrichment is C7, and the sender interview and daily prompt are reached through an injected `SenderFlow` port (C13 is not built yet).
- The open items in design.md (VERIFY 1 to 9) are not requirements. They are reported, not resolved, by the builder.

## Glossary

- **Api**: the FastAPI application returned by `create_app(deps)`.
- **Deps**: the frozen dataclass `ApiDependencies` with `settings`, `manager`, `client`, `resources`, `index_card_prompt`, `sender_flow`, `wall_clock`, `ticker`, and `sleeper`.
- **Settings**: the frozen dataclass `ApiSettings` with `media_dir`, `frontend_dir`, `limits`, `rate_window_s`, `min_dwell_s`, `max_body_bytes`, and `max_results_per_session`.
- **Sandbox**: one visitor's SQLite file managed by the C4 `SandboxManager`.
- **Session_Id**: the 32-character lowercase hexadecimal id of a Sandbox, carried in the `X-Session-Id` header.
- **Guard**: the dependency that validates the Session_Id, confirms the Sandbox exists, and applies the Rate_Limiter.
- **Rate_Limiter**: the per-session sliding-window limiter allowing `limits.per_session_rate` requests per `rate_window_s` seconds.
- **Daily_Cap**: the process-wide counter of model-call units per UTC day, bounded by `limits.daily_call_cap`.
- **Unit**: one model call a request may start. A text check-in costs 2, a chip check-in 1, a contribution 1, an interview step 1.
- **Demo_Clock**: the sandbox's `ClockState`, read with `repo.get_clock()`. It is the only source of `now` for product logic.
- **Wall_Clock**: the injected `deps.wall_clock` callable returning an aware `datetime`.
- **Ticker**: the injected `deps.ticker` callable returning monotonic seconds as a `float`.
- **Sleeper**: the injected `deps.sleeper` callable that takes a number of seconds and returns an awaitable that completes after that time. Only `main.py` supplies the real one (`asyncio.sleep`).
- **Min_Dwell**: `Settings.min_dwell_s`, the minimum seconds between the start of a check-in's result task and the moment that task is done, for every outcome kind.
- **Dwell_Wrapper**: the function `with_dwell(inner, ticker, sleeper, min_dwell_s)` in `backend/app/api/dwell.py`. It awaits the C11 result task, then awaits the Sleeper for the remaining dwell, and returns the C11 result unchanged.
- **Result_Registry**: the in-memory map from `(session_id, result_id)` to the Dwell_Wrapper task, the recipient id, and an optional nudge id.
- **Result_Id**: the 32-character hexadecimal id of one check-in result, from `uuid4().hex`.
- **Checkin_Start**: the C11 return value of `start_checkin`, holding `direction` (a scene direction or `None`) and `result` (the result task).
- **Eligible_None**: a finished `NonePayload` whose `nudge_eligible` field equals `True`.
- **Decision_Reason**: the free-text `reason` field of a C6 `Decision`, produced by the fit model.
- **Sender_Flow**: the `SenderFlow` protocol that carries the C13 interview step and daily prompt.
- **Error_Envelope**: the C1 `ErrorPayload` JSON body (`kind`, `code`, `message`, `retryable`) with `message` equal to the Resting_Message.
- **Resting_Message**: the fixed string `"The demo is resting right now. Please try again in a moment."`.
- **Media_Dir**: `Settings.media_dir`, the only directory served by `GET /media/{file}`.
- **Frontend_Dir**: `Settings.frontend_dir`, the built frontend bundle mounted at `/`.
- **Count_Information**: any value, field, header, message, log entry, or observable behavior that reveals how many contributions exist or whether any exist, beyond the check-in result itself.
- **Private_Content**: check-in text, contribution `text`, `caption`, and `index_card` content, `reveal_safe` flags, `written_at`, prompts, raw model replies, Decision_Reason values, and `message_dev` values.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C12"`, used as the `component` of every App_Error raised by C12 itself.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Application factory and dependency validation

**User Story:** As a developer, I want the app to refuse to start with a missing directory or a malformed dependency, so that a configuration fault is found at start-up and never during a visitor's request.

#### Acceptance Criteria

1. IF `deps` is not an `ApiDependencies` instance, or its `settings`, `manager`, `resources`, or `index_card_prompt` has the wrong type, THEN THE Api factory SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_dependencies`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF `deps.client` has no awaitable `generate` method, or `deps.sender_flow` lacks a callable `next_step` or `daily_prompt`, or `deps.wall_clock`, `deps.ticker`, or `deps.sleeper` is not callable, THEN THE Api factory SHALL raise an App_Error with a `step` of `validate_dependencies` and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF `Settings.rate_window_s` is not greater than zero, or `min_dwell_s` is negative, or `max_body_bytes` or `max_results_per_session` is less than 1, or `limits` is not a `LimitConfig`, THEN THE Api factory SHALL raise an App_Error with a `step` of `validate_settings` and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF Media_Dir is not an existing directory, THEN THE Api factory SHALL raise an App_Error with a `step` of `validate_media_dir` and `code` equal to `ErrorCode.CONFIG_MISSING`.
5. IF Frontend_Dir is not an existing directory containing a file named `index.html`, THEN THE Api factory SHALL raise an App_Error with a `step` of `validate_frontend_dir` and `code` equal to `ErrorCode.CONFIG_MISSING`.
6. WHEN more than one dependency is invalid, THE Api factory SHALL report the first in the order dependencies, settings, media directory, frontend directory.
7. THE Api factory SHALL raise only App_Error for any rejected `deps`, SHALL raise before any application object, thread, file, or task exists, and SHALL read no environment variable and use no default path (test `test_create_app_validation`).

### Requirement 2: Session creation

**User Story:** As a visitor, I want my first visit to create a private sandbox, so that my test notes never mix with anyone else's.

#### Acceptance Criteria

1. WHEN a client sends `POST /api/session`, THE Api SHALL create a sandbox with the C4 `new_session_id()` and `manager.create(session_id, wall_clock())` and respond 201 with a `SessionResponse` holding that id.
2. THE Api SHALL call `manager.create` exactly once per accepted request and SHALL NOT require the `X-Session-Id` header on this route.
3. IF `manager.create` raises an App_Error, THEN THE Api SHALL respond with the Error_Envelope for that error (Requirement 16), and no sandbox file SHALL remain from the failed call.
4. WHEN the sandbox is created, THE Api SHALL run `manager.cleanup_expired(wall_clock())` in a worker thread (`asyncio.to_thread`), and IF it raises an App_Error, THEN THE Api SHALL log that typed error once and still return the new session.
5. THE `SessionResponse` body SHALL contain only the `session_id` field.
6. THE Api SHALL NOT apply the Rate_Limiter or the Daily_Cap to `POST /api/session`.

### Requirement 3: Session identification and sandbox routing

**User Story:** As a visitor, I want every request to reach only my own sandbox, so that I never see or change another visitor's data.

#### Acceptance Criteria

1. IF a guarded request has no `X-Session-Id` header, THEN THE Guard SHALL respond 400 with the Error_Envelope (`code` equal to `VALIDATION_ERROR`) and no sandbox SHALL be opened.
2. IF the header value is not a valid C4 session id (`validate_session_id`), THEN THE Guard SHALL respond 400 with the Error_Envelope before any file-system access.
3. IF the header value is valid and `manager.exists` returns `False`, THEN THE Guard SHALL respond 404 with the Error_Envelope (`code` equal to `SANDBOX_NOT_FOUND`).
4. WHEN a guarded handler opens a sandbox, THE Api SHALL open only the sandbox of the validated Session_Id, and a write in one sandbox SHALL never be visible through another session (test `test_c12_sandbox_isolation_via_api`).
5. THE Api SHALL NOT include a Session_Id in any log record, error body, or response body other than the `SessionResponse` of Requirement 2.
6. THE Guard SHALL run its identity checks before the Rate_Limiter, so that an unknown or malformed id creates no Rate_Limiter state.

### Requirement 4: Per-session rate limit

**User Story:** As the operator, I want each session limited to a fixed request rate, so that one visitor cannot exhaust the demo.

#### Acceptance Criteria

1. THE Rate_Limiter SHALL admit at most `limits.per_session_rate` guarded requests per session in any interval of `rate_window_s` seconds, measured with Ticker. `GET /api/checkins/{result_id}` is excluded from this count and is admitted by a separate limiter of the same kind with a limit of ten times `limits.per_session_rate`.
2. IF a guarded request would exceed that rate, THEN THE Api SHALL respond 429 with the Error_Envelope (`code` equal to `RATE_LIMIT_EXCEEDED`, `retryable` equal to `True`) and a `Retry-After` header holding a whole number of seconds of at least 1, and the handler SHALL NOT run (test `test_rate_limit_returns_demo_resting`).
3. THE Rate_Limiter SHALL keep the sessions independent, so that requests from one session never reduce the allowance of another.
4. WHEN the window has moved past the oldest admitted request, THE Rate_Limiter SHALL admit new requests again.
5. THE Rate_Limiter SHALL discard a session's entries once they leave the window, so that its memory is bounded by the number of recently active sessions.
6. THE Rate_Limiter SHALL take its time only from Ticker and SHALL NOT record a rejected request.
7. THE Api SHALL NOT send any header or field that reports the remaining allowance.

### Requirement 5: Global daily call cap

**User Story:** As the operator, I want a hard cap on model calls per day, so that the demo cannot overspend.

#### Acceptance Criteria

1. THE Daily_Cap SHALL count Units for text check-ins (2), chip check-ins (1), contributions (1), and interview steps (1), and no other endpoint.
2. WHEN a counted request would take the day's total above `limits.daily_call_cap`, THE Api SHALL respond 503 with the Error_Envelope (`code` equal to `DAILY_CAP_EXCEEDED`, `retryable` equal to `False`), SHALL NOT run the handler's work, and SHALL leave the total unchanged (test `test_daily_cap_returns_demo_resting`).
3. THE Api SHALL NOT count `GET` requests, `POST /api/session`, `POST /api/clock`, `POST /api/nudges`, or `POST /api/sandbox/reset`.
4. WHEN the UTC date of Wall_Clock differs from the date of the last acquisition, THE Daily_Cap SHALL reset its total to zero.
5. THE Api SHALL acquire Units only after the request body has validated, so that a rejected body consumes none.
6. THE Daily_Cap SHALL be shared by all sessions.
7. THE Daily_Cap SHALL check and increment its total in one synchronous step with no suspension point between them, and a rejection SHALL never crash the process.

### Requirement 6: Application state

**User Story:** As the frontend, I want one call that gives me the people, relationships, current demo date, and chips, so that I can draw the shell without learning anything about the notes.

#### Acceptance Criteria

1. WHEN a guarded client sends `GET /api/state`, THE Api SHALL respond 200 with an `AppStateResponse` whose `people` and `relationships` come from the sandbox, whose `now` is the Demo_Clock reading, and whose `chips` equal `resources.chips`.
2. THE `AppStateResponse` SHALL contain no contribution, no index card, and no count.
3. THE `now` field SHALL be a timezone-aware instant.
4. THE sandbox SHALL be closed before the response is built.

### Requirement 7: Check-in start

**User Story:** As a recipient, I want my check-in to return a scene direction immediately and a result id to poll, so that the scene starts without waiting for the match.

#### Acceptance Criteria

1. THE Api SHALL parse the body of `POST /api/checkins` as a C1 `CheckinRequest`, and IF the body is invalid, THEN THE Api SHALL respond 422 with the Error_Envelope.
2. IF `text` is blank or only whitespace, or both or neither of `text` and `chip_id` are set, or the body has an unknown key or a wrong type, THEN THE Api SHALL respond 422, SHALL make no model call, SHALL consume no Units, and SHALL open no sandbox (test `test_empty_checkin_rejected`).
3. WHEN the body is valid, THE Api SHALL acquire 2 Units for a text request and 1 Unit for a chip request before opening the sandbox.
4. THE Api SHALL hold the session lock, open the sandbox with `wall_clock()`, read `now` from the Demo_Clock, and call C11 `start_checkin(request, now, repo, client, resources, result_id)` with a fresh Result_Id, once per accepted request.
5. WHEN `start_checkin` returns a Checkin_Start whose `direction` is not `None`, THE Api SHALL create a Dwell_Wrapper task around the C11 result task, SHALL register that wrapper task in the Result_Registry, and SHALL respond 200 with a `CheckinAcceptedResponse` holding the Result_Id and that direction.
6. WHEN `start_checkin` returns a Checkin_Start whose `direction` is `None`, THE Api SHALL await the C11 result task, SHALL respond with the Error_Envelope built from the `ErrorPayload` it resolves to using the status of that code, SHALL issue no Result_Id, SHALL register nothing in the Result_Registry, SHALL apply no Min_Dwell, and SHALL respond with no `NonePayload`, no scene direction, and no default scene (test `test_checkin_direction_none_returns_typed_error`).
7. THE Result_Registry SHALL hold a strong reference to every Dwell_Wrapper task until the task finishes, even after eviction or reset.
8. IF `start_checkin` raises an App_Error, THEN THE Api SHALL respond with the Error_Envelope for that error.
9. THE Api SHALL close the sandbox before it builds the response, and the result task SHALL make no store call.
10. THE Result_Registry SHALL record the request's `recipient_id` with the entry, and SHALL NOT record the check-in text.
11. IF `start_checkin` returns a `direction` of `None` and the resolved result is not an `ErrorPayload`, THEN THE Api SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `checkin_direction_missing`, and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL respond with the Error_Envelope for that error and never with a success response.
12. THE Api SHALL create the Dwell_Wrapper task for an accepted check-in only after `start_checkin` has returned, and SHALL hold no session lock and no open sandbox while the Dwell_Wrapper runs.

### Requirement 8: Check-in poll

**User Story:** As the frontend, I want to poll for the decision, so that the scene can resolve when the result is ready.

#### Acceptance Criteria

1. WHEN a guarded client sends `GET /api/checkins/{result_id}` for a registered result of its own session, THE Api SHALL respond 200 with a `CheckinPollResponse`.
2. IF the Result_Id is unknown, evicted, or registered under another session, THEN THE Api SHALL respond 404 with the same Error_Envelope body in all three cases.
3. WHILE the registered Dwell_Wrapper task is not done, THE Api SHALL respond with `status` equal to `pending` and no result, whatever kind of result the C11 task has produced or will produce.
4. WHEN the registered Dwell_Wrapper task is done, THE Api SHALL respond with `status` equal to `ready` and the `CheckinResult` it returned as the `result`, including a `NonePayload` and an `ErrorPayload`.
5. THE Api SHALL return equal bodies for repeated polls of a ready result.
6. THE Api SHALL leave every field of the result unchanged, except that for a `RevealPayload` with a `media_url` it SHALL replace the value with `/media/` followed by the final path segment of the stored value.
7. THE poll handler SHALL start no task, open no sandbox, make no model call, and write no nudge.
8. THE Result_Registry SHALL hold at most `max_results_per_session` entries per session, SHALL evict the oldest first, and an evicted Result_Id SHALL be treated as unknown.
9. THE Result_Id SHALL be 32 hexadecimal characters from `uuid4().hex`.

### Requirement 9: Contributions and write-time enrichment

**User Story:** As a sender, I want to save a note, so that it is stored exactly as I wrote it and prepared privately for later matching.

#### Acceptance Criteria

1. THE Api SHALL parse the body of `POST /api/contributions` as a C1 `ContributionCreate`, and IF the body is invalid, THEN THE Api SHALL respond 422.
2. IF `type` is not `note`, `memory`, or `event_note`, or `media_path` is not `None`, THEN THE Api SHALL respond 400 with the Error_Envelope, SHALL consume no Units, and SHALL open no sandbox.
3. IF the sender or recipient is unknown to the sandbox, THEN THE Api SHALL respond 400 with the Error_Envelope for the C4 error.
4. THE Api SHALL store the contribution with C4 `add_contribution(create, now=<Demo_Clock reading>)`, so that the text is verbatim, `reveal_safe` is `False`, and no index card exists until enrichment finishes.
5. THE Api SHALL acquire 1 Unit before storing.
6. WHEN the contribution is stored, THE Api SHALL respond 202 with a `ContributionAcceptedResponse` holding only the new `contribution_id`.
7. THE Api SHALL start exactly one background enrichment task per stored contribution, which calls C7 `write_index_card(contribution, client, index_card_prompt)` with a copy of the stored contribution whose `reveal_safe` is `True` (the stored `False` of a new note means "not indexed yet", so the model value alone decides and C7 still only lowers it), then reopens the sandbox under the session lock and calls C4 `set_index_card`.
8. IF enrichment raises an App_Error, THEN THE Api SHALL log that typed error once, SHALL leave the contribution with `reveal_safe` equal to `False`, SHALL NOT retry, and SHALL NOT surface the failure to any client.
9. THE enrichment task SHALL NOT hold the session lock while the model call runs.
10. THE response SHALL NOT contain the contribution text, an index card, or a count.
11. THE Api SHALL keep a strong reference to every enrichment task until it finishes, and on shutdown SHALL wait for them for a bounded time and cancel those still running.

### Requirement 10: Interview step and daily prompt

**User Story:** As a sender, I want the interview and the daily prompt card, so that I can recall specific memories for the people I care about.

#### Acceptance Criteria

1. WHEN a guarded client sends `POST /api/interview/next` with an `InterviewStepRequest`, THE Api SHALL acquire 1 Unit, open the sandbox under the session lock, and respond 200 with the `InterviewStepResponse` returned by `sender_flow.next_step(request, session_id=..., store=repo, now=<Demo_Clock reading>, client=client)`.
2. WHEN a guarded client sends `GET /api/prompts/today` with a `sender_id` query parameter, THE Api SHALL respond 200 with the `DailyPromptCard` returned by `sender_flow.daily_prompt(sender_id, store=repo, now=<Demo_Clock reading>)`.
3. IF the `sender_id` query parameter is missing or is not a valid C1 `Id`, THEN THE Api SHALL respond 422.
4. IF a Sender_Flow result is not an instance of the expected contract, THEN THE Api SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `verify_sender_flow_result`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF Sender_Flow raises an App_Error, THEN THE Api SHALL respond with the Error_Envelope for that error.
6. THE Api SHALL return the Sender_Flow result unchanged and SHALL NOT write, edit, or complete any interview text.
7. THE Api SHALL pass no check-in text, no check-in result, and no Result_Registry entry to Sender_Flow.
8. THE C12 modules SHALL import no C13 module.

### Requirement 11: Nudges

**User Story:** As a recipient who found nothing, I want to ask a sender for a note without revealing what I wrote, so that I can invite a memory.

#### Acceptance Criteria

1. THE Api SHALL parse the body of `POST /api/nudges` as a `NudgeRequest` with `result_id` and `sender_id`, and IF the body is invalid, THEN THE Api SHALL respond 422.
2. IF the result is not registered under the session, or its Dwell_Wrapper task is not done, or its result is not an Eligible_None, THEN THE Api SHALL respond 400 with the Error_Envelope and SHALL store no nudge.
3. IF no relationship from `sender_id` to the recorded recipient exists in the sandbox, THEN THE Api SHALL respond 400 with the same Error_Envelope body as in criterion 2 and SHALL store no nudge.
4. WHEN the request is eligible, THE Api SHALL hold the session lock, open the sandbox, and store one nudge with C4 `add_nudge(sender_id, recipient_id, prompt_text)` where `prompt_text` is the fixed `NUDGE_PROMPT` template filled only with the recipient's name.
5. WHEN a nudge was already stored for the same Result_Id, THE Api SHALL respond with the existing nudge id and SHALL NOT store a second nudge.
6. WHEN the nudge is stored, THE Api SHALL respond 200 with a `NudgeAcceptedResponse` holding only the `nudge_id`.
7. THE nudge text SHALL contain no check-in text, no topic label, and no count.
8. THE `POST /api/nudges` handler SHALL be the only C12 code path that calls C4 `add_nudge`, because C11 persists no nudge and only sets `nudge_eligible` on a `NonePayload`.
9. THE check-in start handler, the poll handler, the Dwell_Wrapper, and C11 SHALL write no nudge row, so that the number of nudge rows in a sandbox equals the number of distinct Result_Ids for which a nudge request was accepted (test `test_nudge_created_only_by_post`, `prop_nudge_written_only_by_post`).
10. THE Api SHALL return the same Error_Envelope body for every rejection reason in criteria 2 and 3, including a pending, reveal, error, unknown, and foreign Result_Id.

### Requirement 12: Demo clock

**User Story:** As a demo operator, I want to read and set the demo date, so that locked notes can unlock on cue.

#### Acceptance Criteria

1. WHEN a guarded client sends `GET /api/clock`, THE Api SHALL respond 200 with the sandbox's `ClockState`.
2. WHEN a guarded client sends `POST /api/clock` with a `ClockState`, THE Api SHALL store it with C4 `set_clock` and respond 200 with the stored `ClockState`.
3. IF the body has a naive datetime, a missing field, or an unknown key, THEN THE Api SHALL respond 422 and SHALL change nothing.
4. THE Demo_Clock SHALL be per sandbox, so that setting it in one session never changes another.
5. THE Api SHALL NOT use Wall_Clock as `now` for any product decision.

### Requirement 13: Sandbox reset

**User Story:** As a visitor, I want to reset the demo to its starting state, so that I can run the scenarios again.

#### Acceptance Criteria

1. WHEN a guarded client sends `POST /api/sandbox/reset`, THE Api SHALL hold the session lock and call `manager.reset(session_id, wall_clock())`, and respond 200 with a `ResetResponse` of `status` equal to `reset`.
2. WHEN the reset succeeds, THE Api SHALL remove every Result_Registry entry of that session, SHALL cancel its unfinished Dwell_Wrapper tasks and the C11 result tasks they await, and SHALL leave other sessions unchanged.
3. IF `manager.reset` raises an App_Error, THEN THE Api SHALL respond with the Error_Envelope for that error and SHALL keep the session's registry entries.
4. WHEN the reset succeeds, THE sandbox state and Demo_Clock SHALL equal the seed state.
5. THE Api SHALL NOT count a reset against the Daily_Cap.
6. WHEN an enrichment task started before a reset runs afterward, THE task SHALL fail closed through Requirement 9.8 and SHALL NOT recreate the contribution.

### Requirement 14: Media serving

**User Story:** As a recipient, I want revealed audio and images to play, and as the operator I want no way to read any other file, so that serving media is safe.

#### Acceptance Criteria

1. THE Api SHALL serve `GET /media/{file}` and `HEAD /media/{file}` with `file` as a single path segment.
2. THE Api SHALL accept only a `file` that fully matches `[A-Za-z0-9][A-Za-z0-9._-]{0,127}` and whose lower-case extension is one of `.mp3`, `.wav`, `.ogg`, `.m4a`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`.
3. THE Api SHALL serve a file only when it is a regular file, is not a symbolic link, and its resolved parent equals the resolved Media_Dir.
4. IF any check in criteria 2 and 3 fails, or the file does not exist, THEN THE Api SHALL respond 404 with one identical Error_Envelope body regardless of the reason (test `test_media_blocks_path_traversal`).
5. WHEN a file is served, THE Api SHALL set `Content-Type` from the extension table, `X-Content-Type-Options` to `nosniff`, and `Cache-Control` to a private value.
6. THE Api SHALL answer methods other than `GET` and `HEAD` on `/media/{file}` with 405 and the Error_Envelope.
7. THE Api SHALL NOT require the `X-Session-Id` header on `/media/{file}` and SHALL NOT apply the Rate_Limiter to it.
8. FOR ANY request path containing `..`, an encoded dot or slash, a backslash, an absolute path, a drive letter, a NUL character, or an alternate data stream marker, THE Api SHALL return no byte of any file outside Media_Dir.

### Requirement 15: Static frontend and unknown routes

**User Story:** As a visitor, I want the frontend served from the same server, and as a developer I want unknown API paths to answer in JSON, so that the single-page app and the API never confuse each other.

#### Acceptance Criteria

1. THE Api SHALL mount `StaticFiles(directory=Frontend_Dir, html=True)` at `/` after every other route.
2. WHEN a client requests `GET /`, THE Api SHALL respond with the contents of `index.html` from Frontend_Dir.
3. WHEN a client requests an unknown path under `/api/`, THE Api SHALL respond 404 with the Error_Envelope and not with HTML.
4. WHEN a client uses an unsupported method on a known `/api` path, THE Api SHALL respond 405 with the Error_Envelope.
5. THE Api SHALL disable `/docs`, `/redoc`, and `/openapi.json`, while `app.openapi()` SHALL still return the schema for tests.
6. THE Api SHALL NOT list a directory.

### Requirement 16: Error envelope and status mapping

**User Story:** As a visitor, I want every failure to look like the same gentle resting message, and as a developer I want typed errors, so that nothing crashes and nothing leaks.

#### Acceptance Criteria

1. THE Api SHALL respond to every non-2xx request under `/api` and `/media` with a body that parses as a C1 `ErrorPayload`, including FastAPI validation errors, Starlette 404 and 405 errors, oversized bodies, and unexpected exceptions.
2. WHEN a handler raises an App_Error, THE Api SHALL build the body with C1 `error_payload_from` and SHALL choose the status from the table in design.md (429 for `RATE_LIMIT_EXCEEDED`, 503 for `DAILY_CAP_EXCEEDED` and `MODEL_*`, 404 for `SANDBOX_NOT_FOUND`, 400 for `VALIDATION_ERROR`, 500 for `TRUST_VIOLATION` and `CONFIG_MISSING`).
3. WHEN FastAPI rejects a request body or parameter, THE Api SHALL respond 422 with an `ErrorPayload` of `code` equal to `VALIDATION_ERROR` and `retryable` equal to `False`, and the body SHALL NOT echo any submitted value, field name, or location.
4. WHEN a Starlette `HTTPException` with status 404 or 405 is raised, THE Api SHALL respond with that status and an `ErrorPayload` of `code` equal to `VALIDATION_ERROR`.
5. WHEN a handler raises any other `Exception`, THE Api SHALL respond 500 with an `ErrorPayload` of `code` equal to `VALIDATION_ERROR` and `retryable` equal to `False`, and SHALL log only the exception type name.
6. THE `message` field of every error body SHALL equal the Resting_Message, and no body SHALL contain `message_dev`, a Decision_Reason, a component, a step, a stack trace, or an input value.
7. THE Api SHALL NOT turn any error into a `NonePayload`, a default scene, or a successful response (`prop_error_envelope_total`).
8. WHEN the Api handles an App_Error, THE Api SHALL log it once with `log_app_error` (component, step, code, retryable).

### Requirement 17: No count or existence leakage

**User Story:** As a recipient, I want the app to never hint how many notes exist or whether any exist, so that silence feels the same whatever the reason.

#### Acceptance Criteria

1. THE Api SHALL define and return no model, field, or key whose name contains `count`, `total`, `size`, `length`, `number`, `num`, `pool`, `remaining`, or `quantity` (test `test_no_count_fields_in_api_responses`).
2. FOR ANY two sandboxes whose pools differ in size, including an empty pool, the same check-in with the same fake model replies SHALL return equal `none` poll bodies.
3. THE Api SHALL return error bodies that do not depend on the number of contributions.
4. THE Api SHALL send no response header whose value derives from the pool.
5. THE responses of `GET /api/state` and `POST /api/nudges` SHALL be independent of the number and existence of contributions.
6. THE Api SHALL write no count of contributions into any log record.
7. THE Api SHALL hold every check-in outcome, including an empty-pool `none`, a model-evaluated `none`, a reveal, and an `ErrorPayload` result, for the Min_Dwell as set out in Requirement 25, so that completion time does not reveal whether eligible notes exist.

### Requirement 18: Request size and response headers

**User Story:** As the operator, I want oversized requests refused and API responses uncached, so that abuse is cheap to stop and private results are not kept by caches.

#### Acceptance Criteria

1. IF a request body is larger than `Settings.max_body_bytes`, by its `Content-Length` header or by the bytes actually received, THEN THE Api SHALL respond 413 with the Error_Envelope and SHALL NOT run the handler.
2. THE Api SHALL set `Cache-Control: no-store` on every response under `/api`.
3. THE Api SHALL accept request bodies only as `application/json` on the `POST` routes that take a body.
4. THE Api SHALL install no CORS middleware.
5. THE Api SHALL send no `Server`-identifying detail beyond what the ASGI server adds, and no stack trace, in any response.

### Requirement 19: Concurrency and async safety

**User Story:** As the operator, I want concurrent requests to finish without deadlock or cross-talk, so that two judges clicking at once never freeze the demo.

#### Acceptance Criteria

1. THE Api SHALL implement every store-touching handler as `async def`, SHALL take the session's `asyncio.Lock` before `manager.open`, and SHALL hold it for the whole `with` block.
2. WHEN two requests for the same session run concurrently and one awaits a model call inside the `with` block, THE Api SHALL complete both without deadlock.
3. WHEN requests for different sessions run concurrently, THE Api SHALL let them overlap in time.
4. THE Api SHALL run any C4 call that may wait on another thread's session lock (`cleanup_expired`) with `asyncio.to_thread`.
5. WHEN a handler raises or is cancelled, THE Api SHALL release the session lock and close the sandbox.
6. THE session lock map SHALL not grow without bound for sessions that no longer exist.

### Requirement 20: Time handling

**User Story:** As a developer, I want `now` to come from the demo clock and the real clock to be confined to one place, so that tests and demos control time.

#### Acceptance Criteria

1. THE Api SHALL pass the Demo_Clock reading as `now` to C11 `start_checkin`, to C4 `add_contribution`, and to `sender_flow`.
2. THE Api SHALL use Wall_Clock only for `manager.create`, `manager.open`, `manager.reset`, `manager.cleanup_expired`, and the Daily_Cap day, and SHALL use Ticker only for the Rate_Limiter and the Dwell_Wrapper, and Sleeper only for the Dwell_Wrapper.
3. THE C12 modules under `backend/app/api/` SHALL contain no call to `datetime.now`, `datetime.utcnow`, `date.today`, `asyncio.sleep`, or any `time` module function, and `backend/app/main.py` SHALL be the only C12 module that supplies the real Wall_Clock, Ticker, and Sleeper.
4. THE Api SHALL include no `written_at` value in any response.

### Requirement 21: Privacy, verbatim words, and logging

**User Story:** As a sender, I want my words to arrive exactly as I wrote them and my private context to stay private, so that I can trust the app with the things I leave behind.

#### Acceptance Criteria

1. THE Api SHALL log only the component, step, code, retryable flag, and exception type names, and SHALL NOT log Private_Content, a Session_Id, a Result_Id, or a count.
2. THE Api SHALL return revealed text, sender name, type, and caption exactly as the C11 result carries them, with no model call, edit, or paraphrase in C12.
3. THE Api SHALL include no `index_card`, `reveal_safe`, check-in text, or `message_dev` value in any response.
4. THE Api SHALL never read or expose `MODEL_API_KEY`, and C12 modules SHALL read no environment variable.
5. THE Result_Registry SHALL hold no check-in text.
6. THE Api SHALL include no Decision_Reason value in any response body or header and SHALL write none to any log record, as set out in Requirement 26.

### Requirement 22: Module conventions and boundaries

**User Story:** As a maintainer, I want C12 to follow the same conventions as every other component, so that a reader who knows C2 can read C12.

#### Acceptance Criteria

1. THE C12 Python modules SHALL each begin with a docstring containing `Purpose:`, `Input:`, `Output:`, `Called by:`, `Calls:`, and `If it breaks check:`, which File_Header_Checker accepts.
2. THE public functions and classes SHALL carry `IN`, `OUT`, and `FAILS-WITH` docstrings.
3. THE package SHALL define `COMPONENT: Final[str] = "C12"` and an `__all__` for each module that exports names.
4. THE C12 modules SHALL contain no bare `except` and no handler that discards an exception without logging or re-raising a typed error.
5. THE C12 modules SHALL read no environment variable, apply no default file path, and call no provider SDK.
6. THE C12 modules SHALL import only the standard library, FastAPI and Starlette, pydantic, `backend.app.contracts`, C3, C4, the C5 `ModelClient` protocol, C7 `write_index_card`, and C11 `start_checkin` and `PipelineResources`.
7. THE C12 modules SHALL pass `ruff` and strict `mypy` without suppression comments that hide a defect.

### Requirement 23: Test deliverables

**User Story:** As a developer, I want a complete, fast, network-free test suite, so that a regression in any invariant is caught before it ships.

#### Acceptance Criteria

1. THE builder SHALL create `backend/tests/c12_helpers.py`, `backend/tests/unit/test_c12_api.py`, `backend/tests/adversarial/test_c12_api_adversarial.py`, `backend/tests/property/test_c12_api.py`, and `backend/tests/integration/test_c12_api_dry_run.py`, each with the required file header where headers are enforced.
2. THE unit tests SHALL include `test_no_count_fields_in_api_responses`, `test_rate_limit_returns_demo_resting`, `test_empty_checkin_rejected`, `test_media_blocks_path_traversal`, `test_checkin_direction_none_returns_typed_error`, `test_dwell_applied_to_none_reveal_and_error`, `test_nudge_created_only_by_post`, `test_decision_reason_not_in_responses_or_logs`, and `test_no_reason_field_in_api_schemas`.
3. THE unit tests SHALL exercise every endpoint of the Introduction through a FastAPI `TestClient`, and SHALL cover the rate limit, the daily cap, sandbox isolation, and a traversal attack.
4. THE tests SHALL use a fake model client and a fake Sender_Flow, SHALL make no network call, and SHALL create all files under a temporary directory.
5. THE property tests SHALL implement Properties 1 to 16 of design.md, each with at least 100 examples and a `# Feature: c12-api-layer, Property {n}: {title}` comment.
6. THE tests SHALL build sandboxes with C4 `build_seed_db` from C1 fixture builders, and every synthetic text SHALL start with `FIXTURE:`.
7. THE tests SHALL include one end-to-end dry run with the real C4, C11, C8, C10, C6, C7, and C2 and a fake C5 client, covering a strong match, a none with a nudge, a contribution with enrichment, a clock change, and a reset.
8. THE tests SHALL use a fake Ticker and a fake Sleeper (one that advances the fake Ticker, or one that waits on an event the test releases), so that no test sleeps in real time.
9. THE adversarial tests SHALL cover a fake fit model that returns Decision_Reason values containing instructions, braces, newlines, and note-like delimiters for strong, none, and error outcomes, and nudge requests for a pending, reveal, foreign-sender, and unknown Result_Id.

### Requirement 24: Verification and reporting

**User Story:** As the project owner, I want proof that the component passes the whole project's checks, so that I can trust the report.

#### Acceptance Criteria

1. WHEN the builder finishes, `python scripts/verify.py --component c12` SHALL pass.
2. WHEN the builder finishes, Verify_Runner (`python scripts/verify.py`) SHALL pass.
3. THE builder SHALL paste the complete output of Verify_Runner verbatim in the completion report, with the report itself at most 15 lines.
4. THE report SHALL list the files created or edited, the assumptions, anything not done, and the VERIFY items of design.md that remain open.

### Requirement 25: Minimum check-in dwell

**User Story:** As a recipient, I want every check-in to take the same minimum time to resolve, so that the speed of a "nothing yet" answer never hints whether any notes exist.

#### Acceptance Criteria

1. THE Dwell_Wrapper SHALL await the C11 result task, SHALL then await the Sleeper with `min_dwell_s` minus the Ticker time elapsed since the wrapper read its start tick, only when that value is greater than zero, and SHALL return the C11 result object unchanged.
2. THE Dwell_Wrapper SHALL finish no earlier than `min_dwell_s` seconds by Ticker after its start tick, for a reveal, an empty-pool `none`, a model-evaluated `none`, and an `ErrorPayload` result alike.
3. THE Dwell_Wrapper SHALL call the Sleeper at most once, with a value greater than zero and at most `min_dwell_s`.
4. WHEN the C11 result task finishes within `min_dwell_s`, THE Dwell_Wrapper SHALL finish at the same Ticker time whatever the kind of result, so that an empty-pool `none` and a model-evaluated `none` are indistinguishable by completion time (`prop_min_dwell_uniform`).
5. THE Dwell_Wrapper SHALL take real time only from the injected Ticker and Sleeper and SHALL call neither the `time` module nor `asyncio.sleep`.
6. THE Dwell_Wrapper SHALL hold no session lock, open no sandbox, make no model call, and write no nudge.
7. WHEN the Dwell_Wrapper task is cancelled, THE Dwell_Wrapper SHALL cancel the C11 result task it awaits.
8. THE Api SHALL enforce the Min_Dwell in C12 and SHALL NOT leave any part of it to the frontend.
9. WHERE `main.py` builds the production `ApiSettings`, THE `main.py` module SHALL set `min_dwell_s` to at least the C5 per-call timeout from the C3 model configuration (VERIFY 10 of design.md).

### Requirement 26: Decision reason confinement

**User Story:** As a sender, I want the model's free-text reasoning kept inside the pipeline, so that it can never quote my private notes or a recipient's check-in to anyone.

#### Acceptance Criteria

1. THE Api SHALL NOT read, copy, or forward Decision_Reason into any response body, response header, payload, or error body.
2. THE Api SHALL NOT pass Decision_Reason to any log call, so that no captured log record contains it in its formatted message, arguments, `exc_text`, or extra fields.
3. THE C12 response models SHALL define no field named `reason`, and `app.openapi()` SHALL show no property named `reason` in any component schema (test `test_no_reason_field_in_api_schemas`).
4. THE C12 modules SHALL contain no attribute access named `reason`.
5. FOR ANY outcome (strong match, `none`, or error) and ANY Decision_Reason text that the fake fit model produces, THE Api SHALL return no response and write no log record that contains that text (test `test_decision_reason_not_in_responses_or_logs`, `prop_decision_reason_not_exposed`).
