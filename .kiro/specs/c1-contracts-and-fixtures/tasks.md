# Implementation Plan: C1 Contracts & Fixtures

## Overview

Build `backend/app/contracts/` in Python with Pydantic v2, following the golden-component conventions (module headers, `IN/OUT/FAILS-WITH` docstrings, typed errors, test layout under `backend/tests/{unit,property,adversarial}`). Tests are written first from the requirements and design (Task 2) and then the implementation is built to pass them (Tasks 3 to 8). The builder must not edit the tests. All C1 test file names contain `c01`. The last task runs `python scripts/verify.py` and shows its output.

## Tasks

- [ ] 1. Preflight: confirm the environment and conventions
  - Confirm `pydantic>=2`, `hypothesis`, `pytest`, `pytest-asyncio`, `mypy`, `ruff`, and `import-linter` are installed (for example `python -m pip list`).
  - Confirm `python scripts/verify.py --fast` runs on the current skeleton.
  - If any dependency is missing or undeclared in `pyproject.toml`, STOP and report it. Do not edit `pyproject.toml` or `scripts/` (C0 files).
  - _Requirements: 13.6_

- [ ] 2. Write the C1 tests before the implementation (test-writer; the builder must not edit these files)
  - [ ] 2.1 Write `backend/tests/unit/test_c01_vocab.py`
    - Check each Vocabulary_Enum has exactly the members in `docs/build_guide.md` section 1.1.
    - Check `FIXTURE_ENUMS` covers every member of every enum.
    - Write `test_scene_vocab_matches_scene_assets`, reading the four `assets/scenes/load_screen_bundles/*/assets/scenes/scenes.json` files (union of `id` equals `set(SceneId)`; palettes, speeds, accessories, and ghost moods are covered by the matching enums).
    - Write `test_consolidated_manifest_validates` for `assets/scenes/scenes.json`: it must call `pytest.skip` with an explicit reason while that file does not exist (see design Open Item 3), and validate through `SceneManifest` once it does.
    - _Requirements: 2.1, 2.3, 2.4_
  - [ ] 2.2 Write `backend/tests/unit/test_c01_models.py`
    - One valid and one invalid payload per validator in the design's Data Models table.
    - `test_enum_rejection`: unknown value, upper-case, padded, and integer inputs for each enum-typed field.
    - `test_decision_none_with_id_rejected`, `test_empty_checkin_request_rejected` (neither field, both fields, blank text, empty `chip_id`).
    - `AppError` tests: construction, empty `component`/`step` rejected, `str()` format, fixed `user_message`, `error_payload_from` hides `message_dev`, `component`, and `step` (`test_error_user_message_fixed`, `test_error_payload_hides_dev_detail`).
    - `test_checkin_result_discriminator`, `test_shortlist_invariants`, and `CheckinPollResponse` status/result consistency.
    - _Requirements: 1.5, 3.1, 3.2, 3.3, 3.4, 3.5, 4.1, 4.2, 4.3, 4.4, 4.5, 5.1, 5.2, 5.4, 6.1, 7.1, 7.2, 8.4, 8.5, 8.6, 10.1, 10.2, 11.1, 11.2, 2.2_
  - [ ] 2.3 Write `backend/tests/unit/test_c01_fixtures.py`
    - `test_all_fixtures_validate`: dict round trip and JSON round trip for every entry in `FIXTURES`.
    - `test_every_contract_has_fixture`: introspect all public `ContractModel` subclasses and every `CheckinResult` variant.
    - `test_fixture_text_is_marked`: free-text fields start with `FIXTURE:` (identifiers, enums, URLs, paths, `Literal` fields exempt).
    - Builder override tests: valid override applies, invalid override raises `ValidationError`.
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5_
  - [ ] 2.4 Write `backend/tests/unit/test_c01_invariants.py`
    - `test_extra_fields_rejected` over every model (top level and nested).
    - `test_no_count_fields_in_contracts` using the design's `scanForCountFields` algorithm, plus the numeric-field rule for `Decision` and each `CheckinResult` variant.
    - `test_shortlist_not_in_api_models` (type-graph walk of `api.py` models).
    - `test_reveal_payload_omits_written_at` and `test_reveal_payload_field_snapshot` (exact field set).
    - `test_contracts_import_isolation`, `test_no_validation_bypass_in_source` (AST scan of `backend/app/`), and a check that `contracts/` has no `os.environ`, `os.getenv`, `open(`, or `Path(` use.
    - Frozen-instance assignment raises; `revalidate_instances` rejects a nested `model_construct` object.
    - _Requirements: 1.1, 1.3, 1.4, 8.1, 8.2, 9.1, 9.2, 9.3, 13.2, 13.3, 13.4, 14.1_
  - [ ] 2.5 Write `backend/tests/property/test_c01_props.py` (Hypothesis)
    - [ ]* 2.5.1 Write property test for extra-key rejection
      - **Property 1: Strictness**
      - **Validates: Requirements 1.1, 1.5**
    - [ ]* 2.5.2 Write property test for fixture round trip
      - **Property 2: Fixtures valid**
      - **Validates: Requirements 12.1, 12.2**
    - [ ]* 2.5.3 Write property test for the Decision biconditional
      - **Property 9: Decision biconditional**
      - **Validates: Requirements 7.1**
    - [ ]* 2.5.4 Write property test for verbatim text preservation
      - **Property 10: Verbatim text**
      - **Validates: Requirements 4.2, 8.3**
    - [ ]* 2.5.5 Write property test for the exactly-one check-in rule
      - **Property 11: Exactly-one check-in**
      - **Validates: Requirements 10.1**
    - [ ]* 2.5.6 Write property test for closed vocabularies
      - **Property 12: Vocabulary closed**
      - **Validates: Requirements 2.2**
    - [ ]* 2.5.7 Write property test for shortlist consistency
      - **Property 13: Shortlist consistency**
      - **Validates: Requirements 6.1**
    - [ ]* 2.5.8 Write property test for `written_at` absence in dumps
      - **Property 7: No `written_at`**
      - **Validates: Requirements 8.1**
  - [ ] 2.6 Write `backend/tests/adversarial/test_c01_schema_bypass.py` with exactly five tests
    - `test_adv_extra_field_smuggling`, `test_adv_type_coercion_bypass`, `test_adv_discriminator_confusion`, `test_adv_cross_field_bypass`, `test_adv_text_and_vocab_bypass`, as specified in the design's Adversarial tests table.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.2, 3.2, 4.2, 4.3, 4.4, 6.1, 7.1, 8.4, 8.5, 10.1, 10.2, 14.3_
  - Confirm the new tests are collected and fail only because the modules do not exist yet (`python -m pytest backend/tests -k c01 --collect-only`).

- [ ] 3. Implement the foundation modules
  - [ ] 3.1 Create `backend/app/contracts/_base.py`
    - Define `ContractModel` (`extra="forbid"`, `frozen=True`, `revalidate_instances="always"`, `validate_default=True`, `str_strip_whitespace=False`), and the `Id`, `Text`, and `Label` aliases with the NUL and blank checks.
    - Add the six-field module header and `IN/OUT/FAILS-WITH` docstrings.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 4.2, 13.1_
  - [ ] 3.2 Create `backend/app/contracts/vocab.py`
    - Define the 12 `StrEnum` classes with the exact members from `docs/build_guide.md` section 1.1, and `FIXTURE_ENUMS`.
    - _Requirements: 2.1, 2.2, 2.4, 13.1_
  - [ ] 3.3 Create `backend/app/contracts/errors.py`
    - Define `RESTING_MESSAGE`, `RestingMessage`, `ErrorInfo`, and `AppError` (keyword-only constructor, read-only properties, `__str__` with component, step, and code).
    - _Requirements: 3.1, 3.2, 3.3, 3.5, 13.1_

- [ ] 4. Checkpoint: foundation tests pass
  - Run `python -m pytest backend/tests/unit/test_c01_vocab.py -k "not consolidated"` and `python -m mypy backend/app/contracts`. Ask the user if questions arise.

- [ ] 5. Implement the data contracts
  - [ ] 5.1 Create `backend/app/contracts/people.py` (`Person`, `Relationship`)
    - _Requirements: 4.1, 4.3, 13.1_
  - [ ] 5.2 Create `backend/app/contracts/contributions.py` (`IndexCard`, `Contribution`, `ContributionCreate`)
    - Verbatim `text`, `AwareDatetime` for `unlock_at`, sender and recipient differ, no `written_at`.
    - _Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 13.1_
  - [ ] 5.3 Create `backend/app/contracts/intent.py` (`IntentCard`, `RevealDirection`, `IntentAndDirection`)
    - `caption_id` as `StrictInt` in 0 to 5; `RevealDirection` has no free-text field.
    - _Requirements: 5.1, 5.2, 5.3, 13.1_
  - [ ] 5.4 Create `backend/app/contracts/pipeline.py` (`EventContext`, `CandidateShortlist`)
    - Validator for size, unique ids, `reveal_safe`, and `allowed_ids` equality.
    - _Requirements: 6.1, 6.2, 13.1_

- [ ] 6. Implement `backend/app/contracts/decision.py`
  - Define `Decision` (none-iff-no-id validator), `RevealPayload` (no `written_at`; strong forbids `framing`), `NonePayload`, `CrisisPayload`, `ErrorPayload`, the discriminated `CheckinResult`, `CHECKIN_RESULT_ADAPTER`, and `error_payload_from`.
  - Confirm no `int`, `float`, or count-like field exists on `Decision` or any variant.
  - _Requirements: 3.4, 7.1, 7.2, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 9.1, 9.2, 13.1_

- [ ] 7. Implement the interaction, API, scene, and eval contracts
  - [ ] 7.1 Create `backend/app/contracts/interactions.py`
    - `InterviewStepRequest`, `InterviewStepResponse`, `DailyPromptCard`, `NudgeRecord`, `ClockState`, `ChipDefinition`.
    - _Requirements: 5.4, 13.1_
  - [ ] 7.2 Create `backend/app/contracts/api.py`
    - `SessionResponse`, `AppStateResponse`, `CheckinRequest` (exactly one of text or chip), `CheckinAcceptedResponse`, `CheckinPollResponse` (ready iff result). Do not reference `CandidateShortlist`.
    - _Requirements: 9.1, 9.3, 10.1, 10.2, 10.3, 10.4, 13.1_
  - [ ] 7.3 Create `backend/app/contracts/scenes.py` (`SceneEntry`, `SceneManifest`)
    - _Requirements: 11.1, 13.1_
  - [ ] 7.4 Create `backend/app/contracts/evals.py` (`EvalScenario`, `EvalRunResult`, `EvalSummaryReport`)
    - _Requirements: 11.2, 13.1_

- [ ] 8. Implement fixtures and the public package surface
  - [ ] 8.1 Create `backend/app/contracts/fixtures.py`
    - One `make_<model>(**overrides)` per model and variant, built from a plain dict through `model_validate`; one `FIXTURE_*` constant each; `FIXTURES` registry. Every free-text value starts with `FIXTURE:`. Use timezone-aware datetimes. Fixture text must not resemble a secret.
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 13.1_
  - [ ] 8.2 Create `backend/app/contracts/__init__.py`
    - Re-export the public names only (no logic). The file is exempt from the header check.
    - _Requirements: 13.2_

- [ ] 9. Checkpoint: component gates
  - Run `python scripts/check_headers.py`, `python -m ruff check backend`, `python -m mypy backend/app`, `lint-imports`, and `python scripts/verify.py --component c01`. Fix root causes in `backend/app/contracts/` only. If a test seems wrong, report it instead of editing it. Ask the user if questions arise.
  - _Requirements: 13.1, 13.2, 13.5, 14.4_

- [ ] 10. Run the full verification and show its output
  - Run `python scripts/verify.py` from the repository root.
  - Paste the complete, verbatim output into the final report, followed by the report in max 15 lines: files created, assumptions, anything not done, and `VERIFY` items (including design Open Items 1 to 5).
  - The task is complete only when the command exits with code 0.
  - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5_

## Notes

- Tasks marked with `*` are property-based tests. They are listed as sub-tasks of 2.5 and are still required for FULL rigor.
- Test files are written first and stay read-only for the builder (`.kiro` agent permissions deny `backend/tests/**` writes to the builder).
- Design Open Items 1 to 5 (dependencies, import-linter coverage, scene manifest shape, `reveal_safe` duplication, length limits) are decisions for the user or for C0/C16. Task 1 stops on the dependency gap rather than working around it.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "2.4", "2.5.1", "2.5.2", "2.5.3", "2.5.4", "2.5.5", "2.5.6", "2.5.7", "2.5.8", "2.6"] },
    { "id": 2, "tasks": ["3.1"] },
    { "id": 3, "tasks": ["3.2", "3.3"] },
    { "id": 4, "tasks": ["4"] },
    { "id": 5, "tasks": ["5.1", "5.2", "5.3", "5.4"] },
    { "id": 6, "tasks": ["6"] },
    { "id": 7, "tasks": ["7.1", "7.2", "7.3", "7.4"] },
    { "id": 8, "tasks": ["8.1"] },
    { "id": 9, "tasks": ["8.2"] },
    { "id": 10, "tasks": ["9"] },
    { "id": 11, "tasks": ["10"] }
  ]
}
```
