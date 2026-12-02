# Design Document: C1 Contracts & Fixtures

## Overview

C1 is the contract layer of Remember. It lives in `backend/app/contracts/` and holds every Pydantic v2 data model, every controlled vocabulary (enums), the typed `AppError`, and a `FIXTURE:` builder for each model. Every other backend component, `scripts/check_assets.py`, and the evals depend on it. C1 depends on nothing in the repository except the Python standard library and Pydantic.

C1 enforces product invariants in the type system instead of prose. Each model rejects unknown fields (`extra="forbid"`). Decision and result models have no count or pool-size fields. `RevealPayload` has no `written_at`. A `Decision` with tier `none` cannot carry a `contribution_id`. A `CheckinRequest` must carry exactly one of non-blank text or a chip ID. A deterministic registry of fixtures lets every later component build and test without a database or a model call.

**Tier:** HEAVY | **Rigor:** FULL | **Language:** Python 3.11+ (Pydantic v2, pytest, Hypothesis). Source of record for field lists: `docs/build_guide.md` section 1. Where this design adds a rule the guide does not state, it is listed under "Design decisions beyond the build guide".

## Repository findings (alignment with existing conventions)

- `backend/app/` and `backend/tests/` are empty. C1 is the first code, so it sets the pattern that C2 copies.
- `scripts/check_headers.py` requires six fields in every module docstring (except `__init__.py`): `Purpose:`, `Input:`, `Output:`, `Called by:`, `Calls:`, `If it breaks check:`.
- `scripts/verify.py --component c01` runs `pytest backend/tests -k c01`. Every C1 test file name and every test module must therefore contain `c01`, or the component check selects nothing.
- `pyproject.toml` has `mypy strict`, ruff rules that ban `os.getenv`/`os.environ` (C3 only), and an import-linter contract that covers only `backend.app.harness.*`. It declares no runtime or dev dependencies (no `pydantic`, `hypothesis`, `pytest-asyncio`).
- `assets/scenes/scenes.json` (consolidated manifest) does not exist yet. Four per-scene bundle manifests exist under `assets/scenes/load_screen_bundles/*/assets/scenes/scenes.json`. Their entries carry extra keys (`name`, `mood`, `speeds`, `sprites`, `interactions`, ...) and have no `assets` key, so they do not match the build guide's `SceneEntry` shape. See Open Items.

## Architecture

```mermaid
graph TD
    subgraph contracts["backend/app/contracts/ (C1)"]
        BASE["_base.py<br/>ContractModel, Id, Text"]
        VOCAB["vocab.py<br/>12 StrEnums"]
        ERR["errors.py<br/>ErrorInfo, AppError"]
        PEOPLE["people.py"]
        CONTRIB["contributions.py"]
        INTENT["intent.py"]
        PIPE["pipeline.py"]
        DEC["decision.py<br/>Decision, CheckinResult"]
        INTER["interactions.py"]
        API["api.py"]
        SCENES["scenes.py"]
        EVALS["evals.py"]
        FIX["fixtures.py<br/>make_*(), FIXTURE_*, FIXTURES"]
        INIT["__init__.py<br/>public re-exports"]
    end

    VOCAB --> ERR
    BASE --> PEOPLE & CONTRIB & INTENT & PIPE & DEC & INTER & API & SCENES & EVALS & ERR
    VOCAB --> CONTRIB & INTENT & DEC & INTER & SCENES & EVALS
    ERR --> DEC
    CONTRIB --> PIPE
    INTENT --> INTER & API
    PEOPLE --> API
    INTER --> API
    DEC --> API
    FIX --> INIT

    C2["C2..C14, C18"] -->|import| INIT
    CHK["scripts/check_assets.py"] -.->|SceneManifest shape| SCENES
    T["backend/tests/**/test_c01_*"] -->|import| INIT
```

Dependency rule: modules inside `contracts/` import only each other (in the order above, no cycles), the standard library, and `pydantic`. Nothing in `contracts/` imports `harness/`, `config.py`, or any other component. Consumers import from `backend.app.contracts` only.

### Data flow: where contracts sit in a check-in

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as C12 API
    participant ADP as C5 Adapter
    participant FIT as C10 Fit
    participant TR as C6 Trust
    FE->>API: JSON body
    API->>API: CheckinRequest.model_validate (422 on failure)
    API->>ADP: IntentAndDirection request
    ADP->>ADP: IntentAndDirection.model_validate_json (once, at boundary)
    ADP-->>API: IntentAndDirection | AppError
    API->>FIT: CandidateShortlist
    FIT->>ADP: Decision request
    ADP->>ADP: Decision.model_validate_json (once)
    ADP-->>FIT: Decision | AppError
    FIT->>TR: Decision, CandidateShortlist
    TR-->>API: CheckinResult (reveal | none | crisis | error)
    API-->>FE: CheckinPollResponse JSON
```

## Components and Interfaces

### Module map

| Module | Contents | Build guide |
|---|---|---|
| `_base.py` | `ContractModel` base class, `Id`, `Text`, `Label` aliases | (added by C1) |
| `vocab.py` | 11 vocabulary enums plus `ErrorCode`, `FIXTURE_ENUMS` | 1.1 |
| `errors.py` | `RESTING_MESSAGE`, `RestingMessage`, `ErrorInfo`, `AppError` | 1.2 |
| `people.py` | `Person`, `Relationship` | 1.3 |
| `contributions.py` | `IndexCard`, `Contribution`, `ContributionCreate` | 1.4, 1.5 |
| `intent.py` | `IntentCard`, `RevealDirection`, `IntentAndDirection` | 1.6 |
| `pipeline.py` | `EventContext`, `CandidateShortlist` | 1.7 |
| `decision.py` | `Decision`, `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`, `CheckinResult`, `CHECKIN_RESULT_ADAPTER`, `error_payload_from()` | 1.8, 1.9 |
| `interactions.py` | `InterviewStepRequest/Response`, `DailyPromptCard`, `NudgeRecord`, `ClockState`, `ChipDefinition` | 1.10 |
| `api.py` | `SessionResponse`, `AppStateResponse`, `CheckinRequest`, `CheckinAcceptedResponse`, `CheckinPollResponse` | 1.11 |
| `scenes.py` | `SceneEntry`, `SceneManifest` | 1.11 |
| `evals.py` | `EvalScenario`, `EvalRunResult`, `EvalSummaryReport` | 1.12 |
| `fixtures.py` | `make_*()` builders, `FIXTURE_*` constants, `FIXTURES` registry | all |
| `__init__.py` | Re-exports of the public API (no logic) | (added by C1) |

### Base class and shared types (`_base.py`)

```python
class ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",                  # unknown keys are errors, at every nesting level
        frozen=True,                     # no mutation after validation
        revalidate_instances="always",   # instances passed into fields are validated again
        validate_default=True,
        str_strip_whitespace=False,      # verbatim human words are never altered
    )

Id    = Annotated[StrictStr, StringConstraints(min_length=1, pattern=r"^\S+$")]
Text  = Annotated[StrictStr, AfterValidator(_non_blank_no_nul)]   # verbatim, never stripped
Label = Text                                                      # short free text (summary, reason, label)
```

- `Id`: non-empty, no whitespace anywhere.
- `Text`: must contain at least one non-whitespace character and no NUL (`\x00`). The stored value is the exact input string.
- Booleans and integers use `StrictBool` and `StrictInt`. Python `1` is not a `bool`, and the string `"3"` is not an `int`.
- Enums stay in lax mode so JSON strings (`"warm"`) and dicts of strings validate. Case variants, padded strings, and integers do not.
- Timestamps use `AwareDatetime`. A naive `datetime` is a validation error.

### `vocab.py`

```python
class EmotionalJob(StrEnum): ...      # 16 members, build guide 1.1
class Situation(StrEnum): ...         # 12 members
class Tone(StrEnum): ...              # 6
class IntentPreference(StrEnum): ...  # 6 (includes NONE)
class SceneId(StrEnum): ...           # lantern, fog, firefly, pumpkin
class PaletteId(StrEnum): ...         # warm, cool, bright
class SpeedId(StrEnum): ...           # slow, normal, lively
class AccessoryId(StrEnum): ...       # none, scarf, party_hat, bandage_cap, tiny_cape
class GhostMoodId(StrEnum): ...       # sleepy, shy, cheerful, cheeky
class DecisionTier(StrEnum): ...      # strong, near, none
class ContributionType(StrEnum): ...  # note, photo, voice, memory, event_note
class ErrorCode(StrEnum): ...         # 10 members

FIXTURE_ENUMS: Mapping[str, tuple[StrEnum, ...]]   # enum class name -> every member
```

Member names are the upper-case form of the value (`Tone.WARM = "warm"`), matching the build guide fixtures (`Tone.WARM`, `Situation.HARD_DAY`).

### `errors.py`

```python
RESTING_MESSAGE: Final = "The demo is resting right now. Please try again in a moment."
RestingMessage = Literal["The demo is resting right now. Please try again in a moment."]

class ErrorInfo(ContractModel):
    component: Id
    step: Id
    code: ErrorCode
    message_dev: Label
    user_message: RestingMessage = RESTING_MESSAGE
    retryable: StrictBool

class AppError(Exception):
    def __init__(self, *, component: str, step: str, code: ErrorCode,
                 message_dev: str, retryable: bool) -> None: ...
    info: ErrorInfo
    # read-only properties: component, step, code, message_dev, user_message, retryable
    def __str__(self) -> str      # "[C5:fit_decide] MODEL_TIMEOUT: <message_dev>"
```

`AppError` is an `Exception` that wraps a validated `ErrorInfo`. The constructor signature matches the build guide fixture. `user_message` cannot be set to anything else. `message_dev` is for developer logs only and is never copied into an API payload.

### `decision.py` (central invariants)

```python
class Decision(ContractModel):
    decision: DecisionTier
    contribution_id: Id | None
    reason: Label
    tone_ok: StrictBool
    # model_validator(after): NONE <=> contribution_id is None

class RevealPayload(ContractModel):
    kind: Literal["reveal"]
    tier: Literal["strong", "near"]
    framing: Label | None
    sender_name: Label
    type: ContributionType
    text: Text                    # verbatim from DB
    media_url: str | None
    caption: Label | None
    # no written_at, no index card, no reveal_safe, no summary
    # model_validator(after): tier == "strong" => framing is None

class NonePayload(ContractModel):    kind: Literal["none"];   message: Label; nudge_eligible: StrictBool
class CrisisPayload(ContractModel):  kind: Literal["crisis"]; message: Label
class ErrorPayload(ContractModel):   kind: Literal["error"];  code: ErrorCode
                                     message: RestingMessage; retryable: StrictBool

CheckinResult = Annotated[RevealPayload | NonePayload | CrisisPayload | ErrorPayload,
                          Field(discriminator="kind")]
CHECKIN_RESULT_ADAPTER: TypeAdapter[CheckinResult]
def error_payload_from(err: AppError) -> ErrorPayload
```

`CheckinResult` is a type alias, not a model. `CHECKIN_RESULT_ADAPTER` is the one supported way to parse a raw dict or JSON into it. `error_payload_from` lives here (not in `errors.py`) to avoid an import cycle.

### `api.py` (selected)

```python
class CheckinRequest(ContractModel):
    recipient_id: Id
    text: Text | None
    chip_id: Id | None
    person_filter_id: Id | None
    # model_validator(after): exactly one of (text, chip_id) is not None

class CheckinPollResponse(ContractModel):
    status: Literal["pending", "ready"]
    result: CheckinResult | None
    # model_validator(after): ready <=> result is not None

class AppStateResponse(ContractModel):
    people: list[Person]; relationships: list[Relationship]
    now: AwareDatetime; chips: list[ChipDefinition]
```

### `fixtures.py`

```python
def make_decision(**overrides: object) -> Decision: ...      # one make_<model>() per model
FIXTURE_DECISION: Final[Decision] = make_decision()           # one FIXTURE_* per model/variant
FIXTURES: Final[Mapping[str, ContractModel]]                  # name -> instance, every public model covered
```

Each `make_*` builds a plain dict, merges `overrides`, and calls `Model.model_validate(...)`. There is one validation path and no `model_construct`. Every free-text field starts with `FIXTURE:`. Identifiers, enums, URLs, paths, and `Literal` fields are exempt.

## Data Models

Field lists are those in `docs/build_guide.md` sections 1.1 to 1.12 and are not repeated here. The validators that go beyond "type and enum membership" are:

| Model | Validator (raises `ValueError`, surfaced as `ValidationError`) |
|---|---|
| `Person` | `name` non-blank |
| `Relationship` | `sender_id != recipient_id` |
| `IndexCard` | `summary` non-blank; tag lists hold enum members only |
| `Contribution` | `sender_id != recipient_id`; `text` non-blank, unmodified; `unlock_at` timezone-aware; no `written_at` field |
| `ContributionCreate` | same as `Contribution` for ids, text, and `unlock_at` |
| `RevealDirection` | `caption_id` in `0..5`; every other field is an enum; no free text |
| `IntentCard` | `topic_label` non-blank |
| `CandidateShortlist` | `len(candidates) <= 8`; candidate ids unique; every candidate has `reveal_safe is True`; `allowed_ids == {c.id for c in candidates}` |
| `Decision` | `none` iff `contribution_id is None`; `strong`/`near` need a non-empty id |
| `RevealPayload` | `tier == "strong"` implies `framing is None` |
| `CheckinRequest` | exactly one of `text`, `chip_id`; blank `text` is rejected, not coerced to `None` |
| `CheckinPollResponse` | `status == "ready"` iff `result is not None` |
| `SceneEntry` | `captions` has exactly 6 entries; `palettes` non-empty |
| `SceneManifest` | ids unique and equal to `set(SceneId)` |
| `EvalRunResult` | `repeat_index >= 0`; `latency_ms >= 0` |

## Key Functions with Formal Specifications

### `ContractModel.model_validate` (inherited behavior, the main entry point)

```python
Model.model_validate(payload: Mapping[str, object]) -> Model
Model.model_validate_json(raw: str | bytes) -> Model
```

**Preconditions:** `payload` is any object (it is untrusted).
**Postconditions:**
- Returns an instance, or raises `pydantic.ValidationError`. No other exception type escapes.
- If it returns, every field satisfies its type, enum membership, and cross-field validators.
- The returned instance is frozen. No key outside the declared fields was accepted at any nesting level.
- The input mapping is not mutated.

### `AppError.__init__`

```python
def __init__(self, *, component: str, step: str, code: ErrorCode,
             message_dev: str, retryable: bool) -> None
```

**Preconditions:** `component` and `step` are non-empty, whitespace-free; `code` is an `ErrorCode`.
**Postconditions:** `self.info` is a valid `ErrorInfo`; `self.user_message == RESTING_MESSAGE`. If a precondition fails, `ValidationError` is raised (a programmer error, not a runtime failure).

### `error_payload_from`

```python
def error_payload_from(err: AppError) -> ErrorPayload
```

**Preconditions:** `err` is an `AppError`.
**Postconditions:** `result.kind == "error"`, `result.code == err.code`, `result.retryable == err.retryable`, `result.message == RESTING_MESSAGE`. `err.message_dev`, `err.component`, and `err.step` appear nowhere in the result.

### `make_<model>`

```python
def make_decision(**overrides: object) -> Decision
```

**Preconditions:** every key in `overrides` names a field of the model.
**Postconditions:** returns a validated instance; with no overrides the result equals `FIXTURE_DECISION`. An override that violates the model raises `ValidationError` (the builder never repairs input).

## Algorithmic Pseudocode

### Decision cross-field validation

```pascal
ALGORITHM validateDecision(d)
INPUT: d with fields decision, contribution_id, reason, tone_ok (types already checked)
OUTPUT: d, or ValueError

BEGIN
  IF d.decision = NONE THEN
    IF d.contribution_id IS NOT NULL THEN RAISE ValueError("none decision must not carry contribution_id")
  ELSE  // STRONG or NEAR
    IF d.contribution_id IS NULL THEN RAISE ValueError("strong/near decision requires contribution_id")
  END IF
  RETURN d
END
```

**Postcondition:** `(d.decision = NONE) <=> (d.contribution_id IS NULL)`. The `Id` type already rejects `""` and whitespace-only ids, so "non-empty" needs no extra branch.

### CheckinRequest exactly-one rule

```pascal
ALGORITHM validateCheckinRequest(r)
INPUT: r with text: Text | NULL, chip_id: Id | NULL (field types already checked; blank text already rejected by Text)
OUTPUT: r, or ValueError

BEGIN
  hasText <- (r.text IS NOT NULL)
  hasChip <- (r.chip_id IS NOT NULL)
  IF hasText = hasChip THEN RAISE ValueError("exactly one of text or chip_id is required")
  RETURN r
END
```

**Postcondition:** `hasText XOR hasChip`. An empty request, a request with both, and `text=""` or `text="   "` are all rejected.

### Count-field scan (used by `test_no_count_fields_in_contracts`)

```pascal
ALGORITHM scanForCountFields(model, seen)
INPUT: model: ContractModel subclass; seen: set of classes
OUTPUT: list of offending "Class.field" paths

BEGIN
  IF model IN seen THEN RETURN []
  seen.add(model)
  offenders <- []
  FOR each (name, info) IN model.model_fields DO
    IF name MATCHES BANNED_NAME_PATTERN THEN offenders.add(model.name + "." + name)
    IF info.annotation CONTAINS int OR float (outside Literal) THEN offenders.add(model.name + "." + name + ":numeric")
    FOR each nested ContractModel type T found in info.annotation (through list, union, Annotated) DO
      offenders.addAll(scanForCountFields(T, seen))
    END FOR
  END FOR
  RETURN offenders
END
```

**Loop invariant:** `seen` contains every class already scanned, so recursion terminates on cyclic type graphs. `BANNED_NAME_PATTERN` matches whole words `count`, `counts`, `total`, `size`, `num`, `number`, `n`, `pool`, `remaining`, `available`, `len`, `length` split on `_`. The numeric-type rule applies to `Decision` and each `CheckinResult` variant, which must have no `int` or `float` field at all.

## Example Usage

```python
from backend.app.contracts import (
    CHECKIN_RESULT_ADAPTER, AppError, Decision, DecisionTier, ErrorCode,
    error_payload_from,
)
from pydantic import ValidationError

# C5: parse model output once at the boundary
decision = Decision.model_validate_json(raw_model_text)

# Invalid: none with an id
try:
    Decision.model_validate({"decision": "none", "contribution_id": "c_1",
                             "reason": "x", "tone_ok": True})
except ValidationError:
    ...  # C5 converts this to AppError(code=ErrorCode.MODEL_INVALID_OUTPUT)

# C6: build a typed error result without leaking dev detail
err = AppError(component="C5", step="fit_decide", code=ErrorCode.MODEL_TIMEOUT,
               message_dev="provider timeout", retryable=True)
payload = error_payload_from(err)

# C12: parse a stored or transmitted result of unknown kind
result = CHECKIN_RESULT_ADAPTER.validate_python({"kind": "reveal", ...})

# Tests: build valid objects with one override
from backend.app.contracts.fixtures import make_decision
bad_tier = make_decision(decision=DecisionTier.NONE, contribution_id=None)
```

## Correctness Properties

Each property is universally quantified and maps to a named test.

### Property 1: Strictness

For every contract model `M` and every valid payload `p` for `M`, adding any key not in `M.model_fields` (top level or nested) makes `M.model_validate` raise `ValidationError`. (`test_extra_fields_rejected`, `prop_extra_key_always_rejected`)

**Validates: Requirements 1.1, 1.5**

### Property 2: Fixtures valid

For every `(name, f)` in `FIXTURES`, `type(f).model_validate(f.model_dump(mode="json")) == f`, and the same holds through `model_validate_json(f.model_dump_json())`. (`test_all_fixtures_validate`, `prop_fixture_roundtrip`)

**Validates: Requirements 12.1, 12.2**

### Property 3: Fixture coverage

Every public `ContractModel` subclass and every `CheckinResult` variant has at least one entry in `FIXTURES`; every enum has an entry in `FIXTURE_ENUMS` containing all its members. (`test_every_contract_has_fixture`, `test_fixture_enums_cover_all_members`)

**Validates: Requirements 12.3, 2.4**

### Property 4: Fixture marking

Every free-text string in every fixture starts with `FIXTURE:`. (`test_fixture_text_is_marked`)

**Validates: Requirements 12.4**

### Property 5: No counts

Over the transitive field graph of `Decision`, `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`, `CheckinPollResponse`, `AppStateResponse`, `CheckinAcceptedResponse`, and `SessionResponse`, no field name matches the banned pattern, and `Decision` plus every `CheckinResult` variant has no numeric field. (`test_no_count_fields_in_contracts`)

**Validates: Requirements 9.1, 9.2**

### Property 6: No shortlist leak

`CandidateShortlist` is not reachable from any model in `api.py`. (`test_shortlist_not_in_api_models`)

**Validates: Requirements 9.3**

### Property 7: No `written_at`

`"written_at"` is not in `RevealPayload.model_fields`, not in any `Contribution`/`ContributionCreate` field, and not in `RevealPayload(...).model_dump()` for any valid instance. (`test_reveal_payload_omits_written_at`, `prop_reveal_dump_has_no_written_at`)

**Validates: Requirements 8.1**

### Property 8: Private context

`set(RevealPayload.model_fields)` equals the documented set exactly, so no `index_card`, `summary`, `reveal_safe`, or check-in text field can be added without failing this test. (`test_reveal_payload_field_snapshot`)

**Validates: Requirements 8.2**

### Property 9: Decision biconditional

For all `(tier, id)`: `Decision(tier, id, ...)` validates if and only if `(tier == none) == (id is None)` and a non-null id is a valid `Id`. (`test_decision_none_with_id_rejected`, `prop_decision_tier_id_biconditional`)

**Validates: Requirements 7.1**

### Property 10: Verbatim text

For any text `t` with a non-whitespace character and no NUL, `Contribution(text=t).text == t` and `RevealPayload(text=t).text == t` (no strip, no normalization). (`prop_text_preserved_verbatim`)

**Validates: Requirements 4.2, 8.3**

### Property 11: Exactly-one check-in

For all `(text, chip_id)`: `CheckinRequest` validates iff exactly one is non-null and non-blank. (`test_empty_checkin_request_rejected`, `prop_checkin_request_exactly_one`)

**Validates: Requirements 10.1**

### Property 12: Vocabulary closed

For every enum field, any string not equal to a member value (including case variants and padded values) is rejected. (`test_enum_rejection`, `prop_unknown_enum_value_rejected`)

**Validates: Requirements 2.2**

### Property 13: Shortlist consistency

`CandidateShortlist` validates iff size ≤ 8, ids unique, all `reveal_safe`, and `allowed_ids` equals the candidate id set. (`test_shortlist_invariants`, `prop_shortlist_allowed_ids_match`)

**Validates: Requirements 6.1**

### Property 14: Union discrimination

For any dict whose `kind` is missing, unknown, or mismatched with the other keys, `CHECKIN_RESULT_ADAPTER` raises `ValidationError`. (`test_checkin_result_discriminator`)

**Validates: Requirements 8.4**

### Property 15: User message fixed

`ErrorPayload.message`, `ErrorInfo.user_message`, and `RESTING_MESSAGE` are one string; no other string validates there; `error_payload_from(e)` contains no `message_dev`. (`test_error_user_message_fixed`, `test_error_payload_hides_dev_detail`)

**Validates: Requirements 3.2, 3.4**

### Property 16: Vocabulary equals scene manifests

`set(SceneId)` equals the union of scene ids in the existing per-scene `scenes.json` files; `PaletteId`, `SpeedId`, `AccessoryId`, `GhostMoodId` each contain every value those files list. (`test_scene_vocab_matches_scene_assets`)

**Validates: Requirements 2.3**

### Property 17: No validation bypass in source

No file under `backend/app/` calls `model_construct`, `model_copy(update=`, or `__setattr__` on a contract. (`test_no_validation_bypass_in_source`)

**Validates: Requirements 13.3**

### Property 18: Isolation

Every import in `backend/app/contracts/*.py` resolves to the standard library, `pydantic`, or `backend.app.contracts`. (`test_contracts_import_isolation`)


**Validates: Requirements 13.2**

## Error Handling

### Invalid payload at a trust boundary

**Condition:** a dict or JSON string fails a model (unknown key, wrong type, bad enum, cross-field violation).
**Response:** `pydantic.ValidationError` is raised by `model_validate*`. C1 does not catch it and does not repair it.
**Recovery:** the boundary owner converts it. C5 raises `AppError(component="C5", step=..., code=MODEL_INVALID_OUTPUT)`. C12 returns HTTP 422 for request bodies, with `VALIDATION_ERROR` where an error code is needed. No default object is substituted.

### Invalid construction of `AppError`

**Condition:** empty `component` or `step`, or an unknown `code`.
**Response:** `ValidationError` from `ErrorInfo`. This is a programmer error caught by tests, not a runtime path.
**Recovery:** fix the call site.

### Invalid fixture override

**Condition:** a test passes an override that breaks the model.
**Response:** `ValidationError`; the builder does not clamp or fix the value.
**Recovery:** tests use this on purpose to produce invalid payloads from a valid base.

### Contract drift detected by tests

**Condition:** a field is added to `RevealPayload`, a count-like field appears, or a vocabulary diverges from the scene assets.
**Response:** `test_reveal_payload_field_snapshot`, `test_no_count_fields_in_contracts`, or `test_scene_vocab_matches_scene_assets` fails in `python scripts/verify.py`.
**Recovery:** change the contract and the snapshot together, with review.

## Testing Strategy

### Layout (copies the C2 layout; all file names contain `c01` so `verify.py --component c01` selects them)

```text
backend/tests/unit/test_c01_vocab.py          enums, FIXTURE_ENUMS, scene-vocab match
backend/tests/unit/test_c01_models.py         valid/invalid payloads per model, errors, AppError
backend/tests/unit/test_c01_fixtures.py       test_all_fixtures_validate, coverage, marking
backend/tests/unit/test_c01_invariants.py     no counts, no written_at, extra rejected, isolation, source scan
backend/tests/property/test_c01_props.py      Hypothesis properties 1, 2, 9, 10, 11, 12, 13
backend/tests/adversarial/test_c01_schema_bypass.py   five adversarial tests
```

### Unit tests (self-tests)

- Valid payload per model (from fixtures) and one invalid payload per validator in the table above.
- Enum rejection: unknown value, upper-case value, padded value, integer, `None` for each enum-typed field class.
- `Decision(none)` with a non-null id rejected; `Decision(strong)` with `None` or `""` rejected.
- Empty `CheckinRequest` rejected; both fields set rejected; `text="   "` rejected.
- `AppError`: fields, `str()` format, fixed `user_message`, `error_payload_from`.
- `test_extra_fields_rejected`, `test_no_count_fields_in_contracts`, `test_reveal_payload_omits_written_at`, `test_all_fixtures_validate` (names fixed by the component card).

### Adversarial tests (exactly five, in `test_c01_schema_bypass.py`)

| # | Test | Attack |
|---|---|---|
| 1 | `test_adv_extra_field_smuggling` | Add `written_at`, `count`, `total_notes`, `index_card`, `__class__`, and case variants to `RevealPayload`, `Decision`, each `CheckinResult` variant, and nested objects inside `CheckinPollResponse`, `AppStateResponse`. All rejected. |
| 2 | `test_adv_type_coercion_bypass` | Send `"true"`, `1`, `"3"`, `3.0`, `True` where `StrictBool`, `StrictInt`, `Id`, or enum is declared (`tone_ok`, `caption_id`, `retryable`, `nudge_eligible`). All rejected. |
| 3 | `test_adv_discriminator_confusion` | `CheckinResult` with missing `kind`, `kind="Reveal"`, `kind="none"` plus reveal-only keys, `tier="none"`, `ErrorPayload.message` with a custom string, `status="ready"` with `result=None`. All rejected. |
| 4 | `test_adv_cross_field_bypass` | `Decision` none+id, strong+null, strong+`""`, strong+`"  "`, near+null; `CandidateShortlist` with 9 candidates, an `allowed_ids` mismatch, a `reveal_safe=False` candidate, duplicate ids; `RevealPayload` strong with `framing`; frozen-model assignment raises; `model_construct` of an invalid object is rejected when nested into a valid parent (`revalidate_instances="always"`). |
| 5 | `test_adv_text_and_vocab_bypass` | Whitespace-only text, NUL bytes, unicode-whitespace-only text, enum values with case or padding changes (`"WARM"`, `" warm"`, `"warm\n"`), empty `CheckinRequest`, naive datetimes for `unlock_at` and `now`, `sender_id == recipient_id`. All rejected; valid verbatim text with leading/trailing spaces and newlines is stored unchanged. |

### Property-based tests

**Library:** Hypothesis (with pytest). Strategies build valid payloads from fixture dicts and mutate them. Properties 1, 2, 9, 10, 11, 12, 13 from the list above. `max_examples` follows the repository default; none are skipped.

### Integration checks

- `python scripts/verify.py --component c01` selects and passes every file above.
- `lint-imports` passes with the contracts isolation rule (see Open Items), and `mypy backend/app` passes under `strict`.
- `python scripts/check_headers.py` passes for every new module.

## Performance Considerations

Validation is in-process and runs once per boundary. Fixture construction happens at import time for about 40 small objects; this is negligible. `CHECKIN_RESULT_ADAPTER` and the Hypothesis strategy helpers are built once at module import, not per call.

## Security Considerations

- `extra="forbid"` at every level stops smuggled fields from reaching storage or the UI.
- Strict scalar types stop type-confusion payloads (a string `"false"` read as truthy).
- `Text` rejects NUL bytes, which can truncate strings in SQLite or C-backed libraries.
- `Id` rejects whitespace and empty strings. It does not by itself prevent path traversal. C4 owns `session_id` path safety (`test_sandbox_rejects_path_traversal`), so no `..` rule is added here.
- `AppError.message_dev` is developer-only. `ErrorInfo`, `ErrorPayload`, and `error_payload_from` ensure it never reaches a response.
- No secrets, environment reads, or file paths are used in C1. `ruff` bans `os.getenv`/`os.environ` outside `backend/app/config.py`, and `detect-secrets` scans fixtures (fixture text must not look like keys).

## Design decisions beyond the build guide

| # | Decision | Reason |
|---|---|---|
| D1 | `AppError` is an `Exception` that wraps a validated `ErrorInfo` model. | The build guide lists `AppError` fields as a model but components `raise` it. One type cannot be both without multiple inheritance. |
| D2 | `ContractModel` is `frozen=True` and `revalidate_instances="always"`. | Blocks post-validation mutation and nested `model_construct` bypass. |
| D3 | Strict scalars (`StrictBool`, `StrictInt`, `StrictStr`); enums stay lax. | Rejects coercion attacks while accepting JSON strings for enums. |
| D4 | Datetimes are `AwareDatetime`. | C2 requires timezone-aware `now`. A naive `unlock_at` would make comparisons ambiguous. |
| D5 | `Text` rejects blank and NUL but never strips. `ContributionCreate.text` "min length 1, stripped" is read as "not blank after strip", with the stored value unmodified. | Hard rule 1: verbatim human words. |
| D6 | `Id` is non-empty and whitespace-free. | Ids are opaque keys; whitespace in them is always a bug. |
| D7 | `CheckinRequest` rejects blank `text` instead of treating it as absent. | Avoids a silent coercion; "exactly one" stays unambiguous. |
| D8 | `RevealPayload`: `tier="strong"` forbids `framing`; `tier="near"` allows `None`. | The build guide says framing is "only set for near" but does not say it is required. |
| D9 | `CheckinPollResponse`: `status="ready"` iff `result` is present. | Prevents an empty "ready" response. |
| D10 | `_base.py` and `__init__.py` are added, and `pyproject.toml` needs dependency and import-linter entries (Open Items). | Shared base is needed by every module; the others are repo-level gaps. |

## Open Items (need an owner before or during the build)

1. **Dependencies are not declared.** `pyproject.toml` has no `dependencies` or dev group. C1 needs `pydantic>=2`, `hypothesis`, `pytest`, `pytest-asyncio`, `mypy`, `ruff`, `import-linter`. This file belongs to C0, so the build task checks the environment and stops to ask rather than editing it.
2. **Import-linter does not cover `contracts`.** The existing contract lists only `backend.app.harness.*`. A forbidden-imports contract for `backend.app.contracts` would be a C0 change. C1 covers the rule with `test_contracts_import_isolation` meanwhile.
3. **Scene manifest shape mismatch.** Real scene manifests have keys that `SceneEntry` (extra="forbid", fields `id, palettes, captions, assets`) rejects (`name`, `mood`, `speeds`, `sprites`, ...) and lack `assets`. `assets/scenes/scenes.json` does not exist yet. C1 follows the build guide; the manifest shape must be reconciled when C16 consolidates scenes (either widen `SceneEntry` or add a projection step). `test_scene_vocab_matches_scene_assets` reads the existing per-scene files and does not use `SceneEntry`.
4. **`IndexCard.reveal_safe` versus `Contribution.reveal_safe`.** The guide has both and does not say they must agree. C1 does not enforce equality. C2 filters on `Contribution.reveal_safe`.
5. **Length limits.** C1 sets no maximum for check-in text or note text, because no limit is specified. C12 enforces limits from C3 config.

## Dependencies

- Runtime: Python >= 3.11, `pydantic` v2 (standard library `enum`, `typing`, `datetime`, `re`, `collections.abc`).
- Test and tooling: `pytest`, `hypothesis`, `mypy` (strict), `ruff`, `import-linter`, `scripts/check_headers.py`, `scripts/verify.py`.
- Upstream components: none. Downstream: C2 to C14, C18, `scripts/check_assets.py`.
