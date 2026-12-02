# Design Document: C8 Intent Reader and Scene Director

## Overview

C8 is the query-time model step that turns one recipient check-in into a validated `IntentAndDirection`. It lives in `backend/app/harness/intent.py` as two public functions: `load_intent_prompt(path)`, a pure file reader, and `read_intent(checkin_text, people, manifest, client, prompt_template)`, which renders the prompt, makes exactly one call through the C5 `ModelClient`, and verifies the reply against the `SceneManifest` and the supplied people before returning it unchanged.

C8 mirrors the golden component C2 (`backend/app/harness/eligibility.py`) and the sibling component C7 (`backend/app/harness/enrichment.py`): a module header docstring, `IN`/`OUT`/`FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C8"`, input validation before any rendering or model call, `AppError` for every rejection, and no bare `except`. Like C7, C8 makes one model call and takes an injected `ModelClient`, so its tests replace that client with a fake and open no network connection.

C8 enforces harness rules and product hard rules 1, 4, and 5 (see `harness` and `product` steering): it never repairs or defaults a rejected model value, every model output is parsed once by C5 and then verified here, and a bad reply fails loudly as an `AppError` rather than silently becoming `pumpkin` or a placeholder. It reads no clock, no environment variable, no database, and no note, index card, or pool — the check-in text and the five arguments are its only inputs, which also satisfies the zero-leakage hard rule 2 (C8 never sees or exposes a count). Tier: MEDIUM. Rigor: STANDARD. Consumer: C11, which runs C8 in parallel with C2 and feeds `crisis_flag`, `preference`, and `topic_label` downstream through C6 and C9.

The build guide sections are `docs/build_guide.md` 1.2, 1.6, 1.11, and C8. The contracts are the existing C1 models `IntentCard`, `RevealDirection`, `IntentAndDirection` (`backend/app/contracts/intent.py`), `SceneManifest`, `SceneEntry` (`backend/app/contracts/scenes.py`), `Person` (`backend/app/contracts/people.py`), the enums in `backend/app/contracts/vocab.py`, and `AppError` (`backend/app/contracts/errors.py`).

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Placeholder rendering | Reuse C7's token-scanning renderer (`{{`/`}}` escapes, named placeholders, reject unknown/unescaped braces) adapted for three placeholders (`checkin_text`, `people_section`, `scene_menu`) | A templating engine (Jinja2, `str.format`) | `str.format` would let a check-in containing `{` or `}` be reinterpreted as a second substitution (Requirement 2.12); C7's regex scanner already solves this and keeps C8 structurally identical to its sibling |
| Verification order | validate args → render prompt → call client → verify result type → verify direction (scene, palette, caption) → verify topic_label → verify person_requested → return | Verify topic_label or person_requested before the direction fields | The requirements number the direction checks before the intent-field checks (Requirements 3 before 5 and 6); a fixed order makes the first failing check deterministic and testable |
| `person_requested` matching | Exact string equality against `Person.name` in `people`; the prompt instructs the model to copy a name verbatim or return `null` | Fuzzy or case-insensitive matching | Hard rule 4 ("model proposes, code verifies") and Requirement 6.1/6.2 call for a strict check; a fuzzy match could let the model invent a near-miss name that C9 then can't resolve either |
| Topic-label echo test | Normalize both strings (case-fold, collapse every run of non-alphanumeric characters to one space, trim), then reject on exact equality or any shared run of 3+ consecutive words | A similarity score or edit distance | A deterministic, pure substring/word-run test is simple to implement correctly, has no tunable threshold to get wrong, and is easy to specify as a property; the user confirmed the 4-word / 40-character / 3-word-run limits |
| No crisis keyword backstop | Return `crisis_flag` exactly as the model sets it; no code-side keyword detector | A keyword list that forces `crisis_flag=True` on certain phrases | Confirmed by the user: C8 trusts the model for this field, and a keyword backstop would duplicate judgment the prompt already asks the model to make, with its own false-positive/negative risk that is out of scope here |
| Scene menu built from the manifest, not hardcoded | `_build_scene_menu` iterates `manifest.scenes` and writes each scene's id, palettes, and six captions with indexes 0–5 | A static scene menu baked into the prompt template | The manifest is the source of truth for which palettes and captions each scene allows (Requirement 3.5, 3.6); a static menu could drift from `scenes.json` |

## Architecture

```mermaid
graph TD
    C11[C11 Orchestrator] -->|checkin_text, people, manifest, client, prompt_template| IR[read_intent]
    IR --> VA[validate_* five checks]
    VA --> RP[render_prompt]
    RP --> CALL[client.generate task=intent_direction]
    CALL -->|AppError| PROP[propagate unchanged]
    CALL -->|IntentAndDirection or other| VT{isinstance IntentAndDirection?}
    VT -->|no| ERR1[AppError verify_result_type]
    VT -->|yes| VD[verify_direction: scene, palette, caption_id]
    VD -->|fails| ERR2[AppError verify_direction_*]
    VD -->|passes| VTOPIC[verify_topic_label]
    VTOPIC -->|Raw_Checkin_Echo or too long| ERR3[AppError verify_topic_label]
    VTOPIC -->|passes| VPERSON[verify_person_requested]
    VPERSON -->|not in people| ERR4[AppError verify_person_requested]
    VPERSON -->|passes or null| OK[return IntentAndDirection unchanged]
    IR -.-> LOADER[load_intent_prompt]
    LOADER -->|path| FS[(prompt file)]
```

### Sequence: a normal check-in

```mermaid
sequenceDiagram
    participant C11 as C11
    participant IR as read_intent
    participant C5 as ModelClient (C5)
    C11->>IR: checkin_text, people, manifest, client, prompt_template
    IR->>IR: validate_checkin_text / validate_people / validate_manifest / validate_client / validate_prompt_template
    IR->>IR: render_prompt (checkin_text, people, scene_menu from manifest)
    IR->>C5: generate(task="intent_direction", prompt=rendered, response_model=IntentAndDirection)
    C5-->>IR: IntentAndDirection(intent, direction)
    IR->>IR: verify_direction(direction, manifest) -> ok
    IR->>IR: verify_topic_label(intent.topic_label, checkin_text) -> ok
    IR->>IR: verify_person_requested(intent.person_requested, people) -> ok
    IR-->>C11: IntentAndDirection(intent, direction), unchanged
```

### Sequence: a hallucinated scene is rejected, never defaulted to pumpkin

```mermaid
sequenceDiagram
    participant C11 as C11
    participant IR as read_intent
    participant C5 as ModelClient (C5)
    C11->>IR: checkin_text, people, manifest, client, prompt_template
    IR->>IR: validate_* pass, render_prompt
    IR->>C5: generate(...)
    C5-->>IR: IntentAndDirection(direction.scene not in manifest.scenes)
    IR->>IR: verify_direction -> scene lookup fails
    IR-->>C11: raise AppError(component="C8", step="verify_direction_scene", code=MODEL_INVALID_OUTPUT, retryable=False)
    Note over IR: No pumpkin, no partial IntentCard, no retry. C11/C6 map this to RESTING_MESSAGE.
```

Boundaries enforced by tooling: `backend/app/harness/intent.py` imports only the standard library, `backend.app.contracts`, and the `ModelClient` protocol from `backend.app.models.adapter` (import-linter, matching C7's one documented exception).

## Components and Interfaces

### `load_intent_prompt` (public)

```python
def load_intent_prompt(path: Path) -> str: ...
```

Reads the file at `path` as UTF-8 and returns its text exactly as stored, with no stripping or substitution. Raises `AppError(component="C8", step="load_prompt", code=ErrorCode.CONFIG_MISSING, retryable=False)` when the file does not exist, cannot be read, or is not valid UTF-8. Takes no default path (Requirement 8.9).

### `read_intent` (public, the only other export besides `COMPONENT`)

```python
async def read_intent(
    checkin_text: str,
    people: list[Person] | None,
    manifest: SceneManifest,
    client: ModelClient,
    prompt_template: str,
) -> IntentAndDirection: ...
```

**Responsibilities**: validate all five arguments; render the prompt; call `client.generate` exactly once with `task="intent_direction"`, `response_model=IntentAndDirection`; verify the reply's type, its `RevealDirection` against the manifest, its `topic_label` against the check-in, and its `person_requested` against `people`; return the reply unchanged when every check passes, otherwise raise `AppError`.

### Internal helpers (module-private, not exported)

```python
def _render_prompt(checkin_text: str, people: list[Person] | None, manifest: SceneManifest, prompt_template: str) -> str: ...
def _build_people_section(people: list[Person] | None) -> str: ...
def _build_scene_menu(manifest: SceneManifest) -> str: ...
def _verify_direction(direction: RevealDirection, manifest: SceneManifest) -> None: ...
def _verify_topic_label(topic_label: str, checkin_text: str) -> None: ...
def _verify_person_requested(person_requested: str | None, people: list[Person] | None) -> None: ...
def _is_raw_checkin_echo(topic_label: str, checkin_text: str) -> bool: ...
def _normalize(text: str) -> str: ...
```

`_render_prompt` substitutes exactly three named placeholders — `{checkin_text}`, `{people_section}`, `{scene_menu}` — using the same `{{`/`}}`-escaping token scanner C7 uses, so a check-in containing `{`, `}`, or a placeholder-like string (e.g. `{scene_menu}`) is copied into the rendered prompt exactly once and triggers no second substitution. It raises `AppError(component="C8", step="render_prompt", code=VALIDATION_ERROR, retryable=False)` when the template is missing a required placeholder, has an unknown placeholder, or has an unescaped brace. `_build_people_section` returns `""` when `people` is `None` or empty, otherwise a line listing each person's `name`. `_build_scene_menu` writes, for each `SceneEntry` in `manifest.scenes` (in manifest order), the scene id, its `palettes`, and its six `captions` with indexes 0 to 5.

`_verify_direction` raises `AppError(component="C8", step="verify_direction_scene", code=MODEL_INVALID_OUTPUT, retryable=False)` when `direction.scene` has no entry in `manifest.scenes`; `step="verify_direction_palette"` when `direction.palette` is not in that entry's `palettes`; `step="verify_direction_caption"` when `direction.caption_id` is not a valid index into that entry's `captions` (unreachable on a valid `SceneManifest`, since every entry holds exactly six captions and `RevealDirection.caption_id` is already constrained to 0–5 by C1 — this check exists for a manifest built through a path that bypasses that invariant, e.g. in adversarial tests). `_verify_topic_label` raises `AppError(component="C8", step="verify_topic_label", code=MODEL_INVALID_OUTPUT, retryable=False)` when `_is_raw_checkin_echo(topic_label, checkin_text)` is `True`, or when the label has more than 4 words or more than 40 characters. `_is_raw_checkin_echo` normalizes both strings with `_normalize` (case-fold, every run of non-alphanumeric characters collapsed to one space, trim) and returns `True` when the normalized label equals the normalized check-in, or when the normalized label contains a contiguous run of 3 or more words that also appears as a contiguous run of words in the normalized check-in. `_verify_person_requested` raises `AppError(component="C8", step="verify_person_requested", code=MODEL_INVALID_OUTPUT, retryable=False)` when `person_requested` is not `None` and does not equal the `name` of some `Person` in `people` (including when `people` is `None` or empty); `person_requested=None` always passes.

## Data Models

No new C1 contracts. C8 constructs no new model instances beyond what `client.generate` already returns; it reads `IntentCard`, `RevealDirection`, `IntentAndDirection` (`backend/app/contracts/intent.py`), `SceneManifest`, `SceneEntry` (`backend/app/contracts/scenes.py`), and `Person` (`backend/app/contracts/people.py`), all already defined in C1.

```python
COMPONENT: Final[str] = "C8"
_TASK: Final[str] = "intent_direction"
_REQUIRED_PLACEHOLDERS: Final[frozenset[str]] = frozenset({"checkin_text", "people_section", "scene_menu"})
_TOPIC_LABEL_MAX_WORDS: Final[int] = 4
_TOPIC_LABEL_MAX_CHARS: Final[int] = 40
_RAW_ECHO_MIN_WORD_RUN: Final[int] = 3
```

These names, `load_intent_prompt`, `read_intent`, and `COMPONENT` are the module's entire public surface (Requirement 12.8).

### Verification table

| Check | Condition for pass | Step on failure | Code |
|---|---|---|---|
| Result type | `isinstance(result, IntentAndDirection)` | `verify_result_type` | `MODEL_INVALID_OUTPUT` |
| Direction scene | `direction.scene` is some `SceneEntry.id` in `manifest.scenes` | `verify_direction_scene` | `MODEL_INVALID_OUTPUT` |
| Direction palette | `direction.palette` in that entry's `palettes` | `verify_direction_palette` | `MODEL_INVALID_OUTPUT` |
| Direction caption | `direction.caption_id` is a valid index into that entry's `captions` | `verify_direction_caption` | `MODEL_INVALID_OUTPUT` |
| Topic label | not a Raw_Checkin_Echo, ≤ 4 words, ≤ 40 characters | `verify_topic_label` | `MODEL_INVALID_OUTPUT` |
| Person requested | `None`, or equals a `Person.name` in `people` | `verify_person_requested` | `MODEL_INVALID_OUTPUT` |

All six checks are `retryable=False` and all run only after `client.generate` has returned successfully; an `AppError` the client itself raises propagates unchanged and never reaches this table (Requirement 4.1).

### Input validation table

| Argument | Check | Step | Code |
|---|---|---|---|
| `checkin_text` | `isinstance(str)`, not blank, no NUL character | `validate_checkin_text` | `VALIDATION_ERROR` |
| `people` | `None`, or a `list` of `Person` instances | `validate_people` | `VALIDATION_ERROR` |
| `manifest` | `isinstance(SceneManifest)` | `validate_manifest` | `VALIDATION_ERROR` |
| `client` | provides an awaitable `generate` method | `validate_client` | `VALIDATION_ERROR` |
| `prompt_template` | `isinstance(str)`, not blank | `validate_prompt_template` | `VALIDATION_ERROR` |

All five checks run, in this order, before `_render_prompt` or `client.generate` is ever called (Requirement 8.6).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: A valid reply is returned unchanged, via exactly one call

For all `checkin_text`, `people`, `manifest`, `prompt_template`, and `client` whose `generate` returns an `IntentAndDirection` that passes the verification table, `read_intent` returns that exact `IntentAndDirection` object's values unchanged, `client.generate` is awaited exactly once with `task="intent_direction"` and `response_model=IntentAndDirection`, and `checkin_text`, `people`, and `manifest` are unmodified by the call (`prop_valid_reply_returned_unchanged`).

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.6**

### Property 2: Rendering is a deterministic, single-pass, literal insertion

For all `checkin_text` (including text containing `{`, `}`, `{{`, `}}`, or a string equal to a placeholder name in braces), all `people` (including `None`), and all `manifest`, the rendered prompt contains the check-in text, each person's name, and the scene menu built from `manifest` exactly once each and exactly as written, with no second substitution pass; and for any two calls with equal `checkin_text`, `people`, and `manifest`, the rendered prompt is equal regardless of any other argument that differs between the calls (`prop_render_prompt_is_literal_and_deterministic`).

**Validates: Requirements 2.9, 2.12, 2.14, 7.1, 7.2, 10.2, 10.4**

### Property 3: The schema block lists every enum member

For all members of `Tone`, `IntentPreference`, `SceneId`, `PaletteId`, `SpeedId`, `AccessoryId`, and `GhostMoodId` defined in `backend/app/contracts/vocab.py`, the text of `backend/app/prompts/intent_direction.txt` contains that member's exact string value (`prop_schema_block_lists_every_enum_member`).

**Validates: Requirements 2.1, 2.10**

### Property 4: A malformed template is rejected before any model call

For all strings used as `prompt_template` that omit one of `{checkin_text}`, `{people_section}`, or `{scene_menu}`, or that contain an unknown `{name}` placeholder or an unescaped `{` or `}`, `read_intent` raises `AppError(component="C8", step="render_prompt", code=VALIDATION_ERROR, retryable=False)` and never calls `client.generate` (`prop_malformed_template_rejected`).

**Validates: Requirements 2.13**

### Property 5: The returned direction is always valid for the manifest, or the call raises

For all `manifest` and all `RevealDirection` that `client.generate` could return, `read_intent` returns an `IntentAndDirection` whose `direction.scene`, `direction.palette`, `direction.speed`, `direction.accessory`, and `direction.ghost_mood` are members of their matching enums, whose `direction.scene` has an entry in `manifest.scenes`, whose `direction.palette` is in that entry's `palettes`, and whose `direction.caption_id` is a valid index into that entry's `captions`, if and only if all of those conditions hold on the reply `client.generate` returned; otherwise it raises `AppError` with `step` equal to `verify_direction_scene`, `verify_direction_palette`, or `verify_direction_caption` and `code=MODEL_INVALID_OUTPUT` (`prop_direction_always_on_fixed_menu`).

**Validates: Requirements 3.1, 3.2, 3.4, 3.5, 3.6, 3.7**

### Property 6: No failure path ever yields a default, partial, or `pumpkin` result

For all `checkin_text`, `people`, `manifest`, `prompt_template`, and `client`, when `client.generate` raises an `AppError`, or returns a value that is not an `IntentAndDirection`, or returns an `IntentAndDirection` that fails any check in the verification table, `read_intent` raises an `AppError` (the client's own `AppError` unchanged in the first case, or one from the verification table in the other two) and returns no value; `read_intent` never returns `SceneId.PUMPKIN`, any other scene, or any `IntentCard` or `RevealDirection` other than exactly what `client.generate` returned and C8 verified (`prop_never_defaults_on_failure`).

**Validates: Requirements 4.2, 4.3, 4.5, 4.7, 7.3**

### Property 7: Topic label is never a raw echo of the check-in, or the call raises

For all `checkin_text` and all `topic_label` values that `client.generate`'s reply could carry, `read_intent` returns that `IntentAndDirection` only if, after normalization (case-fold, non-alphanumeric runs collapsed to one space, trim), `topic_label` is not equal to the normalized `checkin_text`, shares no contiguous run of 3 or more words with it, has at most 4 words, and has at most 40 characters; otherwise `read_intent` raises `AppError(component="C8", step="verify_topic_label", code=MODEL_INVALID_OUTPUT, retryable=False)` and returns no value, with `topic_label` never shortened, rewritten, or replaced (`prop_topic_label_never_raw_checkin`).

**Validates: Requirements 5.1, 5.2, 5.3, 5.5**

### Property 8: `person_requested` is validated against `people`; `person_mentioned` passes through

For all `people` (including `None` and empty) and all `person_requested` values that a reply could carry, `read_intent` returns that reply only if `person_requested` is `None` or equals the `name` of some `Person` in `people`; otherwise it raises `AppError(component="C8", step="verify_person_requested", code=MODEL_INVALID_OUTPUT, retryable=False)`. For all replies that pass every check, the returned `intent.person_mentioned` equals the reply's `person_mentioned` exactly, including `None` (`prop_person_requested_validated_mentioned_passthrough`).

**Validates: Requirements 6.1, 6.2, 6.3, 6.4**

### Property 9: Invalid input is rejected, with the right step, before any rendering or model call

For all values of `checkin_text`, `people`, `manifest`, `client`, and `prompt_template` that fail their check in the input validation table, `read_intent` raises `AppError(component="C8", step=<the matching step>, code=VALIDATION_ERROR, retryable=False)`, never renders a prompt, never calls `client.generate`, and raises no exception type other than `AppError` (`prop_invalid_input_rejected_before_model_call`).

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7**

### Property 10: The prompt loader is a pure, exact round trip

For all byte sequences that decode as valid UTF-8, writing them to a file and calling `load_intent_prompt` on that file's path returns a string equal to the original text, with no stripping or substitution; for all paths that do not exist, cannot be read, or whose content is not valid UTF-8, `load_intent_prompt` raises `AppError(component="C8", step="load_prompt", code=CONFIG_MISSING)` (`prop_load_prompt_round_trip`).

**Validates: Requirements 8.8, 8.10**

### Property 11: No private content in logs or errors

For all `checkin_text` and all `Person.name` values of at least 8 characters, no log record emitted by `read_intent` and no `message_dev` of any `AppError` it raises contains that `checkin_text` or that name as a substring (`prop_errors_and_logs_never_contain_private_content`).

**Validates: Requirements 9.1, 9.2, 9.3**

### Property 12: Determinism

For all valid arguments and a `client` whose `generate` returns the same `IntentAndDirection` on every call, calling `read_intent` twice with equal arguments returns two equal `IntentAndDirection` values and produces two equal rendered prompts (`prop_read_intent_is_deterministic`).

**Validates: Requirements 10.4, 11.4**

## Error Handling

### Invalid argument

**Condition**: `checkin_text`, `people`, `manifest`, `client`, or `prompt_template` fails its check in the input validation table.
**Response**: `AppError(component="C8", step=<matching step>, code=VALIDATION_ERROR, retryable=False)`, raised before `_render_prompt` or `client.generate` is reached.
**Recovery**: a programmer-error path; C11 is expected to always supply well-typed arguments. There is no runtime value from a real check-in that should trigger this.

### Malformed prompt template

**Condition**: `prompt_template` is missing a required placeholder, has an unknown placeholder, or has an unescaped brace.
**Response**: `AppError(component="C8", step="render_prompt", code=VALIDATION_ERROR, retryable=False)`.
**Recovery**: a deployment/config error in `backend/app/prompts/intent_direction.txt`, not a per-request failure; fixed by correcting the template file.

### Model client error

**Condition**: `client.generate` raises an `AppError` (any `ErrorCode`, e.g. `MODEL_INVALID_OUTPUT`, `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, `MODEL_PROVIDER_ERROR`).
**Response**: propagated unchanged; C8 adds nothing and does not retry (C5 owns the single retry).
**Recovery**: C11/C12 map it to `RESTING_MESSAGE` via the same error path used for every component; the recipient sees the generic resting message, never `pumpkin` or a default scene.

### Reply fails verification (hallucinated scene, palette, caption, person, or topic-label echo)

**Condition**: the reply is not an `IntentAndDirection`, or fails any check in the verification table.
**Response**: `AppError(component="C8", step=<matching step from the verification table>, code=MODEL_INVALID_OUTPUT, retryable=False)`, with `message_dev` free of check-in content and person names.
**Recovery**: this is C8's trust boundary; C11/C6 map it to `RESTING_MESSAGE`. There is no repair — C8 never substitutes a default scene or a truncated topic label.

## Testing Strategy

C8 wraps one pure verification layer around a single injected model call: the input space (check-in strings, people lists, scene manifests, and the model's reply shape) is large and already has C1 fixture/strategy builders, and every property above is a genuine "for all inputs" invariant over C8's own logic — not an infrastructure or UI concern. Property-based testing applies directly, mirroring C6 and C7.

**Dual approach**: unit and adversarial tests pin the exact `AppError` steps/codes, the fixed scene/palette/caption examples, and the named crisis/pumpkin/unclear scenarios from the requirements; property tests (Hypothesis, minimum 100 iterations each) sweep the input space for the 12 properties above using a fake `ModelClient`. Tag format: `# Feature: c8-intent-reader-scene-director, Property {number}: {property title}`.

### Layout

```text
backend/tests/unit/test_c08_intent.py
backend/tests/adversarial/test_c08_intent_adversarial.py
backend/tests/property/test_c08_intent.py
```

### Unit tests (`test_c08_intent.py`)

| Test | Covers |
|---|---|
| `test_comfort_checkin_returns_matching_intent` | A comfort-type check-in with a fake valid reply, end to end |
| `test_embarrassment_checkin_returns_matching_intent` | An after-embarrassment check-in, end to end |
| `test_celebration_checkin_returns_matching_intent` | A celebration check-in, end to end |
| `test_unclear_checkin_returns_pumpkin` | Fake reply with `scene=pumpkin` passes verification and is returned as-is (Requirement 4.4) |
| `test_crisis_checkin_sets_crisis_flag` | Fake reply with `crisis_flag=True` is returned with that value (Requirement 6.5) |
| `test_people_none_renders_without_people_section` | `people=None` → rendered prompt has no people section |
| `test_people_list_with_valid_person_requested` | Non-empty `people`, `person_requested` matching a name, passes |
| One test per validation step | Requirement 8.1–8.5, each asserting `step` and `code` |
| `test_load_intent_prompt_missing_file` / `..._bad_utf8` | Requirement 8.8, two concrete cases |
| `test_no_retry_on_client_error` | `client.generate` raises once; `call_count == 1`; the `AppError` propagates (Requirement 11.5) |
| `test_direction_has_no_free_text_field` | `RevealDirection`'s field set matches C1 exactly (Requirement 3.8) |

### Adversarial tests (`test_c08_intent_adversarial.py`, at least five)

1. Fake reply with `direction.scene` not a `SceneId` member (via a non-validated stand-in) → `AppError(step="verify_direction_scene", code=MODEL_INVALID_OUTPUT)`.
2. Fake reply with `direction.caption_id` below 0 and above 5 (via a stand-in that bypasses C1's `Field(ge=0, le=5)`) → `verify_direction_caption`.
3. Fake reply with a `palette` the chosen scene's manifest entry does not offer → `verify_direction_palette`.
4. Fake reply with `person_requested` not present in `people` → `verify_person_requested`; and the same with `people=None`.
5. Fake reply with `topic_label` equal to the check-in text, and one with a 5-word verbatim run copied from it → `verify_topic_label`.
6. `checkin_text` containing prompt-injection text, braces, and a placeholder-like string (`"{scene_menu}"`) → the rendered prompt contains it exactly once and verbatim; a valid fake reply is still returned unchanged; an invalid fake reply still raises the matching `AppError`.
7. Fake client raising each of `MODEL_INVALID_OUTPUT`, `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, and `MODEL_PROVIDER_ERROR` → each propagates unchanged; `read_intent` never returns a `pumpkin` fallback.

### Property-based tests (`test_c08_intent.py`, Hypothesis, ≥100 iterations each)

Each of Properties 1–12 above is implemented as one Hypothesis test built from C1 fixture/strategy builders for `IntentAndDirection`, `IntentCard`, `RevealDirection`, `Person`, and `SceneManifest`, and a fake `ModelClient` whose `generate` returns a generated reply (or raises a generated `AppError`), generating no field that C1 does not define. Property names: `prop_valid_reply_returned_unchanged`, `prop_render_prompt_is_literal_and_deterministic`, `prop_schema_block_lists_every_enum_member`, `prop_malformed_template_rejected`, `prop_direction_always_on_fixed_menu`, `prop_never_defaults_on_failure`, `prop_topic_label_never_raw_checkin`, `prop_person_requested_validated_mentioned_passthrough`, `prop_invalid_input_rejected_before_model_call`, `prop_load_prompt_round_trip`, `prop_errors_and_logs_never_contain_private_content`, `prop_read_intent_is_deterministic`.

### Integration

None beyond the unit/property/adversarial suite: C8's only external dependency is the injected `ModelClient`, which tests replace with a fake. `python scripts/verify.py --component c08` runs lint, type, header, secret, import, unit, adversarial, and property checks and must exit 0; the final task records the verbatim output of `python scripts/verify.py`.

### Independent review

On completion, the verifier sub-agent reviews C8 in a fresh session without the builder's report, listing only findings with a reproducible command and its output.

## Dependencies

- Internal (allowed imports): `backend.app.contracts` — `IntentCard`, `RevealDirection`, `IntentAndDirection` (`intent.py`); `SceneManifest`, `SceneEntry` (`scenes.py`); `Person` (`people.py`); `AppError`, `ErrorCode` (`errors.py`, `vocab.py`); the enums in `vocab.py` for building the schema block. `backend.app.models.adapter` for the `ModelClient` protocol only (the same one documented exception C7 uses).
- External: Python standard library only at runtime (`re` for the placeholder scanner, `pathlib.Path` for the loader). Tests add `pytest` and `hypothesis`.
- Files this spec creates or edits: `backend/app/harness/intent.py`, `backend/app/prompts/intent_direction.txt`, `backend/tests/unit/test_c08_intent.py`, `backend/tests/adversarial/test_c08_intent_adversarial.py`, `backend/tests/property/test_c08_intent.py`.

## VERIFY items (carried from requirements.md, unresolved facts)

1. **Example_Block source.** The prompt's concrete example replies must come from outside `evals/scenarios.json` and `evals/heldout/`. The held-out folder is read-denied to the builder, so a reviewer must manually confirm there is no overlap before this component is considered complete.
