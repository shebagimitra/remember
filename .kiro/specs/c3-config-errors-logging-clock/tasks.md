# Implementation Plan: C3 Config, Typed Errors, Logging & Demo Clock

## Overview

Build `backend/app/config.py`, `backend/app/devlog.py`, `backend/app/clock.py`, and `backend/app/error_helpers.py` in Python, following the golden-component conventions of C2 (module headers, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, test layout under `backend/tests/{unit,adversarial,property}`). Tests are written first from the requirements and design (Task 2). Then the modules are built in dependency order (Tasks 3 to 6) to pass them. The builder must not edit the tests. All C3 test file names contain `c03`. C3 changes no file of C1, C2, or `scripts/`. The last task runs `python scripts/verify.py` and shows its output.

## Tasks

- [ ] 1. Preflight: confirm the environment and conventions
  - Confirm `pydantic>=2`, `python-dotenv`, `hypothesis`, `pytest`, `mypy`, `ruff`, and `import-linter` are installed (for example `python -m pip list`).
  - Confirm `python scripts/verify.py --fast` runs on the current tree.
  - Confirm `backend/app/contracts` exports `AppError`, `ErrorCode.CONFIG_MISSING`, `ErrorCode.VALIDATION_ERROR`, `ClockState`, `ContractModel`, and `Label`.
  - If `python-dotenv` is missing, STOP and report it. If it is installed but not declared in `pyproject.toml`, continue and list it as a `VERIFY` item. Do not edit `pyproject.toml` or `scripts/` (C0 files). Do not read `.env`.
  - _Requirements: 11.2, 12.5_

- [ ] 2. Write the C3 tests before the implementation (test-writer; the builder must not edit these files)
  - [ ] 2.1 Write `backend/tests/unit/test_c03_error_helpers.py`
    - Check `validation_error` and `config_missing_error` return (not raise) an `AppError` with the given component, step, and message, the right `ErrorCode`, and `retryable=False`.
    - Check C3 modules define no exception class and no `ErrorCode` member (source scan lives in 2.5).
    - _Requirements: 8.1, 8.2, 8.3, 8.4_
  - [ ] 2.2 Write `backend/tests/unit/test_c03_clock.py`
    - `require_aware_now`: aware values in several offsets return the same object; naive, `None`, `str`, and `date` raise with the caller's component and step and the default step `validate_now`.
    - `clock_state_from`: valid and invalid input. `advance_clock`: zero, positive, offset preserved, input not mutated, wrong state type (`validate_state`), negative or non-`timedelta` delta (`validate_delta`), out-of-range sum (`advance_clock`).
    - `test_clock_helpers_ignore_system_clock`: patch `datetime`, `time.time`, and `time.monotonic` in the `clock` module namespace and confirm unchanged results.
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 10.2, 10.3_
  - [ ] 2.3 Write `backend/tests/unit/test_c03_config.py`
    - Valid input for each accessor, using an injected `Mapping`.
    - `test_missing_env_raises_typed_error`: every Required_Variable absent, then blank, expects `CONFIG_MISSING`, component `C3`, step equal to the accessor name, `retryable=False`, the variable named in `message_dev`, and no value in the message.
    - Malformed values: integers (`0`, `-1`, `1.5`, `" 20"`, `"20 "`, ten digits, Unicode digits, a 5000-digit string), flag (`True`, `TRUE`, `1`, `yes`), NUL, non-`str` value, non-`Mapping` `env`. Expect `VALIDATION_ERROR` and no value in the message.
    - First-failing-variable order for each accessor; values used verbatim (no stripping of the API key).
    - `test_isolated_config_accessors`: a recording `Mapping` (implements `__getitem__`, `__iter__`, `__len__`; records keys and fails on iteration) proves each accessor looks up only its own key tuple. Also: each accessor succeeds when the other two concerns' variables are absent, blank, or malformed, and its errors never name another concern's variable.
    - `test_error_messages_never_contain_env_values` over a table of bad values.
    - Config objects are frozen, reject extra fields, have exactly the listed fields; `repr`, `str`, `model_dump()`, and `model_dump_json()` of `ModelConfig` hide the key; `MODEL_ENV_KEYS`, `LIMIT_ENV_KEYS`, `DB_ENV_KEYS` match the table.
    - `env=None` reads the live process environment (use `monkeypatch.setenv` and `monkeypatch.delenv`); a supplied mapping never touches it. Same mapping twice gives equal results. Importing `backend.app.config` in a subprocess with an empty environment succeeds.
    - `snapshot_env` with `tmp_path`: `None`; file only; merge with process env winning; blank process value beats file value; bare `KEY` line is blank; `${VAR}` is not expanded; missing path, a directory, and an unreadable file raise `CONFIG_MISSING` with step `snapshot_env` and the path (not content) in the message; non-`Path` argument raises `VALIDATION_ERROR`; the process environment is unchanged afterwards.
    - `test_env_example_matches_accessors`: read `.env.example` (not `.env`); names equal the union of the three key tuples, `MODEL_API_KEY` has no value, and no value matches `AIza[0-9A-Za-z\-_]{35}` or `sk-ant-`.
    - `get_model_config` registers the key (a later `redact_text` hides it), including when a later variable is invalid.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 5.1, 5.2, 5.3, 13.1, 13.4_
  - [ ] 2.4 Write `backend/tests/unit/test_c03_devlog.py`
    - `test_logger_redacts_api_key`: read the key with `get_model_config`, log it through a logger from `get_logger` in the event text, and read `capsys.readouterr().err`. The key must not appear, and the marker must.
    - Redaction in each placement (event text, `%` args, `extra={"fields": ...}` names and values, nested dict and list, exception text from `logger.exception`); sensitive field names; non-string values and numbers equal to a secret; depth limit and a self-referencing dict; two secrets where one contains the other; a secret equal to part of `[REDACTED]`.
    - Output shape: one JSON line with keys `ts`, `level`, `component`, `event`, optional `fields` and `exc`; ASCII only; `component` equals the name given to `get_logger`; `ts` parses as an aware ISO datetime.
    - `get_logger`: valid and invalid names (empty, leading digit, dot, space, 33 characters, non-`str`; message does not echo the name); repeated calls leave exactly one C3 handler on `remember`, `propagate` is `False`, level is `INFO`; output goes to the `sys.stderr` current at emit time and nothing goes to stdout.
    - `register_secret`: non-`str` and blank raise `VALIDATION_ERROR` with step `register_secret`; idempotent.
    - `log_app_error`: fields `component`, `step`, `code`, `retryable`, `message_dev`; no `user_message`; no traceback.
    - A `%`-format mismatch writes the fixed diagnostic line without message or arguments and does not raise.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.9, 7.10, 8.5, 13.1_
  - [ ] 2.5 Write `backend/tests/unit/test_c03_source_rules.py`
    - AST scans of the four C3 modules: `test_env_reads_only_in_config` (only `config.py` references `os.environ`, `os.getenv`, `os.environb`, or `dotenv`; the others do not import `os` or `dotenv`); no call to any System_Clock_Function; import allow-list and no import cycle; no bare `except` and no `except` body that only passes; no class that derives from `Exception` and no `ErrorCode` definition; public names of `config.py` equal the list in Requirement 11 criterion 5; each module header has the six fields; each public function has `IN`, `OUT`, and `FAILS-WITH` in its docstring.
    - _Requirements: 8.4, 8.6, 10.1, 11.1, 11.2, 11.4, 11.5, 11.6, 12.1, 12.2_
  - [ ] 2.6 Write `backend/tests/property/test_c03_props.py` (Hypothesis)
    - [ ]* 2.6.1 Write property test `prop_blank_or_missing_env_raises_config_missing`
      - **Property 1: Loud missing config**
      - **Validates: Requirements 1.1, 1.2, 1.3, 1.4**
    - [ ]* 2.6.2 Write property test `prop_logs_never_contain_registered_secret`
      - **Property 7: Redaction**
      - **Validates: Requirements 7.3, 7.5, 7.8, 7.9**
    - [ ]* 2.6.3 Write property test `prop_advance_clock_adds_exact_delta`
      - **Property 10: Clock purity**
      - **Validates: Requirements 9.4, 9.7, 10.1**
  - [ ] 2.7 Write `backend/tests/adversarial/test_c03_config_adversarial.py` with exactly five tests
    - `test_adv_empty_string_env_value`, `test_adv_blank_lookalikes`, `test_adv_secret_in_wrong_variable`, `test_adv_key_leak_routes`, `test_adv_log_injection`, as specified in the design's Adversarial tests section.
    - _Requirements: 1.2, 2.4, 2.6, 5.4, 7.7, 7.9, 13.3_
  - Build the fake key from a constant that starts with `FIXTURE-NOT-A-REAL-KEY-`, pass it through a mapping, and never write `api_key = "<16 or more characters>"` (the `verify.py` secret scan matches that form). Reference neither `os.environ` nor `os.getenv` in any test.
  - Confirm the new tests are collected and fail only because the modules do not exist yet (`python -m pytest backend/tests -k c03 --collect-only`).
  - _Requirements: 13.5, 13.6, 13.7_

- [ ] 3. Implement `backend/app/error_helpers.py`
  - Define `validation_error(component, step, message_dev) -> AppError` and `config_missing_error(component, step, message_dev) -> AppError`. Each returns the C1 `AppError` with `retryable=False` and does not raise.
  - Add the six-field module header and `IN/OUT/FAILS-WITH` docstrings. Import only `backend.app.contracts`.
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 11.2, 12.1, 12.2, 12.3_

- [ ] 4. Implement `backend/app/clock.py`
  - Define `require_aware_now`, `clock_state_from`, and `advance_clock` as specified in the design. Catch `OverflowError` only, in `advance_clock`, and re-raise as `validation_error` with step `advance_clock`.
  - Call no System_Clock_Function. Hold no state and define no default `now`.
  - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 10.1, 10.3, 12.1, 12.2, 12.3_

- [ ] 5. Implement `backend/app/devlog.py`
  - [ ] 5.1 Redaction: `REDACTED`, `register_secret`, `redact_text`, and the private value redactor
    - Process-wide secret set guarded by a lock; single-pass, longest-first compiled pattern, cached per registration.
    - Recursive value redaction with the 8-level limit, stringify-then-redact for unknown objects and numbers, and whole-value replacement for Sensitive_Field_Names.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.10, 12.1, 12.2_
  - [ ] 5.2 Logging: `RedactingJsonFormatter`, the stderr handler, `get_logger`, and `log_app_error`
    - Compact ASCII JSON, one line per record, `ts` from `record.created`, `exc` from the formatted exception text, redaction before serialization.
    - A handler that resolves `sys.stderr` at emit time and overrides `handleError` to write one fixed line. One handler on `remember`, `propagate=False`, level `INFO`, lock-guarded and idempotent.
    - Component-name validation with `validation_error` and a message that does not echo the name.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 7.7, 7.9, 8.5, 8.6, 10.1, 12.1, 12.2, 12.3_

- [ ] 6. Implement `backend/app/config.py`
  - [ ] 6.1 Models and parsing helpers
    - `PositiveInt`, `ModelConfig`, `LimitConfig`, `DbConfig` (all `ContractModel`; `api_key` is a `SecretStr`), `MODEL_ENV_KEYS`, `LIMIT_ENV_KEYS`, `DB_ENV_KEYS`, `COMPONENT`, and the private `_raw`, `_positive_int`, and `_flag` helpers. Error messages name the variable and never the value.
    - _Requirements: 1.3, 1.4, 1.6, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 3.2, 3.8, 5.1, 12.1, 12.2_
  - [ ] 6.2 `snapshot_env`
    - Explicit `Path` or `None`, no default path, `dotenv_values(..., interpolate=False)`, bare names become blank, process environment wins, `MappingProxyType` result, `os.environ` unchanged. Catch only `OSError` and `UnicodeDecodeError`.
    - _Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 4.7_
  - [ ] 6.3 Accessors
    - `get_model_config`, `get_limit_config`, `get_db_config` with the optional `env` argument, key lookups only, no iteration, declared variable order, no caching, no module-level config. `get_model_config` registers the key before any validation.
    - _Requirements: 1.1, 1.2, 1.5, 2.7, 2.8, 3.1, 3.3, 3.4, 3.5, 3.6, 3.7, 4.1, 5.2, 5.3, 5.4, 11.1, 11.5, 12.3_

- [ ] 7. Checkpoint: component gates
  - Run `python scripts/check_headers.py`, `python -m ruff check backend`, `python -m mypy backend/app`, `lint-imports`, and `python scripts/verify.py --component c03`. Fix root causes in the four C3 modules only. If a test seems wrong, report it instead of editing it. Ask the user if questions arise.
  - _Requirements: 11.3, 12.1, 12.3, 14.1_

- [ ] 8. Run the full verification and show its output
  - Run `python scripts/verify.py` from the repository root.
  - Paste the complete, verbatim output into the final report, followed by the report in max 15 lines: files created, assumptions, anything not done, and `VERIFY` items (including design Open Items 1 to 7).
  - The task is complete only when the command exits with code 0.
  - _Requirements: 14.1, 14.2, 14.3_

## Notes

- Tasks marked with `*` are property-based tests. They are listed as sub-tasks of 2.6 and are required.
- Test files are written first and stay read-only for the builder (`.kiro` agent permissions deny `backend/tests/**` writes to the builder).
- Design Open Items 1 to 7 (undeclared `python-dotenv`, import-linter coverage, source of the first `now`, database paths, provider allow-list, C2's inline `now` check, `--doctor` parsing) are decisions for the user or for C0, C4, C5, and C14. C3 does not work around them.
- `.env.example` is not edited by C3. If `test_env_example_matches_accessors` fails, report the mismatch instead of changing the file or the test.
- C3 does not use mutation testing (STANDARD rigor).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "2.4", "2.5", "2.6.1", "2.6.2", "2.6.3", "2.7"] },
    { "id": 2, "tasks": ["3"] },
    { "id": 3, "tasks": ["4", "5.1"] },
    { "id": 4, "tasks": ["5.2", "6.1"] },
    { "id": 5, "tasks": ["6.2"] },
    { "id": 6, "tasks": ["6.3"] },
    { "id": 7, "tasks": ["7"] },
    { "id": 8, "tasks": ["8"] }
  ]
}
```
