# Implementation Plan: C4 Database & Per-Visitor Sandbox

## Overview

Build `backend/app/db/` (`__init__.py`, `schema.py`, `session_id.py`, `seed.py`, `repository.py`, `sandbox.py`) in Python, following the golden-component conventions of C2 (module headers, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, test layout under `backend/tests/{unit,adversarial,property}`). Tests are written first from the requirements and design (Task 2). Then the modules are built in dependency order (Tasks 3 to 7) to pass them. The builder must not edit the tests. All C4 test file names contain `c04`. C4 changes no file of C1, C2, C3, `pyproject.toml`, or `scripts/`. The last task runs `python scripts/verify.py` and shows its output.

## Tasks

- [ ] 1. Preflight: confirm the environment and conventions
  - Confirm `pydantic>=2`, `hypothesis`, `pytest`, `mypy`, `ruff`, and `import-linter` are installed (for example `python -m pip list`). SQLite is part of the standard library.
  - Confirm `python scripts/verify.py --fast` runs on the current tree.
  - Confirm `backend/app/contracts` exports `Person`, `Relationship`, `Contribution`, `ContributionCreate`, `IndexCard`, `NudgeRecord`, `ClockState`, `AppError`, and `ErrorCode.SANDBOX_NOT_FOUND`. Confirm `backend.app.config.DbConfig`, `backend.app.clock.require_aware_now`, `backend.app.devlog.get_logger`, and `backend.app.error_helpers.validation_error` exist.
  - Confirm `backend/app/db/` does not exist yet. Do not edit `pyproject.toml` or `scripts/` (C0 files) and do not read `.env`. List the missing import-linter contract for `db/` as a `VERIFY` item.
  - _Requirements: 14.3, 14.9_

- [ ] 2. Write the C4 tests before the implementation (test-writer; the builder must not edit these files)
  - [ ] 2.1 Write `backend/tests/unit/test_c04_session_id.py`
    - `validate_session_id` accepts valid ids and returns them unchanged. It rejects every non-`str` value and every non-matching string with `component="C4"`, the caller's `step`, `VALIDATION_ERROR`, `retryable=False`, and no rejected value in `message_dev`.
    - `new_session_id` matches the pattern, differs between calls, and calls no clock.
    - _Requirements: 1.1, 1.2, 1.6, 1.8_
  - [ ] 2.2 Write `backend/tests/unit/test_c04_seed.py`
    - `build_seed_db` content: people, relationships, contributions verbatim (including leading and trailing spaces, newlines, emoji, and a keyboard smash), one `clock` row, empty `sandbox_meta`, `user_version == SCHEMA_VERSION`.
    - Idempotent rebuild gives identical table dumps. Atomic failure keeps the previous seed and leaves no temp file. Dangling reference, duplicate ids, wrong element type, and naive `initial_now` raise before any file is written.
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9_
  - [ ] 2.3 Write `backend/tests/unit/test_c04_sandbox.py`
    - Constructor: wrong types raise `init_manager` with `VALIDATION_ERROR`. A missing seed file or missing directory raises `init_manager` with `CONFIG_MISSING`. The constructor creates no file or directory.
    - Create, read, write, reset, and cleanup, end to end. `test_sandbox_isolation_between_sessions`, `test_sandbox_reset_restores_seed` (writes to people-linked tables, contributions, nudges, and the clock, then compares a full table dump with the seed's), and `test_sandbox_ttl_cleanup` (before, exactly at, and after the TTL; a sandbox touched by `open` is kept; returned ids are sorted).
    - `test_seed_unchanged_by_sandbox_writes` (hash or table dump of the seed before and after).
    - `open` on an absent id raises `SANDBOX_NOT_FOUND`. `create` twice raises and leaves the first file unchanged. `create` with a stale `user_version` and with a deleted seed raise the documented errors and leave no file. `delete` and `reset` on an absent id raise `SANDBOX_NOT_FOUND`. `open` commits on normal exit, rolls back on exception, and the repository is unusable afterwards. Naive and non-datetime `now` raise `validate_now` for `create`, `open`, `reset`, and `cleanup_expired`. A refused replace on reset (hold the file open in the test) raises with `retryable=True` and keeps the old file. No `.tmp` file remains after any failure.
    - `exists` returns a `bool` and reads no contribution.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.6, 3.1, 3.2, 3.5, 3.6, 3.7, 3.8, 4.1, 4.3, 5.1, 5.2, 5.3, 5.4, 5.5, 5.7, 6.1, 6.2, 6.4, 6.5, 6.6, 6.7, 6.8, 7.1, 7.2, 7.3, 7.4, 7.7, 7.8, 11.1_
  - [ ] 2.4 Write `backend/tests/unit/test_c04_repository.py`
    - Each CRUD method returns the C1 contract and no raw row. Ordering by insertion. `list_contributions_for_recipient` returns unsafe, locked, and event-tagged notes (no filtering). Unknown sender or recipient raises and writes nothing. `get_person` and `get_contribution` raise on a missing id. A tampered row (edited with a direct `sqlite3` connection in the test) raises on read with no row value in the message.
    - `test_new_contribution_fails_closed`, `set_index_card` sets `reveal_safe` from the card, rejects an id mismatch and an unknown id, and changes no other field. `written_at` is not returned. `unlock_at` round trip across several UTC offsets, including microseconds. `add_nudge` and `list_nudges_for_sender`. `get_clock` and `set_clock`. Wrong-type arguments raise before any statement.
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.8, 9.9, 9.10, 9.11, 9.12, 9.13, 10.1, 10.2, 10.3, 10.4, 10.5, 13.4_
  - [ ] 2.5 Write `backend/tests/unit/test_c04_concurrency.py`
    - `test_concurrent_create_same_id_single_winner` (16 threads, `threading.Barrier`), `test_concurrent_create_distinct_ids` (16 threads), `test_reset_waits_for_open_block`, `test_cleanup_skips_active_sandbox`. Use bounded joins so a failure cannot hang the suite.
    - _Requirements: 3.3, 3.4, 5.6, 7.3_
  - [ ] 2.6 Write `backend/tests/unit/test_c04_source_rules.py`
    - AST scans of every module in `backend/app/db/`: `test_db_uses_injected_now` (no System_Clock_Function call; also patch the system clock and confirm unchanged results), no `os.environ` or `os.getenv` and no `dotenv`, import allow-list (standard library, `backend.app.contracts`, and the four C3 modules; nothing from `harness`, `api`, `models`, `demo`, `prompts`), no bare `except` and no `except` body that only passes, no new exception class and no `ErrorCode` definition, six-field headers, `IN`, `OUT`, `FAILS-WITH` on every public function and method, `test_no_count_or_existence_api` (no public name or return annotation that reports a count, total, size, or existence of contributions), and the `__init__` export list.
    - _Requirements: 2.5, 11.2, 11.3, 12.4, 12.6, 13.1, 14.1, 14.2, 14.3, 14.4, 14.5_
  - [ ] 2.7 Write `backend/tests/unit/test_c04_error_messages.py`
    - `test_error_messages_never_contain_row_values`: trigger every documented error with text, caption, `media_path`, and index-card content that contains a marker string, then assert the marker, any count, and any rejected session id are absent from `message_dev` and from captured log output.
    - `test_only_app_error_escapes`: drive each public function with bad arguments and with injected storage failures (monkeypatch `sqlite3.connect`, `os.replace`, `os.link`, and `shutil`-free file calls to raise `sqlite3.OperationalError`, `OSError`, and `UnicodeEncodeError`), and assert only `AppError` with component `C4` escapes, that locked or refused-replace cases are `retryable=True`, and that the cause is chained.
    - _Requirements: 12.1, 12.2, 12.3, 13.2, 13.3_
  - [ ] 2.8 Write `backend/tests/property/test_c04_sandbox.py` (Hypothesis)
    - Create temporary directories inside each test body with `tempfile.TemporaryDirectory()`, not with function-scoped fixtures.
    - [ ]* 2.8.1 Write property test `prop_session_id_gate`
      - **Property 2: Session-id gate**
      - **Validates: Requirements 1.1, 1.2, 1.4**
    - [ ]* 2.8.2 Write property test `prop_sandboxes_are_isolated`
      - **Property 1: Isolation**
      - **Validates: Requirements 4.1, 4.2**
    - [ ]* 2.8.3 Write property test `prop_contribution_roundtrip_verbatim`
      - **Property 7: Verbatim round trip**
      - **Validates: Requirements 9.2, 9.3, 9.6**
    - [ ]* 2.8.4 Write property test `prop_ttl_boundary`
      - **Property 4: TTL rule**
      - **Validates: Requirements 7.1, 7.2**
    - [ ]* 2.8.5 Write property test `prop_reset_restores_seed`
      - **Property 3: Reset fidelity**
      - **Validates: Requirements 6.1, 6.2**
  - [ ] 2.9 Write `backend/tests/adversarial/test_c04_sandbox_adversarial.py` with five tests
    - `test_sandbox_rejects_path_traversal`: every attack string listed in Requirement 1 criterion 3, against `create`, `exists`, `open`, `reset`, and `delete`. Each raises `AppError`, and a directory listing taken beforehand (including a sentinel file placed one level above `sandboxes_dir`) is unchanged.
    - `test_sql_injection_shaped_data_is_inert`, `test_unstorable_values_fail_loudly`, `test_cleanup_only_touches_sandbox_files` (stray files, a directory named like a sandbox, a stale `.tmp`, and one corrupt sandbox file), and `test_concurrent_create_same_id_single_winner_stress` (64 threads, repeated).
    - Build any fake secret-looking value without the `api_key = "<16 or more characters>"` assignment form (the `verify.py` secret scan matches it).
    - _Requirements: 1.2, 1.3, 1.5, 1.7, 3.3, 7.5, 7.6, 12.5, 15.4_
  - Confirm the new tests are collected and fail only because the modules do not exist yet (`python -m pytest backend/tests -k c04 --collect-only`).
  - _Requirements: 14.8, 15.1, 15.2, 15.3, 15.5, 15.6, 15.7, 15.8_

- [ ] 3. Implement `backend/app/db/schema.py` and `backend/app/db/session_id.py`
  - `schema.py`: `SCHEMA_VERSION = 1`, `TABLE_NAMES`, the DDL from the design (tables `people`, `relationships`, `contributions`, `nudges`, `clock`, `sandbox_meta`, and both contribution indexes), `create_schema(conn)` (sets `PRAGMA user_version`), and `configure_connection(conn)` (`PRAGMA foreign_keys = ON`).
  - `session_id.py`: `SESSION_ID_PATTERN`, `validate_session_id(session_id, *, step)`, and `new_session_id()`. Use `fullmatch` and an exact `type(...) is str` check. The error message names the rule, never the value.
  - Add the six-field module headers and `IN/OUT/FAILS-WITH` docstrings. Use `COMPONENT: Final[str] = "C4"` as in C2.
  - _Requirements: 1.1, 1.2, 1.3, 1.6, 1.8, 11.4, 14.1, 14.2, 14.5_

- [ ] 4. Implement `backend/app/db/repository.py`
  - [ ] 4.1 Add shared helpers: UTC ISO-8601 encode and decode for datetimes, row-to-contract builders that call `model_validate` and raise `AppError` without row values, and a wrapper that converts `sqlite3.Error`, `OSError`, and `UnicodeEncodeError` into `AppError` with the method's step, the right `retryable` flag, and `from` chaining.
    - _Requirements: 9.7, 9.8, 11.4, 12.2, 12.3_
  - [ ] 4.2 Implement `SandboxRepository` reads: `list_people`, `get_person`, `list_relationships`, `get_contribution`, `list_contributions_for_recipient`, `list_contributions_by_sender`, `list_nudges_for_sender`, `get_clock`. Use parameterized SQL and `ORDER BY seq`. Do not filter on `reveal_safe`, `unlock_at`, or `event_id`. Add no count or existence method.
    - _Requirements: 9.1, 9.4, 9.5, 9.6, 9.9, 9.11, 9.12, 13.1_
  - [ ] 4.3 Implement writes: `add_contribution` (fresh `uuid4().hex` id, `reveal_safe=False`, `index_card=NULL`, `written_at=now`, never returned), `set_index_card`, `add_nudge`, `set_clock`. Validate argument types and unknown people before any statement. Support a closed state so that calls after the `with` block raise.
    - _Requirements: 5.5, 9.2, 9.3, 9.10, 9.13, 10.1, 10.2, 10.3, 10.4, 10.5, 12.5_

- [ ] 5. Implement `backend/app/db/seed.py`
  - Implement `build_seed_db(seed_path, *, people, relationships, contributions, initial_now)`. Validate types, uniqueness, and references before writing. Build into a temporary file in the same directory, set `user_version`, insert rows verbatim and the single `clock` row, then `os.replace` onto `seed_path`. Remove the temporary file in a `finally` block. Read no `seed.json`.
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9, 11.1_

- [ ] 6. Implement `backend/app/db/sandbox.py`
  - [ ] 6.1 Implement the constructor checks and the private helpers: `_sandbox_path` (validated id, containment assertion), a per-session `threading.Lock` registry guarded by one registry lock, a read-only seed opener (`mode=ro` URI), and a copy routine that uses `sqlite3.Connection.backup` into a temporary file with a random suffix in `sandboxes_dir`, checks `user_version`, and writes `created_at` and `last_seen`.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 3.9, 11.4_
  - [ ] 6.2 Implement `create` (copy, then `os.link` to the final name, then remove the temporary file; map `FileExistsError` to the documented error) and `exists`.
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 5.7_
  - [ ] 6.3 Implement `open` as a context manager: validate, take the session lock, require the file, set and commit `last_seen`, yield a repository, then commit or roll back, close the connection and the repository, and release the lock.
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_
  - [ ] 6.4 Implement `reset` (copy into a temporary file, set both meta rows to `now`, `os.replace`, map a refused replace to a retryable error, remove the temporary file on failure) and `delete`.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 7.7_
  - [ ] 6.5 Implement `cleanup_expired`: list only `[0-9a-f]{32}.db` regular files, take each session lock, read `last_seen` under the lock, delete when `now - last_seen > ttl`, record unreadable files, and raise one `AppError` after the loop if any were unreadable. Return the sorted list of deleted ids.
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.8_
  - Log only component, step, and a valid session id through `get_logger`. Never log note content, counts, or a rejected id.
  - _Requirements: 13.3_

- [ ] 7. Implement `backend/app/db/__init__.py`
  - Add the six-field header and re-export `SandboxManager`, `SandboxRepository`, `build_seed_db`, `validate_session_id`, `new_session_id`, `SCHEMA_VERSION`, and `COMPONENT`. Define no other public name.
  - _Requirements: 14.1, 14.3_

- [ ] 8. Checkpoint: run the C4 tests and the fast check
  - Run `python scripts/verify.py --component c04` and `python scripts/verify.py --fast`. Fix every failure at its root cause in the implementation. Do not edit the tests. Ask the user if a test and the requirements appear to disagree.
  - Run `python -m pytest backend/tests -k "c04 and concurrency"` five times in a row and confirm it passes every time.
  - _Requirements: 3.3, 3.4, 14.5, 14.6, 14.7, 16.1_

- [ ] 9. Final verification: run `python scripts/verify.py` and show its output
  - Run `python scripts/verify.py` from the repository root with C4 included. Confirm exit status 0.
  - Paste the complete output verbatim in the completion report. Do not summarize or trim it.
  - Report (maximum 15 lines): files created, assumptions, anything not done, and these `VERIFY` items: no import-linter contract for `db/` in `pyproject.toml` (Open Item 2 of the design), no storage `ErrorCode` (Open Item 1), the liveness clock that C12 must pass to `open` and `cleanup_expired` (Open Item 4), and the blueprint tables not created (Open Item 3).
  - _Requirements: 16.1, 16.2, 16.3_

## Notes

- Tasks marked with `*` are property-based tests. They are listed as sub-tasks of 2.8 and are required.
- Test files are written first and stay read-only for the builder (`.kiro` agent permissions deny `backend/tests/**` writes to the builder).
- Design Open Items 1 to 6 (no storage `ErrorCode`, no import-linter contract for `db/`, blueprint tables not created, the clock that drives the TTL, paths supplied by C12, the per-sandbox `clock` table) are decisions for the user or for C0, C1, C11, C12, and C14. C4 does not work around them.
- `sandbox.py` is built in several sub-tasks that edit one file, so they run one after another, not in parallel.
- C4 does not use mutation testing (STANDARD rigor).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7", "2.8.1", "2.8.2", "2.8.3", "2.8.4", "2.8.5", "2.9"] },
    { "id": 2, "tasks": ["3"] },
    { "id": 3, "tasks": ["4.1", "5"] },
    { "id": 4, "tasks": ["4.2", "4.3", "6.1"] },
    { "id": 5, "tasks": ["6.2"] },
    { "id": 6, "tasks": ["6.3"] },
    { "id": 7, "tasks": ["6.4"] },
    { "id": 8, "tasks": ["6.5"] },
    { "id": 9, "tasks": ["7"] },
    { "id": 10, "tasks": ["8"] },
    { "id": 11, "tasks": ["9"] }
  ]
}
```
