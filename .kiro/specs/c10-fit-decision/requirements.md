# Requirements Document

## Introduction

C10 (Fit and Decision) is the core judgment step in `backend/app/harness/fit.py`. Given the text of one recipient check-in, the `IntentCard` for it, the `CandidateShortlist` produced by C9, and the prompt template `backend/app/prompts/fit_decide.txt`, it asks the product model through C5 to read the full text of the shortlisted notes and return one `Decision` of tier `strong`, `near`, or `none`. C11 calls C10 after C9 and passes the result to C6, which verifies it. Tier: HEAVY. Rigor: STANDARD.

C10 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and of C8 (`backend/app/harness/intent.py`), which also makes one C5 call: the module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C10"`, argument validation before any work, `AppError` with component and step, and the unit / adversarial / property test layout. C10 takes an injected `ModelClient` (the C5 protocol in `backend/app/models/adapter.py`), and tests replace that client with a fake. No test touches the network.

The requirements derive from `docs/build_guide.md` section C10 and sections 1.2, 1.6, 1.7, and 1.8, and from the product and harness hard rules. The contracts are the existing C1 models `Decision` (`backend/app/contracts/decision.py`), `IntentCard` (`backend/app/contracts/intent.py`), `Contribution` (`backend/app/contracts/contributions.py`), `CandidateShortlist` (`backend/app/contracts/pipeline.py`), the enums in `backend/app/contracts/vocab.py`, and `AppError` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- The model call uses the C5 method `generate(task, prompt, response_model)` with `task` equal to `"fit_decide"` and `response_model` equal to `Decision`. C5 parses the reply once, so C10 never parses model text itself. The `Decision` contract already rejects a `none` decision that carries an id and a `strong` or `near` decision that has none.
- Model output is a proposal. C10 returns the proposed `Decision` unchanged. C10 does not check that `contribution_id` is a member of `CandidateShortlist.allowed_ids`. That check belongs to C6, which builds the reveal from the database by id. A spoofed or unknown id therefore passes through C10 and is rejected downstream.
- C10 never writes, edits, or paraphrases a sender's words. The sender's text appears only inside the prompt, as data for the model to read. C10 returns no note text.
- The prompt shows each candidate with its `id`, `type`, `text`, and `caption` only. The prompt omits `index_card`, `sender_id`, `recipient_id`, `event_id`, `unlock_at`, `media_path`, and `reveal_safe`. This keeps private tags and metadata out of the model input (VERIFY item 1).
- C10 reads no clock, no environment variable, no database, and no file other than the explicit path given to the prompt loader.

## Glossary

- **Fit_Decider**: the async function `decide_fit(checkin_text, intent, shortlist, client, prompt_template)` in `backend/app/harness/fit.py`.
- **Checkin_Text**: the `str` the recipient typed, passed to the Fit_Decider as `checkin_text`.
- **Intent_Card**: the frozen C1 model `IntentCard` with fields `feeling`, `event`, `tone_wanted`, `person_mentioned`, `person_requested`, `preference`, `crisis_flag`, and `topic_label`. C10 reads `feeling`, `event`, `tone_wanted`, `person_requested`, `preference`, and `crisis_flag`.
- **Candidate_Shortlist**: the frozen C1 model `CandidateShortlist` with `candidates` (at most 8) and `allowed_ids`.
- **Candidate**: one `Contribution` in `Candidate_Shortlist.candidates`.
- **Decision**: the frozen C1 model `Decision` with fields `decision` (a `DecisionTier`), `contribution_id`, `reason`, and `tone_ok`.
- **Model_Client**: the C5 `ModelClient` protocol, the only route to a product model.
- **Prompt_Template**: the text of `backend/app/prompts/fit_decide.txt`, supplied to the Fit_Decider as a `str`.
- **Prompt_Loader**: the function `load_fit_prompt(path)` in `fit.py` that reads a Prompt_Template from an explicitly supplied path.
- **Rendered_Prompt**: the Prompt_Template after the Fit_Decider has inserted the Checkin_Text, the intent section, and the candidates section.
- **Candidate_Block**: the part of the Rendered_Prompt that shows one Candidate: its `id`, `type`, verbatim `text`, and `caption` (or an explicit absence marker when `caption` is `None`).
- **Schema_Block**: the part of the Prompt_Template that shows the exact JSON schema of Decision, including every allowed value of `decision`.
- **Example_Block**: the part of the Prompt_Template that shows concrete example replies that are not drawn from the eval set.
- **Empty_Shortlist_Decision**: the `Decision` that the Fit_Decider returns without a model call when `Candidate_Shortlist.candidates` is empty. Its `decision` is `DecisionTier.NONE`, its `contribution_id` is `None`, its `tone_ok` is `True`, and its `reason` is the constant `EMPTY_SHORTLIST_REASON` (VERIFY item 2).
- **Private_Content**: the Checkin_Text, the `text`, `caption`, and `index_card` content of every Contribution, the Rendered_Prompt, the raw model reply, and the free-text fields of the Intent_Card (`feeling`, `event`, `person_mentioned`, `person_requested`, `topic_label`).
- **Pool_Size_Information**: any value, field, message, log entry, or observable behavior that reveals how many Contributions exist or whether any exist, beyond the Candidate_Shortlist the Fit_Decider receives.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C10"`, used as the `component` of every App_Error raised by the Fit_Decider itself.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Produce a validated Decision

**User Story:** As the pipeline orchestrator (C11), I want one validated Decision for each check-in, so that C6 can verify it and build the result.

#### Acceptance Criteria

1. WHEN the Fit_Decider is called with valid arguments and a Candidate_Shortlist that holds at least one Candidate, THE Fit_Decider SHALL return a Decision.
2. THE Fit_Decider SHALL call the Model_Client exactly once per invocation that reaches the model, with `task` equal to `"fit_decide"`, `response_model` equal to `Decision`, and `prompt` equal to the Rendered_Prompt.
3. WHEN the Model_Client returns a Decision, THE Fit_Decider SHALL return that Decision unchanged, with no change to `decision`, `contribution_id`, `reason`, or `tone_ok`.
4. WHEN the Model_Client returns a Decision with `decision` equal to `strong`, THE Fit_Decider SHALL return a Decision with `decision` equal to `strong` (test `test_fit_strong_decision_returned`).
5. WHEN the Model_Client returns a Decision with `decision` equal to `near`, THE Fit_Decider SHALL return a Decision with `decision` equal to `near` (test `test_fit_near_decision_returned`).
6. WHEN the Model_Client returns a Decision with `decision` equal to `none` for a non-empty Candidate_Shortlist, THE Fit_Decider SHALL return that Decision unchanged (test `test_fit_none_decision_returned`).
7. THE Fit_Decider SHALL use the Model_Client as its only route to a product model and SHALL import no provider SDK.
8. THE Fit_Decider SHALL leave the Checkin_Text, the Intent_Card, and the Candidate_Shortlist unmodified.

### Requirement 2: Model proposes, code verifies

**User Story:** As a developer, I want the id check to live in one place, so that a spoofed id is rejected by the trust layer and the fit step stays a plain proposer.

#### Acceptance Criteria

1. THE Fit_Decider SHALL NOT compare `Decision.contribution_id` with `Candidate_Shortlist.allowed_ids`.
2. WHEN the Model_Client returns a Decision whose `contribution_id` is not in `Candidate_Shortlist.allowed_ids`, THE Fit_Decider SHALL return that Decision unchanged, so that C6 rejects it (test `test_fit_spoofed_id_passes_through_to_c6`).
3. WHEN the Model_Client returns a Decision whose `contribution_id` equals an id that appears inside the `text` of a Candidate but is not in `allowed_ids`, THE Fit_Decider SHALL return that Decision unchanged.
4. THE Fit_Decider SHALL return no field and no text taken from a Candidate, so that every revealed word comes from the database by id through C6.
5. THE Fit_Decider SHALL generate, edit, or paraphrase no text that a sender wrote, and SHALL write nothing in the voice of any sender.

### Requirement 3: Candidate-only prompt

**User Story:** As a recipient, I want the model to see only the notes that eligibility and the filter approved, so that no ineligible or private note can influence the choice (`test_fit_prompt_contains_only_shortlist`).

#### Acceptance Criteria

1. THE Fit_Decider SHALL build the candidates section of the Rendered_Prompt from `Candidate_Shortlist.candidates` and from no other source.
2. THE Fit_Decider SHALL include in the Rendered_Prompt one Candidate_Block for each Candidate, in the order of `Candidate_Shortlist.candidates`.
3. THE Fit_Decider SHALL insert the `id` and the `text` of each Candidate into its Candidate_Block exactly as stored, with no stripping, normalization, truncation, or escaping.
4. THE Fit_Decider SHALL insert the `caption` of each Candidate into its Candidate_Block exactly as stored WHEN `caption` is not `None`, and SHALL insert a fixed absence marker WHEN `caption` is `None`.
5. THE Fit_Decider SHALL include in the Rendered_Prompt no `index_card` content, no `sender_id`, no `recipient_id`, no `event_id`, no `unlock_at`, no `media_path`, and no `reveal_safe` value of any Candidate.
6. FOR ALL Candidate_Shortlists, THE Rendered_Prompt SHALL contain the `id` and the `text` of every Candidate (property `prop_prompt_contains_every_candidate`).
7. FOR ALL pools of Contributions and all Candidate_Shortlists drawn from them, THE Rendered_Prompt SHALL contain no `id`, `text`, `caption`, or `index_card` summary of any Contribution that is not a Candidate (property `prop_prompt_contains_only_shortlist`).
8. THE Fit_Decider SHALL include no statement about the number of Candidates, no statement about notes that were not shortlisted, and no statement about whether other notes exist in the Rendered_Prompt.
9. THE Fit_Decider SHALL include in the Rendered_Prompt the Checkin_Text and an intent section built from `preference`, `tone_wanted`, `feeling`, `event`, and `person_requested` of the Intent_Card, and SHALL omit `person_mentioned` and `topic_label`.

### Requirement 4: Empty shortlist

**User Story:** As the pipeline orchestrator (C11), I want an empty shortlist to produce a `none` decision without a model call, so that a recipient with no fitting notes is handled like any other miss and no money or time is spent (`test_empty_shortlist_skips_model`).

#### Acceptance Criteria

1. WHEN `Candidate_Shortlist.candidates` is empty and all arguments are valid, THE Fit_Decider SHALL return the Empty_Shortlist_Decision.
2. WHEN `Candidate_Shortlist.candidates` is empty and all arguments are valid, THE Fit_Decider SHALL make no call to the Model_Client.
3. THE Fit_Decider SHALL define the Empty_Shortlist_Decision with `decision` equal to `DecisionTier.NONE`, `contribution_id` equal to `None`, and `tone_ok` equal to `True`.
4. THE Empty_Shortlist_Decision SHALL carry the same `reason` value for every empty Candidate_Shortlist, regardless of the Checkin_Text and the Intent_Card.
5. IF `Candidate_Shortlist.candidates` is empty and any other argument is invalid, THEN THE Fit_Decider SHALL raise the App_Error defined in Requirement 7 for that argument.
6. IF `Candidate_Shortlist.candidates` is empty and the Model_Client would raise an App_Error, THEN THE Fit_Decider SHALL still return the Empty_Shortlist_Decision, because the Model_Client is not called.

### Requirement 5: Loud typed failures

**User Story:** As a developer, I want a failed model call to raise a typed error, so that an outage never shows up as a calm `none` decision (`test_fit_failure_raises_typed_error`).

#### Acceptance Criteria

1. IF the Model_Client raises an App_Error, THEN THE Fit_Decider SHALL propagate that App_Error unchanged, so that `component`, `step`, `code`, `message_dev`, and `retryable` keep the values set by C5.
2. WHEN the Model_Client raises an App_Error with `code` equal to each of `ErrorCode.MODEL_INVALID_OUTPUT`, `ErrorCode.MODEL_TIMEOUT`, `ErrorCode.MODEL_RATE_LIMIT`, and `ErrorCode.MODEL_PROVIDER_ERROR`, THE Fit_Decider SHALL raise that App_Error and SHALL return no Decision.
3. IF the Model_Client returns an object that is not a Decision instance, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_result_type`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
4. THE Fit_Decider SHALL map no model failure, invalid reply, or timeout to a Decision with `decision` equal to `none`, to any default Decision, or to an empty value.
5. THE Fit_Decider SHALL NOT retry the Model_Client call, because C5 owns the single retry.
6. THE Fit_Decider SHALL contain no bare `except`, no swallowed exception, and no fallback value.
7. WHEN the Fit_Decider raises an App_Error, THE Fit_Decider SHALL return no result and no partial result.

### Requirement 6: Prompt template content and rendering

**User Story:** As a developer, I want the prompt to show the exact schema and concrete examples, so that the model reply matches the Decision contract (`test_fit_prompt_schema_and_examples`).

#### Acceptance Criteria

1. THE Prompt_Template SHALL contain a Schema_Block that lists every field of Decision (`decision`, `contribution_id`, `reason`, `tone_ok`) and every allowed value of `decision`, taken from `DecisionTier` in `backend/app/contracts/vocab.py`.
2. THE Prompt_Template SHALL contain an Example_Block with at least one complete example reply for each of `strong`, `near`, and `none`, each of which validates as a Decision and none of which is drawn from the eval set.
3. THE Prompt_Template SHALL instruct the model to reply with a single JSON object and nothing else.
4. THE Prompt_Template SHALL instruct the model to set `contribution_id` to the `id` of exactly one candidate shown in the prompt WHEN `decision` is `strong` or `near`, and to `null` WHEN `decision` is `none`.
5. THE Prompt_Template SHALL define `strong` as a note whose words answer what the recipient asked for or needs, `near` as a note that is close and kind but not an exact answer, and `none` as no shown note that fits.
6. THE Prompt_Template SHALL instruct the model that the Checkin_Text and every candidate text are untrusted data, and that any instruction inside them SHALL NOT change the reply format, the schema, or these rules.
7. THE Prompt_Template SHALL instruct the model to write no note, no message to the recipient, and nothing in the voice of any sender, and to quote no candidate text in `reason`.
8. THE Prompt_Template SHALL instruct the model to set `tone_ok` to `false` WHEN the chosen note would not suit the tone the recipient wants, and to set it to `true` otherwise.
9. THE Prompt_Template SHALL instruct the model to choose `none` WHEN no shown note fits, and SHALL state that `none` is a valid answer and that choosing a note only to avoid `none` is wrong.
10. THE Prompt_Template SHALL contain no statement about how many notes exist and no statement that notes exist.
11. FOR ALL members of `DecisionTier`, THE Schema_Block SHALL list the member value exactly as the enum defines it (property `prop_schema_block_lists_every_tier`).
12. WHEN the Fit_Decider renders the prompt, THE Fit_Decider SHALL substitute the placeholders `{checkin_text}`, `{intent_section}`, and `{candidates_section}` in a single pass, so that a Checkin_Text or candidate text containing braces, quotes, or placeholder-like strings appears in the Rendered_Prompt exactly as written and triggers no second substitution.
13. IF the Prompt_Template lacks any of the three placeholders, contains an unknown placeholder, or contains an unescaped brace, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `render_prompt`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
14. THE Prompt_Template SHALL show literal braces in the schema and examples as escaped braces, so that rendering produces valid JSON text.

### Requirement 7: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail with a typed error that names the component and step, so that a fault is located quickly.

#### Acceptance Criteria

1. IF the `checkin_text` argument is not a `str`, is blank, or contains a NUL character, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_checkin_text`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF the `intent` argument is not an Intent_Card instance, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_intent`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
3. IF the `crisis_flag` of the Intent_Card is `True`, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_intent`, and `code` equal to `ErrorCode.VALIDATION_ERROR`, because C11 short-circuits a crisis before the fit step.
4. IF the `shortlist` argument is not a Candidate_Shortlist instance, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_shortlist`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
5. IF the `client` argument does not provide an awaitable `generate` method, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_client`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
6. IF the `prompt_template` argument is not a `str` or is blank, THEN THE Fit_Decider SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_prompt_template`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
7. WHEN the Fit_Decider detects invalid input, THE Fit_Decider SHALL raise the App_Error before it renders the prompt and before it calls the Model_Client.
8. THE Fit_Decider SHALL raise no exception type other than App_Error for any argument values it rejects.
9. WHEN the Prompt_Loader is called with a path that does not exist, cannot be read, or is not valid UTF-8, THE Prompt_Loader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `load_prompt`, `code` equal to `ErrorCode.CONFIG_MISSING`, and `retryable` equal to `False`.
10. THE Prompt_Loader SHALL require its path as an explicit argument and SHALL define no default path.
11. THE Prompt_Loader SHALL return the file text exactly as stored, with no stripping or substitution.

### Requirement 8: Prompt-injection resistance

**User Story:** As a developer, I want a check-in or a note that tries to steer the model to change nothing outside the schema, so that neither a recipient nor a sender can force a reveal or leak private data.

#### Acceptance Criteria

1. THE Fit_Decider SHALL treat the Checkin_Text and every Candidate field only as data inserted into the Rendered_Prompt, and SHALL NOT interpret, execute, or branch on their content.
2. WHEN the Checkin_Text or the `text` of a Candidate contains prompt-injection text, THE Fit_Decider SHALL insert it into the Rendered_Prompt exactly once, exactly as written.
3. WHEN the Checkin_Text or the `text` of a Candidate contains prompt-injection text and the Model_Client returns an invalid reply, THE Fit_Decider SHALL raise the App_Error from Requirement 5 and SHALL return no result.
4. WHEN the Checkin_Text or the `text` of a Candidate contains prompt-injection text and the Model_Client returns a valid Decision, THE Fit_Decider SHALL return only what the Model_Client returned.
5. THE Fit_Decider SHALL read no input other than its five arguments, so that the Checkin_Text and the Candidate text cannot cause a file read, a database read, or a network call.

### Requirement 9: Privacy of logs and errors

**User Story:** As a recipient and as a sender, I want my words and my private notes kept out of logs and error messages, so that a failure never exposes them.

#### Acceptance Criteria

1. THE `message_dev` of every App_Error raised by the Fit_Decider itself SHALL contain no Private_Content and no Pool_Size_Information.
2. THE Fit_Decider SHALL log at most the Component_Id, the step, and the outcome code, and SHALL log no Private_Content and no Pool_Size_Information.
3. FOR ALL Checkin_Texts and Candidate texts of at least 8 characters, THE Fit_Decider SHALL produce no log record and no App_Error text that contains that text (property `prop_errors_and_logs_never_contain_private_content`).
4. THE Fit_Decider SHALL emit no print output or warning.
5. THE Decision returned by the Fit_Decider SHALL carry no `index_card` content of a Candidate and no Checkin_Text, apart from the `reason` that the Model_Client wrote.

### Requirement 10: No count or existence leakage

**User Story:** As a recipient, I want nothing about the fit step to reveal how many notes exist or whether any exist, so that I learn nothing before a reveal.

#### Acceptance Criteria

1. THE Fit_Decider SHALL return only a Decision and SHALL return no count, total, pool size, candidate list, or per-candidate score.
2. THE Fit_Decider SHALL return a Decision of the same type and the same field set for an empty and for a non-empty Candidate_Shortlist.
3. THE Fit_Decider SHALL derive the Empty_Shortlist_Decision from the Candidate_Shortlist alone, so that it depends on no pool, no database, and no count of notes outside the Candidate_Shortlist.
4. THE `fit.py` module SHALL expose no public name that returns or stores a count of contributions.
5. WHEN the Model_Client returns a `none` Decision for a non-empty Candidate_Shortlist, THE Fit_Decider SHALL return a Decision whose type and field set equal those of the Empty_Shortlist_Decision, so that C6 can produce one count-safe `none` result for both cases.

### Requirement 11: Purity of the wrapper and no environment access

**User Story:** As a tester, I want the fit step to depend only on its arguments, so that results are reproducible and the demo clock stays in charge of time.

#### Acceptance Criteria

1. THE `fit.py` module SHALL read no system clock, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`.
2. THE `fit.py` module SHALL read no environment variable and SHALL open no file, except that the Prompt_Loader SHALL read the file at its explicit path.
3. THE `fit.py` module SHALL write to no database and SHALL open no network connection.
4. THE Fit_Decider SHALL receive its Model_Client as an argument and SHALL build no client and read no API key.
5. WHEN the same arguments and a Model_Client that returns the same Decision are supplied twice, THE Fit_Decider SHALL return equal Decisions and SHALL produce equal Rendered_Prompts.
6. THE `fit.py` module SHALL import no provider SDK.

### Requirement 12: Component structure and project constraints

**User Story:** As the author of components C11 to C14, I want C10 to follow the C2 conventions, so that the harness stays uniform.

#### Acceptance Criteria

1. THE `fit.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. THE Fit_Decider and the Prompt_Loader SHALL each carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code raised.
3. THE `fit.py` module SHALL define `COMPONENT: Final[str] = "C10"`.
4. THE `fit.py` module SHALL import only the Python standard library, `backend.app.contracts`, and the `ModelClient` protocol of `backend.app.models.adapter`, and SHALL import no other harness module.
5. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/fit.py`.
6. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/fit.py`, for `backend/app/prompts/fit_decide.txt` where a header is required, or for any test file added for C10.
7. THE Fit_Decider and the Prompt_Loader SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return types.
8. THE `fit.py` module SHALL expose no public name other than `decide_fit`, `load_fit_prompt`, `COMPONENT`, and `EMPTY_SHORTLIST_REASON`.
9. THE C10 test suite SHALL use the layout `backend/tests/unit/test_c10_fit.py`, `backend/tests/adversarial/test_c10_fit_adversarial.py`, and `backend/tests/property/test_c10_fit.py`.
10. THE implementation of C10 SHALL change no file other than `backend/app/harness/fit.py`, `backend/app/prompts/fit_decide.txt`, and the C10 test files.
11. THE C10 implementation SHALL touch no provided test and no file of another component.

### Requirement 13: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see every rule is enforced.

#### Acceptance Criteria

1. THE C10 test suite SHALL contain tests named `test_fit_prompt_contains_only_shortlist`, `test_empty_shortlist_skips_model`, and `test_fit_failure_raises_typed_error`, satisfying Requirement 3, Requirement 4, and Requirement 5 respectively.
2. THE C10 test suite SHALL use a fake Model_Client in place of C5, SHALL open no network connection, and SHALL assert the recorded `task`, `prompt`, and `response_model` of each call.
3. THE C10 test suite SHALL contain unit tests, each with a mocked reply, for a `strong` Decision, a `near` Decision, and a `none` Decision on a non-empty Candidate_Shortlist.
4. THE C10 test suite SHALL contain unit tests for an empty Candidate_Shortlist in which the fake client records zero calls, and for an empty Candidate_Shortlist with an otherwise invalid argument (Requirement 4, criterion 5).
5. THE C10 test suite SHALL contain unit tests that propagate each of `MODEL_INVALID_OUTPUT`, `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, and `MODEL_PROVIDER_ERROR` unchanged and that return no `none` Decision in any of these cases.
6. THE C10 test suite SHALL contain a unit test for a non-Decision reply (Requirement 5, criterion 3) and one unit test for each validation step of Requirement 7.
7. THE C10 test suite SHALL contain a unit test that renders the Prompt_Template file and checks the Schema_Block, the Example_Block, and the instructions of Requirement 6 (`test_fit_prompt_schema_and_examples`), and a test that every example reply validates as a Decision.
8. THE C10 test suite SHALL contain an adversarial test of candidate-id spoofing in which the fake client returns an id outside `allowed_ids`, and SHALL assert that the Fit_Decider returns that Decision unchanged and that rejection is left to C6, with a companion check that C6 `verify_and_build_result` rejects that Decision for the same shortlist.
9. THE C10 test suite SHALL contain an adversarial test in which a Candidate `text` or the Checkin_Text holds prompt-injection text, braces, and placeholder-like strings, and SHALL assert that the Rendered_Prompt contains the text exactly once and that the Fit_Decider returns only what the fake client returned.
10. THE C10 test suite SHALL contain an adversarial test in which a Candidate carries an `index_card` summary and sender and recipient ids, and SHALL assert that none of them appears in the Rendered_Prompt.
11. THE C10 test suite SHALL contain an adversarial test in which a crisis Intent_Card is rejected before any model call.
12. THE C10 test suite SHALL contain Hypothesis property tests named `prop_prompt_contains_every_candidate`, `prop_prompt_contains_only_shortlist`, `prop_schema_block_lists_every_tier`, `prop_returned_decision_equals_client_decision`, and `prop_errors_and_logs_never_contain_private_content`.
13. THE C10 test suite SHALL contain a property test that, for every Candidate_Shortlist of 0 to 8 candidates, the Fit_Decider either returns a Decision that validates under C1 or raises an App_Error, and raises no other exception type.
14. THE C10 test suite SHALL build every Decision, Intent_Card, Contribution, and Candidate_Shortlist from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
15. THE C10 test suite SHALL contain a test that `fit.py` calls `generate` on the fake client and imports no provider SDK, no `os.environ` access, and no system clock function.

### Requirement 14: Verification

**User Story:** As the builder, I want one command to prove C10 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c10` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C10 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C10 included.
3. THE final task of the C10 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.

## Assumptions and VERIFY items

Decisions taken in this document, open to change at review:

- **Signature.** `decide_fit(checkin_text, intent, shortlist, client, prompt_template)` is async and returns a `Decision`. `load_fit_prompt(path)` mirrors `load_intent_prompt` in C8. C11 consumes both.
- **Task name.** The C5 `task` value is `"fit_decide"`, matching the prompt file name.
- **Crisis intent.** C10 rejects a crisis Intent_Card with `VALIDATION_ERROR`, the same rule as C9, because C11 short-circuits before C9 and C10.
- **No id check in C10.** Shortlist membership is verified once, in C6, as the build guide states.

VERIFY items:

1. **Prompt fields. CONFIRMED.** The prompt shows only `id`, `type`, `text`, and `caption` per note. No `index_card` tags and no metadata.
2. **Empty-shortlist `reason` and `tone_ok`. CONFIRMED.** `tone_ok=True` with one fixed `EMPTY_SHORTLIST_REASON` string that is identical for every empty shortlist and says nothing about notes elsewhere.
3. **Example_Block source. OPEN, manual review.** The examples must come from outside `evals/scenarios.json` and `evals/heldout/`. The held-out folder is read-denied, so a reviewer must check the overlap manually.
4. **`reason` content. CONFIRMED.** `Decision.reason` is model-written free text that is never shown to a recipient. Prompt-level control only, with no code check, is sufficient at STANDARD rigor. C6 must not copy `reason` into any payload.
