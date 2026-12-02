# Requirements Document

## Introduction

C2 (Eligibility) is a pure, deterministic filter in `backend/app/harness/eligibility.py`. Given a list of contributions, a recipient id, an injected timestamp `now`, and an event context, it returns the subset of contributions that are allowed to be considered for that recipient at that moment. It performs no I/O, no model calls, and no clock reads. Tier: MEDIUM. Rigor: FULL.

C2 is the golden component. Its file header, `IN/OUT/FAILS-WITH` docstrings, `AppError` style (component and step), and test layout (unit, adversarial, property) are the pattern that C3 to C14 copy. The requirements derive from `docs/build_guide.md` section C2, `docs/blueprint.md` sections 7.1 and 12.8, and the product hard rules on private context, zero count or existence leakage, and loud typed errors. The input and output types are the existing C1 contracts `Contribution` (`backend/app/contracts/contributions.py`), `EventContext` (`backend/app/contracts/pipeline.py`), and `AppError` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- A contribution passes only if every rule holds: addressed to the recipient, unlocked at `now`, `reveal_safe` is `True`, sender filter satisfied, event filter satisfied.
- `unlock_at` of `None` means unlocked. `unlock_at` equal to `now` means unlocked, because only `unlock_at > now` is locked.
- A `None` value in `EventContext.event_id` or `EventContext.sender_filter_id` means that filter is not applied.
- The check uses `Contribution.reveal_safe`. The `index_card` field is not read.

## Glossary

- **Eligibility_Filter**: the function `eligible(contributions, recipient_id, now, event_context)` in `backend/app/harness/eligibility.py`.
- **Contribution**: the frozen C1 model `Contribution` with fields `id`, `sender_id`, `recipient_id`, `type`, `text`, `media_path`, `caption`, `event_id`, `unlock_at`, `index_card`, and `reveal_safe`.
- **Event_Context**: the frozen C1 model `EventContext` with fields `event_id` and `sender_filter_id`, each a string or `None`.
- **Recipient_Id**: the `recipient_id` argument, the id of the person whose check-in is being served.
- **Now**: the `now` argument, a timezone-aware `datetime` supplied by the caller from the demo clock.
- **Eligible_List**: the `list[Contribution]` returned by the Eligibility_Filter.
- **Locked_Contribution**: a Contribution whose `unlock_at` is not `None` and is later than Now.
- **Unsafe_Contribution**: a Contribution whose `reveal_safe` is `False`.
- **App_Error**: the C1 exception `AppError` in `backend/app/contracts/errors.py`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C2"`, used as the `component` of every App_Error raised by the Eligibility_Filter.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.
- **Mutation_Runner**: the `mutmut` mutation testing tool.
- **Pool_Size_Information**: any value, field, message, log entry, or observable behavior that reveals how many Contributions were supplied or whether any exist beyond the Eligible_List itself.

## Requirements

### Requirement 1: Recipient addressing

**User Story:** As a recipient, I want to be offered only contributions written for me, so that another person's notes never reach me.

#### Acceptance Criteria

1. THE Eligibility_Filter SHALL include a Contribution in the Eligible_List only WHEN the `recipient_id` of that Contribution equals Recipient_Id.
2. FOR ALL pools of Contributions, Recipient_Ids, Now values, and Event_Contexts, THE Eligibility_Filter SHALL return an Eligible_List in which no Contribution has a `recipient_id` different from Recipient_Id (property `prop_wrong_recipient_never_eligible`).
3. WHEN Recipient_Id differs from the `recipient_id` of a Contribution only by letter case or surrounding whitespace, THE Eligibility_Filter SHALL exclude that Contribution.

### Requirement 2: Unlock time

**User Story:** As a sender, I want my notes to stay hidden until the time I chose, so that they arrive at the right moment.

#### Acceptance Criteria

1. WHEN the `unlock_at` of a Contribution is later than Now, THE Eligibility_Filter SHALL exclude that Contribution.
2. WHEN the `unlock_at` of a Contribution is earlier than Now, THE Eligibility_Filter SHALL include that Contribution if all other eligibility rules hold.
3. WHEN the `unlock_at` of a Contribution equals Now, THE Eligibility_Filter SHALL include that Contribution if all other eligibility rules hold.
4. WHEN the `unlock_at` of a Contribution is `None`, THE Eligibility_Filter SHALL treat that Contribution as unlocked.
5. FOR ALL pools, Recipient_Ids, Now values, and Event_Contexts, THE Eligibility_Filter SHALL return an Eligible_List that contains no Locked_Contribution (property `prop_locked_note_never_eligible`).
6. WHEN `unlock_at` and Now are expressed in different UTC offsets, THE Eligibility_Filter SHALL compare them as absolute instants.

### Requirement 3: Reveal safety

**User Story:** As a sender, I want notes flagged as not safe to reveal to stay private, so that sensitive words are never shown by accident.

#### Acceptance Criteria

1. WHEN the `reveal_safe` of a Contribution is `False`, THE Eligibility_Filter SHALL exclude that Contribution.
2. WHEN the `reveal_safe` of a Contribution is `False` and its `recipient_id`, `sender_id`, `event_id`, and `unlock_at` all satisfy the other eligibility rules, THE Eligibility_Filter SHALL still exclude that Contribution.
3. FOR ALL pools, Recipient_Ids, Now values, and Event_Contexts, THE Eligibility_Filter SHALL return an Eligible_List that contains no Unsafe_Contribution (property `prop_unsafe_note_never_eligible`).
4. THE Eligibility_Filter SHALL determine reveal safety from the `reveal_safe` field of the Contribution and SHALL ignore the `index_card` field of the Contribution.

### Requirement 4: Sender filter

**User Story:** As a recipient who asks for something from a specific person, I want only that person's notes considered, so that the answer matches my request.

#### Acceptance Criteria

1. WHILE the `sender_filter_id` of the Event_Context is not `None`, THE Eligibility_Filter SHALL include a Contribution only WHEN its `sender_id` equals `sender_filter_id`.
2. WHILE the `sender_filter_id` of the Event_Context is `None`, THE Eligibility_Filter SHALL apply no sender restriction.
3. WHEN a Contribution carries a `sender_id` that differs from `sender_filter_id` and carries text, `caption`, or `index_card` content that names the filtered sender, THE Eligibility_Filter SHALL exclude that Contribution.

### Requirement 5: Event filter

**User Story:** As a recipient reporting that an anticipated event has happened, I want only notes prepared for that event considered, so that the right words arrive at the right time.

#### Acceptance Criteria

1. WHILE the `event_id` of the Event_Context is not `None`, THE Eligibility_Filter SHALL include a Contribution only WHEN its `event_id` equals the `event_id` of the Event_Context.
2. WHILE the `event_id` of the Event_Context is not `None`, THE Eligibility_Filter SHALL exclude every Contribution whose `event_id` is `None`.
3. WHILE the `event_id` of the Event_Context is `None`, THE Eligibility_Filter SHALL apply no event restriction.
4. FOR ALL pools, Recipient_Ids, Now values, and Event_Contexts, THE Eligibility_Filter SHALL return an Eligible_List in which every Contribution satisfies the sender filter and the event filter of the Event_Context (property `prop_sender_and_event_filters_enforced`).

### Requirement 6: Output shape and ordering

**User Story:** As the author of the filter step (C9), I want a predictable, unmodified subset, so that downstream code can trust what it receives.

#### Acceptance Criteria

1. THE Eligibility_Filter SHALL return a new `list` of Contribution objects that are the same objects, unchanged, as those in the input list.
2. THE Eligibility_Filter SHALL preserve the relative order of Contributions from the input list in the Eligible_List.
3. THE Eligibility_Filter SHALL include in the Eligible_List every Contribution that satisfies all of Requirements 1 to 5, so that the Eligible_List equals the full set of passing Contributions and not a subset of it.
4. THE Eligibility_Filter SHALL leave the input list and every Contribution in it unmodified.
5. WHEN the same arguments are supplied twice, THE Eligibility_Filter SHALL return equal Eligible_Lists (determinism).
6. WHEN the input list contains two Contributions with the same `id`, THE Eligibility_Filter SHALL evaluate and include or exclude each of them independently.

### Requirement 7: Injected time only

**User Story:** As a tester and as a demo operator, I want eligibility to depend only on the clock value I pass in, so that results are reproducible and the demo clock controls time.

#### Acceptance Criteria

1. THE Eligibility_Filter SHALL use Now as its only source of the current time.
2. WHEN the system clock is patched to return a time different from Now, THE Eligibility_Filter SHALL return the same Eligible_List as it returns with the unpatched system clock (test `test_eligibility_uses_injected_now`).
3. THE `eligibility.py` module SHALL contain no call to a system clock function, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`.

### Requirement 8: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail loudly with a typed error that names the component and step, so that a fault is located quickly and never silently becomes an empty result.

#### Acceptance Criteria

1. IF Now is a timezone-naive `datetime`, THEN THE Eligibility_Filter SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_now`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF Now is not a `datetime` instance, THEN THE Eligibility_Filter SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_now`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF Recipient_Id is not a `str` or is an empty string, THEN THE Eligibility_Filter SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_recipient_id`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF an element of the input list is not a Contribution instance, THEN THE Eligibility_Filter SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_contributions`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF the Event_Context argument is not an Event_Context instance, THEN THE Eligibility_Filter SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_event_context`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. WHEN the Eligibility_Filter detects invalid input, THE Eligibility_Filter SHALL raise the App_Error before it evaluates any Contribution, regardless of the contents of the input list.
7. THE Eligibility_Filter SHALL raise no exception type other than App_Error for any argument values it rejects.
8. THE Eligibility_Filter SHALL contain no bare `except`, no swallowed exception, and no default or fallback value that replaces an invalid argument.

### Requirement 9: Empty pool

**User Story:** As the pipeline orchestrator (C11), I want an empty pool to produce an empty result, so that a recipient with no notes is handled like any other miss.

#### Acceptance Criteria

1. WHEN the input list is empty and all other arguments are valid, THE Eligibility_Filter SHALL return an empty list.
2. WHEN the input list is non-empty and no Contribution passes all rules, THE Eligibility_Filter SHALL return an empty list and SHALL NOT raise an error.
3. IF the input list is empty and Now is timezone-naive, THEN THE Eligibility_Filter SHALL raise the App_Error defined in Requirement 8, criterion 1.

### Requirement 10: No count or existence leakage

**User Story:** As a recipient, I want nothing about the eligibility step to reveal how many notes exist or whether any exist, so that I cannot learn what was left for me before it is revealed.

#### Acceptance Criteria

1. THE Eligibility_Filter SHALL return only the Eligible_List and SHALL return no count, total, pool size, rejected list, per-rule tally, or rejection reason.
2. THE Eligibility_Filter SHALL emit no log entry, print output, or warning that contains Pool_Size_Information or the content of a Contribution.
3. THE `message_dev` of every App_Error raised by the Eligibility_Filter SHALL contain no Pool_Size_Information and no Contribution `text`, `caption`, or `index_card` content.
4. WHEN two pools yield the same Eligible_List, THE Eligibility_Filter SHALL return equal results regardless of how many additional ineligible Contributions each pool contains.
5. THE `eligibility.py` module SHALL expose no public name other than `eligible` and, where defined, the Component_Id constant.

### Requirement 11: Golden-component structure and project constraints

**User Story:** As the author of components C3 to C14, I want C2 to demonstrate every project convention, so that I can copy it exactly.

#### Acceptance Criteria

1. THE `eligibility.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`, in the style of `backend/app/contracts/errors.py`.
2. THE Eligibility_Filter SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code that it raises.
3. THE `eligibility.py` module SHALL import only the Python standard library and the `backend.app.contracts` package.
4. THE `eligibility.py` module SHALL contain no read of an environment variable, no file, database, or network access, and no model call.
5. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/eligibility.py`.
6. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/eligibility.py` or for any test file added for C2.
7. THE Eligibility_Filter SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return type.
8. THE C2 test suite SHALL use the layout `backend/tests/unit/test_c02_eligibility.py`, `backend/tests/adversarial/test_c02_eligibility_adversarial.py`, and `backend/tests/property/test_c02_eligibility.py`.

### Requirement 12: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C2 test suite SHALL contain Hypothesis property tests named `prop_wrong_recipient_never_eligible`, `prop_locked_note_never_eligible`, `prop_unsafe_note_never_eligible`, and `prop_sender_and_event_filters_enforced`, each exercising Requirements 1, 2, 3, and 4 and 5 respectively.
2. THE C2 test suite SHALL contain a test named `test_eligibility_uses_injected_now` that satisfies Requirement 7, criterion 2.
3. THE C2 test suite SHALL contain unit tests for the empty pool (Requirement 9, criterion 1), for a pool in which nothing passes (Requirement 9, criterion 2), and for the timezone-naive Now App_Error (Requirement 8, criterion 1).
4. THE C2 test suite SHALL contain exactly five adversarial tests, and those tests SHALL cover the boundary `unlock_at` equal to Now, a spoofed sender whose content names the filtered sender, and a Contribution with `reveal_safe` equal to `False` and a matching event.
5. THE C2 test suite SHALL contain a property test that Eligible_Lists are order-preserving, a subset of the input, and equal to the full set of passing Contributions, using a simple reference implementation as the model (Requirement 6, criteria 2 and 3).
6. THE C2 test suite SHALL contain a property test that adding ineligible Contributions to a pool leaves the Eligible_List unchanged (Requirement 10, criterion 4).
7. THE C2 test suite SHALL build every Contribution and Event_Context from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
8. WHEN the Mutation_Runner runs against `backend/app/harness/eligibility.py` with the C2 test suite, THE C2 test suite SHALL kill every generated mutant, and any surviving mutant SHALL be recorded and justified as an equivalent mutant in `docs/failure_map.md`.

### Requirement 13: Verification

**User Story:** As the builder, I want one command to prove C2 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c02` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C2 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C2 included.
3. THE final task of the C2 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
