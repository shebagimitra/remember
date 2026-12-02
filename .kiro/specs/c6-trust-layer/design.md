# Design Document: C6 Trust Layer

## Overview

C6 is the deterministic verification gate between the model's proposed `Decision` and what a recipient is shown. It lives in `backend/app/harness/trust.py` as one function, `verify_and_build_result`, that takes a `Decision` (or `None`), the `CandidateShortlist` it must have been chosen from, the `IntentCard` that framed the check-in, a `Mapping[str, Person]`, an optional upstream `AppError`, and three keyword-only ids, and returns exactly one `(result, nudge)` pair. `result` is a `RevealPayload`, `NonePayload`, `CrisisPayload`, or `ErrorPayload`; `nudge` is a `NudgeRecord` or `None`.

C6 enforces hard rules 1, 2, 4, 5, and 6 (see `product` steering): verbatim human words only, no AI-authored text, the model proposes and code verifies, fail loudly, and private context stays private. It does no I/O, no model call, and reads no clock — every input it needs arrives as an argument. This mirrors the golden component C2 (`backend/app/harness/eligibility.py`): a module header docstring, an `IN`/`OUT`/`FAILS-WITH` function docstring, a `COMPONENT` constant, validation before any business logic, and `AppError` for every rejection.

Tier: HEAVY. Rigor: FULL. Consumers: C11 (orchestrator) and C12 (API layer). The build guide section is `docs/build_guide.md` C6; the blueprint sections are 5.5 and 7.3 to 7.8 and 11.2.

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Fixed evaluation order | validate args → crisis → error → missing decision → `none` → shortlist membership → `near` tone gate → reveal | Evaluate error before crisis, or shortlist before crisis | Requirement 1's fixed order and Requirement 5's crisis-overrides-everything rule both demand this exact order; a different order changes which message a distressed recipient sees |
| `near` downgrade vs `none` | Build the identical `NonePayload` by routing a downgraded `near` through the same none-message function as an actual `none` Decision | A separate "tone rejected" message | Requirement 3.5 and the zero-leakage hard rule require the two cases to be indistinguishable |
| Nudge construction | A small pure helper called only from the `none` branch, after the `NonePayload` is built | Build the nudge unconditionally and null it out later | Keeps the "nudge is `None` for reveal/crisis/error" rule structural (the helper is simply never called on those paths) rather than an extra branch to get wrong |
| New keyword-only parameters | `recipient_id`, `nudge_sender_id`, `nudge_id` added as keyword-only parameters beyond the build guide's documented signature | Have C6 generate a nudge id or guess a recipient from `people_map` | C6 has no randomness or clock and cannot invent an id; `people_map` has no designated "this is the recipient" entry. Recorded as VERIFY 1 (carried from requirements.md) |
| Crisis vs error precedence | Crisis_Result wins even when `error` is not `None` | Error wins (a broken pipeline step feels more "real") | Requirement 5.4; a recipient in crisis must never see a generic resting message instead of the support message. Recorded as VERIFY 2 (carried from requirements.md) |
| Validation strategy | Plain `isinstance` checks against the exact C1 types, one `AppError` per failing argument | Let pydantic re-validate everything via a wrapper model | C6's arguments are already-validated C1 models; re-validating would duplicate C1 and could silently coerce something C1 would have rejected only at construction time |

## Architecture

```mermaid
graph TD
    C11[C11 Orchestrator] -->|decision, shortlist, intent, people_map, error, recipient_id, nudge_sender_id, nudge_id| TL[C6 verify_and_build_result]
    TL -->|validated args| V[validate_*]
    V --> CR{crisis_flag?}
    CR -->|True| CRISIS[CrisisPayload, nudge=None]
    CR -->|False| ER{error is not None?}
    ER -->|True| ERR[error_payload_from, nudge=None]
    ER -->|False| DEC{decision}
    DEC -->|None| FAIL[AppError validate_decision]
    DEC -->|none tier| NONE1[build_none]
    DEC -->|near, tone_ok=False| NONE2[build_none]
    DEC -->|strong, or near+tone_ok=True| MEMBER{membership + reveal_safe}
    MEMBER -->|fails| TV[AppError TRUST_VIOLATION]
    MEMBER -->|passes| REVEAL[RevealPayload]
    NONE1 --> NUDGE[build_nudge if eligible and sender known]
    NONE2 --> NUDGE
    TL -->|result, nudge| C11
```

### Sequence: a near match downgraded for tone, with a nudge

```mermaid
sequenceDiagram
    participant C11 as C11
    participant TL as verify_and_build_result
    C11->>TL: decision(near, tone_ok=False), shortlist, intent, people_map, error=None, recipient_id, nudge_sender_id, nudge_id
    TL->>TL: validate_intent / validate_shortlist / validate_decision / validate_error / validate_people_map / validate_nudge_args
    TL->>TL: intent.crisis_flag is False
    TL->>TL: error is None
    TL->>TL: decision.decision == near and tone_ok is False -> downgrade
    TL->>TL: build_none(intent) -> NonePayload(message, nudge_eligible)
    TL->>TL: nudge_eligible True and nudge_sender_id is not None -> build_nudge
    TL-->>C11: (NonePayload, NudgeRecord)
```

### Sequence: crisis overrides a hallucinated decision and an upstream error

```mermaid
sequenceDiagram
    participant C11 as C11
    participant TL as verify_and_build_result
    C11->>TL: decision(strong, contribution_id="not_in_shortlist"), shortlist, intent(crisis_flag=True), error=AppError(...)
    TL->>TL: validate_* pass
    TL->>TL: intent.crisis_flag is True
    TL-->>C11: (CrisisPayload(CRISIS_MESSAGE), None)
    Note over TL: Requirement 1 (membership) and Requirement 7 (error mapping)<br/>are never evaluated for this call.
```

Boundaries enforced by tooling: `backend/app/harness/trust.py` imports only the standard library and `backend.app.contracts` (import-linter, matching C2).

## Components and Interfaces

### `verify_and_build_result` (the only public function)

```python
def verify_and_build_result(
    decision: Decision | None,
    shortlist: CandidateShortlist,
    intent: IntentCard,
    people_map: Mapping[str, Person],
    error: AppError | None,
    *,
    recipient_id: str,
    nudge_sender_id: str | None,
    nudge_id: str,
) -> tuple[RevealPayload | NonePayload | CrisisPayload | ErrorPayload, NudgeRecord | None]: ...
```

**Responsibilities**: validate every argument; route in the fixed order (validate → crisis → error → missing decision → `none` → shortlist membership → tone gate → reveal); build at most one `CheckinResult` and at most one `NudgeRecord`; raise `AppError` for anything it cannot resolve to one of those four payload types.

### Internal helpers (module-private, not exported)

```python
def _verify_membership(decision: Decision, shortlist: CandidateShortlist) -> Contribution: ...
def _build_reveal(contribution: Contribution, tier: Literal["strong", "near"], people_map: Mapping[str, Person]) -> RevealPayload: ...
def _build_none(intent: IntentCard) -> NonePayload: ...
def _build_nudge(none_payload: NonePayload, intent: IntentCard, people_map: Mapping[str, Person], *, recipient_id: str, nudge_sender_id: str | None, nudge_id: str) -> NudgeRecord | None: ...
```

`_verify_membership` raises `AppError(COMPONENT, "verify_choice", TRUST_VIOLATION, retryable=False)` when `decision.contribution_id` is not in `shortlist.allowed_ids`, is in `allowed_ids` but matches no candidate, or matches a candidate with `reveal_safe=False`; otherwise it returns the matching `Contribution`. `_build_reveal` copies `text`, `type`, `media_path` to `media_url`, and `caption` unchanged, sets `framing` to `None` for `"strong"` and `NEAR_FRAMING_TEMPLATE.format(sender_name=...)` for `"near"`, and raises `AppError(COMPONENT, "build_reveal", VALIDATION_ERROR)` when the contribution's `sender_id` is absent from `people_map`. `_build_none` reads only `intent.preference` and `intent.person_requested`. `_build_nudge` returns `None` when `not none_payload.nudge_eligible` or `nudge_sender_id is None`, otherwise raises `AppError(COMPONENT, "build_nudge", VALIDATION_ERROR)` when `recipient_id` is absent from `people_map`, else returns a `NudgeRecord`.

## Data Models

No new C1 contracts. C6 constructs only instances of the existing `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`, and `NudgeRecord` (`backend/app/contracts/decision.py`, `backend/app/contracts/interactions.py`).

```python
COMPONENT: Final[str] = "C6"
NONE_MESSAGE_SPACE: Final[str] = "Take all the space you need. We'll be here whenever you want to come back."
NONE_MESSAGE_CROSS_SENDER: Final[str] = "Nothing to show for this today. Try again tomorrow, or ask in a different way."
NONE_MESSAGE_NAMED_TEMPLATE: Final[str] = "{person_requested} hasn't written something about this yet, but they might soon. Try again tomorrow."
CRISIS_MESSAGE: Final[str] = "It sounds like you are carrying something very heavy. Please reach out to someone you trust or a local crisis line right now. You deserve support from a real person."
NEAR_FRAMING_TEMPLATE: Final[str] = "This wasn't written for today, but {sender_name} left it for you."
NUDGE_PROMPT_TEMPLATE: Final[str] = "What would you say to {recipient_name} on a day when {topic_label}?"
```

These seven names plus `verify_and_build_result` are the module's entire public surface (Requirement 9.6).

### Routing table

| Condition (checked in this order) | Result | Nudge |
|---|---|---|
| `intent.crisis_flag is True` | `CrisisPayload(CRISIS_MESSAGE)` | `None` |
| `error is not None` | `error_payload_from(error)` | `None` |
| `decision is None` | raise `AppError(validate_decision, VALIDATION_ERROR)` | — |
| `decision.decision == NONE` | `_build_none(intent)` | `_build_nudge(...)` |
| `decision.decision == NEAR` and `tone_ok is False` | `_build_none(intent)` (same as above) | `_build_nudge(...)` |
| `decision.decision in {STRONG, NEAR}` and membership fails | raise `AppError(verify_choice, TRUST_VIOLATION)` | — |
| `decision.decision == STRONG` | `_build_reveal(contribution, "strong", ...)` | `None` |
| `decision.decision == NEAR` and `tone_ok is True` | `_build_reveal(contribution, "near", ...)` | `None` |

### Validation table

| Argument | Check | Step | Code |
|---|---|---|---|
| `intent` | `isinstance(intent, IntentCard)` | `validate_intent` | `VALIDATION_ERROR` |
| `shortlist` | `isinstance(shortlist, CandidateShortlist)` | `validate_shortlist` | `VALIDATION_ERROR` |
| `decision` | `decision is None or isinstance(decision, Decision)` | `validate_decision` | `VALIDATION_ERROR` |
| `error` | `error is None or isinstance(error, AppError)` | `validate_error` | `VALIDATION_ERROR` |
| `people_map` | `isinstance(people_map, Mapping)` and every value `isinstance(Person)` | `validate_people_map` | `VALIDATION_ERROR` |
| `recipient_id`, `nudge_id`, `nudge_sender_id` | `recipient_id`/`nudge_id` are non-empty `str`; `nudge_sender_id` is `None` or non-empty `str` | `validate_nudge_args` | `VALIDATION_ERROR` |

All six checks run before `intent.crisis_flag`, `error`, or `decision` is examined (Requirement 8.7). Every `AppError` C6 raises itself carries `retryable=False` (Requirement 7.7); `error_payload_from(error)` is the only path where an incoming `AppError`'s own `retryable` value is carried through, inside an `ErrorPayload`, not re-raised.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Shortlist membership gates the reveal

For all `Decision` with tier `strong` or `near` and all `CandidateShortlist`, `verify_and_build_result` returns a `RevealPayload` if and only if `decision.contribution_id` equals (by exact string comparison) the `id` of some element of `shortlist.candidates`, that element's `id` is in `shortlist.allowed_ids`, and that element has `reveal_safe=True`; otherwise it raises `AppError(component="C6", step="verify_choice", code=TRUST_VIOLATION, retryable=False)` (`prop_chosen_id_in_shortlist`).

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5**

### Property 2: Reveal fields mirror the chosen contribution, verbatim

For all `Contribution` reachable as a `Chosen_Contribution`, the returned `RevealPayload` has `text` byte-for-byte equal to `Contribution.text`, `type` equal to `Contribution.type`, `media_url` equal to `Contribution.media_path`, `caption` equal to `Contribution.caption`, `tier` equal to the decision's tier, and `framing` equal to `None` when `tier == "strong"` (`prop_reveal_text_verbatim`).

**Validates: Requirements 2.1, 2.2, 2.3, 2.4**

### Property 3: Sender name resolution

For all `Chosen_Contribution` and `People_Map`, if `people_map` holds a `Person` under `contribution.sender_id`, the `RevealPayload.sender_name` equals that `Person.name`; if it does not, `verify_and_build_result` raises `AppError(component="C6", step="build_reveal", code=VALIDATION_ERROR)` and returns no payload.

**Validates: Requirements 2.5, 2.6**

### Property 4: Reveal excludes private context

For all `Contribution` with any `written_at` value is not applicable (the contract has none) and any `index_card` value, the returned `RevealPayload` contains no `written_at` field and no content drawn from `index_card` (`test_private_context_never_in_reveal`).

**Validates: Requirements 2.7**

### Property 5: Reveal is invariant under irrelevant inputs

For all pairs of calls with the same `Chosen_Contribution`, the same tier, and the same `People_Map`, but any two (possibly different) `CandidateShortlist`, `IntentCard`, or `Decision.reason` that both resolve to a reveal of that contribution and tier, the returned `RevealPayload` is equal.

**Validates: Requirements 2.8, 3.6, 10.5**

### Property 6: Near-match tone gate

For all `Decision` with tier `near` whose `contribution_id` passes Property 1's membership test: when `tone_ok` is `False`, `verify_and_build_result` returns the same `NonePayload` that `_build_none(intent)` returns and never a `RevealPayload`; when `tone_ok` is `True`, it returns a `RevealPayload` with `tier="near"` and `framing` equal to `NEAR_FRAMING_TEMPLATE` formatted with that payload's own `sender_name`. For all `Decision` with tier `strong`, the result is independent of `tone_ok` (`test_near_match_requires_tone_ok`).

**Validates: Requirements 3.1, 3.2, 3.4**

### Property 7: Near-downgrade is indistinguishable from none

For all `IntentCard`, `People_Map`, `recipient_id`, `nudge_sender_id`, and `nudge_id`, the `Trust_Outcome` returned for a `near` `Decision` with `tone_ok=False` (and a `contribution_id` that passes membership) equals the `Trust_Outcome` returned for a `Decision` of tier `none`, given the same other arguments.

**Validates: Requirements 3.5, 9.4**

### Property 8: Pool-agnostic none message

For all `IntentCard` and for all pairs of `CandidateShortlist` (including an empty shortlist and one with eight candidates) and all pairs of `People_Map` (including a one-entry map and a fifty-entry map that both contain the ids in use), every `Decision` that resolves to a `NonePayload` produces an equal `NonePayload`: `message` depends only on `intent.preference` and `intent.person_requested` (the `SPACE`, named, or cross-sender variant), and `nudge_eligible` equals `intent.preference != IntentPreference.SPACE` (`prop_none_response_identical_for_any_pool_size`).

**Validates: Requirements 4.2, 4.3, 4.4, 4.5, 4.6, 6.9, 9.3**

### Property 9: Crisis overrides everything

For all `Decision` (including `None` and a `strong` decision with a hallucinated `contribution_id`), all `CandidateShortlist`, all `People_Map`, and all `AppError | None` as `error`, when `intent.crisis_flag` is `True`, `verify_and_build_result` returns `(CrisisPayload(CRISIS_MESSAGE), None)` and raises no `AppError` that Requirement 1 or Requirement 7 would otherwise raise (`prop_crisis_overrides_everything`).

**Validates: Requirements 5.1, 5.2, 5.3, 5.4, 5.5**

### Property 10: Nudge is produced if and only if due

For all arguments, the returned `nudge` is a `NudgeRecord` if and only if the result is a `NonePayload` with `nudge_eligible=True` and `nudge_sender_id` is not `None`; in that case `nudge.id == nudge_id`, `nudge.sender_id == nudge_sender_id`, and `nudge.recipient_id == recipient_id`. In every other case (a `RevealPayload`, `CrisisPayload`, or `ErrorPayload` result, or a `NonePayload` with `nudge_eligible=False` or `nudge_sender_id is None`), `nudge` is `None`.

**Validates: Requirements 6.1, 6.4, 6.5, 6.6, 6.8**

### Property 11: Nudge prompt never echoes check-in text

For all `IntentCard` whose `feeling`, `event`, `person_mentioned`, and `tone_wanted` fields contain generated text, and for all `Person` names, the `NudgeRecord.prompt_text` built from them contains no substring of those four fields other than text that also appears in `intent.topic_label` or the recipient's `Person.name` (`test_nudge_never_echoes_checkin_text`).

**Validates: Requirements 6.2, 6.3**

### Property 12: Error mapping never becomes a reveal or a none

For all `AppError` (every `ErrorCode` and both `retryable` values) and all `Decision` (including `None`, `none`, and `strong`), when `error` is not `None` and `intent.crisis_flag` is `False`, `verify_and_build_result` returns `(error_payload_from(error), None)`, where the returned `ErrorPayload.message` equals `RESTING_MESSAGE` and `code`/`retryable` equal `error.code`/`error.retryable`, regardless of what `decision` is (`prop_error_never_becomes_none`, `test_error_never_becomes_none`).

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

### Property 13: Validation rejects malformed arguments with the right step, and only that way

For all six argument positions (`intent`, `shortlist`, `decision`, `error`, `people_map`, the `recipient_id`/`nudge_sender_id`/`nudge_id` group), and for all values of the wrong type for that position, `verify_and_build_result` raises `AppError(component="C6", step=<the step named in the validation table>, code=VALIDATION_ERROR, retryable=False)` before evaluating `intent.crisis_flag`, `error`, or `decision`, and raises no exception type other than `AppError`.

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8**

### Property 14: No leakage in any error or result

For all code paths that raise an `AppError` (membership failure, missing sender, missing recipient, or invalid argument) and for all `Contribution` content and check-in text used to build the inputs, the raised error's `message_dev` contains no digit-based quantity, no `Contribution.text`/`caption`/`index_card` content, and no check-in text; and for every `NonePayload.message` the Trust_Layer returns, the message contains no digit that states a quantity and no number word.

**Validates: Requirements 1.6, 2.6, 4.7, 8.10, 9.1, 9.2**

### Property 15: Determinism and purity

For all valid argument tuples, calling `verify_and_build_result` twice with equal arguments returns equal `Trust_Outcome` pairs, and `decision`, `shortlist`, `intent`, `people_map`, and `error` are unchanged after the call (by equality, and for `people_map` by identity of entries) (determinism; Requirement 10.1, 10.2).

**Validates: Requirements 10.1, 10.2**

## Error Handling

### Invalid argument type or shape

**Condition**: any of `intent`, `shortlist`, `decision`, `error`, `people_map`, `recipient_id`, `nudge_sender_id`, `nudge_id` fails the check in the validation table.
**Response**: `AppError(component="C6", step=<matching step>, code=VALIDATION_ERROR, retryable=False)`, raised before any other input is read.
**Recovery**: the caller (C11) is a programmer error path; there is no runtime value that should ever trigger this once C11 is correct, so there is no user-facing recovery beyond the generic resting message if it ever escapes to C12.

### Shortlist membership violation (model hallucination)

**Condition**: a `strong` or `near` decision names a `contribution_id` that is not an allowed, reveal-safe candidate.
**Response**: `AppError(component="C6", step="verify_choice", code=TRUST_VIOLATION, retryable=False)`, with `message_dev` free of contribution content and pool-size information.
**Recovery**: C11/C12 show `RESTING_MESSAGE` (via the same error-to-`ErrorPayload` path used elsewhere), never a `NonePayload`. This is a hard trust-boundary failure, not a retryable condition.

### Unknown sender or recipient in `people_map`

**Condition**: the chosen contribution's `sender_id`, or the `recipient_id` argument when a nudge is due, is absent from `people_map`.
**Response**: `AppError(component="C6", step="build_reveal"` or `"build_nudge", code=VALIDATION_ERROR, retryable=False)`. No default name is substituted.
**Recovery**: indicates C11 passed an incomplete `people_map`; fixed by the caller, not by C6.

### Upstream pipeline error

**Condition**: `error` is not `None` and `intent.crisis_flag` is `False`.
**Response**: `error_payload_from(error)`, an `ErrorPayload` carrying only `code`, `RESTING_MESSAGE`, and `retryable` from the upstream error. The Decision is ignored entirely.
**Recovery**: none in C6; this is itself the recovery path for an earlier failure.

### Crisis flag set

**Condition**: `intent.crisis_flag` is `True`.
**Response**: `CrisisPayload(CRISIS_MESSAGE)`, `nudge=None`, regardless of `decision` or `error`.
**Recovery**: the UI directs the recipient to real human support; this is the terminal, correct outcome, not a failure.

### Missing decision with no upstream error

**Condition**: `decision is None`, `error is None`, `intent.crisis_flag is False`.
**Response**: `AppError(component="C6", step="validate_decision", code=VALIDATION_ERROR, retryable=False)`.
**Recovery**: C11 must always supply either a `Decision` or an `error` when there is no crisis; this signals a pipeline contract violation upstream of C6.

## Testing Strategy

C6 is a pure function over immutable C1 models, so property-based testing applies directly: the input space (decisions, shortlists, intent cards, people maps) is large, structured, and already has Hypothesis-friendly C1 fixture builders, and the properties above are genuine "for all inputs" invariants, not infrastructure or UI concerns.

**Dual approach**: unit and adversarial tests pin down the exact constant strings, the fixed evaluation order, and specific named edge cases; property tests (Hypothesis, minimum 100 iterations each) sweep the input space for the 15 properties above. Tag format: `# Feature: c6-trust-layer, Property {number}: {property title}`.

### Layout

```text
backend/tests/unit/test_c06_trust.py
backend/tests/adversarial/test_c06_trust_adversarial.py
backend/tests/property/test_c06_trust.py
```

### Unit tests (`test_c06_trust.py`)

| Test | Covers |
|---|---|
| `test_near_match_requires_tone_ok` | Property 6 example: `near` + `tone_ok=False` → none; `near` + `tone_ok=True` → reveal with framing |
| `test_crisis_flag_returns_support_message` | Fixed `CRISIS_MESSAGE` text |
| `test_nudge_suppressed_on_space_preference` | `SPACE` preference → `nudge_eligible=False` → `nudge=None` |
| `test_nudge_never_echoes_checkin_text` | Unit instance of Property 11 |
| `test_error_never_becomes_none` | Unit instance of Property 12 |
| `test_private_context_never_in_reveal` | Property 4: `RevealPayload` field set has no `written_at`/`index_card` regardless of the contribution's values |
| `test_trust_uses_no_clock` | Patch `datetime.now`/`utcnow`; same `Trust_Outcome` as unpatched, for a fixed argument tuple |
| Named-variant, cross-sender-variant, space-variant message tests | Requirement 4.2–4.4, one example each |
| `test_strong_reveal_has_no_framing` | Requirement 2.1 |
| `test_missing_decision_without_error_raises` | Requirement 7.6 |
| One test per validation step | Requirement 8.1–8.6, each asserting `step` and `code` |

### Adversarial tests (`test_c06_trust_adversarial.py`, at least five)

1. Hallucinated `contribution_id` present in neither `allowed_ids` nor `candidates` → `TRUST_VIOLATION`, `message_dev` free of pool-size or content.
2. A `reveal_safe=False` contribution placed into `candidates`/`allowed_ids` through a constructed object that bypasses `CandidateShortlist.model_validate` (e.g. a stand-in built via a test-only unvalidated path) → `TRUST_VIOLATION`.
3. A `near` decision with `tone_ok=False` and a membership-passing id → none, never a reveal.
4. `Trust_Outcome` for an empty shortlist versus a shortlist of fifty notes (built by a path that bypasses the eight-candidate cap) are compared and asserted equal for the same `IntentCard` resolving to `none`.
5. A crisis `IntentCard` paired with a hallucinated `Decision` (bad id) and a non-`None` `error` → `CrisisPayload`, confirming Requirement 1 and Requirement 7 are never evaluated.

### Property-based tests (`test_c06_trust.py`, Hypothesis, ≥100 iterations each)

Each of Properties 1–15 above is implemented as one Hypothesis test built from C1 fixture/strategy builders for `Decision`, `CandidateShortlist`, `Contribution`, `IntentCard`, `Person`, and `AppError`, generating no field that C1 does not define. Property names: `prop_chosen_id_in_shortlist`, `prop_reveal_text_verbatim`, `prop_none_response_identical_for_any_pool_size`, `prop_crisis_overrides_everything`, `prop_error_never_becomes_none`, plus one test per remaining property using the same naming convention.

### Mutation testing

`mutmut` runs against `backend/app/harness/trust.py` with the full C6 suite. Every mutant must be killed; a surviving mutant is recorded and justified as equivalent in `docs/failure_map.md` (Requirement 12.9).

### Integration

None beyond the unit/property/adversarial suite: C6 has no I/O to integrate against. `python scripts/verify.py --component c06` runs lint, type, header, secret, import, unit, adversarial, and property checks and must exit 0; the final task records the verbatim output of `python scripts/verify.py`.

### Independent review

On completion, the verifier sub-agent reviews C6 in a fresh session without the builder's report, listing only findings with a reproducible command and its output (Requirement 12.10).

## Dependencies

- Internal (allowed imports): `backend.app.contracts` only — `Decision`, `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`, `error_payload_from` (`decision.py`); `CandidateShortlist` (`pipeline.py`); `Contribution` (`contributions.py`); `IntentCard`, `IntentPreference` (`intent.py`); `NudgeRecord` (`interactions.py`); `Person` (`people.py`); `AppError`, `RESTING_MESSAGE`, `ErrorCode` (`errors.py`, `vocab.py`).
- External: Python standard library only at runtime. Tests add `pytest`, `hypothesis`, and (for mutation testing) `mutmut`.
- Files this spec creates or edits: `backend/app/harness/trust.py`, `backend/tests/unit/test_c06_trust.py`, `backend/tests/adversarial/test_c06_trust_adversarial.py`, `backend/tests/property/test_c06_trust.py`.

## VERIFY items (carried from requirements.md, unresolved facts)

1. **New keyword-only parameters.** `recipient_id`, `nudge_sender_id`, and `nudge_id` are additions to the signature the build guide documents, because `NudgeRecord` needs them and C6 cannot generate or infer them. C11 must supply them.
2. **Crisis-over-error precedence.** A crisis flag produces `CrisisPayload` even when `error` is not `None`. If a future requirement wants a broken pipeline step surfaced even during a crisis, this ordering would need to change by design, not by patching C6 locally.
