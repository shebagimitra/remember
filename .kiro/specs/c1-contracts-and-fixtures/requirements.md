# Requirements Document

## Introduction

C1 (Contracts & Fixtures) defines every shared data contract in Remember as a strict Pydantic v2 model in `backend/app/contracts/`. It also defines the controlled vocabularies, the typed `AppError`, and one `FIXTURE:` builder per model, so every other component can be built and tested on its own. Tier: HEAVY. Rigor: FULL. These requirements are derived from `design.md` and `docs/build_guide.md` section 1, and they enforce the product hard rules on verbatim human words, zero count leakage, private context, and loud typed errors.

## Glossary

- **Contracts_Package**: the Python package `backend/app/contracts/`.
- **Contract_Model**: any Pydantic model defined in the Contracts_Package that derives from `ContractModel`.
- **Vocabulary_Enum**: any enum defined in `backend/app/contracts/vocab.py`.
- **Fixture_Registry**: the mapping `FIXTURES` in `backend/app/contracts/fixtures.py`, from fixture name to validated Contract_Model instance.
- **Fixture_Builder**: a `make_<model>(**overrides)` function in `fixtures.py`.
- **App_Error**: the typed exception class `AppError` in `backend/app/contracts/errors.py`.
- **Resting_Message**: the exact string `The demo is resting right now. Please try again in a moment.`
- **Checkin_Result**: the discriminated union (on `kind`) of `RevealPayload`, `NonePayload`, `CrisisPayload`, and `ErrorPayload`.
- **Count_Field**: a field whose name or numeric type reveals or implies how many notes exist, the size of a candidate pool, or whether any exist.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Strict schema validation

**User Story:** As a component author, I want every contract to reject anything it does not declare, so that malformed or smuggled data never crosses a component boundary.

#### Acceptance Criteria

1. WHEN a payload contains a key that is not a declared field of a Contract_Model, at any nesting level, THE Contract_Model SHALL raise a `pydantic.ValidationError`.
2. WHEN a payload supplies a value of the wrong scalar type for a boolean, integer, or string field (for example the string `"true"`, the integer `1` for a boolean, or the string `"3"` for an integer), THE Contract_Model SHALL raise a `pydantic.ValidationError` without coercing the value.
3. WHEN code assigns to a field of a validated Contract_Model instance, THE Contract_Model SHALL raise an error and leave the instance unchanged.
4. WHEN a Contract_Model instance is passed as a field value of another Contract_Model, THE parent Contract_Model SHALL validate that instance again.
5. WHEN validation fails, THE Contract_Model SHALL raise only `pydantic.ValidationError` and SHALL NOT substitute default or repaired values.

### Requirement 2: Controlled vocabularies

**User Story:** As a harness author, I want one authoritative set of enums, so that filters and routing never depend on free text.

#### Acceptance Criteria

1. THE Contracts_Package SHALL define the Vocabulary_Enums `EmotionalJob`, `Situation`, `Tone`, `IntentPreference`, `SceneId`, `PaletteId`, `SpeedId`, `AccessoryId`, `GhostMoodId`, `DecisionTier`, `ContributionType`, and `ErrorCode` with exactly the members listed in `docs/build_guide.md` section 1.1.
2. WHEN a payload supplies, for a Vocabulary_Enum field, a string that is not an exact member value (including a different letter case, leading or trailing whitespace, or a non-string value), THE Contract_Model SHALL raise a `pydantic.ValidationError`.
3. THE `SceneId` members SHALL equal the set of scene ids found in the scene manifests under `assets/scenes/`, and the `PaletteId`, `SpeedId`, `AccessoryId`, and `GhostMoodId` members SHALL include every value those manifests list.
4. THE Contracts_Package SHALL expose `FIXTURE_ENUMS`, a mapping from each Vocabulary_Enum name to a tuple containing every member of that enum.

### Requirement 3: Typed errors

**User Story:** As a developer, I want every failure to be a typed error that names its component and step, so that I can locate a fault without exposing details to the user.

#### Acceptance Criteria

1. THE `ErrorInfo` model SHALL contain `component`, `step`, `code`, `message_dev`, `user_message`, and `retryable`, and SHALL reject an empty or whitespace-containing `component` or `step`.
2. THE `user_message` of `ErrorInfo` and the `message` of `ErrorPayload` SHALL each accept only the Resting_Message, and a payload with any other string SHALL raise a `pydantic.ValidationError`.
3. THE App_Error SHALL be an `Exception` subclass that is constructed with the keyword arguments `component`, `step`, `code`, `message_dev`, and `retryable`, and SHALL expose them and a fixed `user_message`.
4. WHEN `error_payload_from(err)` is called with an App_Error, THE Contracts_Package SHALL return an `ErrorPayload` carrying only `code`, `retryable`, and the Resting_Message, and SHALL NOT include `message_dev`, `component`, or `step`.
5. THE string form of an App_Error SHALL include its component, step, and code name so that a log line identifies the failing step.

### Requirement 4: People and contribution contracts

**User Story:** As a component author, I want exact contracts for people, notes, and index cards, so that sender words stay verbatim and private data stays typed.

#### Acceptance Criteria

1. THE Contracts_Package SHALL define `Person` (non-blank `name`) and `Relationship` with the fields in `docs/build_guide.md` section 1.3.
2. WHEN a `Contribution` or `ContributionCreate` is validated, THE Contract_Model SHALL store `text` exactly as supplied, without stripping or normalizing it, and SHALL reject text that is empty, whitespace-only, or contains a NUL character.
3. WHEN `sender_id` equals `recipient_id` in a `Contribution`, `ContributionCreate`, or `Relationship`, THE Contract_Model SHALL raise a `pydantic.ValidationError`.
4. WHEN `unlock_at` (or any `now` field) is a datetime without timezone information, THE Contract_Model SHALL raise a `pydantic.ValidationError`.
5. THE `IndexCard` model SHALL accept only Vocabulary_Enum members in `emotional_jobs`, `suits`, `avoid_when`, and `tone`, and SHALL reject a blank `summary`.
6. THE `Contribution` and `ContributionCreate` models SHALL NOT define a `written_at` field.

### Requirement 5: Intent, direction, and interaction contracts

**User Story:** As a pipeline author, I want typed intent and scene-direction data, so that the model's output can be parsed once and trusted afterwards.

#### Acceptance Criteria

1. THE Contracts_Package SHALL define `IntentCard` with the fields in `docs/build_guide.md` section 1.6, and SHALL reject a blank `topic_label`.
2. THE `RevealDirection` model SHALL contain only Vocabulary_Enum fields and `caption_id`, and SHALL reject a `caption_id` outside 0 to 5 inclusive or of a non-integer type.
3. THE `IntentAndDirection` model SHALL contain exactly `intent` and `direction`.
4. THE Contracts_Package SHALL define `InterviewStepRequest`, `InterviewStepResponse`, `DailyPromptCard`, `NudgeRecord`, `ClockState`, and `ChipDefinition` with the fields in `docs/build_guide.md` section 1.10, and `InterviewStepRequest.action` SHALL accept only `answer`, `skip`, and `stop`.

### Requirement 6: Pipeline and shortlist contracts

**User Story:** As the author of the trust layer, I want a shortlist that cannot be built inconsistently, so that any chosen id can be checked against it.

#### Acceptance Criteria

1. WHEN a `CandidateShortlist` is validated, THE Contract_Model SHALL require at most 8 candidates, unique candidate ids, `reveal_safe` true on every candidate, and `allowed_ids` equal to the set of candidate ids.
2. THE Contracts_Package SHALL define `EventContext` with optional `event_id` and `sender_filter_id`.

### Requirement 7: Decision contract

**User Story:** As the author of the fit step, I want the decision shape to make invalid choices impossible, so that a `none` decision can never point to a note.

#### Acceptance Criteria

1. WHEN a `Decision` has `decision` equal to `none` and a non-null `contribution_id`, or has `decision` equal to `strong` or `near` and a null, empty, or whitespace-only `contribution_id`, THE Decision model SHALL raise a `pydantic.ValidationError`.
2. THE `Decision` model SHALL contain exactly `decision`, `contribution_id`, `reason`, and `tone_ok`, and SHALL accept only `strong`, `near`, or `none` for `decision`.

### Requirement 8: Check-in result contracts

**User Story:** As a recipient, I want revealed content to be exactly what the sender wrote with nothing else attached, so that I never see dates, private tags, or generated words.

#### Acceptance Criteria

1. THE `RevealPayload` model SHALL NOT define a `written_at` field, and WHEN a payload supplies `written_at`, THE `RevealPayload` SHALL raise a `pydantic.ValidationError`.
2. THE `RevealPayload` model SHALL define exactly the fields `kind`, `tier`, `framing`, `sender_name`, `type`, `text`, `media_url`, and `caption`, and no field carrying an index card, summary, `reveal_safe` flag, or check-in text.
3. THE `RevealPayload` model SHALL store `text` exactly as supplied, without stripping or normalizing it.
4. WHEN a payload for the Checkin_Result has a missing, unknown, or mismatched `kind`, THE `CHECKIN_RESULT_ADAPTER` SHALL raise a `pydantic.ValidationError`.
5. WHEN a `RevealPayload` has `tier` equal to `strong` and a non-null `framing`, THE `RevealPayload` SHALL raise a `pydantic.ValidationError`.
6. THE Contracts_Package SHALL define `NonePayload` (`message`, `nudge_eligible`), `CrisisPayload` (`message`), and `ErrorPayload` (`code`, `message`, `retryable`) with the fields in `docs/build_guide.md` section 1.9.

### Requirement 9: No count or existence leakage

**User Story:** As a recipient, I want nothing in any response to hint how many notes exist or whether any exist, so that the product never reveals the pool.

#### Acceptance Criteria

1. THE `Decision`, every Checkin_Result variant, `CheckinPollResponse`, `CheckinAcceptedResponse`, `SessionResponse`, and `AppStateResponse` SHALL NOT define, at any nesting level, a field whose name is or contains the word `count`, `counts`, `total`, `size`, `num`, `number`, `n`, `pool`, `remaining`, `available`, `len`, or `length`.
2. THE `Decision` and every Checkin_Result variant SHALL NOT define any field of type `int` or `float`.
3. THE `CandidateShortlist` model SHALL NOT be reachable from any model in `backend/app/contracts/api.py`.

### Requirement 10: API contracts

**User Story:** As the author of the API layer, I want request and response contracts that reject empty or inconsistent input at the boundary.

#### Acceptance Criteria

1. WHEN a `CheckinRequest` has both or neither of `text` and `chip_id`, or has blank `text`, or has an empty `chip_id`, THE `CheckinRequest` SHALL raise a `pydantic.ValidationError`.
2. WHEN a `CheckinPollResponse` has `status` equal to `ready` and a null `result`, or `status` equal to `pending` and a non-null `result`, THE `CheckinPollResponse` SHALL raise a `pydantic.ValidationError`.
3. THE `AppStateResponse` SHALL contain `people`, `relationships`, `now`, and `chips`, and SHALL NOT contain any contribution list or count.
4. THE Contracts_Package SHALL define `SessionResponse` and `CheckinAcceptedResponse` with the fields in `docs/build_guide.md` section 1.11.

### Requirement 11: Scene manifest and eval contracts

**User Story:** As the author of the asset checker and eval harness, I want typed manifest and eval shapes, so that drift is caught by validation.

#### Acceptance Criteria

1. WHEN a `SceneManifest` is validated, THE Contract_Model SHALL require scene ids that are unique and equal to the set of `SceneId` members, and each `SceneEntry` SHALL require exactly 6 captions and at least one palette.
2. THE Contracts_Package SHALL define `EvalScenario`, `EvalRunResult`, and `EvalSummaryReport` with the fields in `docs/build_guide.md` section 1.12, and `EvalScenario.split` SHALL accept only `dev` or `heldout`.

### Requirement 12: Fixtures

**User Story:** As a component author, I want a valid, clearly synthetic example of every contract, so that I can build and test without real data.

#### Acceptance Criteria

1. THE Fixture_Registry SHALL contain a validated instance for every Contract_Model and every Checkin_Result variant, and each instance SHALL equal the result of validating its own `model_dump(mode="json")`.
2. THE Fixture_Registry instances SHALL equal the result of validating their own `model_dump_json()` output through `model_validate_json`.
3. THE Contracts_Package SHALL fail its own test suite WHEN a public Contract_Model has no entry in the Fixture_Registry.
4. THE free-text fields of every fixture instance SHALL begin with `FIXTURE:` (identifiers, enum values, URLs, paths, and `Literal` fields are exempt).
5. WHEN a Fixture_Builder receives an override that violates its model, THE Fixture_Builder SHALL raise a `pydantic.ValidationError` and SHALL NOT repair the value.
6. THE Fixture_Builder for each model SHALL build its instance through `model_validate` and SHALL NOT use `model_construct`.

### Requirement 13: Repository conventions and isolation

**User Story:** As the maintainer, I want C1 to follow the golden-component structure and the tooling rules, so that every later component can copy it.

#### Acceptance Criteria

1. THE Contracts_Package SHALL place every module in `backend/app/contracts/`, and every module other than `__init__.py` SHALL start with a docstring containing `Purpose:`, `Input:`, `Output:`, `Called by:`, `Calls:`, and `If it breaks check:`.
2. THE Contracts_Package SHALL import only the Python standard library, `pydantic`, and its own modules.
3. THE source under `backend/app/` SHALL NOT call `model_construct` or `model_copy(update=...)` on a Contract_Model.
4. THE Contracts_Package SHALL NOT read environment variables, read or write files, or define default paths.
5. THE Contracts_Package SHALL pass `mypy` under the strict settings in `pyproject.toml` and SHALL pass `ruff` with the repository configuration.
6. IF a required development dependency (`pydantic`, `hypothesis`, `pytest`, `pytest-asyncio`, `mypy`, `ruff`, `import-linter`) is not installed or declared, THEN the builder SHALL stop and report the gap instead of editing `pyproject.toml` or substituting a different tool.

### Requirement 14: Tests and verification

**User Story:** As the maintainer, I want the invariants proven by named tests that run on every verify, so that "done" is shown by command output.

#### Acceptance Criteria

1. THE test suite SHALL include tests named `test_no_count_fields_in_contracts`, `test_reveal_payload_omits_written_at`, `test_extra_fields_rejected`, and `test_all_fixtures_validate`.
2. THE test suite SHALL include unit tests for valid and invalid payloads of every model, enum rejection, `Decision(none)` with a non-null id rejected, and an empty `CheckinRequest` rejected.
3. THE test suite SHALL include exactly five adversarial schema-bypass tests in `backend/tests/adversarial/test_c01_schema_bypass.py`, and Hypothesis property tests in `backend/tests/property/test_c01_props.py`.
4. THE name of every C1 test file SHALL contain `c01`, so that `python scripts/verify.py --component c01` selects them.
5. WHEN the builder finishes, THE Verify_Runner (`python scripts/verify.py`) SHALL exit with code 0, and its verbatim output SHALL be shown in the final report.
