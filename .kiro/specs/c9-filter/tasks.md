# Implementation Plan: C9 Filter

## Overview

Implement `backend/app/harness/filter.py` and its three test files only. Follow C2's structure. Stop and ask if a fact about a contract or tool is missing.

## Tasks

- [ ] 1. Write the unit tests
  - Create `backend/tests/unit/test_c09_filter.py` with the required file header
  - Cover: empty list, 25 notes capped at 8, widening below 5 Tier_1 notes, widening on preference `none`, no widening at 5 or more Tier_1 notes, `test_filter_respects_avoid_when`, tie break by input order, profile table covers every `IntentPreference`
  - Build models from C1 fixture builders
  - _Requirements: 1.2, 3.4, 4.1, 4.2, 4.3, 5.1, 6.1, 10.1, 10.3, 10.4, 10.8_

- [ ] 2. Write the adversarial tests
  - Create `backend/tests/adversarial/test_c09_filter_adversarial.py` with the required file header
  - Cover: index card `reveal_safe=False` during widening, `wants_space` note under `space` during widening, crisis intent, duplicate ids, enum names inside free-text fields
  - Assert every error is `AppError` with component `C9` and the specified step and code
  - _Requirements: 3.2, 5.2, 5.3, 7.1 to 7.5, 10.5_

- [ ] 3. Write the property tests
  - Create `backend/tests/property/test_c09_filter.py` with the required file header and Hypothesis strategies that produce valid C1 models
  - [ ] 3.1 Write `prop_filter_never_exceeds_cap`
    - **Property 1: Cap**
    - **Validates: Requirements 1.1, 1.3**
  - [ ] 3.2 Write `prop_filter_subset_of_eligible`
    - **Property 2: Subset of input**
    - **Validates: Requirements 1.4, 2.1, 2.2**
  - [ ] 3.3 Write `prop_filter_wants_space_safety`
    - **Property 3: Space safety**
    - **Validates: Requirements 5.2, 5.4**
  - [ ] 3.4 Write `prop_filter_respects_avoid_when`
    - **Property 4: avoid_when respected**
    - **Validates: Requirements 5.1, 5.3, 5.5**
  - [ ] 3.5 Write the reference-model and determinism property
    - **Property 5: Model equivalence and determinism**
    - **Validates: Requirements 3.1, 3.4, 3.6, 3.8, 4.1 to 4.4**
  - [ ] 3.6 Write the irrelevant-pool-changes property
    - **Property 6: Irrelevant pool changes**
    - **Validates: Requirement 8.4**
  - [ ] 3.7 Write the typed-error property
    - **Property 7: Invalid input is typed**
    - **Validates: Requirement 7**

- [ ] 4. Implement `backend/app/harness/filter.py`
  - Add the module header (`Purpose`, `Input`, `Output`, `Called by`, `Calls`, `If it breaks check`), `COMPONENT`, `MIN_CANDIDATES`, the `_PROFILES` table, and `build_shortlist` with an `IN/OUT/FAILS-WITH` docstring
  - Validate arguments first, then apply hard exclusions, score, tier, widen, cap, and build the `CandidateShortlist`
  - Import only the standard library and `backend.app.contracts`; no clock, env, IO, logging, or model call
  - Expose no public name other than `build_shortlist`, `COMPONENT`, and `MIN_CANDIDATES`
  - _Requirements: 1 to 9_

- [ ] 5. Checkpoint: component check
  - Run `python scripts/verify.py --component c09` and fix failures at the root cause, without editing tests to fit the code
  - Ask the user if a test and a requirement disagree

- [ ] 6. Run the full verification and report
  - Run `python scripts/verify.py`
  - Paste its complete output verbatim in the completion report (max 15 lines of reporting plus the verbatim output): files created, assumptions, anything not done, and any `VERIFY` items
  - _Requirements: 11.1, 11.2, 11.3_

## Notes

- Tests are written before the implementation. Do not modify a test to make the implementation pass.
- Only `backend/app/harness/filter.py` and the three C9 test files may be created or edited.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1", "2", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6", "3.7"] },
    { "id": 1, "tasks": ["4"] },
    { "id": 2, "tasks": ["5"] },
    { "id": 3, "tasks": ["6"] }
  ]
}
```
