# Requirements Document

## Introduction

C7 (Index-Card Writer) is the write-time enrichment step in `backend/app/harness/enrichment.py`. Given one `Contribution` and the prompt template `backend/app/prompts/index_card.txt`, it asks the model through C5 for the private tags of that contribution and returns a validated `IndexCard`, including the `reveal_safe` flag. The card is private: it feeds C9 (filter) and C10 (fit) and is never shown to a recipient. C7 hands its result to C4 (storage), C12 (API write path), and C14 (seed tooling). Tier: MEDIUM. Rigor: STANDARD.

C7 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`): the module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C7"`, argument validation before any work, `AppError` with component and step, and the unit / adversarial / property test layout. C7 differs from C2 in that it makes one model call, so it takes an injected `ModelClient` (the C5 protocol in `backend/app/models/adapter.py`) and tests replace that client with a fake. No test touches the network.

The requirements derive from `docs/build_guide.md` sections 1.4, 1.5 and C7, and from the product hard rules. The contracts are the existing C1 models `IndexCard` and `Contribution` (`backend/app/contracts/contributions.py`), the enums in `backend/app/contracts/vocab.py`, and `AppError` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- The model call uses the C5 method `generate(task, prompt, response_model)` with `response_model` equal to `IndexCard`. C5 parses the reply once, so C7 never parses model text itself.
- Model output is a proposal. C7 verifies that the returned card belongs to the contribution that was submitted, and it can only lower `reveal_safe`, never raise it.
- C7 never writes, edits, or paraphrases sender words. The `Contribution.text` is read only to build the prompt. Nothing C7 returns replaces it.
- C7 performs no database write and no clock read. Storing the card is the job of C4 and its callers.

## Glossary

- **Index_Card_Writer**: the async function `write_index_card(contribution, client, prompt_template)` in `backend/app/harness/enrichment.py`.
- **Contribution**: the frozen C1 model `Contribution` with fields `id`, `sender_id`, `recipient_id`, `type`, `text`, `media_path`, `caption`, `event_id`, `unlock_at`, `index_card`, and `reveal_safe`.
- **Index_Card**: the frozen C1 model `IndexCard` with fields `contribution_id`, `summary`, `emotional_jobs`, `suits`, `avoid_when`, `tone`, `reveal_safe`, and `media_text`.
- **Model_Client**: the C5 `ModelClient` protocol, the only route to a product model.
- **Prompt_Template**: the text of `backend/app/prompts/index_card.txt`, supplied to the Index_Card_Writer as a `str`.
- **Prompt_Loader**: the function `load_index_card_prompt(path)` in `enrichment.py` that reads a Prompt_Template from an explicitly supplied path.
- **Rendered_Prompt**: the Prompt_Template after the Index_Card_Writer has inserted the contribution fields.
- **Schema_Block**: the part of the Prompt_Template that shows the exact JSON schema of Index_Card, including every allowed value of each enum field.
- **Example_Block**: the part of the Prompt_Template that shows one concrete example reply that is not drawn from the eval set.
- **Controlled_Vocabulary**: the enums `EmotionalJob`, `Situation`, and `Tone` in `backend/app/contracts/vocab.py`.
- **Unsafe_Content**: sensitive or harsh content whose reveal could hurt the recipient, for example insults, blame, anger at the recipient, or content about self-harm.
- **Media_Contribution**: a Contribution whose `type` is `ContributionType.PHOTO` or `ContributionType.VOICE`.
- **Media_Text**: the `media_text` field of an Index_Card, a short description of the media derived from the caption.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C7"`, used as the `component` of every App_Error raised by the Index_Card_Writer itself.
- **Private_Content**: the `text`, `caption`, and `media_path` of a Contribution, the Rendered_Prompt, the raw model reply, and the `summary` and `media_text` of an Index_Card.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Produce a validated Index_Card

**User Story:** As the write path (C12), I want one validated Index_Card for each new Contribution, so that C4 can store it and C9 and C10 can filter on it later.

#### Acceptance Criteria

1. WHEN the Index_Card_Writer is called with a valid Contribution, a valid Model_Client, and a valid Prompt_Template, THE Index_Card_Writer SHALL return an Index_Card.
2. THE Index_Card_Writer SHALL call the Model_Client exactly once per invocation, with `task` equal to `"index_card"`, `response_model` equal to `IndexCard`, and `prompt` equal to the Rendered_Prompt.
3. THE Index_Card_Writer SHALL return an Index_Card whose `contribution_id` equals the `id` of the submitted Contribution.
4. THE Index_Card_Writer SHALL use the Model_Client as its only route to a product model and SHALL import no provider SDK.
5. THE Index_Card_Writer SHALL leave the submitted Contribution unmodified, including its `text`, `caption`, and `index_card` fields.
6. THE Index_Card_Writer SHALL ignore any existing `index_card` on the submitted Contribution and SHALL NOT place it in the Rendered_Prompt.

### Requirement 2: Schema enforcement and prompt content

**User Story:** As a developer, I want the prompt to show the exact schema and a concrete example, so that the model output matches the Index_Card contract (`test_index_card_schema_enforced`).

#### Acceptance Criteria

1. THE Prompt_Template SHALL contain a Schema_Block that lists every field of Index_Card and every allowed value of `emotional_jobs`, `suits`, `avoid_when`, and `tone`, taken from the Controlled_Vocabulary.
2. THE Prompt_Template SHALL contain an Example_Block with one complete example reply that validates as an Index_Card and whose content is not drawn from the eval set.
3. THE Prompt_Template SHALL instruct the model to reply with a single JSON object and to ask no questions, write no message to the recipient, and write nothing in the sender's voice.
4. WHEN the Index_Card_Writer renders the prompt, THE Index_Card_Writer SHALL insert the `id`, `type`, `text`, and `caption` of the Contribution into the Prompt_Template.
5. FOR ALL members of the Controlled_Vocabulary, THE Schema_Block SHALL list the member value exactly as the enum defines it (property `prop_schema_block_lists_every_enum_member`).
6. WHEN the Example_Block is parsed, THE Index_Card model SHALL accept it without error (test `test_index_card_schema_enforced`).
7. IF the Prompt_Template lacks any placeholder that the Index_Card_Writer needs, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `render_prompt`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
8. THE Index_Card_Writer SHALL render the Rendered_Prompt so that Contribution text containing braces, quotes, or placeholder-like strings appears in the Rendered_Prompt exactly as written and triggers no second substitution.

### Requirement 3: Reject unknown and malformed model output

**User Story:** As a developer, I want an unknown tag or malformed reply to fail loudly, so that no invented value reaches the database (`test_index_card_rejects_unknown_enum`).

#### Acceptance Criteria

1. IF the Model_Client raises an App_Error, THEN THE Index_Card_Writer SHALL propagate that App_Error unchanged, so that `component`, `step`, `code`, and `retryable` keep the values set by C5.
2. WHEN the model reply contains an `emotional_jobs`, `suits`, `avoid_when`, or `tone` value outside the Controlled_Vocabulary, THE Model_Client SHALL raise an App_Error with `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and THE Index_Card_Writer SHALL propagate it (test `test_index_card_rejects_unknown_enum`).
3. THE Index_Card_Writer SHALL map no unknown, missing, or malformed tag to a default value, to another enum member, or to an empty list.
4. IF the Index_Card returned by the Model_Client has a `contribution_id` different from the `id` of the submitted Contribution, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_card_identity`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
5. IF the Model_Client returns an object that is not an Index_Card instance, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_card_type`, and `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`.
6. THE Index_Card_Writer SHALL return no card, no partial card, and no placeholder card WHEN any of criteria 1 to 5 applies.
7. THE Index_Card_Writer SHALL contain no bare `except`, no swallowed exception, and no fallback card.

### Requirement 4: Reveal safety flag

**User Story:** As a sender, I want sensitive or harsh notes marked as not safe to reveal, so that they are never shown to the recipient by accident (`test_sensitive_note_flagged_unsafe`).

#### Acceptance Criteria

1. THE Prompt_Template SHALL define Unsafe_Content and SHALL instruct the model to set `reveal_safe` to `false` for Unsafe_Content and when the model is uncertain.
2. WHEN the model replies with `reveal_safe` equal to `false`, THE Index_Card_Writer SHALL return an Index_Card with `reveal_safe` equal to `False`.
3. WHEN the submitted Contribution has `reveal_safe` equal to `False`, THE Index_Card_Writer SHALL return an Index_Card with `reveal_safe` equal to `False`, whatever value the model proposed.
4. THE Index_Card_Writer SHALL never change an Index_Card `reveal_safe` value from `False` to `True`.
5. FOR ALL model replies and all Contributions, THE Index_Card_Writer SHALL return an Index_Card whose `reveal_safe` equals the model value AND the Contribution `reveal_safe` (property `prop_reveal_safe_never_raised`).
6. WHEN a Contribution contains Unsafe_Content and the mocked model replies with `reveal_safe` equal to `false`, THE Index_Card_Writer SHALL return an Index_Card that the Eligibility_Filter of C2 excludes when the card flag is copied onto the Contribution `reveal_safe` field (test `test_sensitive_note_flagged_unsafe`).
7. THE Index_Card_Writer SHALL NOT set `reveal_safe` from keyword matching, from the `summary`, or from any other free text.

### Requirement 5: Photo and voice enrichment

**User Story:** As a sender who leaves a photo or a voice recording, I want its caption used to describe it, so that the recipient's check-in can match it later.

#### Acceptance Criteria

1. WHEN the Contribution is a Media_Contribution with a non-`None` `caption`, THE Index_Card_Writer SHALL include the `caption` and the `type` in the Rendered_Prompt.
2. THE Prompt_Template SHALL instruct the model to derive `media_text` only from the caption and the contribution text, and to describe no detail that neither of them states.
3. WHEN the Contribution is a Media_Contribution with a `caption` of `None`, THE Index_Card_Writer SHALL render the prompt without a caption and SHALL still request an Index_Card.
4. THE Index_Card_Writer SHALL NOT place `media_path` in the Rendered_Prompt, and SHALL NOT open, read, or transcribe the media file.
5. THE Index_Card_Writer SHALL return the `media_text` exactly as the validated model reply provides it, including `None`.

### Requirement 6: No impersonation and verbatim words

**User Story:** As a sender, I want the AI to keep out of my voice, so that the recipient only ever receives my own words.

#### Acceptance Criteria

1. THE Index_Card_Writer SHALL return no field that is intended for display to a recipient, and SHALL NOT replace, rewrite, or shorten `Contribution.text`.
2. THE Prompt_Template SHALL instruct the model that `summary` and `media_text` are private descriptions in the third person and are not messages from the sender.
3. THE Index_Card_Writer SHALL use `Contribution.text` only as an input to the Rendered_Prompt.
4. THE Index_Card_Writer SHALL NOT include `sender_id`, `recipient_id`, `unlock_at`, or `event_id` in the Rendered_Prompt, because the tags do not depend on them.

### Requirement 7: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail with a typed error that names the component and step, so that a fault is located quickly.

#### Acceptance Criteria

1. IF the `contribution` argument is not a Contribution instance, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_contribution`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF the `client` argument does not provide an awaitable `generate` method, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_client`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF the `prompt_template` argument is not a `str` or is blank, THEN THE Index_Card_Writer SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_prompt_template`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. WHEN the Index_Card_Writer detects invalid input, THE Index_Card_Writer SHALL raise the App_Error before it renders the prompt and before it calls the Model_Client.
5. THE Index_Card_Writer SHALL raise no exception type other than App_Error for any argument values it rejects.
6. WHEN the Prompt_Loader is called with a path that does not exist or cannot be read, THE Prompt_Loader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `load_prompt`, and `code` equal to `ErrorCode.CONFIG_MISSING`.
7. THE Prompt_Loader SHALL require its path as an explicit argument and SHALL define no default path.
8. THE Prompt_Loader SHALL return the file text exactly as stored, with no stripping or substitution.

### Requirement 8: Privacy of logs and errors

**User Story:** As a sender, I want my private words kept out of logs and error messages, so that a failure never exposes them.

#### Acceptance Criteria

1. THE `message_dev` of every App_Error raised by the Index_Card_Writer SHALL contain no Private_Content.
2. THE Index_Card_Writer SHALL log at most the Component_Id, the step, the Contribution `id`, the Contribution `type`, and the outcome code, and SHALL log no Private_Content.
3. FOR ALL Contribution texts and captions of at least 8 characters, THE Index_Card_Writer SHALL produce no log record and no App_Error text that contains that text or caption (property `prop_errors_and_logs_never_contain_private_content`).
4. THE Index_Card_Writer SHALL emit no print output or warning.

### Requirement 9: No count or existence leakage

**User Story:** As a recipient, I want nothing about enrichment to reveal how many notes exist or whether any exist, so that I learn nothing before a reveal.

#### Acceptance Criteria

1. THE Index_Card_Writer SHALL accept one Contribution and SHALL return one Index_Card, and SHALL read no other Contribution, no pool, and no count.
2. THE Index_Card_Writer SHALL return no count, total, or pool-size field, and the Rendered_Prompt SHALL contain no count or existence statement about other notes.
3. THE `enrichment.py` module SHALL expose no public name that returns or stores a count of contributions or index cards.

### Requirement 10: Injected dependencies and determinism of the wrapper

**User Story:** As a tester, I want enrichment to depend only on its arguments, so that results are reproducible and the demo clock stays in charge of time.

#### Acceptance Criteria

1. THE Index_Card_Writer SHALL read no system clock, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`.
2. THE Index_Card_Writer SHALL read no environment variable and SHALL open no file, except that the Prompt_Loader SHALL read the file at its explicit path.
3. THE Index_Card_Writer SHALL write to no database and SHALL open no network connection.
4. WHEN the same Contribution, Prompt_Template, and a Model_Client that returns the same card are supplied twice, THE Index_Card_Writer SHALL return equal Index_Cards and SHALL produce equal Rendered_Prompts.
5. THE Index_Card_Writer SHALL NOT retry the Model_Client call, because C5 owns the single retry.

### Requirement 11: Component structure and project constraints

**User Story:** As the author of components C8 to C14, I want C7 to follow the C2 conventions, so that the harness stays uniform.

#### Acceptance Criteria

1. THE `enrichment.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. THE Index_Card_Writer and the Prompt_Loader SHALL each carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code raised.
3. THE `enrichment.py` module SHALL define `COMPONENT: Final[str] = "C7"`.
4. THE `enrichment.py` module SHALL import only the Python standard library, `backend.app.contracts`, and the `ModelClient` protocol of `backend.app.models.adapter`, and SHALL import no other harness module.
5. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/enrichment.py`.
6. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/enrichment.py`, `backend/app/prompts/index_card.txt` where a header is required, or any test file added for C7.
7. THE Index_Card_Writer and the Prompt_Loader SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return types.
8. THE `enrichment.py` module SHALL expose no public name other than `write_index_card`, `load_index_card_prompt`, and the Component_Id constant.
9. THE C7 test suite SHALL use the layout `backend/tests/unit/test_c07_enrichment.py`, `backend/tests/adversarial/test_c07_enrichment_adversarial.py`, and `backend/tests/property/test_c07_enrichment.py`.

### Requirement 12: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see every rule is enforced.

#### Acceptance Criteria

1. THE C7 test suite SHALL contain tests named `test_index_card_schema_enforced`, `test_index_card_rejects_unknown_enum`, and `test_sensitive_note_flagged_unsafe`, satisfying Requirement 2 criterion 6, Requirement 3 criterion 2, and Requirement 4 criterion 6 respectively.
2. THE C7 test suite SHALL use a fake Model_Client in place of C5 and SHALL open no network connection.
3. THE C7 test suite SHALL contain unit tests for a valid reply for each ContributionType, for a photo with a caption, for a voice recording with a caption, for a Media_Contribution without a caption, and for each validation step of Requirement 7.
4. THE C7 test suite SHALL contain adversarial tests for an unknown tag in each of the four tag fields, a reply whose `contribution_id` names another Contribution, a reply with `reveal_safe` equal to `true` for a Contribution whose `reveal_safe` is `False`, and a Contribution text that contains prompt-injection text, braces, and placeholder-like strings.
5. WHEN the adversarial prompt-injection text appears in `Contribution.text`, THE C7 test suite SHALL assert that the Rendered_Prompt contains the text exactly once and that the Index_Card_Writer still returns only what the fake client returned, with its `reveal_safe` equal to the model value AND the Contribution value.
6. THE C7 test suite SHALL contain Hypothesis property tests named `prop_reveal_safe_never_raised`, `prop_schema_block_lists_every_enum_member`, and `prop_errors_and_logs_never_contain_private_content`.
7. THE C7 test suite SHALL build every Contribution and Index_Card from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
8. THE C7 test suite SHALL contain a test that `enrichment.py` calls `generate` on the fake client and imports no provider SDK, no `os.environ` access, and no system clock function.

### Requirement 13: Verification

**User Story:** As the builder, I want one command to prove C7 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c07` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C7 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C7 included.
3. THE final task of the C7 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.

## Assumptions and VERIFY items

1. **Narrowing `reveal_safe`.** Requirement 4 criteria 3 to 5 let the code lower `reveal_safe` to match `Contribution.reveal_safe` but never raise it. The build guide does not state how the two flags relate. Confirm this rule.
2. **Fields sent to the model.** Requirement 2 criterion 4 and Requirement 6 criterion 4 limit the prompt to `id`, `type`, `text`, and `caption`. Confirm that sender and recipient names are not wanted for tagging.
3. **`media_text` for non-media types.** The requirements do not force `media_text` to be `None` for notes and memories. Confirm whether a note may carry `media_text`.
4. **Explicit prompt path.** The workspace rules ban default file paths, so the Index_Card_Writer takes the template text and the Prompt_Loader takes an explicit path. Callers (C12, C14) pass `backend/app/prompts/index_card.txt`.
5. **Cross-component import.** `import-linter` currently has the harness independence contract commented out. Requirement 11 criterion 4 allows one import from `backend.app.models.adapter` (the `ModelClient` type). Confirm that C7 may reference the C5 protocol this way.
6. **Eval set.** The Example_Block must come from outside `evals/scenarios.json` and `evals/heldout/`. The held-out folder is read-denied, so the builder cannot check the overlap and a reviewer must.
