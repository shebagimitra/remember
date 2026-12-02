# Requirements Document

## Introduction

C11 (Pipeline Orchestrator) is the async coordinator of one recipient check-in, in `backend/app/harness/pipeline.py`. Given a `CheckinRequest`, an injected timestamp `now`, a C4 store handle, a C5 model client, and the fixed pipeline resources, it runs C2 (eligibility) concurrently with C8 (intent and scene direction), or skips C8 on the chip path and uses the fixed `ChipDefinition.preset_intent`. It then runs C9 (filter), C10 (fit decision), and C6 (trust layer) in a background task. It returns an immediate `RevealDirection` and a task that resolves to exactly one `CheckinResult`. Tier: MEDIUM. Rigor: STANDARD.

C11 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and its siblings C8 and C10: module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C11"`, argument validation before any work, `AppError` with component and step, no bare `except`, and the unit / adversarial / property test layout. The requirements derive from `docs/build_guide.md` section C11, blueprint sections 6.3, 7.1, 12.4, and 12.5, `.kiro/specs/c11-pipeline-orchestrator/design.md`, and the product and harness hard rules.

Semantics fixed by these requirements:

- `start_checkin` is `async`. It returns once C8 (or the chip lookup) and C2 have both finished. The remaining work (C9, C10, C6) runs in a task that C11 creates with `asyncio.create_task`.
- Every store read finishes before `start_checkin` returns. The background task makes no store call, because the C4 connection closes when the caller's `with` block ends.
- Every `CheckinResult` is built by C6 `verify_and_build_result`. C11 builds no payload text. The only exception is the last-resort `error_payload_from` call, which builds an `ErrorPayload` and never a `NonePayload`.
- `CheckinStart.direction` is `None` if and only if the intent stage failed. The result is then an `ErrorPayload`. No default scene is ever used.
- Argument validation raises `AppError` before anything starts. Every failure after validation becomes an `ErrorPayload` (or a `CrisisPayload` when the intent is a crisis).
- The eligibility step uses `EventContext(event_id=None, sender_filter_id=request.person_filter_id)`. It depends on the request only, never on C8 output.
- C11 calls C6 with `nudge_sender_id=None` and `nudge_id=checkin_id`. It persists nothing.
- The open items in design.md (VERIFY 1 to 8) are not requirements. They are reported, not resolved, by the builder.

## Glossary

- **Pipeline**: the coroutine `start_checkin(request, now, store, client, resources, checkin_id)` in `backend/app/harness/pipeline.py`.
- **Checkin_Request**: the frozen C1 model `CheckinRequest` with `recipient_id`, `text`, `chip_id`, and `person_filter_id`. Exactly one of `text` and `chip_id` is set.
- **Now**: the `now` argument, a timezone-aware `datetime` supplied by the caller from the demo clock.
- **Store**: the `CheckinStore` protocol (`list_people()` and `list_contributions_for_recipient(recipient_id)`), satisfied by the C4 `SandboxRepository`.
- **Model_Client**: the C5 `ModelClient` protocol, the only route to a product model.
- **Resources**: the frozen dataclass `PipelineResources` with `manifest`, `chips`, `intent_prompt`, and `fit_prompt`.
- **Checkin_Id**: the `checkin_id` argument, a non-empty string assigned by C12, used as the C6 `nudge_id`.
- **Checkin_Start**: the frozen dataclass `CheckinStart` with `direction` (`RevealDirection` or `None`) and `result` (an `asyncio.Task` resolving to a `CheckinResult`).
- **Direction**: `CheckinStart.direction`, the scene to start loading.
- **Result_Task**: `CheckinStart.result`.
- **Intent_Stage**: the step that yields an `IntentAndDirection`: C8 `read_intent` for a text request, or the chip preset for a chip request.
- **Eligibility_Stage**: the step that reads the recipient's contributions from the Store and applies C2 `eligible`.
- **Chip_Path**: a Checkin_Request with `chip_id` set.
- **Text_Path**: a Checkin_Request with `text` set.
- **Crisis_Intent**: an `IntentCard` with `crisis_flag` equal to `True`.
- **Checkin_Result**: the C1 union `RevealPayload | NonePayload | CrisisPayload | ErrorPayload`.
- **Resting_Message**: the fixed string `"The demo is resting right now. Please try again in a moment."`.
- **Error_Intent**: the private placeholder `IntentCard` passed to C6 only on an error path where no real intent exists.
- **Private_Content**: the check-in text, the `text`, `caption`, and `index_card` content of every Contribution, every prompt, every raw model reply, and every `message_dev` written by another component.
- **Pool_Size_Information**: any value, field, message, log entry, or observable behavior that reveals how many Contributions exist or whether any exist, beyond the Checkin_Result itself.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C11"`, used as the `component` of every App_Error raised by the Pipeline itself.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Argument validation

**User Story:** As a developer, I want a wrongly typed argument to fail loudly with a typed error that names the component and step, so that a fault is located quickly and never silently becomes a result.

#### Acceptance Criteria

1. IF `request` is not a Checkin_Request instance, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_request`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF Now is not a `datetime` or is timezone-naive, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_now`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF `store` does not provide a callable `list_people` and a callable `list_contributions_for_recipient`, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_store`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF `client` does not provide an awaitable `generate` method, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_client`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF Resources is not a `PipelineResources` instance, or its `manifest` is not a `SceneManifest`, or an element of its `chips` is not a `ChipDefinition`, or its `intent_prompt` or `fit_prompt` is not a non-blank `str`, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_resources`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. IF Checkin_Id is not a `str` or is an empty string, THEN THE Pipeline SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_checkin_id`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
7. WHEN more than one argument is invalid, THE Pipeline SHALL report the first invalid argument in the order request, now, store, client, resources, checkin_id.
8. WHEN the Pipeline detects an invalid argument, THE Pipeline SHALL raise the App_Error before it calls the Store, calls the Model_Client, or creates any task (property `prop_invalid_input_rejected_first`).
9. THE Pipeline SHALL raise no exception type other than App_Error for any argument values it rejects.

### Requirement 2: Intent stage on the text path

**User Story:** As a recipient who types how I feel, I want my words read once into an intent and a scene direction, so that the scene starts quickly and the match fits what I said.

#### Acceptance Criteria

1. WHEN the request is on the Text_Path, THE Pipeline SHALL call C8 `read_intent` exactly once, with the request `text` unchanged, the people list from the Store, `resources.manifest`, the Model_Client, and `resources.intent_prompt`.
2. WHEN C8 returns an `IntentAndDirection`, THE Pipeline SHALL use that value unchanged as the intent and direction of the check-in.
3. WHEN C8 raises an App_Error, THE Pipeline SHALL set `Checkin_Start.direction` to `None` and SHALL resolve Result_Task to an `ErrorPayload` built by C6 from that App_Error (Requirement 8).
4. THE Pipeline SHALL NOT repair, default, or substitute any field of the `IntentAndDirection` returned by C8.

### Requirement 3: Chip path

**User Story:** As a recipient who taps a chip, I want the scene to start immediately from a pre-written intent, so that no model wait comes before the scene.

#### Acceptance Criteria

1. WHEN the request is on the Chip_Path, THE Pipeline SHALL use the `preset_intent` of the chip in `resources.chips` whose `id` equals `request.chip_id` as the `IntentAndDirection`, unchanged (test `test_chip_path_skips_intent_model`).
2. WHEN the request is on the Chip_Path, THE Pipeline SHALL make no Model_Client call with `task` equal to `"intent_direction"`, and SHALL NOT call C8.
3. WHEN the request is on the Chip_Path, THE Pipeline SHALL set `Checkin_Start.direction` equal to `chip.preset_intent.direction`.
4. WHEN the request is on the Chip_Path, THE Pipeline SHALL pass `chip.preset_intent.intent` to C9, C10, and C6 as the intent, and SHALL pass `chip.label` to C10 as the check-in text.
5. IF no chip in `resources.chips` has an `id` equal to `request.chip_id`, or more than one does, THEN THE Pipeline SHALL treat the Intent_Stage as failed with an App_Error whose `component` is Component_Id, `step` is `resolve_chip`, `code` is `ErrorCode.VALIDATION_ERROR`, and `retryable` is `False`, and Requirement 2, criterion 3 SHALL apply.
6. WHEN the request is on the Chip_Path, THE Pipeline SHALL run the Eligibility_Stage, C9, C10, and C6 exactly as on the Text_Path.

### Requirement 4: Concurrent eligibility

**User Story:** As a recipient, I want the notes to be gathered while my words are being read, so that the reveal is not delayed by work that could overlap.

#### Acceptance Criteria

1. WHEN the request is on the Text_Path, THE Pipeline SHALL create the Intent_Stage task before the Eligibility_Stage task, and SHALL start both before it awaits either (test `test_eligibility_runs_parallel_with_intent`).
2. WHILE the Intent_Stage model call is in flight, THE Pipeline SHALL perform the Store contributions read and the C2 call (property `prop_eligibility_overlaps_intent`).
3. THE Eligibility_Stage SHALL read contributions with `store.list_contributions_for_recipient(request.recipient_id)` and SHALL call C2 `eligible` with that list, `request.recipient_id`, Now, and `EventContext(event_id=None, sender_filter_id=request.person_filter_id)`.
4. THE Eligibility_Stage SHALL NOT use the output of the Intent_Stage.
5. WHEN the Eligibility_Stage raises, THE Pipeline SHALL record the error and SHALL NOT cancel or fail the Intent_Stage.
6. WHEN the Intent_Stage fails, THE Pipeline SHALL let the Eligibility_Stage finish and SHALL ignore its value.

### Requirement 5: Immediate direction and background result

**User Story:** As the API layer (C12), I want the scene direction at once and the result later, so that I can answer the check-in request quickly and serve the result by polling.

#### Acceptance Criteria

1. THE Pipeline SHALL return a Checkin_Start only after the Intent_Stage and the Eligibility_Stage have both finished, whether by value or by error.
2. THE Pipeline SHALL create Result_Task with `asyncio.create_task` before it returns, so that C9, C10, and C6 run without the caller awaiting them.
3. THE Pipeline SHALL set `Checkin_Start.direction` to the direction of the `IntentAndDirection` when the Intent_Stage succeeded, and to `None` otherwise.
4. THE Pipeline SHALL make Result_Task resolve to exactly one Checkin_Result and SHALL NOT let Result_Task end with an exception (property `prop_pipeline_total`).
5. THE Pipeline SHALL make no Store call after `start_checkin` returns (test `test_store_not_called_after_start_returns`).
6. WHEN the recipient is not in the people list returned by the Store, THE Pipeline SHALL treat the check-in as failed with an App_Error whose `component` is Component_Id, `step` is `resolve_recipient`, `code` is `ErrorCode.VALIDATION_ERROR`, and `retryable` is `False`, SHALL set `direction` to `None`, and SHALL resolve Result_Task to an `ErrorPayload`.
7. WHEN the Store raises while the people list is read, THE Pipeline SHALL treat the check-in as failed in the same way, with that error.

### Requirement 6: Crisis short-circuit

**User Story:** As a recipient in distress, I want to be shown the human-support message at once, so that nothing else stands between me and help.

#### Acceptance Criteria

1. WHEN the Intent_Stage succeeded with a Crisis_Intent, THE Pipeline SHALL resolve Result_Task to the `CrisisPayload` that C6 returns for that intent (test `test_pipeline_crisis_short_circuit`).
2. WHEN the intent is a Crisis_Intent, THE Pipeline SHALL NOT call C9, SHALL NOT call C10, and SHALL make no Model_Client call after the Intent_Stage (property `prop_crisis_short_circuit`).
3. WHEN the intent is a Crisis_Intent, THE Pipeline SHALL call C6 with `decision` equal to `None`, an empty `CandidateShortlist`, and `error` equal to `None`.
4. WHEN the intent is a Crisis_Intent and the Eligibility_Stage raised, THE Pipeline SHALL still resolve Result_Task to a `CrisisPayload`.
5. WHEN the intent is a Crisis_Intent that came from a chip preset, THE Pipeline SHALL apply criteria 1 to 4.
6. WHEN the Intent_Stage failed, THE Pipeline SHALL NOT infer a crisis and SHALL follow Requirement 8.

### Requirement 7: Filter, fit, and trust

**User Story:** As a recipient, I want the right words chosen only from notes I am allowed to see, and verified by code, so that I never receive a wrong or private note.

#### Acceptance Criteria

1. WHEN the intent is not a Crisis_Intent and the Eligibility_Stage succeeded, THE Pipeline SHALL call C9 `build_shortlist` with the Eligible_List from C2 and the intent.
2. WHEN C9 returns a shortlist, THE Pipeline SHALL call C10 `decide_fit` with the check-in text (the request `text`, or `chip.label` on the Chip_Path), the intent, the shortlist, the Model_Client, and `resources.fit_prompt`.
3. WHEN C10 returns a Decision, THE Pipeline SHALL call C6 `verify_and_build_result` with that Decision, the shortlist, the intent, a people map built from the Store people list, `error` equal to `None`, `recipient_id` equal to `request.recipient_id`, `nudge_sender_id` equal to `None`, and `nudge_id` equal to Checkin_Id.
4. THE Pipeline SHALL resolve Result_Task to the first element of the tuple that C6 returns, and SHALL discard the second element.
5. THE Pipeline SHALL pass to C10 only the shortlist built by C9, and SHALL NOT pass any other Contribution, `index_card`, or pool-derived value to any model call.
6. THE Pipeline SHALL NOT inspect, compare, or rewrite `Decision.contribution_id`. C6 is the only check on shortlist membership.
7. WHEN C9 returns an empty shortlist, THE Pipeline SHALL still call C10 and C6 and SHALL NOT build a `NonePayload` itself.
8. WHEN C10 returns a Decision of tier `none`, or C6 downgrades a `near` Decision, THE Pipeline SHALL resolve Result_Task to the `NonePayload` that C6 returns.
9. WHEN a spoofed `contribution_id` (outside `allowed_ids`) reaches C6, THE Pipeline SHALL resolve Result_Task to an `ErrorPayload` with `code` equal to `ErrorCode.TRUST_VIOLATION` and no reveal (property `prop_reveal_is_verbatim_and_from_pool`).

### Requirement 8: Errors convert to ErrorPayload

**User Story:** As a recipient, I want a failure to be shown as the resting message and never as "nothing for you", so that an outage never looks like an empty answer.

#### Acceptance Criteria

1. IF any stage (store read, C2, C8, chip lookup, C9, C10, or C6) raises an App_Error, THEN THE Pipeline SHALL resolve Result_Task to an `ErrorPayload` built by C6 from that App_Error, unless Requirement 6 applies (test `test_pipeline_error_returns_error_payload`).
2. IF any stage raises an exception that is not an App_Error, THEN THE Pipeline SHALL convert it to an App_Error with `component` equal to Component_Id, `step` naming the stage, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`, chain the original exception with `raise ... from`, and apply criterion 1 to it.
3. THE `ErrorPayload` produced SHALL carry `message` equal to Resting_Message, and `code` and `retryable` equal to those of the originating App_Error (property `prop_failure_never_none`).
4. THE Pipeline SHALL NOT resolve Result_Task to a `NonePayload` for any run in which a stage raised.
5. WHEN no real intent exists because the Intent_Stage failed, THE Pipeline SHALL pass Error_Intent to C6 together with the error, and Error_Intent SHALL NOT appear in any log record, payload, or return value.
6. IF C6 itself raises an App_Error while building a result, THEN THE Pipeline SHALL call C6 again with `decision` equal to `None` and that App_Error as `error`, so that the result is an `ErrorPayload`.
7. IF the retry in criterion 6 raises as well, or any other exception escapes the final step, THEN THE Pipeline SHALL build the result with `error_payload_from`, and SHALL NOT let the exception end Result_Task.
8. THE Pipeline SHALL NOT catch `asyncio.CancelledError` or any other `BaseException` that is not an `Exception`.
9. THE Pipeline SHALL contain no bare `except`, no swallowed exception, no default scene, and no default or fallback decision.
10. WHEN the Model_Client raises an App_Error with code `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, `MODEL_PROVIDER_ERROR`, or `MODEL_INVALID_OUTPUT` in C8 or C10, THE Pipeline SHALL propagate that code to the `ErrorPayload` unchanged.

### Requirement 9: Injected time only

**User Story:** As a tester and a demo operator, I want the pipeline to depend only on the clock value I pass in, so that results are reproducible and the demo clock controls time.

#### Acceptance Criteria

1. THE Pipeline SHALL use Now as its only source of the current time, and SHALL pass it unchanged to C2.
2. WHEN the system clock is patched to return a time different from Now, THE Pipeline SHALL produce the same eligible set and the same result as with the unpatched clock (property `prop_now_is_injected`).
3. WHEN a contribution has `unlock_at` equal to Now, THE Pipeline SHALL treat it as eligible, because C2 does.
4. THE `pipeline.py` module SHALL contain no call to a system clock function, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`, and no call to `asyncio.sleep` or `asyncio.wait_for` that adds a timeout or delay of its own.

### Requirement 10: Privacy and no count or existence leakage

**User Story:** As a recipient and as a sender, I want nothing in the pipeline to reveal how many notes exist, whether any exist, or any private context, so that words arrive only when they fit.

#### Acceptance Criteria

1. THE Pipeline SHALL expose no count, total, pool size, eligible-list size, shortlist size, empty flag, rejected list, or rejection reason in `CheckinStart`, in any Checkin_Result, or in any App_Error it raises.
2. WHEN two pools lead to a model `none` decision or an empty shortlist under the same intent, THE Pipeline SHALL resolve Result_Task to equal `NonePayload` values (property `prop_none_result_is_pool_agnostic`).
3. THE Pipeline SHALL emit no log record, print output, or warning that contains Private_Content or Pool_Size_Information. A log record SHALL contain only the component, step, code, retryable flag, and a fixed message (property `prop_no_private_content_in_logs_or_errors`).
4. THE `message_dev` of every App_Error raised by the Pipeline itself SHALL be fixed text and SHALL contain no Private_Content and no Pool_Size_Information.
5. WHEN a non-App_Error exception is converted under Requirement 8, criterion 2, THE Pipeline SHALL include in `message_dev` only the exception type name, never its message.
6. THE Pipeline SHALL pass to the Model_Client, through C8 and C10, only the check-in text, the people list, the scene manifest, and the C9 shortlist. A note that is another recipient's, locked at Now, or `reveal_safe` equal to `False` SHALL NOT appear in any prompt (property `prop_only_eligible_notes_reach_the_model`).
7. THE Pipeline SHALL NOT copy `index_card`, `message_dev` of another component, or check-in text into any Checkin_Result.
8. THE Pipeline SHALL NOT read or return `written_at`.

### Requirement 11: Verbatim words and model proposes, code verifies

**User Story:** As a sender, I want only my own words shown, exactly as I left them, so that nothing is ever invented in my voice.

#### Acceptance Criteria

1. THE Pipeline SHALL build no text of its own for any Checkin_Result. Every payload SHALL come from C6.
2. WHEN a `RevealPayload` is returned, its `text` SHALL equal the `text` of exactly one Contribution that passed C2 and is in the C9 shortlist, and its `sender_name` SHALL equal the name of that Contribution's sender (property `prop_reveal_is_verbatim_and_from_pool`).
3. THE Pipeline SHALL pass every model output (the `IntentAndDirection` and the `Decision`) to the next step as the typed object returned by C8 and C10, and SHALL NOT parse model text.
4. THE Pipeline SHALL NOT call any product model SDK, and SHALL reach a model only through the injected Model_Client by way of C8 and C10.

### Requirement 12: Determinism and non-mutation

**User Story:** As a tester, I want equal inputs to give equal outputs and no hidden mutation, so that runs are reproducible.

#### Acceptance Criteria

1. WHEN the same arguments and the same scripted replies are supplied twice, THE Pipeline SHALL return equal `direction` values and Result_Task values that resolve to equal results (property `prop_pipeline_deterministic`).
2. THE Pipeline SHALL leave `request`, the people list, the contributions list, and every Contribution in it unmodified.
3. THE Pipeline SHALL keep no module-level mutable state between calls, so that two check-ins run concurrently do not affect each other.

### Requirement 13: Structure and project constraints

**User Story:** As the author of C12 and C18, I want C11 to follow the conventions of C2, so that it is easy to read and cannot break the build.

#### Acceptance Criteria

1. THE `pipeline.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`, in the style of `backend/app/harness/eligibility.py`.
2. THE function `start_checkin` SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code it raises.
3. THE `pipeline.py` module SHALL import only the Python standard library, `backend.app.contracts`, `backend.app.clock`, `backend.app.devlog`, the public functions of `backend.app.harness.eligibility`, `intent`, `filter`, `fit`, and `trust`, and the `ModelClient` protocol from `backend.app.models.adapter`.
4. THE `pipeline.py` module SHALL import no module of `backend.app.db`, no provider SDK, and no `os`, file, database, or network facility, and SHALL read no environment variable.
5. THE `pipeline.py` module SHALL expose no public name other than `start_checkin`, `PipelineResources`, `CheckinStart`, `CheckinStore`, and `COMPONENT`, set by `__all__`.
6. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/pipeline.py`.
7. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `pipeline.py` or for any C11 test file.
8. THE Pipeline SHALL pass `ruff` and strict `mypy` or `pyright` type checking, with every parameter and return type annotated.
9. THE `PipelineResources` and `CheckinStart` classes SHALL be frozen dataclasses and SHALL NOT be reachable from any API contract.
10. A real C4 `SandboxRepository` SHALL satisfy the `CheckinStore` protocol (test `test_sandbox_repository_satisfies_store_protocol`).

### Requirement 14: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C11 test suite SHALL contain tests named `test_chip_path_skips_intent_model`, `test_eligibility_runs_parallel_with_intent`, `test_pipeline_crisis_short_circuit`, and `test_pipeline_error_returns_error_payload`, satisfying Requirements 3, 4, 6, and 8 respectively.
2. THE C11 test suite SHALL contain a test named `test_eligibility_runs_parallel_with_intent` that fails against a sequential implementation, by making the fake client's intent reply wait (with a bounded timeout) for the Store contributions read.
3. THE C11 test suite SHALL contain Hypothesis property tests named `prop_pipeline_total`, `prop_failure_never_none`, `prop_crisis_short_circuit`, `prop_chip_never_calls_intent_model`, `prop_eligibility_overlaps_intent`, `prop_only_eligible_notes_reach_the_model`, `prop_reveal_is_verbatim_and_from_pool`, `prop_none_result_is_pool_agnostic`, `prop_now_is_injected`, `prop_invalid_input_rejected_first`, `prop_no_private_content_in_logs_or_errors`, and `prop_pipeline_deterministic`.
4. THE C11 test suite SHALL contain a full dry-run test with the real C2, C8, C9, C10, and C6 and a fake C5 and fake Store, covering a strong match, a none, a chip, a crisis, and a timeout error, and a parallel execution check.
5. THE C11 test suite SHALL contain adversarial tests for a spoofed `contribution_id`, a pool with locked, unsafe, and other-recipient notes, a crisis with a failing Store, injection-like check-in text, and a non-App_Error exception whose message holds note text.
6. THE C11 test suite SHALL contain one unit test per validation step in Requirement 1.
7. THE C11 test suite SHALL build every model from C1 fixture builders or Hypothesis strategies that produce valid C1 models, SHALL start every synthetic text with `FIXTURE:`, and SHALL NOT define fields that C1 does not define.
8. THE C11 test suite SHALL use the layout `backend/tests/unit/test_c11_pipeline.py`, `backend/tests/adversarial/test_c11_pipeline_adversarial.py`, `backend/tests/property/test_c11_pipeline.py`, and `backend/tests/integration/test_c11_pipeline_dry_run.py`, with shared helpers in `backend/tests/c11_helpers.py`.
9. THE C11 test suite SHALL open no network connection and SHALL call no real product model.

### Requirement 15: Verification

**User Story:** As the builder, I want one command to prove C11 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c11` runs, THE Verify_Runner SHALL run the C11 tests and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C11 included.
3. THE final task of the C11 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
