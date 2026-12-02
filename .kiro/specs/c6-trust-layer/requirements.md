# Requirements Document

## Introduction

C6 (Trust Layer) is the deterministic verification gate in `backend/app/harness/trust.py`. The model proposes a `Decision`; C6 verifies it and turns it into exactly one `CheckinResult` (`RevealPayload`, `NonePayload`, `CrisisPayload`, or `ErrorPayload`) plus an optional `NudgeRecord`. It performs no I/O, no model calls, no logging of note content, and no clock reads. Tier: HEAVY. Rigor: FULL. The verifier agent reviews C6 on every change, and `mutmut` runs against it.

C6 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`, `.kiro/specs/c2-eligibility`): module header docstring, `COMPONENT` constant, `IN`/`OUT`/`FAILS-WITH` function docstring, validation before any work, `AppError` with component and step, and the unit, adversarial, and property test layout. The requirements derive from `docs/build_guide.md` section C6, `docs/blueprint.md` sections 5.5, 7.3 to 7.8 and 11.2, and the product hard rules: verbatim human words only, zero count or existence leakage, model proposes and code verifies, fail loudly, and private context stays private.

Inputs and outputs are existing C1 contracts: `Decision`, `RevealPayload`, `NonePayload`, `CrisisPayload`, `ErrorPayload`, `error_payload_from` (`backend/app/contracts/decision.py`); `CandidateShortlist` (`backend/app/contracts/pipeline.py`); `Contribution` (`backend/app/contracts/contributions.py`); `IntentCard` (`backend/app/contracts/intent.py`); `NudgeRecord` (`backend/app/contracts/interactions.py`); `Person` (`backend/app/contracts/people.py`); `AppError` and `RESTING_MESSAGE` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- The entry point is `verify_and_build_result(decision, shortlist, intent, people_map, error, *, recipient_id, nudge_sender_id, nudge_id)`, which returns the tuple `(result, nudge)`.
- The first three parameters after `error` are keyword-only additions to the inputs listed in the build guide. `NudgeRecord` requires `id`, `sender_id`, and `recipient_id`, and C6 cannot generate an id (no randomness or clock) or infer a recipient from its other inputs. The caller (C11) supplies them. These additions are recorded as a `VERIFY` item.
- Evaluation order is fixed: argument validation, then crisis, then error, then missing decision, then `none`, then shortlist membership, then the `near` tone check, then reveal construction.
- Crisis takes precedence over error. A recipient who raised a crisis flag receives the human-support message and not the resting message. This precedence is recorded as a `VERIFY` item.
- A `Decision` of tier `none` and a `near` decision downgraded for `tone_ok=False` produce the same `NonePayload` for the same `IntentCard`, so the two cases are indistinguishable.
- `people_map` is a mapping from person id to `Person`. Sender names for reveals and the recipient name for nudges come from it.
- The reveal text is read from the `Contribution` objects in `shortlist.candidates`, which C9 loaded from the database by id. C6 does no database access.

## Glossary

- **Trust_Layer**: the function `verify_and_build_result` in `backend/app/harness/trust.py`.
- **Decision**: the frozen C1 model `Decision` with fields `decision` (`DecisionTier`), `contribution_id`, `reason`, and `tone_ok`.
- **Shortlist**: the frozen C1 model `CandidateShortlist` with fields `candidates` and `allowed_ids`.
- **Chosen_Contribution**: the `Contribution` in `Shortlist.candidates` whose `id` equals the `contribution_id` of the Decision.
- **Intent_Card**: the frozen C1 model `IntentCard`, including `person_requested`, `preference`, `crisis_flag`, and `topic_label`.
- **People_Map**: the `Mapping[str, Person]` argument, keyed by person id.
- **Error_Input**: the `error` argument, either `None` or an `AppError` raised by an earlier pipeline step.
- **Recipient_Id**: the keyword-only `recipient_id` argument, the id of the person checking in.
- **Nudge_Sender_Id**: the keyword-only `nudge_sender_id` argument, the id of the sender to nudge, or `None` when no sender can be nudged.
- **Nudge_Id**: the keyword-only `nudge_id` argument, the id the caller assigns to a `NudgeRecord`.
- **Trust_Outcome**: the tuple `(result, nudge)` returned by the Trust_Layer, where `result` is a `RevealPayload`, `NonePayload`, `CrisisPayload`, or `ErrorPayload`, and `nudge` is a `NudgeRecord` or `None`.
- **Reveal_Result**: a `RevealPayload` returned by the Trust_Layer.
- **None_Result**: a `NonePayload` returned by the Trust_Layer.
- **Crisis_Result**: a `CrisisPayload` returned by the Trust_Layer.
- **Error_Result**: an `ErrorPayload` returned by the Trust_Layer.
- **Space_Variant**: the None_Result message used WHEN `Intent_Card.preference` equals `IntentPreference.SPACE`.
- **Named_Variant**: the None_Result message used WHEN `preference` is not `space` and `person_requested` is not `None`.
- **Cross_Sender_Variant**: the None_Result message used WHEN `preference` is not `space` and `person_requested` is `None`.
- **Pool_Size_Information**: any value, field, message, log entry, exception text, or observable behavior that reveals how many contributions exist, how many were eligible, how many are in the Shortlist, or whether any exist, beyond the content of the single chosen Reveal_Result.
- **Private_Context**: the `written_at` value of a contribution, the `index_card` of a contribution, the `reveal_safe=False` notes, and the check-in text of the recipient.
- **App_Error**: the C1 exception `AppError`.
- **Component_Id**: the string `"C6"`, used as the `component` of every App_Error raised by the Trust_Layer.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.
- **Mutation_Runner**: the `mutmut` mutation testing tool.
- **Verifier_Agent**: the independent read-only verifier sub-agent that tries to break C6 invariants with reproducible commands.

## Requirements

### Requirement 1: Shortlist membership

**User Story:** As the product owner, I want every chosen note to come from the deterministic shortlist, so that a model hallucination can never put an unknown or ineligible note in front of a recipient.

#### Acceptance Criteria

1. WHEN the Decision has a tier of `strong` or `near` and its `contribution_id` is not in `Shortlist.allowed_ids`, THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `verify_choice`, `code` equal to `ErrorCode.TRUST_VIOLATION`, and `retryable` equal to `False`.
2. WHEN the Decision has a tier of `strong` or `near` and its `contribution_id` is in `Shortlist.allowed_ids` but matches the `id` of no element of `Shortlist.candidates`, THE Trust_Layer SHALL raise the App_Error defined in criterion 1.
3. WHEN the Chosen_Contribution has `reveal_safe` equal to `False`, THE Trust_Layer SHALL raise the App_Error defined in criterion 1.
4. FOR ALL Decisions with a tier of `strong` or `near` and all Shortlists, WHEN the Trust_Layer returns a Reveal_Result, THE Trust_Layer SHALL have used a Chosen_Contribution whose `id` is in `Shortlist.allowed_ids` (property `prop_chosen_id_in_shortlist`).
5. THE Trust_Layer SHALL decide membership by exact string equality between `contribution_id` and `Contribution.id`, with no case folding, trimming, or prefix matching.
6. WHEN the Trust_Layer raises a TRUST_VIOLATION App_Error, THE `message_dev` of that App_Error SHALL contain no Pool_Size_Information and no Contribution `text`, `caption`, or `index_card` content.

### Requirement 2: Verbatim reveal construction

**User Story:** As a sender, I want my words shown to the recipient exactly as I wrote them, so that the app never speaks in my voice.

#### Acceptance Criteria

1. WHEN the Decision has a tier of `strong` and passes Requirement 1, THE Trust_Layer SHALL return a Reveal_Result with `tier` equal to `"strong"`, `framing` equal to `None`, and `text` equal to the `text` of the Chosen_Contribution.
2. THE Trust_Layer SHALL copy `text` from the Chosen_Contribution with no stripping, normalization, truncation, re-encoding, or paraphrase, so that the UTF-8 bytes of `RevealPayload.text` equal the UTF-8 bytes of `Contribution.text`.
3. FOR ALL Contributions, THE Trust_Layer SHALL return a Reveal_Result whose `text` is byte-for-byte identical to the stored `Contribution.text` (property `prop_reveal_text_verbatim`).
4. THE Trust_Layer SHALL set `type` of the Reveal_Result to the `type` of the Chosen_Contribution, `media_url` to the `media_path` of the Chosen_Contribution, and `caption` to the `caption` of the Chosen_Contribution, each unchanged.
5. THE Trust_Layer SHALL set `sender_name` of the Reveal_Result to the `name` of the `Person` that People_Map holds under the `sender_id` of the Chosen_Contribution.
6. IF People_Map holds no `Person` under the `sender_id` of the Chosen_Contribution, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `build_reveal`, and `code` equal to `ErrorCode.VALIDATION_ERROR`, and SHALL NOT substitute a default sender name.
7. THE Trust_Layer SHALL return a Reveal_Result that contains the fields of `RevealPayload` only, and no `written_at` value and no `IndexCard` content, regardless of the `written_at` and `index_card` values of the Chosen_Contribution (test `test_private_context_never_in_reveal`).
8. THE Trust_Layer SHALL make the `RevealPayload` returned for a given Chosen_Contribution, tier, and People_Map equal to the `RevealPayload` returned for any other Shortlist, Intent_Card, or Decision `reason` that leads to the same Chosen_Contribution and tier.

### Requirement 3: Near-match tone gate

**User Story:** As a recipient, I want a not-quite-fitting note shown only when its tone suits what I expressed, so that a wrong-tone note never lands on a raw moment.

#### Acceptance Criteria

1. WHEN the Decision has a tier of `near`, `tone_ok` equal to `False`, and a `contribution_id` that passes Requirement 1, THE Trust_Layer SHALL return a None_Result chosen by Requirement 4 and SHALL NOT return a Reveal_Result (test `test_near_match_requires_tone_ok`).
2. WHEN the Decision has a tier of `near`, `tone_ok` equal to `True`, and a `contribution_id` that passes Requirement 1, THE Trust_Layer SHALL return a Reveal_Result with `tier` equal to `"near"` and `framing` equal to `"This wasn't written for today, but {sender_name} left it for you."`, where `{sender_name}` is the `sender_name` of that Reveal_Result.
3. IF the Decision has a tier of `near` and its `contribution_id` fails Requirement 1, THEN THE Trust_Layer SHALL raise the App_Error defined in Requirement 1, regardless of `tone_ok`.
4. WHEN the Decision has a tier of `strong`, THE Trust_Layer SHALL ignore `tone_ok` and return a Reveal_Result if Requirement 1 passes.
5. THE Trust_Layer SHALL return, for a `near` decision downgraded under criterion 1, a Trust_Outcome equal to the Trust_Outcome it returns for a `none` Decision with the same Intent_Card, People_Map, Recipient_Id, Nudge_Sender_Id, and Nudge_Id.
6. THE Trust_Layer SHALL base routing on `Decision.decision`, `Decision.contribution_id`, and `Decision.tone_ok` only, and SHALL ignore the free-text `Decision.reason`.

### Requirement 4: Pool-agnostic none message

**User Story:** As a recipient, I want the same gentle answer whenever nothing is shown, so that I can never learn how many notes exist or whether any exist.

#### Acceptance Criteria

1. WHEN the Decision has a tier of `none`, THE Trust_Layer SHALL return a None_Result.
2. WHILE `Intent_Card.preference` equals `IntentPreference.SPACE`, THE Trust_Layer SHALL return a None_Result whose `message` equals the constant `NONE_MESSAGE_SPACE`, with the text `"Take all the space you need. We'll be here whenever you want to come back."`, and `nudge_eligible` equal to `False`.
3. WHILE `Intent_Card.preference` does not equal `IntentPreference.SPACE` and `Intent_Card.person_requested` is not `None`, THE Trust_Layer SHALL return a None_Result whose `message` equals `"{person_requested} hasn't written something about this yet, but they might soon. Try again tomorrow."`, with `{person_requested}` replaced by `Intent_Card.person_requested` unchanged, and `nudge_eligible` equal to `True`.
4. WHILE `Intent_Card.preference` does not equal `IntentPreference.SPACE` and `Intent_Card.person_requested` is `None`, THE Trust_Layer SHALL return a None_Result whose `message` equals the constant `NONE_MESSAGE_CROSS_SENDER`, with the text `"Nothing to show for this today. Try again tomorrow, or ask in a different way."`, and `nudge_eligible` equal to `True`.
5. THE Trust_Layer SHALL compute the None_Result from `Intent_Card.preference` and `Intent_Card.person_requested` only, and SHALL NOT read `Shortlist`, People_Map, the Decision `reason`, or any other input when it builds a None_Result.
6. FOR ALL pairs of Shortlists, including an empty Shortlist and a Shortlist of eight candidates, and for all Decisions that resolve to a None_Result, THE Trust_Layer SHALL return equal None_Results when the Intent_Card is the same (property `prop_none_response_identical_for_any_pool_size`).
7. THE message of every None_Result SHALL contain no digit that states a quantity, no number word, and no wording that states or implies how many notes exist or whether any exist.
8. WHEN the Trust_Layer returns a None_Result, THE Trust_Layer SHALL complete the same validation and branching steps for every pool size, with no extra work that depends on `len(Shortlist.candidates)`.

### Requirement 5: Crisis handling

**User Story:** As a recipient who may be in distress, I want a short human-support message and no reveal, so that I am pointed to real people instead of an automated note.

#### Acceptance Criteria

1. WHEN `Intent_Card.crisis_flag` is `True`, THE Trust_Layer SHALL return a Crisis_Result whose `message` equals the constant `CRISIS_MESSAGE`, with the text `"It sounds like you are carrying something very heavy. Please reach out to someone you trust or a local crisis line right now. You deserve support from a real person."` (test `test_crisis_flag_returns_support_message`).
2. WHEN `Intent_Card.crisis_flag` is `True`, THE Trust_Layer SHALL return `None` as the `nudge` of the Trust_Outcome.
3. WHEN `Intent_Card.crisis_flag` is `True`, THE Trust_Layer SHALL return the Crisis_Result for every value of Decision, including `None`, a `strong` Decision with a hallucinated `contribution_id`, and a `near` Decision, and SHALL NOT evaluate Requirement 1 or Requirement 3 for that Decision.
4. WHEN `Intent_Card.crisis_flag` is `True` and Error_Input is not `None`, THE Trust_Layer SHALL return the Crisis_Result and SHALL NOT return an Error_Result.
5. FOR ALL Decisions, Shortlists, and People_Maps, WHEN `Intent_Card.crisis_flag` is `True`, THE Trust_Layer SHALL return a Trust_Outcome equal to the Trust_Outcome it returns for any other Decision, Shortlist, and People_Map with the same crisis Intent_Card (property `prop_crisis_overrides_everything`).

### Requirement 6: Nudge guard

**User Story:** As a sender, I want to be nudged only with a topic-level prompt and only when the recipient did not ask for space, so that I am invited and never pressured, and the recipient's private words stay private.

#### Acceptance Criteria

1. WHEN the Trust_Layer returns a None_Result with `nudge_eligible` equal to `True` and Nudge_Sender_Id is not `None`, THE Trust_Layer SHALL return a `NudgeRecord` with `id` equal to Nudge_Id, `sender_id` equal to Nudge_Sender_Id, and `recipient_id` equal to Recipient_Id.
2. THE Trust_Layer SHALL set the `prompt_text` of a `NudgeRecord` to `"What would you say to {recipient_name} on a day when {topic_label}?"`, where `{recipient_name}` is the `name` of the `Person` that People_Map holds under Recipient_Id and `{topic_label}` is `Intent_Card.topic_label` unchanged (test `test_nudge_never_echoes_checkin_text`).
3. THE Trust_Layer SHALL build `NudgeRecord.prompt_text` from the template in criterion 2, `Person.name`, and `Intent_Card.topic_label` only, and SHALL NOT include the fields `feeling`, `event`, `person_mentioned`, `person_requested`, or `tone_wanted` of the Intent_Card, or any other check-in text.
4. WHILE `Intent_Card.preference` equals `IntentPreference.SPACE`, THE Trust_Layer SHALL return `None` as the `nudge` of the Trust_Outcome (test `test_nudge_suppressed_on_space_preference`).
5. WHEN the Trust_Layer returns a Reveal_Result, a Crisis_Result, or an Error_Result, THE Trust_Layer SHALL return `None` as the `nudge` of the Trust_Outcome.
6. WHEN the Trust_Layer returns a None_Result with `nudge_eligible` equal to `True` and Nudge_Sender_Id is `None`, THE Trust_Layer SHALL return `None` as the `nudge` of the Trust_Outcome.
7. IF a nudge is due under criterion 1 and People_Map holds no `Person` under Recipient_Id, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `build_nudge`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
8. THE Trust_Layer SHALL return a `nudge` that is `None` or a `NudgeRecord`, and the `nudge` SHALL be `None` if and only if no nudge is due under criteria 1, 4, 5, and 6.
9. THE `nudge_eligible` value of every None_Result SHALL equal `False` WHILE `Intent_Card.preference` equals `IntentPreference.SPACE` and SHALL equal `True` otherwise.

### Requirement 7: Error mapping

**User Story:** As a recipient, I want a technical failure to look like a failure and never like "nothing was written for me", so that a broken step does not give me a false answer.

#### Acceptance Criteria

1. WHEN Error_Input is not `None` and `Intent_Card.crisis_flag` is `False`, THE Trust_Layer SHALL return the Error_Result produced by `error_payload_from(Error_Input)` and `None` as the `nudge`.
2. WHEN Error_Input is not `None` and `Intent_Card.crisis_flag` is `False`, THE Trust_Layer SHALL ignore the Decision, including a Decision of tier `none` or `strong`, and SHALL NOT return a None_Result or a Reveal_Result (test `test_error_never_becomes_none`).
3. THE `message` of every Error_Result returned by the Trust_Layer SHALL equal `RESTING_MESSAGE`.
4. THE Error_Result SHALL carry the `code` and `retryable` values of Error_Input and SHALL carry no `component`, `step`, or `message_dev` value of Error_Input.
5. FOR ALL AppErrors and all `ErrorCode` values, WHEN `Intent_Card.crisis_flag` is `False`, THE Trust_Layer SHALL return an Error_Result and never a None_Result (property `prop_error_never_becomes_none`).
6. IF Decision is `None`, Error_Input is `None`, and `Intent_Card.crisis_flag` is `False`, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_decision`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`, and SHALL NOT return a None_Result.
7. WHEN the Trust_Layer raises an App_Error that it created, THE Trust_Layer SHALL have created it with `retryable` equal to `False`.

### Requirement 8: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail loudly with a typed error that names the component and step, so that a fault is located quickly and never silently becomes a result.

#### Acceptance Criteria

1. IF `intent` is not an Intent_Card instance, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_intent`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
2. IF `shortlist` is not a `CandidateShortlist` instance, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_shortlist`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF `decision` is neither `None` nor a Decision instance, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_decision`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF `error` is neither `None` nor an App_Error instance, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_error`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF `people_map` is not a `Mapping`, or any value in `people_map` is not a `Person` instance, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_people_map`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. IF Recipient_Id or Nudge_Id is not a `str` or is an empty string, or Nudge_Sender_Id is neither `None` nor a non-empty `str`, THEN THE Trust_Layer SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_nudge_args`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
7. WHEN the Trust_Layer detects invalid input under criteria 1 to 6, THE Trust_Layer SHALL raise the App_Error before it evaluates `crisis_flag`, Error_Input, or the Decision.
8. THE Trust_Layer SHALL raise no exception type other than App_Error for any argument values it rejects.
9. THE Trust_Layer SHALL contain no bare `except`, no swallowed exception, and no default or fallback value that replaces an invalid argument, an unknown sender, or an unknown recipient.
10. THE `message_dev` of every App_Error raised by the Trust_Layer SHALL contain no Pool_Size_Information and no Contribution `text`, `caption`, or `index_card` content, and no check-in text.

### Requirement 9: No count or existence leakage

**User Story:** As a recipient, I want nothing about the trust step to reveal how many notes exist or whether any exist, so that I cannot learn what was left for me before it is revealed.

#### Acceptance Criteria

1. THE Trust_Layer SHALL return only a Trust_Outcome and SHALL return no count, total, pool size, candidate count, rejected list, per-rule tally, or rejection reason.
2. THE Trust_Layer SHALL emit no log entry, print output, or warning that contains Pool_Size_Information, Contribution content, or check-in text.
3. FOR ALL Intent_Cards and Decisions that resolve to a None_Result, THE Trust_Layer SHALL return a Trust_Outcome that is equal for an empty Shortlist and for a Shortlist of eight candidates, and equal for a People_Map of one `Person` and a People_Map of fifty `Person` values that includes the ids in use.
4. THE Trust_Layer SHALL NOT return a Reveal_Result, a None_Result, or a nudge whose content differs between a `near` decision downgraded for `tone_ok=False` and a `none` Decision (Requirement 3, criterion 5).
5. THE Trust_Layer SHALL NOT use `len(Shortlist.candidates)`, `len(Shortlist.allowed_ids)`, or `len(People_Map)` in any value it returns or in any message it builds.
6. THE `trust.py` module SHALL expose no public name other than `verify_and_build_result`, `COMPONENT`, `NONE_MESSAGE_SPACE`, `NONE_MESSAGE_CROSS_SENDER`, `NONE_MESSAGE_NAMED_TEMPLATE`, `CRISIS_MESSAGE`, `NEAR_FRAMING_TEMPLATE`, and `NUDGE_PROMPT_TEMPLATE`.

### Requirement 10: Purity and determinism

**User Story:** As a tester, I want C6 to depend only on its arguments, so that results are reproducible and no hidden state can change an answer.

#### Acceptance Criteria

1. WHEN the same arguments are supplied twice, THE Trust_Layer SHALL return equal Trust_Outcomes (determinism).
2. THE Trust_Layer SHALL leave `decision`, `shortlist`, `intent`, `people_map`, and `error` unmodified.
3. THE `trust.py` module SHALL contain no call to a system clock function, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`, and no call to a random or unique-id generator.
4. THE `trust.py` module SHALL contain no read of an environment variable, no file, database, or network access, and no model call.
5. THE Trust_Layer SHALL route on `DecisionTier`, `IntentPreference`, and boolean fields only, and SHALL NOT route on any free-text value.
6. WHEN the system clock is patched to return any time, THE Trust_Layer SHALL return the same Trust_Outcome as with the unpatched system clock (test `test_trust_uses_no_clock`).

### Requirement 11: Golden-component structure and project constraints

**User Story:** As the author of components C7 to C14, I want C6 to follow the C2 conventions exactly, so that the project stays uniform.

#### Acceptance Criteria

1. THE `trust.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`, in the style of `backend/app/harness/eligibility.py`.
2. THE Trust_Layer SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code that the Trust_Layer raises.
3. THE `trust.py` module SHALL define the constant `COMPONENT` equal to `"C6"`.
4. THE `trust.py` module SHALL import only the Python standard library and the `backend.app.contracts` package.
5. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/trust.py`.
6. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/trust.py` or for any test file added for C6.
7. THE Trust_Layer SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return type.
8. THE C6 test suite SHALL use the layout `backend/tests/unit/test_c06_trust.py`, `backend/tests/adversarial/test_c06_trust_adversarial.py`, and `backend/tests/property/test_c06_trust.py`.
9. THE Trust_Layer SHALL be exported for C11 and C12 under the name `verify_and_build_result`.

### Requirement 12: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C6 test suite SHALL contain Hypothesis property tests named `prop_chosen_id_in_shortlist`, `prop_reveal_text_verbatim`, `prop_none_response_identical_for_any_pool_size`, `prop_crisis_overrides_everything`, and `prop_error_never_becomes_none`, each exercising Requirements 1, 2, 4, 5, and 7 respectively.
2. THE C6 test suite SHALL contain unit tests named `test_near_match_requires_tone_ok`, `test_crisis_flag_returns_support_message`, `test_nudge_suppressed_on_space_preference`, `test_nudge_never_echoes_checkin_text`, `test_error_never_becomes_none`, `test_private_context_never_in_reveal`, and `test_trust_uses_no_clock`.
3. THE C6 test suite SHALL contain unit tests for the Named_Variant, the Cross_Sender_Variant, and the Space_Variant messages, for the `near` framing text, for a `strong` reveal with `framing` equal to `None`, for a missing decision without an error, and for each validation step of Requirement 8.
4. THE C6 test suite SHALL contain at least five adversarial tests, and those tests SHALL cover a hallucinated `contribution_id` that is in no Shortlist, a `reveal_safe=False` contribution placed in `Shortlist.candidates` and `allowed_ids` through a path that bypasses `CandidateShortlist` validation, a `near` decision with `tone_ok=False`, a None_Result comparison between an empty Shortlist and a Shortlist of fifty notes where the Shortlist is built by a path that bypasses the eight-candidate cap, and a crisis Intent_Card with a hallucinated Decision.
5. THE C6 test suite SHALL contain an adversarial test that compares the complete Trust_Outcome for an empty pool and for a fifty-note pool and asserts the two are equal.
6. THE C6 test suite SHALL contain a property test that no Reveal_Result carries a `written_at` value, an `IndexCard` value, or text from the `index_card` of any contribution.
7. THE C6 test suite SHALL contain a property test that, for any check-in text embedded in `Intent_Card.feeling`, `event`, `person_mentioned`, or `tone_wanted`, the `NudgeRecord.prompt_text` contains no substring of those fields other than text that also appears in `Intent_Card.topic_label` or `Person.name`.
8. THE C6 test suite SHALL build every `Decision`, `CandidateShortlist`, `Contribution`, `IntentCard`, `Person`, and `AppError` from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
9. WHEN the Mutation_Runner runs against `backend/app/harness/trust.py` with the C6 test suite, THE C6 test suite SHALL kill every generated mutant, and any surviving mutant SHALL be recorded and justified as an equivalent mutant in `docs/failure_map.md`.
10. WHEN C6 is complete, THE Verifier_Agent SHALL review C6 in a fresh session without the builder report, and THE review SHALL list only findings that carry a reproducible command and its output.

### Requirement 13: Verification

**User Story:** As the builder, I want one command to prove C6 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c06` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C6 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C6 included.
3. THE final task of the C6 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.
