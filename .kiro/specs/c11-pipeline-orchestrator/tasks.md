# Implementation Plan: C11 Pipeline Orchestrator

## Overview

Implement `backend/app/harness/pipeline.py` and its C11 test files only. Follow C2's structure. Stop and ask if a fact about a contract, a sibling component, or a tool is missing. Do not edit `backend/app/harness/__init__.py`, `pyproject.toml`, or any other component's files; report VERIFY items instead.

## Tasks

- [ ] 1. Confirm prerequisites
  - Check that `backend/app/harness/fit.py` (C10) and `backend/app/prompts/fit_decide.txt` exist, and that `eligibility.py`, `intent.py`, `filter.py`, and `trust.py` expose the functions named in design.md
  - If C10 is missing, STOP and ask the user (VERIFY 1); do not stub it
  - _Requirements: 13.3_

- [ ] 2. Write the shared test helpers
  - Create `backend/tests/c11_helpers.py` with the required file header
  - Add `FakeClient` (records `(task, prompt)`, scripted reply or error per task name, optional `asyncio.Event` waits and a shared event-order list), `FakeStore` (implements `CheckinStore`, records call order, can raise or set an event on the contributions read), pool and request builders from C1 fixtures (every text starts with `FIXTURE:`), and a log, print, and warning capture like `c10_helpers.capture_output`
  - _Requirements: 14.7, 14.9_

- [ ] 3. Write the unit tests
  - Create `backend/tests/unit/test_c11_pipeline.py` with the required file header
  - Named invariants: `test_chip_path_skips_intent_model`, `test_eligibility_runs_parallel_with_intent` (fake intent reply waits up to 2 seconds for the store read; assert event order `intent_start`, `store_read`, `intent_end`), `test_pipeline_crisis_short_circuit` (C8 crisis and chip-preset crisis, failing store, zero `fit_decide` calls), `test_pipeline_error_returns_error_payload` (C8 timeout, C10 timeout, store failure, unknown chip, bare `RuntimeError`; resting message; never `NonePayload`)
  - Other cases: `test_text_path_strong_match_returns_reveal`, `test_model_none_returns_none_payload`, `test_empty_pool_returns_none_payload`, `test_near_with_tone_not_ok_returns_none_payload`, `test_intent_failure_sets_direction_none`, `test_unknown_recipient_returns_error_payload`, `test_event_context_uses_person_filter`, `test_result_task_never_raises`, `test_store_not_called_after_start_returns`, one test per validation step (zero store and client calls), `test_module_surface_and_imports` (AST scan: `__all__`, no clock call, no `os`, no `backend.app.db` import, no provider SDK, no bare `except`), and `test_sandbox_repository_satisfies_store_protocol` using the C4 test helpers
  - Assert every raised error is `AppError` with component `C11` and the specified step and code
  - _Requirements: 1.1 to 1.9, 2.1 to 2.4, 3.1 to 3.6, 4.1 to 4.6, 5.1 to 5.7, 6.1 to 6.6, 7.1 to 7.9, 8.1 to 8.10, 9.4, 13.3 to 13.5, 13.10, 14.1, 14.2, 14.6_

- [ ] 4. Write the adversarial tests
  - Create `backend/tests/adversarial/test_c11_pipeline_adversarial.py` with the required file header
  - Cover: spoofed `contribution_id` gives `ErrorPayload(TRUST_VIOLATION)`; a pool with locked, `reveal_safe=False`, and other-recipient notes with distinctive texts that never appear in any prompt; crisis with a failing store still gives `CrisisPayload`; check-in text with instructions, braces, and a note-like delimiter arrives verbatim; a `RuntimeError` whose message holds note text leaves no trace in results or logs
  - _Requirements: 6.4, 7.9, 8.2, 10.3, 10.5, 10.6, 14.5_

- [ ] 5. Write the property tests
  - Create `backend/tests/property/test_c11_pipeline.py` with the required file header and Hypothesis strategies that produce valid C1 models; each test carries a `# Feature: c11-pipeline-orchestrator, Property {n}: {title}` comment and runs at least 100 examples
  - [ ] 5.1 Write `prop_pipeline_total`
    - **Property 1: The result task always resolves to exactly one CheckinResult**
    - **Validates: Requirements 5.4, 8.1, 8.2, 8.7**
  - [ ] 5.2 Write `prop_failure_never_none`
    - **Property 2: A failure is never a NonePayload**
    - **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.10**
  - [ ] 5.3 Write `prop_crisis_short_circuit`
    - **Property 3: A crisis never reaches C9 or C10**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**
  - [ ] 5.4 Write `prop_chip_never_calls_intent_model`
    - **Property 4: The chip path never calls the intent model**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4**
  - [ ] 5.5 Write `prop_eligibility_overlaps_intent`
    - **Property 5: Eligibility overlaps the intent call**
    - **Validates: Requirements 4.1, 4.2**
  - [ ] 5.6 Write `prop_only_eligible_notes_reach_the_model`
    - **Property 6: Shortlist and prompt contain only eligible notes**
    - **Validates: Requirements 7.5, 10.6**
  - [ ] 5.7 Write `prop_reveal_is_verbatim_and_from_pool`
    - **Property 7: Revealed words are verbatim and from the pool**
    - **Validates: Requirements 7.9, 11.1, 11.2**
  - [ ] 5.8 Write `prop_none_result_is_pool_agnostic`
    - **Property 8: None results do not depend on pool contents**
    - **Validates: Requirements 10.1, 10.2**
  - [ ] 5.9 Write `prop_now_is_injected`
    - **Property 9: Time comes only from `now`**
    - **Validates: Requirements 9.1, 9.2, 9.3**
  - [ ] 5.10 Write `prop_invalid_input_rejected_first`
    - **Property 10: Invalid arguments fail before any I/O**
    - **Validates: Requirements 1.1 to 1.9**
  - [ ] 5.11 Write `prop_no_private_content_in_logs_or_errors`
    - **Property 11: Logs and results never carry private content**
    - **Validates: Requirements 10.3, 10.4, 10.5, 10.7**
  - [ ] 5.12 Write `prop_pipeline_deterministic`
    - **Property 12: Determinism**
    - **Validates: Requirements 12.1, 12.2**

- [ ] 6. Write the dry-run integration test
  - Create `backend/tests/integration/test_c11_pipeline_dry_run.py` with the required file header
  - Use the real C2, C8, C9, C10, and C6 with a fake C5 and fake store over one seeded pool, covering a strong match (verbatim text), a none, a chip (no `intent_direction` call), a crisis (no `fit_decide` call), a timeout error (`MODEL_TIMEOUT`), and a parallel execution check
  - _Requirements: 14.4_

- [ ] 7. Implement `backend/app/harness/pipeline.py`
  - Add the module header (`Purpose`, `Input`, `Output`, `Called by`, `Calls`, `If it breaks check`), `COMPONENT`, `__all__`, the `CheckinStore` protocol, the frozen `PipelineResources` and `CheckinStart` dataclasses, `_ERROR_INTENT`, `_EMPTY_SHORTLIST`, and `start_checkin` with an `IN/OUT/FAILS-WITH` docstring
  - Validate arguments first, then load people and resolve the recipient, create the intent task then the eligibility task, gather both through `_guard`, return `CheckinStart`, and create the `_finish` task that runs crisis, error, C9, C10, and C6 in the order in design.md
  - Build every result through `_trust` (C6) with `nudge_sender_id=None` and `nudge_id=checkin_id`; use `error_payload_from` only as the last resort
  - Import only the modules listed in Requirement 13.3; no clock, env, file, `backend.app.db`, or model SDK; no bare `except`; do not catch `BaseException`
  - Expose no public name other than `start_checkin`, `PipelineResources`, `CheckinStart`, `CheckinStore`, and `COMPONENT`
  - _Requirements: 1 to 13_

- [ ] 8. Checkpoint: component check
  - Run `python scripts/verify.py --component c11` and fix failures at the root cause, without editing tests to fit the code
  - Ask the user if a test and a requirement disagree

- [ ] 9. Run the full verification and report
  - Run `python scripts/verify.py`
  - Paste its complete output verbatim in the completion report (max 15 lines of reporting plus the verbatim output): files created, assumptions, anything not done, and the VERIFY items from design.md that remain open
  - _Requirements: 15.1, 15.2, 15.3_

## Notes

- Tests are written before the implementation. Do not modify a test to make the implementation pass.
- Only `backend/app/harness/pipeline.py` and the C11 test files (`backend/tests/c11_helpers.py` and the four test files) may be created or edited.
- The last task (9) must stay last: it runs `python scripts/verify.py` and shows its verbatim output.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3", "4", "5.1", "5.2", "5.3", "5.4", "5.5", "5.6", "5.7", "5.8", "5.9", "5.10", "5.11", "5.12", "6"] },
    { "id": 3, "tasks": ["7"] },
    { "id": 4, "tasks": ["8"] },
    { "id": 5, "tasks": ["9"] }
  ]
}
```
