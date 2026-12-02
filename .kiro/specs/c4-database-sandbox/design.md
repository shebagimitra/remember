# Design Document: C4 Database & Per-Visitor Sandbox

## Overview

C4 is the SQLite persistence layer of Remember. It lives in `backend/app/db/`. It has three jobs. It defines the database schema and builds the template `seed.db` from validated C1 contracts. It clones that template into one isolated file per visitor, `sandboxes/<session_id>.db`, and supports reset to the exact seed state and deletion of expired sandboxes. It gives the rest of the backend typed CRUD operations that return C1 contracts (`Person`, `Relationship`, `Contribution`, `NudgeRecord`, `ClockState`) and never raw rows.

C4 turns four product rules into code. Every visitor owns a separate file, so one visitor's writes cannot appear for another (blueprint 12.3, hard rule 6). A `session_id` is accepted only if it is exactly 32 lowercase hex characters, so it can never name a path outside `sandboxes/`. Time is never read from the system clock: every operation that needs a time takes `now` as an argument (steering `product`, `harness`). Failures raise `AppError` with component `C4` and a step; nothing falls back to a default path, an empty result, or a silent skip (steering `tech`, hard rule 5). Contribution text is stored and returned verbatim and C4 exposes no count, total, or existence check (hard rules 1 and 2).

**Tier:** MEDIUM | **Rigor:** STANDARD | **Language:** Python 3.11+ (detected from the FastAPI and Pydantic stack in the workspace rules). Source of record: `docs/build_guide.md` section C4, `docs/blueprint.md` sections 12.1 and 12.3, and the C1 and C3 code in `backend/app/`. C4 follows the structure of C2 (`backend/app/harness/eligibility.py` and `.kiro/specs/c2-eligibility/requirements.md`): six-field module header, `IN/OUT/FAILS-WITH` docstrings, `AppError` with component and step, and the `unit + adversarial + property` test layout. C4 does not use mutation testing (STANDARD rigor).

## Repository findings (alignment with existing conventions)

- `backend/app/db/` does not exist yet. `backend/app/` holds `config.py`, `clock.py`, `devlog.py`, `error_helpers.py` (C3), `contracts/` (C1), and `harness/eligibility.py` (C2).
- `backend/app/config.py` exposes `DbConfig(sandbox_ttl_hours: PositiveInt)` through `get_db_config(env)`. It exposes **no path setting**. C4 therefore receives `seed_path` and `sandboxes_dir` as explicit constructor arguments from C12 startup, and never invents a default path. `.env.example` has `SANDBOX_TTL_HOURS=6`. `.gitignore` already ignores `sandboxes/` and `*.db`.
- `backend/app/contracts/errors.py` defines `AppError`. `ErrorCode` already has `SANDBOX_NOT_FOUND`, `VALIDATION_ERROR`, and `CONFIG_MISSING`. It has no storage-specific code (Open Item 1).
- `backend/app/contracts/_base.py` defines `Id` as a non-empty string with no whitespace and no NUL, and `Text` as non-blank and NUL-free. `Contribution` has no `written_at` field. The blueprint stores `written_at`, so C4 stores it as a column that no C1 contract exposes.
- `backend/app/contracts/contributions.py`: `ContributionCreate` has no `reveal_safe` and no `index_card`. `Contribution.reveal_safe` is a separate field from `IndexCard.reveal_safe`.
- `backend/app/clock.py` provides `require_aware_now(now, component=, step=)`. C4 reuses it for `now` validation. `backend/app/error_helpers.py` provides `validation_error` and `config_missing_error`. `backend/app/devlog.py` provides `get_logger(component)`.
- `pyproject.toml` has one import-linter contract (contracts never import `os`, `pathlib`, `sqlite3`). The component-independence contract is commented out. `pyproject.toml` and `scripts/` are C0 files that C4 must not edit, so C4's import rules are also enforced by an AST test (Open Item 2).
- `scripts/verify.py --component c04` runs `pytest backend/tests -k c04`. Every C4 test file name must contain `c04`.
- `scripts/check_headers.py` requires six docstring fields in every module: `Purpose:`, `Input:`, `Output:`, `Called by:`, `Calls:`, `If it breaks check:`.
- The build guide lists C4's consumers as C11, C12, C13, and C14. C14 parses `seed/seed.json` into C1 contracts and calls C4's `build_seed_db`. C4 does not read `seed.json`.

## Architecture

```mermaid
graph TD
    subgraph c1["backend/app/contracts/ (C1)"]
        CON["contributions.py<br/>Contribution, ContributionCreate, IndexCard"]
        PEO["people.py<br/>Person, Relationship"]
        INT["interactions.py<br/>NudgeRecord, ClockState"]
        ERR["errors.py + vocab.py<br/>AppError, ErrorCode"]
    end

    subgraph c3["backend/app/ (C3)"]
        CFG["config.py<br/>DbConfig"]
        CLK["clock.py<br/>require_aware_now"]
        LOG["devlog.py<br/>get_logger"]
        HLP["error_helpers.py"]
    end

    subgraph c4["backend/app/db/ (C4)"]
        SCH["schema.py<br/>DDL, SCHEMA_VERSION"]
        SEED["seed.py<br/>build_seed_db"]
        SID["session_id.py<br/>validate_session_id, new_session_id"]
        MGR["sandbox.py<br/>SandboxManager"]
        REPO["repository.py<br/>SandboxRepository"]
    end

    C14["C14 seed loader"] -->|contracts + seed path| SEED
    C12["C12 API / startup"] -->|DbConfig, seed_path, sandboxes_dir| MGR
    C12 -->|"open(session_id, now)"| MGR
    C11["C11 / C13 / C12 handlers"] -->|typed CRUD| REPO

    SCH --> SEED & MGR & REPO
    SID --> MGR
    MGR -->|yields| REPO
    SEED -->|writes| SEEDDB[("seed.db (read-only template)")]
    MGR -->|"backup copy"| SEEDDB
    MGR -->|creates / resets / deletes| SBX[("sandboxes/&lt;session_id&gt;.db")]
    REPO -->|reads / writes| SBX

    CON & PEO & INT --> REPO
    CON & PEO --> SEED
    ERR --> SID & MGR & REPO & SEED
    CFG --> MGR
    CLK --> MGR & REPO & SEED
    LOG --> MGR
    HLP --> SID & MGR & REPO & SEED
```

Dependency rules:

- `db/` modules import only the standard library (`sqlite3`, `pathlib`, `os`, `threading`, `secrets`, `re`, `json`, `uuid`, `datetime`, `contextlib`, `typing`), `backend.app.contracts`, and the C3 modules `backend.app.config` (type `DbConfig` only), `backend.app.clock`, `backend.app.devlog`, and `backend.app.error_helpers`. No import of `backend.app.harness`, `backend.app.api`, `backend.app.models`, `backend.app.demo`, or `backend.app.prompts`.
- C4 reads no environment variable and never references `os.environ` or `os.getenv`. The TTL arrives as a `DbConfig` argument.
- C1 imports nothing from C4.
- Import order inside `db/`: `schema` and `session_id` import no other `db` module. `seed` and `repository` import `schema`. `sandbox` imports `schema`, `session_id`, and `repository`. No cycles.

### Isolation model

One SQLite file per visitor. The file name is derived only from a validated `session_id`. A repository holds a connection to exactly one file. There is no shared connection, no shared table, and no cross-file query. The seed file is opened read-only and only to copy from.

### Sandbox lifecycle

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> Active: create(session_id, now)
    Active --> Active: open(session_id, now) touches last_seen
    Active --> Active: reset(session_id, now) re-copies seed
    Active --> Absent: delete(session_id)
    Active --> Absent: cleanup_expired(now) when now - last_seen > ttl
    Absent --> Absent: open / reset / delete raise SANDBOX_NOT_FOUND
```

### Create, open, and reset

```mermaid
sequenceDiagram
    participant A as C12 handler
    participant M as SandboxManager
    participant S as seed.db (read-only)
    participant T as tmp file
    participant F as sandboxes/sid.db

    A->>M: create(session_id, now)
    M->>M: validate session_id and now
    M->>M: take per-session lock
    M->>S: open read-only, check user_version
    M->>T: sqlite backup(seed -> tmp)
    M->>T: insert created_at, last_seen = now
    M->>F: os.link(tmp, final) (fails if final exists)
    M->>T: unlink tmp
    M-->>A: None

    A->>M: open(session_id, now)
    M->>M: validate, take per-session lock
    M->>F: connect, set last_seen = now, commit
    M-->>A: SandboxRepository (typed CRUD)
    A->>M: leave with-block: commit or rollback, close, release lock

    A->>M: reset(session_id, now)
    M->>M: validate, take per-session lock, require file exists
    M->>T: sqlite backup(seed -> tmp), set created_at and last_seen = now
    M->>F: os.replace(tmp, final)
```

### Expiry cleanup

```mermaid
sequenceDiagram
    participant J as C12 cleanup job
    participant M as SandboxManager
    participant D as sandboxes dir

    J->>M: cleanup_expired(now)
    M->>D: list files matching session-id pattern + ".db"
    loop each candidate session_id
        M->>M: take per-session lock
        M->>D: read last_seen
        alt now - last_seen > ttl
            M->>D: unlink file
        else not expired
            M->>M: leave file
        end
        M->>M: release lock
    end
    M-->>J: list of deleted session_ids (sorted)
```

## Components and Interfaces

### Component 1: `session_id.py`

**Purpose:** The only definition of a valid session id. Accepts exactly 32 lowercase hex characters (`secrets.token_hex(16)` output). This closes path traversal, separators, drive letters, alternate data streams, device names, trailing dots and spaces, and case-folding collisions on Windows and macOS in one rule.

```python
SESSION_ID_PATTERN: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{32}")  # used with fullmatch

def validate_session_id(session_id: object, *, step: str) -> str: ...
def new_session_id() -> str: ...
```

**Responsibilities:**
- `validate_session_id` returns the same string when `type(session_id) is str` and `SESSION_ID_PATTERN.fullmatch` succeeds. Otherwise it raises `AppError(component="C4", step=step, code=VALIDATION_ERROR, retryable=False)`. The message names the rule, never the offending value, so a hostile value cannot reach the log.
- `new_session_id` returns `secrets.token_hex(16)`. It reads no clock.

### Component 2: `schema.py`

**Purpose:** The single definition of table layout and the schema version.

```python
SCHEMA_VERSION: Final[int] = 1
TABLE_NAMES: Final[tuple[str, ...]] = (
    "people", "relationships", "contributions", "nudges", "clock", "sandbox_meta",
)

def create_schema(conn: sqlite3.Connection) -> None: ...
def configure_connection(conn: sqlite3.Connection) -> None: ...   # PRAGMA foreign_keys=ON, busy handling
```

### Component 3: `seed.py`

**Purpose:** Build `seed.db` from validated contracts. C14 calls it. It is idempotent and atomic.

```python
def build_seed_db(
    seed_path: Path,
    *,
    people: Sequence[Person],
    relationships: Sequence[Relationship],
    contributions: Sequence[Contribution],
    initial_now: datetime,
) -> None: ...
```

**Responsibilities:**
- Write to a temporary file in the same directory, then `os.replace` onto `seed_path`, so a failed build never leaves a half-written template and a rebuild with the same input yields identical table contents.
- Reject dangling references (a relationship or contribution that names a person not in `people`) with `AppError` before writing.
- Store each contribution's `written_at` as `initial_now` (the seed has no writing time of its own; the column is never returned).
- Set `PRAGMA user_version = SCHEMA_VERSION`. Leave `sandbox_meta` empty. Insert the single `clock` row from `initial_now`.

### Component 4: `sandbox.py`

**Purpose:** Create, open, reset, delete, and expire sandboxes. All file-level work and all locking is here.

```python
class SandboxManager:
    def __init__(self, *, seed_path: Path, sandboxes_dir: Path, config: DbConfig) -> None: ...
    def create(self, session_id: str, now: datetime) -> None: ...
    def exists(self, session_id: str) -> bool: ...
    @contextmanager
    def open(self, session_id: str, now: datetime) -> Iterator[SandboxRepository]: ...
    def reset(self, session_id: str, now: datetime) -> None: ...
    def delete(self, session_id: str) -> None: ...
    def cleanup_expired(self, now: datetime) -> list[str]: ...
```

**Responsibilities:**
- The constructor validates its arguments and touches no sandbox. `seed_path` must be an existing file and `sandboxes_dir` an existing directory. C4 never creates `sandboxes_dir` and never substitutes a default.
- `create` is atomic and fails if the sandbox exists. Of N concurrent creates for one id, exactly one succeeds.
- `open` is the only way to obtain a `SandboxRepository`. It holds the per-session lock for the whole `with` block, so `reset`, `delete`, and `cleanup_expired` cannot replace or remove the file under an active operation in the same process.
- `cleanup_expired` is the only automatic deleter. It re-reads `last_seen` under the session lock, so a sandbox touched by `open` an instant earlier is not deleted.
- `exists` answers only for a sandbox id, not for notes. It leaks nothing about contributions.

### Component 5: `repository.py`

**Purpose:** Typed CRUD on one sandbox connection. Every method takes and returns C1 contracts, uses parameterized SQL only, and validates what it reads back.

```python
class SandboxRepository:
    # reads
    def list_people(self) -> list[Person]: ...
    def get_person(self, person_id: str) -> Person: ...
    def list_relationships(self) -> list[Relationship]: ...
    def get_contribution(self, contribution_id: str) -> Contribution: ...
    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]: ...
    def list_contributions_by_sender(self, sender_id: str) -> list[Contribution]: ...
    def list_nudges_for_sender(self, sender_id: str) -> list[NudgeRecord]: ...
    def get_clock(self) -> ClockState: ...
    # writes
    def add_contribution(self, create: ContributionCreate, *, now: datetime) -> Contribution: ...
    def set_index_card(self, contribution_id: str, card: IndexCard) -> Contribution: ...
    def add_nudge(self, sender_id: str, recipient_id: str, prompt_text: str) -> NudgeRecord: ...
    def set_clock(self, state: ClockState) -> ClockState: ...
```

**Responsibilities:**
- `list_contributions_for_recipient` returns the recipient's whole pool in insertion order, with no filtering on `reveal_safe`, `unlock_at`, or event. C2 owns eligibility. C4 filters only on the addressee, which is the lookup key the caller asked for.
- Expose no count, total, `exists`, `has_any`, or `LIMIT`-reporting method for contributions (hard rule 2). A caller learns how many notes it got only by taking `len()` of a list it is entitled to hold.
- `add_contribution` assigns `id = uuid.uuid4().hex`, stores `reveal_safe = False` and `index_card = NULL` (fail closed, hard rule 6), and stores `written_at = now`. A new note stays unrevealable until C7 calls `set_index_card`.
- `set_index_card` writes the card JSON and sets the `reveal_safe` column to `card.reveal_safe`. It requires `card.contribution_id == contribution_id`.
- Every read validates its rows into the C1 model with `model_validate`. A row that fails raises `AppError` whose message names the table and step only, never a row value (`text`, `caption`, and `index_card` stay out of messages).

### Component 6: `backend/app/db/__init__.py`

**Purpose:** Re-export the public names: `SandboxManager`, `SandboxRepository`, `build_seed_db`, `validate_session_id`, `new_session_id`, `SCHEMA_VERSION`, and the constant `COMPONENT`. The module carries the six-field header.

## Data Models

C4 adds no new C1 contract and no new `ErrorCode`. It uses `Person`, `Relationship`, `Contribution`, `ContributionCreate`, `IndexCard`, `NudgeRecord`, `ClockState`, and `AppError`.

### SQLite schema (version 1)

```sql
CREATE TABLE people (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    avatar_key  TEXT
);
CREATE TABLE relationships (
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    label        TEXT NOT NULL,
    PRIMARY KEY (sender_id, recipient_id),
    CHECK (sender_id <> recipient_id)
);
CREATE TABLE contributions (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,   -- insertion order
    id           TEXT NOT NULL UNIQUE,
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    type         TEXT NOT NULL,
    text         TEXT NOT NULL,                       -- verbatim, never normalized
    media_path   TEXT,
    caption      TEXT,
    event_id     TEXT,
    written_at   TEXT NOT NULL,                       -- stored, never returned (no C1 field)
    unlock_at    TEXT,                                -- UTC ISO-8601 or NULL
    index_card   TEXT,                                -- IndexCard JSON or NULL
    reveal_safe  INTEGER NOT NULL CHECK (reveal_safe IN (0, 1)),
    CHECK (sender_id <> recipient_id)
);
CREATE INDEX contributions_by_recipient ON contributions(recipient_id, seq);
CREATE INDEX contributions_by_sender    ON contributions(sender_id, seq);
CREATE TABLE nudges (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    id           TEXT NOT NULL UNIQUE,
    sender_id    TEXT NOT NULL REFERENCES people(id),
    recipient_id TEXT NOT NULL REFERENCES people(id),
    prompt_text  TEXT NOT NULL
);
CREATE TABLE clock (
    id       INTEGER PRIMARY KEY CHECK (id = 1),      -- exactly one row
    demo_now TEXT NOT NULL                            -- UTC ISO-8601
);
CREATE TABLE sandbox_meta (
    key   TEXT PRIMARY KEY CHECK (key IN ('created_at', 'last_seen')),
    value TEXT NOT NULL                               -- UTC ISO-8601
);
PRAGMA user_version = 1;
```

**Validation rules:**
- Datetimes are stored as `value.astimezone(timezone.utc).isoformat()` and read with `datetime.fromisoformat`. Instants round-trip exactly, including microseconds. The original offset is not preserved. Aware datetimes that denote the same instant compare equal, so C2's `unlock_at > now` check is unaffected.
- Text columns hold the caller's string exactly. C4 never calls `strip`, `lower`, or `normalize`.
- `PRAGMA foreign_keys = ON` is set on every connection. Journal mode stays at the SQLite default (rollback journal) so each sandbox is one file with no `-wal` or `-shm` side files to copy, clean, or leak.
- `index_card` is validated with `IndexCard.model_validate_json` on read.
- Tables `events`, `checkins`, `reveals`, and `interview_state` from the blueprint list are not created. No C1 contract stores them, and no listed consumer needs them yet (Open Item 3).

### Sandbox path rule

`sandbox_path(session_id) = sandboxes_dir / (validate_session_id(session_id) + ".db")`, with `sandboxes_dir` resolved once in the constructor. A second check asserts `path.parent == sandboxes_dir` before any file operation (defense in depth; the pattern already guarantees it).

## Key Functions with Formal Specifications

### `validate_session_id(session_id, *, step) -> str`

**Preconditions:** `step` is a valid `Id` string.
**Postconditions:**
- Returns `session_id` unchanged iff `type(session_id) is str` and `SESSION_ID_PATTERN.fullmatch(session_id)`.
- Otherwise raises `AppError(component="C4", step=step, code=VALIDATION_ERROR, retryable=False)` and the message does not contain `session_id`.
- No file or directory is touched.
**Loop invariants:** N/A.

### `SandboxManager.create(session_id, now)`

**Preconditions:** the constructor succeeded; `session_id` is a valid session id; `now` is a timezone-aware `datetime`; `seed_path` holds a database with `user_version == SCHEMA_VERSION`.
**Postconditions:**
- On success, `sandboxes_dir/<session_id>.db` exists, every user table equals the seed's table contents, `created_at == last_seen == now` (UTC), and no `.tmp` file remains.
- If the file already exists, raises `AppError(step="create_sandbox", code=VALIDATION_ERROR)` and the existing file is unchanged.
- On any failure no partial `<session_id>.db` is visible. A leftover temp file is removed in a `finally` block.
- No other session's file is read or modified.

### `SandboxManager.open(session_id, now)`

**Preconditions:** valid `session_id`; aware `now`.
**Postconditions:**
- If the sandbox file is absent: raises `AppError(step="open_sandbox", code=SANDBOX_NOT_FOUND, retryable=False)`.
- Otherwise `last_seen` is set to `now` and committed, then a repository bound to that file is yielded.
- On normal exit the transaction commits. On any exception inside the block the transaction rolls back, the connection closes, the lock releases, and the exception propagates unchanged.
- The repository is invalid after the block (calls raise `AppError`).

### `SandboxManager.reset(session_id, now)`

**Preconditions:** valid `session_id`; aware `now`; sandbox exists.
**Postconditions:**
- After success, all user tables (`people`, `relationships`, `contributions`, `nudges`, `clock`) equal the seed's, and `created_at == last_seen == now`.
- The replacement is atomic: a reader sees the old file or the new file, never a mixture.
- A sandbox that does not exist raises `SANDBOX_NOT_FOUND` and creates nothing.
- If the OS refuses the replace (file held open elsewhere), raises `AppError(step="reset_sandbox", retryable=True)` and the old file is unchanged.

### `SandboxManager.cleanup_expired(now) -> list[str]`

**Preconditions:** aware `now`.
**Postconditions:**
- Deletes exactly the sandboxes `s` for which `now - last_seen(s) > timedelta(hours=config.sandbox_ttl_hours)`, with a strict comparison. A sandbox at exactly the TTL is kept.
- Returns the sorted `session_id`s it deleted.
- Considers only files whose name is `<32 hex>.db`. Any other file in the directory (including `seed.db` if misplaced, `.gitkeep`, temp files) is never touched.
- A sandbox file that cannot be read as a database is left in place. After all other candidates are processed, the call raises one `AppError(step="cleanup_expired")` that lists those session ids. Nothing is deleted on a guess.
**Loop invariant:** every candidate processed so far is either deleted (expired when examined under its lock) or left (not expired, or unreadable and recorded).

### `SandboxRepository.add_contribution(create, *, now) -> Contribution`

**Preconditions:** `create` is a `ContributionCreate`; `now` is aware; `create.sender_id` and `create.recipient_id` exist in `people`.
**Postconditions:**
- Returns a `Contribution` with a fresh `id`, `text == create.text` exactly, `reveal_safe is False`, `index_card is None`.
- `written_at` is stored as `now` and appears in no return value.
- Unknown sender or recipient raises `AppError(step="add_contribution", code=VALIDATION_ERROR)`.

### `build_seed_db(seed_path, *, people, relationships, contributions, initial_now)`

**Preconditions:** all contracts are C1 instances; ids are unique within each list; `initial_now` is aware; the parent directory of `seed_path` exists.
**Postconditions:**
- `seed_path` holds a database with `user_version == SCHEMA_VERSION` whose tables contain exactly the supplied rows, `sandbox_meta` empty, one `clock` row.
- Calling it twice with the same input yields identical table contents.
- On any failure the previous `seed_path` (if any) is unchanged.

## Algorithmic Pseudocode

### Create a sandbox

```pascal
ALGORITHM createSandbox(session_id, now)
INPUT: session_id, now
OUTPUT: nothing (raises AppError on failure)

BEGIN
  sid  ← validate_session_id(session_id, step = "create_sandbox")
  require_aware_now(now, component = "C4", step = "validate_now")
  final ← sandboxes_dir / (sid + ".db")
  ASSERT final.parent = sandboxes_dir

  ACQUIRE lock_for(sid)
  tmp ← sandboxes_dir / (sid + "." + token_hex(8) + ".tmp")
  TRY
    src ← open_read_only(seed_path)
    IF user_version(src) ≠ SCHEMA_VERSION THEN RAISE AppError("create_sandbox", VALIDATION_ERROR) END IF
    dst ← connect(tmp)
    src.backup(dst)                         // consistent copy, no byte-level file copy
    insert sandbox_meta('created_at', utc(now)), ('last_seen', utc(now)) INTO dst
    commit(dst); close(dst); close(src)
    link(tmp, final)                        // atomic; fails if final exists
  CATCH FileExistsError  → RAISE AppError("create_sandbox", VALIDATION_ERROR, "sandbox already exists")
  CATCH sqlite3.Error, OSError → RAISE AppError("create_sandbox", ..., retryable = is_transient)
  FINALLY
    unlink(tmp) IF tmp exists
    RELEASE lock_for(sid)
  END TRY
END
```

**Preconditions:** see `create`.
**Postconditions:** see `create`.
**Loop invariants:** N/A.

### Expire sandboxes

```pascal
ALGORITHM cleanupExpired(now)
INPUT: now (aware datetime)
OUTPUT: deleted (sorted list of session_id)

BEGIN
  require_aware_now(now, component = "C4", step = "validate_now")
  ttl ← timedelta(hours = config.sandbox_ttl_hours)
  deleted ← []
  unreadable ← []

  FOR each file f IN sandboxes_dir DO
    ASSERT every sid in deleted had now - last_seen(sid) > ttl when examined
    IF NOT fullmatch(SESSION_ID_PATTERN + ".db", f.name) THEN CONTINUE END IF
    sid ← f.name without ".db"
    ACQUIRE lock_for(sid)
    TRY
      last_seen ← read sandbox_meta('last_seen') FROM f
      IF now - last_seen > ttl THEN
        unlink(f); deleted.append(sid)
      END IF
    CATCH sqlite3.Error → unreadable.append(sid)
    FINALLY RELEASE lock_for(sid)
    END TRY
  END FOR

  IF unreadable IS NOT EMPTY THEN
    RAISE AppError("cleanup_expired", ..., "unreadable sandboxes: " + join(unreadable))
  END IF
  RETURN sorted(deleted)
END
```

**Preconditions:** `now` is aware.
**Postconditions:** see `cleanup_expired`.
**Loop invariants:** `deleted` holds only expired sandboxes. A file is unlinked only while its session lock is held and after its `last_seen` was read under that lock.

### Typed read

```pascal
ALGORITHM listContributionsForRecipient(recipient_id)
INPUT: recipient_id
OUTPUT: list of Contribution in insertion order

BEGIN
  ASSERT recipient_id is a non-empty str          // else AppError(step = method name)
  rows ← SELECT ... FROM contributions WHERE recipient_id = ? ORDER BY seq   // parameterized
  result ← []
  FOR each row IN rows DO
    result.append(Contribution.model_validate(row_to_dict(row)))   // AppError on failure, no row value in message
  END FOR
  RETURN result
END
```

**Loop invariants:** every element of `result` is a validated `Contribution` with `text` exactly equal to the stored column value.

## Example Usage

```python
# Startup (C12): configuration arrives only through C3 and explicit paths.
config = get_db_config(snapshot)
manager = SandboxManager(
    seed_path=Path(seed_db_path),          # decided by C12; C4 has no default
    sandboxes_dir=Path(sandboxes_path),    # must already exist
    config=config,
)

# POST /api/session
session_id = new_session_id()
manager.create(session_id, now)

# Any handler
with manager.open(session_id, now) as repo:
    pool = repo.list_contributions_for_recipient("mia")        # list[Contribution]
    created = repo.add_contribution(
        ContributionCreate(sender_id="ana", recipient_id="mia", type=ContributionType.NOTE,
                           text="  keep every space  ", media_path=None, caption=None,
                           event_id=None, unlock_at=None),
        now=now,
    )
    assert created.text == "  keep every space  " and created.reveal_safe is False

# POST /api/sandbox/reset
manager.reset(session_id, now)

# Periodic job
deleted_ids = manager.cleanup_expired(now)

# Error handling
try:
    with manager.open("../../etc/passwd", now):
        pass
except AppError as err:
    assert (err.component, err.step, err.code) == ("C4", "open_sandbox", ErrorCode.VALIDATION_ERROR)
```

## Correctness Properties

### Property 1: Isolation

For any two distinct valid session ids A and B and any sequence of writes to A, every read from B returns what it returned before the writes (`test_sandbox_isolation_between_sessions`, `prop_sandboxes_are_isolated`).

**Validates: Requirements 4.1, 4.2, 4.4**

### Property 2: Session-id gate

`validate_session_id(x)` succeeds iff `x` is a `str` that fully matches `[0-9a-f]{32}`. For every accepted id the sandbox path's parent equals `sandboxes_dir`. Every other value raises `AppError(component="C4", code=VALIDATION_ERROR)` from every public manager method, before any file operation (`test_sandbox_rejects_path_traversal`, `prop_session_id_gate`).

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.7**

### Property 3: Reset fidelity

After `reset`, the contents of all user tables equal the seed's contents, whatever was written before (`test_sandbox_reset_restores_seed`, `prop_reset_restores_seed`).

**Validates: Requirements 6.1, 6.2, 6.3**

### Property 4: TTL rule

For every sandbox `s`, `cleanup_expired(now)` deletes `s` iff `now - last_seen(s) > ttl` (strict) (`test_sandbox_ttl_cleanup`, `prop_ttl_boundary`).

**Validates: Requirements 7.1, 7.2, 7.3, 7.5**

### Property 5: Seed immutability

No operation on a sandbox changes `seed.db` (`test_seed_unchanged_by_sandbox_writes`).

**Validates: Requirements 4.3, 3.9**

### Property 6: Atomic single-winner create

Of N concurrent `create` calls for one id, exactly one returns and N-1 raise `AppError`. N concurrent creates for N different ids all succeed with N distinct files (`test_concurrent_create_same_id_single_winner`, `test_concurrent_create_distinct_ids`).

**Validates: Requirements 3.2, 3.3, 3.4, 3.5, 3.6**

### Property 7: Verbatim round trip

For any valid `ContributionCreate`, the `Contribution` read back has the same `text`, `caption`, and `media_path` string-for-string, and `written_at` is not an attribute (`prop_contribution_roundtrip_verbatim`).

**Validates: Requirements 8.7, 9.2, 9.3, 9.6**

### Property 8: Fail closed on write

A contribution created by `add_contribution` has `reveal_safe is False` and `index_card is None` until `set_index_card` is called (`test_new_contribution_fails_closed`).

**Validates: Requirements 10.1, 10.2, 10.3**

### Property 9: No count leakage

The public surface of `db/` has no function, method, or return field named or typed as a count, total, size, or existence check for contributions, and no `AppError.message_dev` contains row values or counts (`test_no_count_or_existence_api`, `test_error_messages_never_contain_row_values`).

**Validates: Requirements 13.1, 13.2, 13.3, 13.5**

### Property 10: Time injection

C4 modules contain no call to a system-clock function, and results do not change when `datetime`, `time.time`, or `time.monotonic` are patched (`test_db_uses_injected_now`).

**Validates: Requirements 11.1, 11.2, 11.3**

### Property 11: Loud failure

Every rejected argument and every storage failure raises `AppError` (never a raw `sqlite3` or `OSError`), with no bare `except` and no fallback value (`test_only_app_error_escapes`).

**Validates: Requirements 12.1, 12.2, 12.4, 12.5**

## Error Handling

All errors are `AppError(component="C4", ...)`. `message_dev` never contains a session-id candidate, a row value, a contribution field, or a count.

| Condition | step | code | retryable |
|---|---|---|---|
| `session_id` not a valid session id | the calling method's step (`create_sandbox`, `open_sandbox`, `reset_sandbox`, `delete_sandbox`, `exists_sandbox`) | `VALIDATION_ERROR` | False |
| `now` naive or not a `datetime` | `validate_now` | `VALIDATION_ERROR` | False |
| `seed_path` missing or not a file; `sandboxes_dir` missing or not a directory; wrong argument types | `init_manager` | `CONFIG_MISSING` (missing path) or `VALIDATION_ERROR` (wrong type) | False |
| Seed deleted after startup | `create_sandbox` / `reset_sandbox` | `CONFIG_MISSING` | False |
| Seed `user_version` differs from `SCHEMA_VERSION` | `create_sandbox` / `reset_sandbox` | `VALIDATION_ERROR` | False |
| Sandbox already exists on `create` | `create_sandbox` | `VALIDATION_ERROR` | False |
| Sandbox absent on `open`, `reset`, or `delete` | `open_sandbox`, `reset_sandbox`, `delete_sandbox` | `SANDBOX_NOT_FOUND` | False |
| Database locked or OS refuses file replace | the method's step | `VALIDATION_ERROR` | True |
| Other `sqlite3.Error` or `OSError` | the method's step | `VALIDATION_ERROR` | False |
| Stored row fails C1 validation | the repository method's step | `VALIDATION_ERROR` | False |
| Unknown person on write; `card.contribution_id` mismatch | `add_contribution`, `add_nudge`, `set_index_card` | `VALIDATION_ERROR` | False |
| Unreadable sandbox found during cleanup | `cleanup_expired` (raised after processing the rest) | `VALIDATION_ERROR` | False |
| Repository used after its `with` block | method name | `VALIDATION_ERROR` | False |
| Value SQLite cannot store (lone surrogate in text) | method name | `VALIDATION_ERROR` | False |
| `build_seed_db`: dangling reference, duplicate id, or write failure | `build_seed_db` | `VALIDATION_ERROR` | False |

**Recovery:** C4 does not retry. A retryable error tells C12 that the same call may succeed later. A request that fails with any C4 error becomes the fixed resting message at C12; C4 never returns an empty result in place of an error. A sandbox that is `SANDBOX_NOT_FOUND` after TTL expiry is handled by C12, which creates a new session (Open Item 4).

## Testing Strategy

All C4 test file names contain `c04`. Fixtures come from C1 builders (`backend/app/contracts/fixtures.py`) or Hypothesis strategies that produce valid C1 models. Tests build their own `seed.db` in `tmp_path` with `build_seed_db` and never touch the real `seed/`, `sandboxes/`, or `.env`.

### Unit tests (`backend/tests/unit/test_c04_*.py`)

- `test_c04_session_id.py`: valid ids; `new_session_id` matches the pattern and differs between calls.
- `test_c04_seed.py`: `build_seed_db` content, `user_version`, empty `sandbox_meta`, one clock row, idempotent rebuild, atomic failure (previous seed kept), dangling reference rejected.
- `test_c04_sandbox.py`: create, read, write, reset, cleanup; `test_sandbox_isolation_between_sessions`; `test_sandbox_reset_restores_seed`; `test_sandbox_ttl_cleanup` (before, at, and after the TTL; touched sandbox kept); `test_seed_unchanged_by_sandbox_writes`; open on absent sandbox raises `SANDBOX_NOT_FOUND`; create twice raises; delete; `open` rollback on exception; repository unusable after the block; naive `now` raises `validate_now`; constructor argument errors.
- `test_c04_repository.py`: each CRUD method returns the C1 contract; `test_new_contribution_fails_closed`; `set_index_card` sets `reveal_safe` and rejects an id mismatch; text kept verbatim (leading and trailing spaces, newlines, emoji, a keyboard smash); unlock_at round trip across offsets; ordering by insertion.
- `test_c04_source_rules.py` (AST scans): `test_db_uses_injected_now` (no system-clock call), no `os.environ` or `os.getenv`, import allow-list and no import of other components, no bare `except` and no `except` body that only passes, `test_no_count_or_existence_api`, six-field headers, `IN/OUT/FAILS-WITH` on every public function, public names equal the list in the `__init__` export.
- `test_c04_error_messages.py`: `test_error_messages_never_contain_row_values`, `test_only_app_error_escapes`.

### Concurrency tests (`backend/tests/unit/test_c04_concurrency.py`)

- `test_concurrent_create_same_id_single_winner`: N=16 threads released by a `threading.Barrier`, one id; exactly one success, N-1 `AppError`, one file, content equals seed.
- `test_concurrent_create_distinct_ids`: N=16 threads, N ids; N files, all equal to seed, no `.tmp` left.
- `test_reset_waits_for_open_block` and `test_cleanup_skips_active_sandbox`: a thread holds `open`; reset and cleanup in another thread block or skip, and the file is intact afterwards.

### Adversarial tests (`backend/tests/adversarial/test_c04_sandbox_adversarial.py`)

Five tests, each marked with the attack it covers:

1. `test_sandbox_rejects_path_traversal`: `../x`, `..\\x`, `a/b`, `a\\b`, an absolute POSIX and Windows path, `C:\\x`, `%2e%2e%2f`, a NUL byte, the empty string, whitespace, a valid id plus `\n`, a valid id plus `.db`, uppercase hex, 31 and 33 characters, Unicode digits, `CON`, `aux.db`, `id:stream`, a trailing dot and space, and non-`str` types, against **every** public manager method. Each raises `AppError`, creates or deletes no file, and leaves a directory listing taken beforehand unchanged.
2. `test_sql_injection_shaped_data_is_inert`: ids and text such as `'; DROP TABLE contributions;--` are stored and read back verbatim and all tables survive.
3. `test_unstorable_values_fail_loudly`: a lone surrogate in text raises `AppError`, and the sandbox and its other rows stay intact.
4. `test_cleanup_only_touches_sandbox_files`: stray files (`notes.txt`, `.gitkeep`, a `<hex>.db.tmp`, a `seed.db` copy, a directory named like a sandbox) survive cleanup; a corrupt sandbox file survives and the call raises after deleting the other expired ones.
5. `test_concurrent_create_same_id_single_winner_stress`: a repeat of the race with 64 threads and a barrier, run several times.

### Property-based tests (`backend/tests/property/test_c04_sandbox.py`)

**Library:** Hypothesis. Tests that need files create a `tempfile.TemporaryDirectory()` inside the test body, not a function-scoped fixture, to avoid the Hypothesis fixture health check.

- `prop_session_id_gate`: accepts exactly the pattern language; every accepted id's path parent equals the directory.
- `prop_sandboxes_are_isolated`: random interleaved writes to two sessions; each session's reads equal a per-session reference model.
- `prop_contribution_roundtrip_verbatim`: random valid `ContributionCreate`; text, caption, and media path round trip exactly.
- `prop_ttl_boundary`: random `last_seen`, `now`, and TTL hours; deletion occurs iff `now - last_seen > ttl`.
- `prop_reset_restores_seed`: random write sequences followed by reset; table dump equals the seed dump.

### Verification

`python scripts/verify.py --component c04` runs the C4 tests. `python scripts/verify.py` runs everything. The last task records its output verbatim.

## Performance Considerations

A sandbox is a few kilobytes. The backup API copies it in milliseconds. `create` and `reset` each do one copy and one rename. `cleanup_expired` opens each sandbox file once to read one row, which is fine for hundreds of files. Connections are opened per `open` block and closed at the end, so no pool is held and Windows file replace is not blocked by idle connections. The busy timeout is a module constant of 5 seconds. Locks are per session, so unrelated sessions never wait on each other. The lock registry grows by one small object per session id seen and is not pruned (acceptable for a short-lived demo server).

## Security Considerations

- **Path traversal:** the session id pattern is a whitelist, applied with `fullmatch`, before any path is built. A containment check follows as defense in depth.
- **Windows and case-insensitive file systems:** lowercase hex only, so no reserved device names, no trailing dots or spaces, no `:` streams, and no two ids that differ only by case.
- **SQL injection:** every statement is parameterized. Table and column names are constants in `schema.py`.
- **Isolation:** one file per visitor. The seed is opened `mode=ro` and only to copy from.
- **Privacy:** C4 stores `reveal_safe=False` notes and index cards but never filters or echoes them. It returns whole contracts to trusted backend callers only. Error messages and logs carry session ids (random, not secret in a demo) and step names, never note content. The session id of a failed request is not logged when it failed validation.
- **No count leakage:** no count or existence method for contributions, and no count in any error message.
- **Resource limits:** the id pattern bounds file names to 32 characters. Per-session and global rate limits live in C12.
- **Secrets:** C4 reads no environment and no secret.

## Dependencies

- Python standard library: `sqlite3`, `pathlib`, `os`, `threading`, `secrets`, `re`, `json`, `uuid`, `datetime`, `contextlib`, `collections.abc`, `typing`.
- C1: `backend.app.contracts` (`Person`, `Relationship`, `Contribution`, `ContributionCreate`, `IndexCard`, `NudgeRecord`, `ClockState`, `AppError`, `ErrorCode`, `ContributionType`).
- C3: `backend.app.config.DbConfig`, `backend.app.clock.require_aware_now`, `backend.app.devlog.get_logger`, `backend.app.error_helpers`.
- Test tools: `pytest`, `hypothesis` (already installed).
- Consumers: C11, C12, C13 (typed CRUD and sandbox lifecycle), C14 (`build_seed_db`).

## Open Items

1. **No storage error code.** C1's `ErrorCode` has no storage or I/O member. C4 uses `VALIDATION_ERROR` with `retryable` to distinguish transient failures. Adding a code is a C1 change and is out of scope.
2. **Import-linter contract for `db/`.** `pyproject.toml` has no contract for C4 and is a C0 file. C4 enforces its import allow-list with an AST test. A `forbidden` contract from `backend.app.db` to the other components should be added by the owner of C0 (`VERIFY`).
3. **Blueprint tables not created.** `events`, `checkins`, `reveals`, and `interview_state` have no C1 storage contract and no consumer spec yet. C11 and C13 specs should add them with a schema version bump.
4. **Which clock drives the TTL.** The demo clock is visitor-controlled and can jump forward. `last_seen` and `cleanup_expired` must use one consistent instant source. C4 treats `now` as an opaque injected instant. C12 must pass the same liveness instant to `open` and `cleanup_expired`, not a visitor-set demo date, or one visitor's clock jump can expire every sandbox. C4 stores the visitor's demo date separately in the `clock` table.
5. **Seed path and sandboxes directory.** C3 has no path settings. C12 chooses and passes both paths. If a C3 accessor is added later, C4 does not change.
6. **`clock` table.** The blueprint says `GET/POST /api/clock` is per visitor, but no table is listed for it. C4 stores one `demo_now` row per sandbox. The seed row comes from `initial_now`, which C14 supplies because `seed.json` has no clock field.
