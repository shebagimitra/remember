# Requirements Document

## Introduction

C9 (Filter) is a pure, deterministic ranker in `backend/app/harness/filter.py`. Given the eligible contributions produced by C2 and the `IntentCard` produced by C8 or a chip preset, it ranks the contributions by comparing the controlled enums of each `IndexCard` with the enums implied by the intent, and returns a `CandidateShortlist` of at most 8 contributions for the fit step (C10). It performs no I/O, no model calls, and no clock reads, and it never reads free text (`summary`, `text`, `caption`, `media_text`, `feeling`, `topic_label`). Tier: LIGHT. Rigor: STANDARD.

C9 follows the structure of the golden component C2: module header, `IN/OUT/FAILS-WITH` docstring, `COMPONENT` constant, input validation before any ranking, `AppError` with component and step, and the unit, adversarial, and property test layout. The requirements derive from `docs/build_guide.md` section C9, `docs/blueprint.md` sections 7.1, 7.9, and 12.8, and the product hard rules on controlled vocabularies, zero count or existence leakage, private context, and loud typed errors. The input and output types are the existing C1 contracts `Contribution`, `IndexCard` (`backend/app/contracts/contributions.py`), `IntentCard` (`backend/app/contracts/intent.py`), `CandidateShortlist` and `MAX_CANDIDATES` (`backend/app/contracts/pipeline.py`), and `AppError` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- `IntentCard` carries no situation or emotional-job enums. C9 derives them from `IntentCard.preference` through a fixed in-code table (Intent_Profile), and also compares `IntentCard.tone_wanted` with `IndexCard.tone`.
- The score of a contribution is `2 * |suits ∩ Target_Situations| + 2 * |emotional_jobs ∩ Target_Jobs| + |tone ∩ tone_wanted|`. A contribution without an `index_card` scores 0.
- A contribution is a Conflicting_Contribution when its `avoid_when` intersects Target_Situations. `IntentPreference.NONE` has empty Target_Situations, so it is the ambiguous intent and no contribution conflicts under it.
- Tier 1 holds scored, non-conflicting contributions (score above 0). Tier 2 holds zero-score, non-conflicting contributions. Widening appends Tier 2 after Tier 1 and applies when Tier 1 has fewer than 5 members or the intent is ambiguous.
- Hard exclusions apply in every tier, including widening: an `index_card` with `reveal_safe` equal to `False`, and, when the preference is `space`, an `index_card` whose `avoid_when` contains `wants_space`.
- Ties break by position in the input list, so the result is deterministic without sorting by id or content.

## Glossary

- **Filter**: the function `build_shortlist(contributions, intent)` in `backend/app/harness/filter.py`.
- **Contribution**: the frozen C1 model `Contribution`.
- **Index_Card**: the frozen C1 model `IndexCard` held in `Contribution.index_card`, with enum lists `emotional_jobs`, `suits`, `avoid_when`, and `tone`.
- **Intent_Card**: the frozen C1 model `IntentCard`, read only through `preference`, `tone_wanted`, and `crisis_flag`.
- **Eligible_List**: the `list[Contribution]` argument, already gated by C2.
- **Candidate_Shortlist**: the frozen C1 model `CandidateShortlist` with `candidates` and `allowed_ids`.
- **Candidate_Cap**: the constant `MAX_CANDIDATES`, equal to 8, imported from `backend.app.contracts.pipeline`.
- **Widening_Floor**: the constant `MIN_CANDIDATES`, equal to 5, defined in `filter.py`.
- **Intent_Profile**: the fixed in-code table mapping each `IntentPreference` to Target_Jobs and Target_Situations.
- **Target_Jobs**: the set of `EmotionalJob` members the Intent_Profile assigns to a preference.
- **Target_Situations**: the set of `Situation` members the Intent_Profile assigns to a preference. Empty for `IntentPreference.NONE`.
- **Score**: the integer defined in the Introduction.
- **Conflicting_Contribution**: a Contribution whose Index_Card `avoid_when` intersects Target_Situations.
- **Hard_Exclusion**: the exclusion of a Contribution whose Index_Card has `reveal_safe` equal to `False`, or, WHILE the preference is `space`, whose Index_Card `avoid_when` contains `Situation.WANTS_SPACE`.
- **Tier_1**: non-excluded, non-conflicting Contributions with Score above 0, ordered by Score descending then input position.
- **Tier_2**: non-excluded, non-conflicting Contributions with Score equal to 0, in input order.
- **Widening**: appending Tier_2 members after Tier_1 members, in order, until the Candidate_Cap is reached or Tier_2 is exhausted.
- **Ambiguous_Intent**: an Intent_Card whose preference is `IntentPreference.NONE`.
- **App_Error**: the C1 exception `AppError`.
- **Component_Id**: the string `"C9"`, used as the `component` of every App_Error raised by the Filter.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.
- **Pool_Size_Information**: any value, field, message, log entry, or observable behavior that reveals how many Contributions were supplied or whether any exist, beyond the Candidate_Shortlist itself.

## Requirements

### Requirement 1: Shortlist cap

**User Story:** As the fit step (C10), I want a shortlist of bounded size, so that the model call reads a small, fixed-cost set of notes.

#### Acceptance Criteria

1. THE Filter SHALL return a Candidate_Shortlist whose `candidates` list holds no more than the Candidate_Cap Contributions.
2. WHEN the Eligible_List holds more than 20 Contributions, THE Filter SHALL return a Candidate_Shortlist whose `candidates` list holds no more than the Candidate_Cap Contributions.
3. FOR ALL Eligible_Lists and Intent_Cards, THE Filter SHALL return a Candidate_Shortlist with no more than the Candidate_Cap candidates (property `prop_filter_never_exceeds_cap`).
4. THE Filter SHALL return a Candidate_Shortlist whose `allowed_ids` equals the set of the `id` values of its `candidates`.

### Requirement 2: Subset of the eligible list

**User Story:** As the trust layer (C6), I want the shortlist to contain only notes that eligibility approved, so that no ineligible note can be revealed.

#### Acceptance Criteria

1. THE Filter SHALL return only Contributions that are the same objects, unchanged, as members of the Eligible_List.
2. FOR ALL Eligible_Lists and Intent_Cards, THE Filter SHALL return a Candidate_Shortlist in which every candidate is a member of the Eligible_List (property `prop_filter_subset_of_eligible`).
3. THE Filter SHALL leave the Eligible_List and every Contribution in it unmodified.
4. THE Filter SHALL return Candidates in a fixed order: Tier_1 members first, then Tier_2 members appended by Widening, as defined in Requirements 3 and 4.

### Requirement 3: Enum-based ranking

**User Story:** As the pipeline, I want notes ranked by how well their controlled tags match the recipient's intent, so that the best candidates reach the fit step.

#### Acceptance Criteria

1. THE Filter SHALL compute the Score of each Contribution from `Index_Card.suits`, `Index_Card.emotional_jobs`, and `Index_Card.tone` compared with the Intent_Profile for `Intent_Card.preference` and with `Intent_Card.tone_wanted`, using the formula in the Introduction.
2. THE Filter SHALL read no free-text field of any Contribution or Intent_Card, including `text`, `caption`, `summary`, `media_text`, `feeling`, and `topic_label`.
3. THE Filter SHALL assign a Score of 0 to a Contribution whose `index_card` is `None`.
4. THE Filter SHALL order Tier_1 by Score descending and, for equal Scores, by position in the Eligible_List ascending.
5. THE Filter SHALL define the Intent_Profile with an entry for every member of `IntentPreference`.
6. WHEN the same arguments are supplied twice, THE Filter SHALL return equal Candidate_Shortlists (determinism).
7. WHEN a Tier_1 Contribution has a higher Score than another Tier_1 Contribution, THE Filter SHALL place the higher-Score Contribution earlier in `candidates`, unless the Candidate_Cap removed the lower-Score Contribution.
8. IF more than the Candidate_Cap Contributions belong to Tier_1, THEN THE Filter SHALL keep the first Candidate_Cap Contributions of the Tier_1 order.

### Requirement 4: Widening

**User Story:** As a recipient whose words are vague or match few notes, I want the shortlist widened, so that a fitting note is not missed because of narrow tags.

#### Acceptance Criteria

1. WHEN Tier_1 holds fewer than the Widening_Floor Contributions, THE Filter SHALL apply Widening.
2. WHEN the Intent_Card is an Ambiguous_Intent, THE Filter SHALL apply Widening.
3. WHEN Tier_1 holds at least the Widening_Floor Contributions and the Intent_Card is not an Ambiguous_Intent, THE Filter SHALL return the Tier_1 Contributions only.
4. WHEN the Eligible_List holds no Contribution with a positive Score, THE Filter SHALL apply Widening so that the shortlist contains up to the Candidate_Cap non-excluded, non-conflicting Contributions in input order.
5. THE Filter SHALL exclude every Hard_Exclusion Contribution from Widening.
6. WHEN Widening applies, THE Filter SHALL exclude every Conflicting_Contribution unless the intent is an Ambiguous_Intent, in which case no Contribution is conflicting by definition.

### Requirement 5: avoid_when and space safety

**User Story:** As a recipient who wants space or is angry at a sender, I want notes that the sender marked unsuitable for my situation kept out, so that the wrong words never arrive.

#### Acceptance Criteria

1. WHEN the Index_Card of a Contribution has an `avoid_when` member that belongs to Target_Situations, THE Filter SHALL exclude that Contribution from the shortlist (test `test_filter_respects_avoid_when`).
2. WHILE the Intent_Card preference is `IntentPreference.SPACE`, THE Filter SHALL exclude every Contribution whose Index_Card `avoid_when` contains `Situation.WANTS_SPACE`, including during Widening.
3. THE Filter SHALL exclude every Contribution whose Index_Card has `reveal_safe` equal to `False`, including during Widening.
4. FOR ALL Eligible_Lists and Intent_Cards with preference `IntentPreference.SPACE`, THE Filter SHALL return a Candidate_Shortlist with no candidate whose Index_Card `avoid_when` contains `Situation.WANTS_SPACE` (property `prop_filter_wants_space_safety`).
5. FOR ALL Eligible_Lists and Intent_Cards, THE Filter SHALL return a Candidate_Shortlist with no candidate whose Index_Card `avoid_when` intersects Target_Situations (property `prop_filter_respects_avoid_when`).
6. THE Filter SHALL include a Contribution with a `None` `index_card` only through Widening.

### Requirement 6: Empty pool

**User Story:** As the pipeline orchestrator (C11), I want an empty input to produce an empty shortlist, so that a recipient with no eligible notes is handled like any other miss.

#### Acceptance Criteria

1. WHEN the Eligible_List is empty and the Intent_Card is valid, THE Filter SHALL return a Candidate_Shortlist with empty `candidates` and empty `allowed_ids`.
2. WHEN the Eligible_List is non-empty and every Contribution is a Hard_Exclusion or a Conflicting_Contribution, THE Filter SHALL return a Candidate_Shortlist with empty `candidates` and SHALL NOT raise an error.
3. THE Filter SHALL return the same type and the same field set for an empty result as for a non-empty result.
4. IF the Eligible_List is empty and the Intent_Card is not an Intent_Card instance, THEN THE Filter SHALL raise the App_Error defined in Requirement 7, criterion 2.

### Requirement 7: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail loudly with a typed error that names the component and step, so that a fault is located quickly and never becomes a silent empty shortlist.

#### Acceptance Criteria

1. IF the `contributions` argument is not a `list`, or an element of it is not a Contribution instance, THEN THE Filter SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_contributions`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF the `intent` argument is not an Intent_Card instance, THEN THE Filter SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_intent`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
3. IF the `crisis_flag` of the Intent_Card is `True`, THEN THE Filter SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_intent`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF two Contributions in the Eligible_List have the same `id`, THEN THE Filter SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_contributions`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF a Contribution in the Eligible_List has `reveal_safe` equal to `False`, THEN THE Filter SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_contributions`, and `code` equal to `ErrorCode.TRUST_VIOLATION`.
6. WHEN the Filter detects invalid input, THE Filter SHALL raise the App_Error before it scores any Contribution.
7. THE Filter SHALL raise no exception type other than App_Error for any argument values it rejects.
8. THE Filter SHALL contain no bare `except`, no swallowed exception, and no default or fallback value that replaces an invalid argument.

### Requirement 8: No count or existence leakage

**User Story:** As a recipient, I want nothing about the filter step to reveal how many notes exist or whether any exist, so that I cannot learn what was left for me before it is revealed.

#### Acceptance Criteria

1. THE Filter SHALL return only the Candidate_Shortlist and SHALL return no count, total, pool size, rejected list, per-tier tally, score, or exclusion reason.
2. THE Filter SHALL emit no log entry, print output, or warning that contains Pool_Size_Information or the content of a Contribution.
3. THE `message_dev` of every App_Error raised by the Filter SHALL contain no Pool_Size_Information and no Contribution `text`, `caption`, or `index_card` content.
4. WHEN two Eligible_Lists differ only by additional Contributions that are Hard_Exclusion or Conflicting_Contributions, THE Filter SHALL return equal Candidate_Shortlists.
5. THE Filter SHALL return a Candidate_Shortlist that contains no field beyond those defined by the C1 contract.
6. THE `filter.py` module SHALL expose no public name other than `build_shortlist` and the constants `COMPONENT` and `MIN_CANDIDATES`.

### Requirement 9: Purity, no clock, and module constraints

**User Story:** As the author of components C10 to C14, I want C9 to follow every project convention, so that it can be reused and verified like C2.

#### Acceptance Criteria

1. THE `filter.py` module SHALL begin with the module header docstring required by the File_Header_Checker, with the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. THE Filter SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code that it raises.
3. THE `filter.py` module SHALL import only the Python standard library and the `backend.app.contracts` package.
4. THE `filter.py` module SHALL contain no read of an environment variable, no call to a system clock function, no file, database, or network access, and no model call.
5. THE Filter SHALL accept no `now` parameter, because C9 compares enums only.
6. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/filter.py`.
7. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/filter.py` or for any test file added for C9.
8. THE Filter SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return type.
9. THE implementation of C9 SHALL touch only `backend/app/harness/filter.py` and the C9 test files.

### Requirement 10: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C9 test suite SHALL use the layout `backend/tests/unit/test_c09_filter.py`, `backend/tests/adversarial/test_c09_filter_adversarial.py`, and `backend/tests/property/test_c09_filter.py`.
2. THE C9 test suite SHALL contain Hypothesis property tests named `prop_filter_never_exceeds_cap`, `prop_filter_subset_of_eligible`, `prop_filter_wants_space_safety`, and `prop_filter_respects_avoid_when`.
3. THE C9 test suite SHALL contain a unit test named `test_filter_respects_avoid_when` that satisfies Requirement 5, criterion 1.
4. THE C9 test suite SHALL contain unit tests for the empty list (Requirement 6, criterion 1), for more than 20 Contributions capped at 8 (Requirement 1, criterion 2), for Widening when Tier_1 is below the Widening_Floor and for the Ambiguous_Intent (Requirement 4, criteria 1 and 2), and for an `avoid_when` conflict (Requirement 5, criterion 1).
5. THE C9 test suite SHALL contain adversarial tests for a Contribution with `reveal_safe` equal to `False` in the Index_Card during Widening, a `wants_space` Contribution under the `space` preference during Widening, a crisis Intent_Card, duplicate ids, and a free-text field that contains enum names.
6. THE C9 test suite SHALL contain a property test that the result equals a simple reference implementation of the ranking, using the reference as a model (Requirement 3, criteria 4 and 6).
7. THE C9 test suite SHALL contain a property test that adding Hard_Exclusion or Conflicting_Contributions to an Eligible_List leaves the Candidate_Shortlist unchanged (Requirement 8, criterion 4).
8. THE C9 test suite SHALL build every Contribution, Index_Card, and Intent_Card from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.

### Requirement 11: Verification

**User Story:** As the builder, I want one command to prove C9 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c09` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C9 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C9 included.
3. THE final task of the C9 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
