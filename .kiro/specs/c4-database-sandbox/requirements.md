# Requirements Document

## Introduction

C4 (Database & Per-Visitor Sandbox) is the SQLite persistence layer in `backend/app/db/`. It builds the template `seed.db` from validated C1 contracts, clones it into one isolated file per visitor at `sandboxes/<session_id>.db`, resets a sandbox to the exact seed state, deletes expired sandboxes, and gives callers typed CRUD operations that return C1 contracts. Tier: MEDIUM. Rigor: STANDARD.

C4 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`): a six-field file header, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, and a unit, adversarial, and property test layout. The requirements derive from `.kiro/specs/c4-database-sandbox/design.md`, `docs/build_guide.md` section C4, `docs/blueprint.md` sections 12.1 and 12.3, and the product hard rules on verbatim words, zero count or existence leakage, private context, and loud typed errors. The C1 types are `Person`, `Relationship`, `Contribution`, `ContributionCreate`, `IndexCard`, `NudgeRecord`, `ClockState`, `AppError`, and `ErrorCode`. The C3 pieces are `DbConfig`, `require_aware_now`, `get_logger`, and the error helpers.

Semantics fixed by these requirements:

- A valid session id is a `str` that fully matches `[0-9a-f]{32}`. Nothing else is accepted.
- Sandbox expiry is strict: a sandbox is expired only when `now - last_seen` is greater than the TTL. A sandbox at exactly the TTL is kept.
- `now` is always an argument. C4 never reads a system clock.
- C4 receives `seed_path` and `sandboxes_dir` from its caller. It has no default path and creates no directory.
- A contribution written through C4 is not reveal-safe until an index card is set for it.

## Glossary

- **Sandbox_Manager**: the class `SandboxManager` in `backend/app/db/sandbox.py`.
- **Sandbox_Repository**: the class `SandboxRepository` in `backend/app/db/repository.py`, bound to one sandbox file and obtained only from `Sandbox_Manager.open`.
- **Seed_Builder**: the function `build_seed_db` in `backend/app/db/seed.py`.
- **Session_Id_Validator**: the function `validate_session_id` in `backend/app/db/session_id.py`.
- **Session_Id**: a `str` that fully matches `[0-9a-f]{32}`.
- **Seed_Db**: the template SQLite file at `seed_path`.
- **Sandbox_File**: the file `sandboxes_dir/<Session_Id>.db`.
- **Sandboxes_Dir**: the existing directory passed to the Sandbox_Manager constructor.
- **Now**: the `now` argument, a timezone-aware `datetime` supplied by the caller.
- **Last_Seen**: the instant stored in the `sandbox_meta` row `last_seen` of a Sandbox_File.
- **TTL**: `timedelta(hours=config.sandbox_ttl_hours)`, where `config` is the `DbConfig` given to the Sandbox_Manager.
- **Expired_Sandbox**: a Sandbox_File whose Last_Seen satisfies `Now - Last_Seen > TTL`.
- **User_Tables**: the tables `people`, `relationships`, `contributions`, `nudges`, and `clock`.
- **Schema_Version**: the constant `SCHEMA_VERSION` in `backend/app/db/schema.py`, stored in the SQLite `user_version` of every Seed_Db and Sandbox_File.
- **Component_Id**: the string `"C4"`, used as the `component` of every AppError raised by C4.
- **App_Error**: the C1 exception `AppError`.
- **System_Clock_Function**: `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, `time.monotonic`, `time.perf_counter`, or `time.time_ns`.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.
- **Pool_Size_Information**: any value, field, message, log entry, or observable return that reveals how many Contributions exist or whether any exist, other than the list a caller is entitled to receive.

## Requirements

### Requirement 1: Session id validation and path safety

**User Story:** As a developer, I want every session id checked against one strict rule before any file path is built, so that a hostile id can never read, write, or delete a file outside the sandbox directory.

#### Acceptance Criteria

1. THE Session_Id_Validator SHALL return its argument unchanged WHEN the argument is of type `str` and fully matches `[0-9a-f]{32}`.
2. IF the argument to the Session_Id_Validator is not of type `str`, or does not fully match `[0-9a-f]{32}`, THEN THE Session_Id_Validator SHALL raise an App_Error with `component` equal to Component_Id, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
3. THE Session_Id_Validator SHALL reject path separators, `..` segments, absolute paths, drive letters, NUL, whitespace, a valid id followed by a newline, a valid id followed by an extension, uppercase hex, Unicode digits, device names, `:` stream suffixes, and trailing dots or spaces (test `test_sandbox_rejects_path_traversal`).
4. FOR ALL valid Session_Ids, THE Sandbox_Manager SHALL build a path whose parent equals Sandboxes_Dir (property `prop_session_id_gate`).
5. EVERY public Sandbox_Manager method that takes a session id (`create`, `exists`, `open`, `reset`, `delete`) SHALL validate it before any file operation, and SHALL raise the App_Error of criterion 2 with the `step` of that method (`create_sandbox`, `exists_sandbox`, `open_sandbox`, `reset_sandbox`, `delete_sandbox`).
6. WHEN a session id is rejected, THE App_Error `message_dev` SHALL NOT contain the rejected value.
7. WHEN a session id is rejected, THE Sandbox_Manager SHALL NOT create, modify, or delete any file.
8. THE `new_session_id` function SHALL return a Session_Id built from `secrets.token_hex(16)` and SHALL NOT read a system clock.

### Requirement 2: Manager construction and configuration

**User Story:** As the author of C12 startup, I want C4 to fail loudly when its paths or settings are wrong, so that no sandbox silently lands in a default location.

#### Acceptance Criteria

1. THE Sandbox_Manager constructor SHALL take `seed_path`, `sandboxes_dir`, and `config` as keyword-only arguments, with no default value for any of them.
2. IF `seed_path` is not a `Path` or `sandboxes_dir` is not a `Path` or `config` is not a `DbConfig`, THEN THE Sandbox_Manager constructor SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `init_manager`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF `seed_path` is not an existing file, or `sandboxes_dir` is not an existing directory, THEN THE Sandbox_Manager constructor SHALL raise an App_Error with `step` equal to `init_manager` and `code` equal to `ErrorCode.CONFIG_MISSING`.
4. THE Sandbox_Manager SHALL NOT create `sandboxes_dir` and SHALL NOT substitute a path when an argument is invalid.
5. THE Sandbox_Manager SHALL take its TTL only from `config.sandbox_ttl_hours` and SHALL NOT read an environment variable.
6. THE Sandbox_Manager constructor SHALL NOT create, open for writing, or delete any file.

### Requirement 3: Sandbox creation

**User Story:** As a visitor, I want my own sandbox created from the seed in one step, so that I start from the same state as every other visitor.

#### Acceptance Criteria

1. WHEN `create(session_id, now)` succeeds, THE Sandbox_Manager SHALL leave a Sandbox_File whose User_Tables contain exactly the rows of the Seed_Db, and whose `sandbox_meta` rows `created_at` and `last_seen` both equal Now.
2. IF the Sandbox_File already exists, THEN THE Sandbox_Manager SHALL raise an App_Error with `step` equal to `create_sandbox` and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL leave the existing file unchanged.
3. WHEN N threads call `create` with the same Session_Id at the same time, THE Sandbox_Manager SHALL let exactly one call succeed and SHALL raise an App_Error in the other N-1 calls (test `test_concurrent_create_same_id_single_winner`).
4. WHEN N threads call `create` with N different Session_Ids at the same time, THE Sandbox_Manager SHALL let every call succeed and SHALL produce N distinct files, each equal to the seed content (test `test_concurrent_create_distinct_ids`).
5. THE Sandbox_Manager SHALL make the Sandbox_File appear only when it is complete, so that no reader sees a partial file under the final name.
6. WHEN `create` fails for any reason, THE Sandbox_Manager SHALL remove its temporary file and SHALL leave no `.tmp` file for that call.
7. IF the Seed_Db no longer exists, THEN THE Sandbox_Manager SHALL raise an App_Error with `step` equal to `create_sandbox` and `code` equal to `ErrorCode.CONFIG_MISSING`.
8. IF the `user_version` of the Seed_Db differs from Schema_Version, THEN THE Sandbox_Manager SHALL raise an App_Error with `step` equal to `create_sandbox` and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL create no file.
9. THE Sandbox_Manager SHALL copy the Seed_Db using the SQLite backup interface and SHALL open the Seed_Db read-only.

### Requirement 4: Isolation between visitors

**User Story:** As a judge testing the demo, I want my notes to stay in my own sandbox, so that I never see another visitor's test notes and they never see mine.

#### Acceptance Criteria

1. FOR ALL pairs of distinct Session_Ids A and B and all sequences of writes to A, THE Sandbox_Repository for B SHALL return the same results after the writes as before them (test `test_sandbox_isolation_between_sessions`, property `prop_sandboxes_are_isolated`).
2. WHEN a contribution is added through the Sandbox_Repository of session A, THE Sandbox_Repository of session B SHALL NOT return it from any read method.
3. THE Sandbox_Manager and the Sandbox_Repository SHALL NOT modify the Seed_Db, and the Seed_Db content SHALL be identical before and after any sandbox operation (test `test_seed_unchanged_by_sandbox_writes`).
4. THE Sandbox_Repository SHALL hold a connection to exactly one Sandbox_File and SHALL execute no statement against another file.

### Requirement 5: Opening a sandbox

**User Story:** As the author of the API layer, I want one safe way to get a repository for a visitor, so that every request uses that visitor's file and refreshes its liveness.

#### Acceptance Criteria

1. IF the Sandbox_File does not exist, THEN `open` SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `open_sandbox`, `code` equal to `ErrorCode.SANDBOX_NOT_FOUND`, and `retryable` equal to `False`, and SHALL create no file.
2. WHEN `open(session_id, now)` succeeds, THE Sandbox_Manager SHALL set Last_Seen to Now and commit it before it yields the Sandbox_Repository.
3. WHEN the `with` block of `open` ends normally, THE Sandbox_Manager SHALL commit the transaction, close the connection, and release the per-session lock.
4. IF an exception leaves the `with` block of `open`, THEN THE Sandbox_Manager SHALL roll back the transaction, close the connection, release the per-session lock, and re-raise the exception unchanged.
5. AFTER the `with` block of `open` has ended, ANY call on the yielded Sandbox_Repository SHALL raise an App_Error with `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. WHILE one thread holds `open` for a Session_Id, THE Sandbox_Manager SHALL make `reset`, `delete`, and `cleanup_expired` for that Session_Id wait or skip, and SHALL NOT replace or remove the file under the active block (test `test_reset_waits_for_open_block`, test `test_cleanup_skips_active_sandbox`).
7. THE `exists` method SHALL return a `bool` for a sandbox id only, and SHALL NOT read or reveal anything about the contributions in the file.

### Requirement 6: Reset to seed

**User Story:** As a judge, I want a reset action that returns my sandbox to the exact starting state, so that I can retry the demo from the beginning.

#### Acceptance Criteria

1. WHEN `reset(session_id, now)` succeeds, THE Sandbox_Manager SHALL leave a Sandbox_File whose User_Tables contain exactly the rows of the Seed_Db, whatever was written before (test `test_sandbox_reset_restores_seed`, property `prop_reset_restores_seed`).
2. WHEN `reset` succeeds, THE Sandbox_Manager SHALL set `created_at` and `last_seen` to Now.
3. THE Sandbox_Manager SHALL replace the Sandbox_File atomically, so that a reader sees either the old file or the new file and never a mixture.
4. IF the Sandbox_File does not exist, THEN `reset` SHALL raise an App_Error with `step` equal to `reset_sandbox` and `code` equal to `ErrorCode.SANDBOX_NOT_FOUND`, and SHALL create no file.
5. IF the operating system refuses to replace the file, THEN `reset` SHALL raise an App_Error with `step` equal to `reset_sandbox` and `retryable` equal to `True`, and SHALL leave the old file unchanged.
6. WHEN `reset` fails for any reason, THE Sandbox_Manager SHALL remove its temporary file.
7. THE `reset` method SHALL apply the Seed_Db checks of Requirement 3, criteria 7 and 8, with `step` equal to `reset_sandbox`.
8. THE `reset` method SHALL leave every other sandbox unchanged.

### Requirement 7: Expiry cleanup and deletion

**User Story:** As the server operator, I want old sandboxes removed on a schedule, so that the disk does not fill with abandoned visitor files.

#### Acceptance Criteria

1. WHEN `cleanup_expired(now)` runs, THE Sandbox_Manager SHALL delete every Sandbox_File that is an Expired_Sandbox (test `test_sandbox_ttl_cleanup`, property `prop_ttl_boundary`).
2. THE Sandbox_Manager SHALL keep every Sandbox_File whose `Now - Last_Seen` is less than or equal to the TTL, including one that equals the TTL exactly.
3. THE Sandbox_Manager SHALL read Last_Seen of each candidate while holding that session's lock, immediately before it decides to delete, so that a sandbox touched by `open` just before the decision is kept.
4. WHEN `cleanup_expired` finishes without error, THE Sandbox_Manager SHALL return a sorted `list[str]` of the Session_Ids it deleted.
5. THE `cleanup_expired` method SHALL consider only files whose name fully matches `[0-9a-f]{32}\.db`, and SHALL NOT touch any other file or directory in Sandboxes_Dir.
6. IF a candidate Sandbox_File cannot be read as a database, THEN THE Sandbox_Manager SHALL leave it in place, SHALL process every other candidate, and SHALL then raise one App_Error with `step` equal to `cleanup_expired` whose message lists the unreadable Session_Ids.
7. WHEN `delete(session_id)` succeeds, THE Sandbox_Manager SHALL remove the Sandbox_File. IF the file does not exist, THEN it SHALL raise an App_Error with `step` equal to `delete_sandbox` and `code` equal to `ErrorCode.SANDBOX_NOT_FOUND`.
8. IF Now is not a timezone-aware `datetime`, THEN `cleanup_expired` SHALL raise the App_Error of Requirement 11, criterion 1 before it examines any file.

### Requirement 8: Seed database construction

**User Story:** As the author of the seed loader (C14), I want one function that turns validated contracts into the template database, so that every sandbox starts from the same verified state.

#### Acceptance Criteria

1. WHEN `build_seed_db` succeeds, THE Seed_Db SHALL contain exactly the supplied people, relationships, and contributions, one `clock` row equal to `initial_now`, an empty `sandbox_meta` table, and `user_version` equal to Schema_Version.
2. WHEN `build_seed_db` is called twice with the same input, THE Seed_Builder SHALL produce a Seed_Db with identical User_Tables content.
3. THE Seed_Builder SHALL write to a temporary file in the directory of `seed_path` and SHALL move it into place atomically.
4. IF `build_seed_db` fails, THEN THE Seed_Builder SHALL leave any previous Seed_Db unchanged and SHALL leave no temporary file.
5. IF a relationship or contribution names a person id that is not in `people`, or an id is duplicated within `people`, `contributions`, or the relationship pairs, THEN THE Seed_Builder SHALL raise an App_Error with `step` equal to `build_seed_db` and `code` equal to `ErrorCode.VALIDATION_ERROR` before it writes any file.
6. IF an element of an input sequence is not an instance of its C1 contract, or `initial_now` is not timezone-aware, THEN THE Seed_Builder SHALL raise an App_Error with `component` equal to Component_Id and `code` equal to `ErrorCode.VALIDATION_ERROR`.
7. THE Seed_Builder SHALL store each contribution's `text`, `caption`, and `media_path` exactly as supplied, without trimming or normalization.
8. THE Seed_Builder SHALL store each contribution's `reveal_safe` and `index_card` exactly as supplied.
9. THE Seed_Builder SHALL read no file other than writing its own output, and SHALL NOT read `seed/seed.json`.

### Requirement 9: Typed CRUD returning C1 contracts

**User Story:** As the author of the pipeline and API, I want database reads and writes to give me validated contracts, so that I never handle raw rows.

#### Acceptance Criteria

1. THE Sandbox_Repository SHALL return `Person`, `Relationship`, `Contribution`, `NudgeRecord`, or `ClockState` instances, or lists of them, from every read and write method, and SHALL return no raw row, tuple, or dict.
2. FOR ALL valid `ContributionCreate` values, THE Contribution returned by `add_contribution` and by every later read SHALL carry `text`, `caption`, and `media_path` equal to the supplied strings character for character (property `prop_contribution_roundtrip_verbatim`).
3. THE Sandbox_Repository SHALL expose no `written_at` value in any return value.
4. THE `list_contributions_for_recipient` method SHALL return every contribution addressed to that recipient, in insertion order, and SHALL NOT filter on `reveal_safe`, `unlock_at`, `event_id`, or `sender_id`.
5. THE `list_contributions_by_sender` method SHALL return every contribution from that sender, in insertion order.
6. WHEN `unlock_at` is stored and read back, THE Sandbox_Repository SHALL return a timezone-aware `datetime` that denotes the same instant, including microseconds.
7. THE Sandbox_Repository SHALL execute only parameterized SQL, with no caller value formatted into a statement.
8. WHEN a stored row fails C1 validation on read, THE Sandbox_Repository SHALL raise an App_Error with `step` equal to the method name and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL NOT return a default or partial object.
9. IF a read method that returns one object (`get_person`, `get_contribution`) finds no row, THEN THE Sandbox_Repository SHALL raise an App_Error with `step` equal to the method name and `code` equal to `ErrorCode.VALIDATION_ERROR`.
10. IF a write method receives a sender or recipient id that is not in `people`, THEN THE Sandbox_Repository SHALL raise an App_Error with `step` equal to the method name and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL write nothing.
11. THE `add_nudge` method SHALL return a `NudgeRecord` with a fresh `id`, and `list_nudges_for_sender` SHALL return the nudges for that sender in insertion order.
12. THE `get_clock` and `set_clock` methods SHALL read and write exactly one `ClockState` row per sandbox.
13. IF a method receives an argument of the wrong type, THEN THE Sandbox_Repository SHALL raise an App_Error before it executes any statement.

### Requirement 10: Fail-closed contribution writes

**User Story:** As a sender, I want a note I just wrote to stay unrevealable until its safety has been tagged, so that nothing private is shown by accident.

#### Acceptance Criteria

1. WHEN `add_contribution` succeeds, THE returned Contribution SHALL have `reveal_safe` equal to `False` and `index_card` equal to `None` (test `test_new_contribution_fails_closed`).
2. WHEN `set_index_card(contribution_id, card)` succeeds, THE Sandbox_Repository SHALL store the card, SHALL set the contribution's `reveal_safe` to `card.reveal_safe`, and SHALL return the updated Contribution.
3. IF `card.contribution_id` differs from `contribution_id`, or no contribution has that id, THEN `set_index_card` SHALL raise an App_Error with `step` equal to `set_index_card` and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL change nothing.
4. THE Sandbox_Repository SHALL NOT change `text`, `caption`, `media_path`, `sender_id`, `recipient_id`, `event_id`, or `unlock_at` of an existing contribution through any method.
5. THE Sandbox_Repository SHALL assign each new contribution an `id` made from `uuid.uuid4().hex`.

### Requirement 11: Injected time only

**User Story:** As a tester and demo operator, I want C4 to depend only on the instant I pass in, so that expiry and writes are reproducible and the demo clock stays under control.

#### Acceptance Criteria

1. IF Now is not a `datetime`, or is timezone-naive, THEN EVERY C4 function that takes `now` SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_now`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`, before it touches any file.
2. THE modules in `backend/app/db/` SHALL contain no call to a System_Clock_Function (test `test_db_uses_injected_now`).
3. WHEN the system clock is patched to a time different from Now, THE C4 functions SHALL return the same results as with the unpatched clock.
4. THE Sandbox_Manager SHALL store instants as UTC ISO-8601 text, and SHALL compare Now and Last_Seen as absolute instants regardless of their UTC offsets.

### Requirement 12: Typed errors and no swallowed failures

**User Story:** As a developer, I want every failure to raise a typed error naming the component and step, so that a fault is found quickly and never turns into an empty or default result.

#### Acceptance Criteria

1. THE C4 modules SHALL raise no exception type other than `AppError` for any argument value or storage failure they reject, with `component` equal to Component_Id and a non-blank `step` (test `test_only_app_error_escapes`).
2. WHEN a `sqlite3.Error`, `OSError`, or `UnicodeEncodeError` occurs inside a C4 function, THE function SHALL convert it to an App_Error with `step` equal to its own step and SHALL chain the cause, without including row values in `message_dev`.
3. IF an App_Error is caused by a locked database or a refused file replace, THEN its `retryable` SHALL be `True`. Otherwise `retryable` SHALL be `False`.
4. THE C4 modules SHALL contain no bare `except`, no `except` body that only passes, and no default or fallback value that replaces an invalid argument or a failed read.
5. WHEN a value SQLite cannot store (such as a lone surrogate in `text`) is written, THE Sandbox_Repository SHALL raise an App_Error and SHALL leave the sandbox and its other rows unchanged (test `test_unstorable_values_fail_loudly`).
6. THE C4 modules SHALL define no new exception class and no new `ErrorCode` member.

### Requirement 13: No count or existence leakage and private context

**User Story:** As a recipient, I want nothing about the database layer to reveal how many notes exist or whether any exist, and I want private tags to stay private, so that I cannot learn what was left for me before it is revealed.

#### Acceptance Criteria

1. THE public names of `backend/app/db/` SHALL include no function, method, or return field that reports a count, total, size, or existence of contributions (test `test_no_count_or_existence_api`).
2. THE `message_dev` of every App_Error raised by C4 SHALL contain no Pool_Size_Information and no contribution `text`, `caption`, `media_path`, or `index_card` content (test `test_error_messages_never_contain_row_values`).
3. THE C4 modules SHALL emit no log entry, print output, or warning that contains Pool_Size_Information or contribution content, and SHALL log only the component, a step, and a session id of a valid session.
4. THE Sandbox_Repository SHALL return the stored `reveal_safe` value and index card of every contribution exactly as stored, without hiding or altering them, and SHALL leave every visibility decision to C2 and C6.
5. THE `cleanup_expired` return value SHALL list sandbox ids only and SHALL contain no contribution information.

### Requirement 14: Golden-component structure and project constraints

**User Story:** As the author of components C5 to C14, I want C4 to follow every project convention, so that the pattern stays uniform.

#### Acceptance Criteria

1. EVERY module under `backend/app/db/` (`__init__.py`, `schema.py`, `session_id.py`, `seed.py`, `sandbox.py`, `repository.py`) SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. EVERY public function and method of C4 SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code it raises.
3. THE modules of `backend/app/db/` SHALL import only the Python standard library, `backend.app.contracts`, and the C3 modules `backend.app.config`, `backend.app.clock`, `backend.app.devlog`, and `backend.app.error_helpers`, and SHALL import no other component.
4. THE modules of `backend/app/db/` SHALL contain no read of an environment variable, no network access, and no model call.
5. THE modules of `backend/app/db/` SHALL carry full type annotations on all parameters and return types, and SHALL pass `ruff` and strict `mypy`.
6. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/db/`.
7. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/db/` or for any test file added for C4.
8. THE C4 test suite SHALL use the layout `backend/tests/unit/test_c04_*.py`, `backend/tests/adversarial/test_c04_sandbox_adversarial.py`, and `backend/tests/property/test_c04_sandbox.py`, and every C4 test file name SHALL contain `c04`.
9. THE C4 task list SHALL NOT edit `pyproject.toml`, `scripts/`, C1, C2, or C3 files.

### Requirement 15: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C4 test suite SHALL contain the four tests `test_sandbox_isolation_between_sessions`, `test_sandbox_rejects_path_traversal`, `test_sandbox_reset_restores_seed`, and `test_sandbox_ttl_cleanup`, each exercising Requirements 4, 1, 6, and 7 respectively.
2. THE C4 test suite SHALL contain unit tests for create, read, write, reset, and cleanup, and for an invalid session id.
3. THE C4 test suite SHALL contain concurrency tests for N threads creating the same id and for N threads creating different ids (Requirement 3, criteria 3 and 4).
4. THE C4 test suite SHALL contain at least five adversarial tests, and those tests SHALL cover path-traversal and look-alike ids against every public method, SQL-injection-shaped data, unstorable values, stray files in Sandboxes_Dir, and a repeated same-id creation race.
5. THE C4 test suite SHALL contain Hypothesis property tests named `prop_session_id_gate`, `prop_sandboxes_are_isolated`, `prop_contribution_roundtrip_verbatim`, `prop_ttl_boundary`, and `prop_reset_restores_seed`.
6. THE C4 test suite SHALL build every contract from C1 fixture builders or from Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
7. THE C4 test suite SHALL build its own Seed_Db and Sandboxes_Dir under a temporary directory, and SHALL NOT read or write the repository's `seed/`, `sandboxes/`, or `.env`.
8. THE C4 test suite SHALL contain AST-based source-rule tests for System_Clock_Function calls, environment reads, the import allow-list, bare `except`, headers, and docstring sections.

### Requirement 16: Verification

**User Story:** As the builder, I want one command to prove C4 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c04` runs, THE Verify_Runner SHALL run the C4 tests and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C4 included.
3. THE final task of the C4 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
