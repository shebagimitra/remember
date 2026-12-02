# Implementation Plan: C12 FastAPI API Layer

## Overview

Implement `backend/app/api/*` (nine modules and the package file), `backend/app/main.py`, and the C12 test files only. Follow C2's structure. Stop and ask if a fact about a contract, a sibling component, or a tool is missing. Do not edit `pyproject.toml`, `backend/app/harness/__init__.py`, or any other component's files; report VERIFY items instead.

## Tasks

- [ ] 1. Confirm prerequisites
  - Check that C4 (`SandboxManager`, `new_session_id`, `validate_session_id`), C5 (`ModelClient`), C7 (`write_index_card`), C11 (`start_checkin`, `PipelineResources`, `CheckinStart`), and the C3 helpers (`get_limit_config`, `snapshot_env`, `log_app_error`, `get_logger`) exist and expose the names in design.md, and that `fastapi`, `starlette`, and `httpx` import
  - Note whether C13 and C14 exist. Their absence does not block tasks 2 to 12. If they are missing when task 11 starts, STOP and ask the user (VERIFY 1); do not stub them
  - Report whether `uvicorn` is installed and that `pyproject.toml` is not edited (VERIFY 8)
  - _Requirements: 22.6, 24.4_

- [ ] 2. Write the shared test helpers
  - Create `backend/tests/c12_helpers.py` with the required file header
  - Add `FakeClient` (records `(task, prompt)`, scripted reply or error per task name, optional `asyncio.Event` waits), `FakeSenderFlow` (records calls, scripted results or errors), `ManualClocks` (settable `wall_clock` and `ticker`), a seeded-sandbox builder using C4 `build_seed_db` and C1 fixture builders (every text starts with `FIXTURE:`, pools of 0, 1, and many notes), temporary `media_dir` and `frontend_dir` builders (with `index.html` and a sentinel file outside `media_dir`), an `ApiDependencies` builder with test settings (ready-delay 0.0), an `app_and_client` builder returning `TestClient(app, raise_server_exceptions=False)`, and a log, print, and warning capture like `c11_helpers`
  - _Requirements: 23.4, 23.6_

- [ ] 3. Write the unit tests
  - Create `backend/tests/unit/test_c12_api.py` with the required file header
  - Named invariants: `test_no_count_fields_in_api_responses` (schema scan of `app.openapi()` plus a runtime scan for pools of 0, 1, and many), `test_rate_limit_returns_demo_resting` (429, resting `ErrorPayload`, `Retry-After`, no crash), `test_empty_checkin_rejected` (blank, whitespace, both-set, neither-set give 422, no model call), `test_media_blocks_path_traversal`
  - Other cases: `test_daily_cap_returns_demo_resting`, `test_daily_cap_resets_next_day`, `test_session_create_and_state`, `test_missing_session_header`, `test_malformed_session_header`, `test_unknown_session_404`, `test_checkin_text_returns_direction_and_poll_ready`, `test_checkin_chip_skips_intent_model`, `test_checkin_direction_none_returns_error`, `test_poll_unknown_result_404`, `test_poll_pending_until_ready_delay`, `test_poll_rewrites_media_url`, `test_contribution_stored_fail_closed_then_enriched`, `test_contribution_enrichment_failure_stays_hidden`, `test_contribution_rejects_photo_type_and_media_path`, `test_interview_next_delegates_to_port`, `test_daily_prompt_delegates_to_port`, `test_nudge_idempotent_and_generic_text`, `test_nudge_rejects_ineligible_result`, `test_clock_get_set_roundtrip`, `test_clock_rejects_naive_datetime`, `test_reset_restores_seed_and_drops_results`, `test_c12_sandbox_isolation_via_api`, `test_unknown_api_path_json_404`, `test_wrong_method_json_405`, `test_static_frontend_served`, `test_oversized_body_413`, `test_api_responses_no_store`, `test_create_app_validation` (one case per `validate_*` step), `test_concurrent_same_session_no_deadlock`, and `test_module_surface_and_imports` (AST scan: `__all__`, no `os.environ`, no `datetime.now` or `time.*` call outside `main.py`, no C13 or C14 import, no provider SDK import, no bare `except`)
  - Assert every raised error is `AppError` with component `C12` and the specified step and code, and every error response parses as `ErrorPayload` with the resting message
  - _Requirements: 1.1 to 1.7, 2.1 to 2.6, 3.1 to 3.6, 4.1 to 4.7, 5.1 to 5.7, 6.1 to 6.4, 7.1 to 7.10, 8.1 to 8.9, 9.1 to 9.11, 10.1 to 10.8, 11.1 to 11.7, 12.1 to 12.5, 13.1 to 13.6, 14.1 to 14.8, 15.1 to 15.6, 16.1 to 16.8, 17.1 to 17.6, 18.1 to 18.5, 19.1 to 19.6, 20.1 to 20.4, 21.1 to 21.5, 22.1 to 22.7, 23.2, 23.3_

- [ ] 4. Write the adversarial tests
  - Create `backend/tests/adversarial/test_c12_api_adversarial.py` with the required file header
  - Cover: check-in text with instructions, braces, and a note-like delimiter reaches C11 unchanged and no error body echoes it; a 422 caused by a body holding private-looking text echoes none of it; a fake model raising `RuntimeError("FIXTURE: secret note text")` leaves no trace in any response or log record; a result id from session A used with session B gives the same 404 body as an unknown id; session id strings with separators, NUL, uppercase hex, and 33 characters never reach the file system; flooding one session leaves another session's allowance unchanged; a symlink inside the media directory pointing outside returns 404 (skip with a stated reason if the platform cannot create symlinks); nudge attempts on a pending result, a reveal result, a foreign sender, and an unknown result id return one identical 400 body
  - _Requirements: 3.2, 3.5, 4.3, 8.2, 11.2, 11.3, 14.3, 16.3, 16.6, 21.1_

- [ ] 5. Write the property tests
  - Create `backend/tests/property/test_c12_api.py` with the required file header and Hypothesis strategies that produce valid C1 models; each test carries a `# Feature: c12-api-layer, Property {n}: {title}` comment and runs at least 100 examples
  - [ ] 5.1 Write `prop_error_envelope_total`
    - **Property 1: Every failure is the resting ErrorPayload**
    - **Validates: Requirements 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7**
  - [ ] 5.2 Write `prop_no_count_or_existence_leak`
    - **Property 2: No count or existence leakage**
    - **Validates: Requirements 17.1, 17.2, 17.3, 17.4, 17.5, 4.7**
  - [ ] 5.3 Write `prop_rate_limit_window`
    - **Property 3: The rate limiter never admits more than the limit per window**
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6**
  - [ ] 5.4 Write `prop_daily_cap_bound`
    - **Property 4: The daily cap is never exceeded and is all-or-nothing**
    - **Validates: Requirements 5.1, 5.2, 5.4, 5.6, 5.7**
  - [ ] 5.5 Write `prop_media_confined`
    - **Property 5: Media serving stays inside the media directory**
    - **Validates: Requirements 14.1, 14.2, 14.3, 14.4, 14.8**
  - [ ] 5.6 Write `prop_session_isolation`
    - **Property 6: Sessions are isolated**
    - **Validates: Requirements 3.4, 8.2, 12.4, 13.2, 13.4**
  - [ ] 5.7 Write `prop_session_header_validated`
    - **Property 7: Invalid session identities never reach the store**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.6**
  - [ ] 5.8 Write `prop_invalid_body_rejected_first`
    - **Property 8: Invalid bodies are rejected before any work**
    - **Validates: Requirements 7.1, 7.2, 9.2, 5.5, 16.3**
  - [ ] 5.9 Write `prop_demo_clock_is_now`
    - **Property 9: Product logic uses the demo clock only**
    - **Validates: Requirements 12.1, 12.2, 12.3, 20.1, 20.2**
  - [ ] 5.10 Write `prop_reveal_verbatim_and_stable`
    - **Property 10: Revealed words are returned verbatim and polls are stable**
    - **Validates: Requirements 8.4, 8.5, 8.6, 20.4, 21.2, 21.3**
  - [ ] 5.11 Write `prop_concurrent_requests_complete`
    - **Property 11: Concurrent requests never deadlock and never share a store**
    - **Validates: Requirements 19.1, 19.2, 19.3, 19.5, 7.9**
  - [ ] 5.12 Write `prop_registry_bounded`
    - **Property 12: Results registry is bounded and ordered**
    - **Validates: Requirements 8.8, 8.9, 7.7**

- [ ] 6. Write the integration dry run
  - Create `backend/tests/integration/test_c12_api_dry_run.py` with the required file header
  - Run the real C4, C11, C8, C10, C6, C7, and C2 with a fake C5 client and a fake `SenderFlow`: create a session, read state, run a strong-match check-in and poll to ready, run a none check-in and send a nudge, add a contribution and wait (bounded polling) until enrichment sets `reveal_safe`, set the clock and see a locked note unlock, reset, and confirm the seed state and clock return
  - _Requirements: 23.7_

- [ ] 7. Implement the building blocks
  - Create `backend/app/api/__init__.py` (header only), `deps.py` (`ApiSettings`, `ApiDependencies`, `SenderFlow`), `schemas.py` (`ContributionAcceptedResponse`, `NudgeRequest`, `NudgeAcceptedResponse`, `ResetResponse`), `limits.py` (`SlidingWindowLimiter`, `DailyCallCap`), `registry.py` (`SessionGate`, `ResultRegistry`, background task set), and `media.py` (`resolve_media_path`, media router), each with the required header, `COMPONENT`, `__all__`, and `IN` / `OUT` / `FAILS-WITH` docstrings
  - Take every time value from the injected callables. Make the limiter and cap fully synchronous with no suspension point
  - Make the media check pure and allow-list based exactly as in design.md
  - _Requirements: 4.1 to 4.7, 5.1 to 5.7, 7.7, 8.8, 8.9, 14.1 to 14.8, 19.6, 20.3, 22.1 to 22.7_

- [ ] 8. Implement errors, guard, and middleware
  - Create `backend/app/api/errors.py` (status table, `error_response`, handlers for `AppError`, `RequestValidationError`, Starlette `HTTPException`, and `Exception`), `guards.py` (the session guard dependency in the order header, `validate_session_id`, `manager.exists`, limiter), and `middleware.py` (`BodyLimitMiddleware` as pure ASGI that counts streamed bytes, and `NoStoreMiddleware` for `/api`)
  - The 422 handler must echo no input, field name, or location. Log each handled `AppError` once with `log_app_error`; log only the type name for other exceptions
  - _Requirements: 3.1 to 3.6, 4.2, 16.1 to 16.8, 18.1 to 18.5, 21.1_

- [ ] 9. Implement the routes
  - Create `backend/app/api/routes.py` with `build_api_router(deps, runtime)` implementing all endpoints of design.md as `async def`: session creation (with off-loop `cleanup_expired`), state, check-in start and poll, contributions with the background enrichment task, interview step, daily prompt, nudges, clock, and reset
  - Take the session lock before `manager.open` in every store-touching handler; read `now` from `repo.get_clock()`; close the sandbox before building any response; acquire Units only after the body validates
  - _Requirements: 2.1 to 2.6, 5.5, 6.1 to 6.4, 7.1 to 7.10, 8.1 to 8.9, 9.1 to 9.11, 10.1 to 10.8, 11.1 to 11.7, 12.1 to 12.5, 13.1 to 13.6, 19.1 to 19.5, 20.1, 20.2, 21.2, 21.3_

- [ ] 10. Implement the app factory
  - Create `backend/app/main.py` with `create_app(deps)`: validate dependencies in the order of Requirement 1.6, build the runtime objects, register middleware and handlers, include the API router and media router, add the JSON 404 fallback for `/api/{path:path}`, mount `StaticFiles(html=True)` last, disable docs and OpenAPI URLs, and add a lifespan that waits for background tasks for a bounded time, cancels the rest, and awaits `deps.client.aclose()`
  - _Requirements: 1.1 to 1.7, 9.11, 15.1 to 15.6, 19.4_

- [ ] 11. Implement the process entry point
  - In `backend/app/main.py` add `build_dependencies(root, env_file)` and `main(argv)` (`python -m backend.app.main --root <repo root> [--env-file <path>]`): take C3 config only through `snapshot_env`, `get_limit_config`, `get_db_config`, and `get_model_config`; derive the layout paths from the explicit `root`; build the C4 manager, the C5 client, the C11 resources, and the C7 prompt; supply `wall_clock` and `ticker` here and nowhere else; run `uvicorn`
  - Wire the C13 `SenderFlow` and C14 data only if those components exist. If they are missing, STOP and ask the user (VERIFY 1); do not stub them
  - _Requirements: 1.7, 20.3, 22.5_

- [ ] 12. Checkpoint: component check
  - Run `python scripts/verify.py --component c12` and fix failures at the root cause, without editing tests to fit the code
  - Ask the user if a test and a requirement disagree
  - _Requirements: 24.1_

- [ ] 13. Run the full verification and report
  - Run `python scripts/verify.py`
  - Paste its complete output verbatim in the completion report (max 15 lines of reporting plus the verbatim output): files created, assumptions, anything not done, and the VERIFY items from design.md that remain open
  - _Requirements: 24.2, 24.3, 24.4_

## Notes

- Tests are written before the implementation. Do not modify a test to make the implementation pass.
- Only `backend/app/api/*`, `backend/app/main.py`, and the C12 test files (`backend/tests/c12_helpers.py` and the four test files) may be created or edited.
- The last task (13) must stay last: it runs `python scripts/verify.py` and shows its verbatim output.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3", "4", "5.1", "5.2", "5.3", "5.4", "5.5", "5.6", "5.7", "5.8", "5.9", "5.10", "5.11", "5.12", "6"] },
    { "id": 3, "tasks": ["7"] },
    { "id": 4, "tasks": ["8"] },
    { "id": 5, "tasks": ["9"] },
    { "id": 6, "tasks": ["10"] },
    { "id": 7, "tasks": ["11"] },
    { "id": 8, "tasks": ["12"] },
    { "id": 9, "tasks": ["13"] }
  ]
}
```
