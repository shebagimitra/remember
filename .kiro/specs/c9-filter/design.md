# Design Document: C9 Filter

## Overview

C9 is a pure ranker in `backend/app/harness/filter.py`. Its one public function, `build_shortlist(contributions, intent) -> CandidateShortlist`, validates its arguments, scores each eligible contribution against the intent through controlled enums, and returns at most 8 candidates. It mirrors the golden component C2 (`backend/app/harness/eligibility.py`): module header docstring, `IN/OUT/FAILS-WITH` docstring, `COMPONENT: Final[str] = "C9"`, validation before any ranking, `AppError` for each rejection, and no bare `except`.

C9 reads no clock, environment variable, file, database, or model, and no free-text field. It enforces product hard rules 2, 4, and 6 and the harness rule to route only on `vocab.py` enums. Consumers: C11 (calls it after C2 and C8) and C10 (reads the shortlist). Tier: LIGHT. Rigor: STANDARD.

`CandidateShortlist` is never reachable from an API model, so its size may vary with the pool. C9 adds no count, score, or reason field and logs nothing.

### Design decisions

| Decision | Choice | Alternative rejected | Reason |
|---|---|---|---|
| Intent to enums | Fixed `_PROFILES` table from `IntentPreference` to target jobs and situations, plus `tone_wanted` vs `IndexCard.tone` | Matching `feeling` or `topic_label` text | `IntentCard` has no situation enums, and the harness rules forbid routing on free text |
| Score | `2*|suits ∩ S| + 2*|jobs ∩ J| + |tone ∩ tone_wanted|` | Learned or weighted scores | Small, readable, testable against a reference model |
| Tie break | Input position | Sort by id or recency | Deterministic with no content read, and there is no `written_at` |
| avoid_when relaxation | `avoid_when` is evaluated against the preference's target situations, which are empty for `none`. Widening never relaxes a conflict for a specific preference | Letting widening add conflicting notes when few match | The product rule is that the wrong words must not arrive. Widening adds only zero-score, non-conflicting notes |
| Space safety | Under `space`, `wants_space` in `avoid_when` is a hard exclusion in every tier | Treating it as an ordinary conflict | It is already a conflict through the profile, and the separate hard rule keeps it in force if the profile table changes |
| Index card `reveal_safe=False` | Hard exclusion in every tier | Trusting `Contribution.reveal_safe` only | C2 checks only the contribution flag, and private index-card flags must stay private |
| Unsafe or duplicate input | `AppError` (`TRUST_VIOLATION` for `reveal_safe=False`, `VALIDATION_ERROR` for duplicates) | Silently dropping | `CandidateShortlist` rejects both, and a silent drop would hide a C2 fault |
| Crisis flag | `AppError` at `validate_intent` | Returning an empty shortlist | C11 short-circuits crisis before C9, so reaching C9 is a programming error and must fail loudly |
| Widening depth | Fill with Tier_2 up to the cap in both widening cases | Fill only to 5 | A single rule is easier to test, and C10 reads full text of the candidates anyway |

### Intent_Profile

| Preference | Target_Jobs | Target_Situations |
|---|---|---|
| `comfort` | comfort, reassurance, unconditional_love, thinking_of_you, encouragement | hard_day, loneliness, heartbreak, self_doubt, after_embarrassment |
| `reconcile` | reconciliation, patience, shared_memory, unconditional_love | wants_to_reconcile, anger_at_sender |
| `space` | space_respect, patience, unconditional_love | wants_space |
| `celebrate` | celebration, pride, admiration, recognition, gratitude | after_success, light_mood |
| `distraction` | humor, shared_memory | dull_day, light_mood |
| `none` | empty | empty |

The table is a module-level constant built from `Mapping[IntentPreference, _Profile]`, with a test that it has an entry for every `IntentPreference` member.

## Architecture

```mermaid
graph TD
    C11[C11 Orchestrator] -->|eligible list, IntentCard| BS[build_shortlist]
    BS --> V[validate: list, elements, ids unique, reveal_safe, intent, crisis_flag]
    V -->|fail| ERR[AppError C9 validate_*]
    V --> HX[hard exclusions]
    HX --> SC[score and conflict per contribution]
    SC --> T1[Tier_1: score>0, no conflict, sorted]
    SC --> T2[Tier_2: score=0, no conflict, input order]
    T1 --> W{len T1 < 5 or preference none?}
    W -->|no| OUT[CandidateShortlist: T1 up to 8]
    W -->|yes| FILL[T1 then T2 up to 8]
    FILL --> OUT
    OUT --> C10[C10 Fit and Decision]
```

Algorithm, in order:

1. `validate_contributions`: `contributions` is a `list`; every element is a `Contribution`; ids are unique; every `reveal_safe` is `True`.
2. `validate_intent`: `intent` is an `IntentCard`; `crisis_flag` is `False`.
3. For each contribution in input order, skip it when it is a Hard_Exclusion. Otherwise compute its Score and conflict flag from `_PROFILES[intent.preference]`.
4. Tier_1 is the non-conflicting contributions with Score above 0, stable-sorted by Score descending. Tier_2 is the non-conflicting contributions with Score 0, in input order.
5. If `len(tier_1) < MIN_CANDIDATES` or `intent.preference is IntentPreference.NONE`, the pool is `tier_1 + tier_2`. Otherwise it is `tier_1`.
6. Build `CandidateShortlist(candidates=pool[:MAX_CANDIDATES], allowed_ids=frozenset(ids))`.

## Components and Interfaces

```python
COMPONENT: Final[str] = "C9"
MIN_CANDIDATES: Final[int] = 5

def build_shortlist(contributions: list[Contribution], intent: IntentCard) -> CandidateShortlist: ...
```

Private helpers (not exported): `_validate_contributions`, `_validate_intent`, `_is_hard_excluded`, `_score`, `_conflicts`. The module imports `collections.abc`, `typing`, and `backend.app.contracts` (`contributions`, `errors`, `intent`, `pipeline`, `vocab`).

FAILS-WITH, all `AppError` with component `C9`, `retryable=False`:

| Step | Code | Condition |
|---|---|---|
| `validate_contributions` | `VALIDATION_ERROR` | not a list, non-Contribution element, or duplicate id |
| `validate_contributions` | `TRUST_VIOLATION` | an element with `reveal_safe=False` |
| `validate_intent` | `VALIDATION_ERROR` | not an `IntentCard`, or `crisis_flag` is `True` |

`message_dev` text names the argument index or type only. It never includes ids, text, or counts.

## Data Models

C9 defines no model. It consumes `Contribution`, `IndexCard`, `IntentCard` and returns `CandidateShortlist` (C1). `extra="forbid"` is inherited from `ContractModel`.

## Correctness Properties

*A property is a statement that must hold for all valid inputs. Each property below is checked by a Hypothesis test.*

### Property 1: Cap
For any eligible list and intent, `len(result.candidates) <= 8`. Test: `prop_filter_never_exceeds_cap`. **Validates: Requirements 1.1, 1.2, 1.3**

### Property 2: Subset of input
For any eligible list and intent, every candidate is an object from the input list, and `allowed_ids` equals the candidate id set. Test: `prop_filter_subset_of_eligible`. **Validates: Requirements 1.4, 2.1, 2.2, 2.3**

### Property 3: Space safety
For any eligible list and an intent with preference `space`, no candidate has `wants_space` in its index card `avoid_when`. Test: `prop_filter_wants_space_safety`. **Validates: Requirements 5.2, 5.4**

### Property 4: avoid_when respected
For any eligible list and intent, no candidate has an `avoid_when` member in the target situations of the preference, and no candidate has an index card with `reveal_safe=False`. Test: `prop_filter_respects_avoid_when`. **Validates: Requirements 5.1, 5.3, 5.5**

### Property 5: Model equivalence and determinism
For any eligible list and intent, the result equals the output of a simple reference implementation, and two calls return equal results. **Validates: Requirements 3.1, 3.4, 3.6, 3.8, 4.1, 4.2, 4.3, 4.4**

### Property 6: Irrelevant pool changes
Adding hard-excluded or conflicting contributions to an eligible list leaves the result unchanged. **Validates: Requirements 8.4**

### Property 7: Invalid input is typed
For any invalid argument (non-list, bad element, duplicate id, unsafe contribution, non-intent, crisis intent), the only exception raised is `AppError` with component `C9` and the specified step. **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.7**

## Error Handling

All rejections raise `AppError` before any scoring. There is no fallback shortlist, no default intent, and no catch of `ValidationError` from `CandidateShortlist`: a failure there would indicate a C9 bug and must surface.

## Testing Strategy

- Unit (`backend/tests/unit/test_c09_filter.py`): empty list, 25 notes capped at 8, widening below the floor, widening on `none`, no widening at 5 or more Tier_1 notes, `test_filter_respects_avoid_when`, tone tie-break, input-order tie-break, profile table covers every `IntentPreference`, header and public-name checks.
- Adversarial (`backend/tests/adversarial/test_c09_filter_adversarial.py`): index card `reveal_safe=False` during widening, `wants_space` note under `space` during widening, crisis intent, duplicate ids, enum names inside `text`, `summary`, and `topic_label` that must not change the result.
- Property (`backend/tests/property/test_c09_filter.py`): Properties 1 to 7 with strategies that build valid C1 models.
- Mutation testing is not required at STANDARD rigor.

Tooling check: `python scripts/verify.py --component c09`, then `python scripts/verify.py`.
