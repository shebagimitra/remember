# Requirements Document

## Introduction

C3 (Config, Typed Errors, Logging & Demo Clock) is the shared-wrapper layer in `backend/app/config.py`, `backend/app/devlog.py`, `backend/app/clock.py`, and `backend/app/error_helpers.py`. It is the only code that reads environment variables, the only code that writes the developer log, and the home of the helpers that components use to raise typed errors and to validate the injected demo-clock time. Tier: MEDIUM. Rigor: STANDARD.

C3 follows the structure of the golden component C2: six-field module header, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, and tests split into unit, adversarial, and property files. The requirements derive from `docs/build_guide.md` section C3, `docs/blueprint.md` sections 12.6 and 12.9, `.env.example`, the product hard rule on loud typed errors, and the workspace rules that ban env reads outside C3, silent fallbacks, default file paths, and system-clock reads. The error type and codes are the existing C1 definitions `AppError` (`backend/app/contracts/errors.py`) and `ErrorCode` (`backend/app/contracts/vocab.py`). The clock value type is the existing C1 `ClockState` (`backend/app/contracts/interactions.py`). C3 defines no new error class and no new error code.

Semantics fixed by these requirements:

- All seven variables in `.env.example` are required. C3 has no default for any of them.
- An absent, empty, or whitespace-only value is a missing value (`CONFIG_MISSING`). A present but malformed value is `VALIDATION_ERROR`.
- Each config accessor reads only the variables of its own concern.
- The `MODEL_API_KEY` value is held as a `SecretStr`, is registered for redaction as soon as it is read, and never appears in a log line or an error message.
- C3 owns no initial `now` and no clock state. Callers pass `now` in.

## Glossary

- **Config_Module**: `backend/app/config.py`, the only module allowed to reference `os.environ`, `os.getenv`, or `dotenv`.
- **Devlog_Module**: `backend/app/devlog.py`, the logger factory, redaction, and `log_app_error`.
- **Clock_Module**: `backend/app/clock.py`, the pure demo-clock helpers.
- **Error_Helpers_Module**: `backend/app/error_helpers.py`, containing `validation_error` and `config_missing_error`.
- **C3_Modules**: the Config_Module, Devlog_Module, Clock_Module, and Error_Helpers_Module together.
- **Env_Mapping**: a `Mapping[str, str]` of variable names to values, either supplied through the `env` argument or the live process environment.
- **Required_Variable**: one of `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_API_KEY`, `DEMO_MODE`, `DAILY_CALL_CAP`, `PER_SESSION_RATE`, `SANDBOX_TTL_HOURS`.
- **Blank_Value**: a value that is absent, `None`, an empty string, or a string made only of whitespace characters.
- **Config_Accessor**: one of `get_model_config`, `get_limit_config`, `get_db_config`.
- **Model_Config**: the frozen result of `get_model_config`, with fields `provider`, `name`, and `api_key`.
- **Limit_Config**: the frozen result of `get_limit_config`, with fields `demo_mode`, `daily_call_cap`, and `per_session_rate`.
- **Db_Config**: the frozen result of `get_db_config`, with the field `sandbox_ttl_hours`.
- **Env_Snapshot**: the read-only mapping returned by `snapshot_env`.
- **Secret_Value**: the value of `MODEL_API_KEY`.
- **Registered_Secret**: a string passed to `register_secret`, which the Devlog_Module redacts from every log line.
- **Redaction_Marker**: the string `[REDACTED]`.
- **Sensitive_Field_Name**: a log field name that contains, case-insensitively, `api_key`, `apikey`, `secret`, `password`, `authorization`, `credential`, or `token`.
- **Dev_Log_Line**: one record written by a logger from `get_logger`, as one JSON object on one line.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C3"`, used as the `component` of every App_Error that a C3 function raises on its own behalf.
- **Demo_Clock_State**: the C1 model `ClockState` with the field `now`.
- **Now**: a timezone-aware `datetime` supplied by the caller from the demo clock.
- **System_Clock_Function**: any of `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, `time.time_ns`, `time.monotonic`, and `time.perf_counter`.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Missing configuration fails loudly

**User Story:** As a developer, I want a missing setting to stop the app with a clear typed error, so that the demo never runs on a silent default.

#### Acceptance Criteria

1. IF a Required_Variable of a Config_Accessor is absent from the Env_Mapping, THEN THE Config_Accessor SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to the accessor name, `code` equal to `ErrorCode.CONFIG_MISSING`, and `retryable` equal to `False`.
2. IF the value of a Required_Variable is a Blank_Value, THEN THE Config_Accessor SHALL raise the same App_Error as for an absent variable (adversarial empty-string case).
3. THE `message_dev` of that App_Error SHALL name the variable and SHALL NOT contain the value of any variable.
4. THE Config_Module SHALL define no default, fallback, or placeholder value for any Required_Variable, and no Config_Accessor SHALL return a config object built from an absent or blank variable.
5. WHEN more than one variable of an accessor is invalid, THE Config_Accessor SHALL report the first one in the order given in Requirement 3, criterion 1.
6. THE Config_Accessor SHALL use each value exactly as supplied, with no stripping, case change, or other alteration.
7. THE test `test_missing_env_raises_typed_error` SHALL cover criteria 1 to 3 for every Required_Variable.

### Requirement 2: Strict value parsing

**User Story:** As a developer, I want a wrongly formatted setting rejected with a clear error, so that a typo cannot become a wrong limit or a wrong mode.

#### Acceptance Criteria

1. THE Config_Accessor SHALL accept `DAILY_CALL_CAP`, `PER_SESSION_RATE`, and `SANDBOX_TTL_HOURS` only WHEN the value is 1 to 9 ASCII digits `0` to `9` and its numeric value is at least 1, and SHALL otherwise raise an App_Error with `code` equal to `ErrorCode.VALIDATION_ERROR`.
2. THE `get_limit_config` accessor SHALL accept `DEMO_MODE` only WHEN the value is exactly `true` or `false`, and SHALL otherwise raise an App_Error with `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. THE `get_model_config` accessor SHALL accept `MODEL_PROVIDER`, `MODEL_NAME`, and `MODEL_API_KEY` as any non-blank string and SHALL leave the check of provider names to C5.
4. IF the value of a Required_Variable contains a NUL character, THEN THE Config_Accessor SHALL raise an App_Error with `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF the value of a Required_Variable is present, is not a Blank_Value, and is not a `str`, THEN THE Config_Accessor SHALL raise an App_Error with `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. THE `message_dev` of every parsing App_Error SHALL name the variable and the expected format and SHALL NOT contain the supplied value.
7. IF the `env` argument is neither `None` nor a `Mapping`, THEN THE Config_Accessor SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to the accessor name, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
8. THE App_Error raised for criteria 1 to 7 SHALL have `component` equal to Component_Id, `step` equal to the accessor name, and `retryable` equal to `False`.

### Requirement 3: One accessor per concern, with isolation

**User Story:** As the author of a component, I want to read only the settings my component needs, so that a problem in another component's settings cannot break mine.

#### Acceptance Criteria

1. THE Config_Module SHALL provide `get_model_config`, `get_limit_config`, and `get_db_config`, which read these variables in this order: `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_API_KEY`; `DEMO_MODE`, `DAILY_CALL_CAP`, `PER_SESSION_RATE`; and `SANDBOX_TTL_HOURS`.
2. THE Config_Accessor SHALL return a frozen model (Model_Config, Limit_Config, or Db_Config) that has exactly the fields of its own concern, rejects unknown fields, and has no field of another concern.
3. THE Config_Accessor SHALL look up only the variables of its own concern, by key, and SHALL NOT iterate, copy, or list the Env_Mapping.
4. WHEN the variables of the other two concerns are absent, blank, or malformed, THE Config_Accessor SHALL still return its own config for valid own variables, and SHALL NOT name a variable of another concern in any error (test `test_isolated_config_accessors`).
5. THE Config_Module SHALL define no function that returns the settings of more than one concern, and no module-level config object.
6. WHEN the Config_Module is imported with an empty environment, THE import SHALL read no variable and raise no error.
7. WHEN the same Env_Mapping is supplied twice, THE Config_Accessor SHALL return equal results, and SHALL cache nothing between calls.
8. THE Config_Module SHALL expose `MODEL_ENV_KEYS`, `LIMIT_ENV_KEYS`, and `DB_ENV_KEYS`, each listing exactly the variables its accessor reads.

### Requirement 4: Environment sources

**User Story:** As a developer, I want settings to come from the host environment or from an explicitly named `.env` file, so that nothing is read from a hidden location.

#### Acceptance Criteria

1. WHEN the `env` argument of a Config_Accessor is `None`, THE Config_Accessor SHALL read the live process environment, and WHEN the `env` argument is a `Mapping`, THE Config_Accessor SHALL read only that mapping.
2. WHEN `snapshot_env` is called with `None`, THE `snapshot_env` function SHALL return a read-only copy of the process environment.
3. WHEN `snapshot_env` is called with a `Path` to an existing file, THE `snapshot_env` function SHALL return the file values overlaid beneath the process environment, so that for a name in both, the process value is returned, including when the process value is a Blank_Value.
4. IF the `Path` is not an existing file or cannot be read, THEN THE `snapshot_env` function SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `snapshot_env`, `code` equal to `ErrorCode.CONFIG_MISSING`, and `retryable` equal to `False`, and its `message_dev` SHALL name the path and SHALL NOT contain file content.
5. THE `snapshot_env` function SHALL use no default path, SHALL record a file line with a name and no value as a Blank_Value, and SHALL NOT expand references to other variables.
6. IF the argument of `snapshot_env` is neither `None` nor a `Path`, THEN THE `snapshot_env` function SHALL raise an App_Error with `step` equal to `snapshot_env` and `code` equal to `ErrorCode.VALIDATION_ERROR`.
7. THE `snapshot_env` function SHALL leave the process environment unchanged.
8. THE file `.env.example` SHALL list exactly the Required_Variables, SHALL give `MODEL_API_KEY` no value, and SHALL contain no value shaped like a real key (test `test_env_example_matches_accessors`).

### Requirement 5: Secret handling in config objects

**User Story:** As the owner of the demo's API key, I want the key to be impossible to print by accident, so that it never ends up in a log, an error, or a response.

#### Acceptance Criteria

1. THE `api_key` field of Model_Config SHALL be a `SecretStr`, so that the Secret_Value does not appear in `repr`, `str`, `model_dump()`, or `model_dump_json()` of the Model_Config.
2. WHEN `get_model_config` reads a `MODEL_API_KEY` value that is not a Blank_Value, THE `get_model_config` function SHALL register it as a Registered_Secret before it validates any variable and before it returns or raises.
3. THE Config_Module SHALL expose the Secret_Value only through `Model_Config.api_key` and SHALL NOT place it in any other config object, error, or log call.
4. THE `message_dev` of every App_Error raised by a C3 function SHALL NOT contain the Secret_Value.

### Requirement 6: Logger factory and structured output

**User Story:** As a developer, I want one consistent, machine-readable log format, so that I can find a failing component and step quickly.

#### Acceptance Criteria

1. WHEN `get_logger` is called with a component name that matches `[A-Za-z][A-Za-z0-9_]{0,31}`, THE `get_logger` function SHALL return the logger named `remember.<component>`.
2. IF the component name does not match that pattern or is not a `str`, THEN THE `get_logger` function SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `get_logger`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and a `message_dev` that does not echo the name.
3. WHEN `get_logger` is called any number of times, THE Devlog_Module SHALL leave exactly one C3 handler on the `remember` logger, with propagation to the root logger disabled.
4. THE Devlog_Module SHALL write each record as one Dev_Log_Line, a compact JSON object with the keys `ts`, `level`, `component`, and `event`, plus `fields` when the record has fields and `exc` when the record has exception information, serialized as ASCII.
5. THE Devlog_Module SHALL write to the `sys.stderr` that is current at emit time, SHALL NOT write to `sys.stdout`, and SHALL provide no function that returns log text to a caller.
6. WHEN a record cannot be formatted (for example `%` arguments that do not match the message), THE Devlog_Module SHALL write one fixed diagnostic line that contains neither the message nor the arguments, and SHALL NOT raise into the caller.
7. THE `ts` value SHALL be derived from the `created` value of the log record, and THE Devlog_Module SHALL call no System_Clock_Function.
8. THE Devlog_Module SHALL set the level of the `remember` logger to `INFO`.

### Requirement 7: Redaction

**User Story:** As the owner of the demo's API key, I want secrets removed from every log line before it is written, so that a mistake in a log call cannot leak the key.

#### Acceptance Criteria

1. WHEN `register_secret` is called with a non-blank `str`, THE `register_secret` function SHALL add it to the Registered_Secrets, and calling it again with the same value SHALL change nothing.
2. IF the argument of `register_secret` is not a `str` or is a Blank_Value, THEN THE `register_secret` function SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `register_secret`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. THE Devlog_Module SHALL replace every occurrence of every Registered_Secret with the Redaction_Marker in the event text (after `%` formatting), in every field name and field value at any depth up to 8 levels, and in the exception text.
4. WHEN a field value is not a `str`, THE Devlog_Module SHALL convert it to text and redact it, and SHALL replace nested content deeper than 8 levels with `[TRUNCATED]`.
5. WHEN a field name is a Sensitive_Field_Name, THE Devlog_Module SHALL replace the whole value of that field with the Redaction_Marker.
6. THE Devlog_Module SHALL apply all Registered_Secrets in a single pass, longest first, so that no Registered_Secret can alter the Redaction_Marker or another Registered_Secret's match.
7. WHEN a message or field contains carriage returns, line feeds, or other control characters, THE Devlog_Module SHALL still emit exactly one Dev_Log_Line for the record.
8. FOR ALL Registered_Secrets and all placements of them in the event text, `%` arguments, field names, field values, and exception text, THE Dev_Log_Line SHALL NOT contain the Registered_Secret (property `prop_logs_never_contain_registered_secret`).
9. WHEN the Secret_Value has been read through `get_model_config` and is then logged through a logger from `get_logger`, THE output on `sys.stderr` SHALL NOT contain the Secret_Value (test `test_logger_redacts_api_key`).
10. THE `redact_text` function SHALL be a pure function of its argument and the Registered_Secrets and SHALL raise no exception for a `str`.

### Requirement 8: AppError helpers and error logging

**User Story:** As the author of a component, I want short helpers for the two most common errors and a safe way to log any error, so that I follow the typed-error pattern without boilerplate.

#### Acceptance Criteria

1. THE `validation_error` function SHALL return an App_Error with the given `component`, `step`, and `message_dev`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. THE `config_missing_error` function SHALL return an App_Error with the given `component`, `step`, and `message_dev`, `code` equal to `ErrorCode.CONFIG_MISSING`, and `retryable` equal to `False`.
3. THE Error_Helpers_Module SHALL return the App_Error and SHALL NOT raise it.
4. THE C3_Modules SHALL import `AppError` and `ErrorCode` from `backend.app.contracts` and SHALL define no exception class and no error code of their own.
5. WHEN `log_app_error` is called with a logger and an App_Error, THE `log_app_error` function SHALL write one Dev_Log_Line at level `ERROR` with the event `app_error` and the fields `component`, `step`, `code` (the code string), `retryable`, and `message_dev`, and SHALL write neither `user_message` nor a traceback.
6. THE C3_Modules SHALL raise no exception type other than App_Error for any argument value they reject.

### Requirement 9: Demo clock helpers

**User Story:** As the author of the clock endpoint and of tests, I want small pure helpers for the demo clock, so that `now` is validated in one place and moved forward predictably.

#### Acceptance Criteria

1. WHEN `require_aware_now` is called with a timezone-aware `datetime`, THE `require_aware_now` function SHALL return that same object.
2. IF the argument of `require_aware_now` is a timezone-naive `datetime` or is not a `datetime`, THEN THE `require_aware_now` function SHALL raise an App_Error with the `component` and `step` given by the caller (default step `validate_now`), `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
3. WHEN `clock_state_from` is called with a timezone-aware `datetime`, THE `clock_state_from` function SHALL return a Demo_Clock_State whose `now` equals the argument, and for any other argument it SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_now`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. WHEN `advance_clock` is called with a Demo_Clock_State and a `timedelta` that is zero or positive, THE `advance_clock` function SHALL return a new Demo_Clock_State whose `now` equals the old `now` plus the `timedelta`, with the same UTC offset.
5. IF the first argument of `advance_clock` is not a Demo_Clock_State, THEN THE `advance_clock` function SHALL raise an App_Error with `step` equal to `validate_state`; IF the second argument is not a `timedelta` or is negative, THEN it SHALL raise one with `step` equal to `validate_delta`; IF the sum is outside the `datetime` range, THEN it SHALL raise one with `step` equal to `advance_clock`. Each of these App_Errors SHALL have `component` equal to Component_Id and `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. THE Clock_Module SHALL leave its arguments unmodified, SHALL define no initial `now`, no default `now`, and no mutable clock holder, and SHALL leave per-visitor clock state to its callers.
7. FOR ALL timezone-aware Now values and all zero or positive `timedelta` values whose sum is in range, THE result of `advance_clock` SHALL equal the exact sum (property `prop_advance_clock_adds_exact_delta`).

### Requirement 10: Injected time only

**User Story:** As a tester and as a demo operator, I want time to depend only on the value I pass in, so that results are reproducible and the demo clock controls time.

#### Acceptance Criteria

1. THE C3_Modules SHALL contain no call to a System_Clock_Function.
2. WHEN the system clock functions are patched to return a different time, THE Clock_Module helpers SHALL return the same results as with the unpatched system clock (test `test_clock_helpers_ignore_system_clock`).
3. THE Clock_Module SHALL receive Now only as an argument.

### Requirement 11: Single env-read boundary and import rules

**User Story:** As the reviewer of any component, I want exactly one place where the environment is read, so that I can audit configuration by reading one file.

#### Acceptance Criteria

1. THE Config_Module SHALL be the only C3 module that references `os.environ`, `os.getenv`, `os.environb`, or `dotenv`, and the other C3_Modules SHALL NOT import `os` or `dotenv` (test `test_env_reads_only_in_config`).
2. THE C3_Modules SHALL import only the Python standard library, `pydantic`, `dotenv` (Config_Module only), `backend.app.contracts`, and each other, without an import cycle.
3. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for the C3_Modules.
4. THE C3_Modules SHALL contain no database access, network access, model call, or file access, except that `snapshot_env` reads the file named by its argument.
5. THE Config_Module SHALL expose no public name other than `COMPONENT`, `MODEL_ENV_KEYS`, `LIMIT_ENV_KEYS`, `DB_ENV_KEYS`, `ModelConfig`, `LimitConfig`, `DbConfig`, `PositiveInt`, `snapshot_env`, `get_model_config`, `get_limit_config`, and `get_db_config`.
6. THE C3_Modules SHALL contain no bare `except`, no swallowed exception, and no default or fallback value that replaces an invalid argument.

### Requirement 12: Golden-component structure and project constraints

**User Story:** As the author of components C4 to C14, I want C3 to follow the C2 pattern, so that the shared wrappers look and behave like the rest of the backend.

#### Acceptance Criteria

1. EACH module of the C3_Modules SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. EACH public function and class of the C3_Modules SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections in the style of `backend/app/harness/eligibility.py`.
3. THE C3_Modules SHALL pass `ruff` and strict `mypy` with fully annotated parameters and return types.
4. THE C3 test suite SHALL use the layout `backend/tests/unit/test_c03_config.py`, `backend/tests/unit/test_c03_devlog.py`, `backend/tests/unit/test_c03_clock.py`, `backend/tests/unit/test_c03_error_helpers.py`, `backend/tests/unit/test_c03_source_rules.py`, `backend/tests/adversarial/test_c03_config_adversarial.py`, and `backend/tests/property/test_c03_props.py`.
5. THE C3 modules SHALL be `backend/app/config.py`, `backend/app/devlog.py`, `backend/app/clock.py`, and `backend/app/error_helpers.py`, and C3 SHALL change no file of C1, C2, or `scripts/`.

### Requirement 13: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C3 test suite SHALL contain the tests `test_missing_env_raises_typed_error`, `test_isolated_config_accessors`, and `test_logger_redacts_api_key`, which satisfy Requirement 1 criterion 7, Requirement 3 criterion 4, and Requirement 7 criterion 9 respectively.
2. THE C3 test suite SHALL contain the Hypothesis property tests `prop_blank_or_missing_env_raises_config_missing`, `prop_logs_never_contain_registered_secret`, and `prop_advance_clock_adds_exact_delta`.
3. THE C3 test suite SHALL contain exactly five adversarial tests, which cover an empty-string env value, blank look-alike values, the secret placed in the wrong variable, every logging route for the secret, and log injection.
4. THE C3 test suite SHALL contain unit tests for each Required_Variable being absent, blank, and malformed, for `snapshot_env` (merge order, missing file, bare name, no interpolation, unchanged process environment), for the logger factory, for each clock helper, and for the AppError helpers.
5. THE C3 test suite SHALL start every synthetic free-text value that is not an environment value with `FIXTURE:`, and SHALL build the fake API key from a constant that starts with `FIXTURE-NOT-A-REAL-KEY-` and is passed through a mapping, so that the secret scan of the Verify_Runner does not match it.
6. THE C3 test suite SHALL NOT reference `os.environ` or `os.getenv`, and SHALL use an injected `Mapping` or `monkeypatch.setenv`.
7. THE C3 test suite SHALL read no `.env` file and SHALL read `.env.example` only for the check in Requirement 4 criterion 8.

### Requirement 14: Verification

**User Story:** As the builder, I want one command to prove C3 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c03` runs, THE Verify_Runner SHALL run the C3 unit, adversarial, and property tests and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL run the lint, type, header, secret, and import checks and all test suites with C3 included, and exit with status 0.
3. THE final task of the C3 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
