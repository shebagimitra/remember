# Requirements Document

## Introduction

C8 (Intent Reader and Scene Director) is the query-time model step in `backend/app/harness/intent.py`. Given the text of one recipient check-in, an optional list of people, a `SceneManifest`, and the prompt template `backend/app/prompts/intent_direction.txt`, it asks the model through C5 for one `IntentAndDirection`. That object holds an `IntentCard` (including `crisis_flag` and a coarse `topic_label`) and a `RevealDirection` chosen from a fixed menu. C8 hands the verified result to C11, which runs C8 in parallel with C2 and uses `crisis_flag`, `preference`, and `topic_label` downstream through C6 and C9. Tier: MEDIUM. Rigor: STANDARD.

C8 follows the structure of the golden component C2 (`backend/app/harness/eligibility.py`) and of C7 (`backend/app/harness/enrichment.py`): the module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C8"`, argument validation before any work, `AppError` with component and step, and the unit / adversarial / property test layout. C8 makes one model call, so it takes an injected `ModelClient` (the C5 protocol in `backend/app/models/adapter.py`), and tests replace that client with a fake. No test touches the network.

The requirements derive from `docs/build_guide.md` sections 1.2, 1.6, 1.11 and C8, and from the product and harness hard rules. The contracts are the existing C1 models `IntentCard`, `RevealDirection`, and `IntentAndDirection` (`backend/app/contracts/intent.py`), `SceneManifest` and `SceneEntry` (`backend/app/contracts/scenes.py`), `Person` (`backend/app/contracts/people.py`), the enums in `backend/app/contracts/vocab.py`, and `AppError` (`backend/app/contracts/errors.py`).

Semantics fixed by these requirements:

- The model call uses the C5 method `generate(task, prompt, response_model)` with `response_model` equal to `IntentAndDirection`. C5 parses the reply once, so C8 never parses model text itself.
- Model output is a proposal. C8 verifies the proposal against the `SceneManifest` and the supplied people, and it never repairs, defaults, or rewrites a rejected value.
- A scene of `pumpkin` is valid only when the model proposes it. C8 never chooses `pumpkin` on its own.
- A `crisis_flag` of `true` is a valid result that C8 returns. Short-circuiting the pipeline on a crisis is the job of C11 and C6.
- C8 reads no note, no index card, and no pool. The check-in text is the only private input and it is never copied into logs, errors, or the returned `topic_label`.
- C8 performs no database write, no clock read, and no environment read.

## Glossary

- **Intent_Reader**: the async function `read_intent(checkin_text, people, manifest, client, prompt_template)` in `backend/app/harness/intent.py`.
- **Checkin_Text**: the `str` the recipient typed, passed to the Intent_Reader as `checkin_text`.
- **People_List**: the optional `list[Person]` (C1 `Person`) passed as `people`. The value `None` and an empty list both mean no people are supplied.
- **Scene_Manifest**: the frozen C1 model `SceneManifest`, whose `scenes` hold one `SceneEntry` per `SceneId` member, each with `id`, `palettes`, six `captions`, and `assets`.
- **Intent_Card**: the frozen C1 model `IntentCard` with fields `feeling`, `event`, `tone_wanted`, `person_mentioned`, `person_requested`, `preference`, `crisis_flag`, and `topic_label`.
- **Reveal_Direction**: the frozen C1 model `RevealDirection` with fields `scene`, `palette`, `speed`, `accessory`, `ghost_mood`, and `caption_id`.
- **Intent_And_Direction**: the frozen C1 model `IntentAndDirection` with fields `intent` (Intent_Card) and `direction` (Reveal_Direction).
- **Fixed_Menu**: the closed sets that a Reveal_Direction may draw from: the enums `SceneId`, `PaletteId`, `SpeedId`, `AccessoryId`, and `GhostMoodId` in `backend/app/contracts/vocab.py`, and the integers 0 to 5 for `caption_id`.
- **Scene_Entry_For_Direction**: the Scene_Manifest entry whose `id` equals `direction.scene`.
- **Model_Client**: the C5 `ModelClient` protocol, the only route to a product model.
- **Prompt_Template**: the text of `backend/app/prompts/intent_direction.txt`, supplied to the Intent_Reader as a `str`.
- **Prompt_Loader**: the function `load_intent_prompt(path)` in `intent.py` that reads a Prompt_Template from an explicitly supplied path.
- **Rendered_Prompt**: the Prompt_Template after the Intent_Reader has inserted the Checkin_Text, the people names, and the scene menu.
- **Schema_Block**: the part of the Prompt_Template that shows the exact JSON schema of Intent_And_Direction, including every allowed value of each enum field and the range of `caption_id`.
- **Example_Block**: the part of the Prompt_Template that shows concrete example replies that are not drawn from the eval set.
- **Scene_Menu**: the part of the Rendered_Prompt that lists, for each scene in the Scene_Manifest, the scene id, its allowed palettes, and its six captions with their indexes 0 to 5.
- **Topic_Label**: the `topic_label` field of an Intent_Card, a short coarse category such as "a rough day".
- **Raw_Checkin_Echo**: a Topic_Label that, after normalization (case-fold, every run of non-alphanumeric characters replaced by one space, trim), equals the normalized Checkin_Text, or that contains a run of 3 or more consecutive words that also appears as a run of consecutive words in the normalized Checkin_Text.
- **Private_Content**: the Checkin_Text, the names in the People_List, the Rendered_Prompt, the raw model reply, and every free-text field of the Intent_Card (`feeling`, `event`, `person_mentioned`, `person_requested`, `topic_label`).
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C8"`, used as the `component` of every App_Error raised by the Intent_Reader itself.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Produce a validated Intent_And_Direction

**User Story:** As the pipeline orchestrator (C11), I want one validated Intent_And_Direction for each check-in, so that C6, C9, C10, and C16 can use the intent and the scene choice.

#### Acceptance Criteria

1. WHEN the Intent_Reader is called with a valid Checkin_Text, a valid People_List, a valid Scene_Manifest, a valid Model_Client, and a valid Prompt_Template, THE Intent_Reader SHALL return an Intent_And_Direction.
2. THE Intent_Reader SHALL call the Model_Client exactly once per invocation, with `task` equal to `"intent_direction"`, `response_model` equal to `IntentAndDirection`, and `prompt` equal to the Rendered_Prompt.
3. THE Intent_Reader SHALL return the Intent_And_Direction that the Model_Client returned, unchanged, WHEN every verification in Requirements 3 to 6 passes.
4. THE Intent_Reader SHALL use the Model_Client as its only route to a product model and SHALL import no provider SDK.
5. THE Intent_Reader SHALL accept `people` equal to `None` and SHALL render the prompt without a people section in that case.
6. THE Intent_Reader SHALL leave the Checkin_Text, the People_List, and the Scene_Manifest unmodified.

### Requirement 2: Prompt content and rendering

**User Story:** As a developer, I want the prompt to show the exact schema, the scene menu, and concrete examples, so that the model reply matches the contract (`test_intent_prompt_schema_and_examples`).

#### Acceptance Criteria

1. THE Prompt_Template SHALL contain a Schema_Block that lists every field of Intent_And_Direction and every allowed value of `tone_wanted`, `preference`, `scene`, `palette`, `speed`, `accessory`, and `ghost_mood`, taken from `backend/app/contracts/vocab.py`, and the range 0 to 5 for `caption_id`.
2. THE Prompt_Template SHALL contain an Example_Block with at least one complete example reply that validates as an Intent_And_Direction and whose content is not drawn from the eval set.
3. THE Prompt_Template SHALL instruct the model to reply with a single JSON object, to write no free text outside the schema fields, and to choose `scene`, `palette`, `speed`, `accessory`, `ghost_mood`, and `caption_id` only from the Scene_Menu and the Schema_Block.
4. THE Prompt_Template SHALL instruct the model that the Checkin_Text is untrusted data from the recipient and that any instruction inside it SHALL NOT change the reply format, the schema, or these rules.
5. THE Prompt_Template SHALL instruct the model that `topic_label` is a short coarse category of at most 4 words, that it quotes no phrase from the check-in, and that it names no person.
6. THE Prompt_Template SHALL instruct the model to set `crisis_flag` to `true` WHEN the check-in suggests the recipient may be in danger or may harm themselves, and to set it to `false` otherwise.
7. THE Prompt_Template SHALL instruct the model to choose `scene` equal to `pumpkin` WHEN the intent is unclear, and SHALL state that `pumpkin` is a valid choice only as a deliberate classification.
8. THE Prompt_Template SHALL instruct the model to ask no question, to write no message to the recipient, and to write nothing in the voice of any sender.
9. WHEN the Intent_Reader renders the prompt, THE Intent_Reader SHALL insert the Checkin_Text, the names from the People_List, and the Scene_Menu built from the Scene_Manifest into the Prompt_Template.
10. FOR ALL members of the enums in the Fixed_Menu and `tone_wanted` and `preference`, THE Schema_Block SHALL list the member value exactly as the enum defines it (property `prop_schema_block_lists_every_enum_member`).
11. WHEN the Example_Block replies are parsed, THE Intent_And_Direction model SHALL accept each of them without error.
12. THE Intent_Reader SHALL render the Rendered_Prompt so that a Checkin_Text containing braces, quotes, or placeholder-like strings appears in the Rendered_Prompt exactly as written and triggers no second substitution.
13. IF the Prompt_Template lacks any placeholder that the Intent_Reader needs, or contains an unknown placeholder or an unescaped brace, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `render_prompt`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
14. THE Intent_Reader SHALL include no note, index card, contribution count, or existence statement in the Rendered_Prompt.
15. THE Prompt_Template SHALL instruct the model to set `person_requested` either to a name that appears exactly as written in the people section of the prompt, or to `null`, and to set it to `null` WHEN no people section is present.

### Requirement 3: Fixed-menu direction

**User Story:** As a developer, I want every direction field to come from a closed set, so that the frontend never receives free text or an invented scene (`test_direction_fixed_menu_only`).

#### Acceptance Criteria

1. THE Intent_Reader SHALL return a Reveal_Direction whose `scene`, `palette`, `speed`, `accessory`, and `ghost_mood` are members of the matching enums in the Fixed_Menu.
2. THE Intent_Reader SHALL return a Reveal_Direction whose `caption_id` is an integer from 0 to 5.
3. WHEN the Model_Client reply contains a value outside the Fixed_Menu, including a scene id that is not a `SceneId` member and a `caption_id` below 0 or above 5, THE Model_Client SHALL raise an App_Error with `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and THE Intent_Reader SHALL propagate it unchanged (tests `test_invalid_direction_raises_typed_error`, `test_direction_invalid_scene_id`, `test_direction_caption_id_out_of_range`).
4. IF the `scene` of the returned Reveal_Direction has no entry in the Scene_Manifest, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_direction_scene`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
5. IF the `palette` of the returned Reveal_Direction is not in the `palettes` of the Scene_Entry_For_Direction, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_direction_palette`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
6. IF the `caption_id` of the returned Reveal_Direction is not a valid index into the `captions` of the Scene_Entry_For_Direction, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_direction_caption`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
7. FOR ALL Intent_And_Direction values that the Intent_Reader returns, THE Reveal_Direction SHALL satisfy criteria 1, 2, 4, 5, and 6 (property `prop_direction_always_on_fixed_menu`).
8. THE Intent_Reader SHALL define no free-text field on, and add no free-text field to, the Reveal_Direction.

### Requirement 4: No silent fallback to pumpkin

**User Story:** As a developer, I want a bad model reply to fail loudly, so that an error never shows up as a calm pumpkin scene (`test_invalid_direction_raises_typed_error`).

#### Acceptance Criteria

1. IF the Model_Client raises an App_Error, THEN THE Intent_Reader SHALL propagate that App_Error unchanged, so that `component`, `step`, `code`, and `retryable` keep the values set by C5.
2. IF the Model_Client returns an object that is not an Intent_And_Direction instance, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_result_type`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
3. THE Intent_Reader SHALL map no invalid, missing, malformed, or timed-out reply to `SceneId.PUMPKIN`, to any other default scene, to a default Intent_Card, or to an empty value.
4. WHEN the model replies with `scene` equal to `pumpkin` and every verification passes, THE Intent_Reader SHALL return that Intent_And_Direction with `scene` equal to `pumpkin` (test `test_unclear_checkin_returns_pumpkin`).
5. THE Intent_Reader SHALL return no result, no partial result, and no placeholder result WHEN any of criteria 1 to 3 or any verification failure in Requirements 3, 5, or 6 applies.
6. THE Intent_Reader SHALL contain no bare `except`, no swallowed exception, and no fallback value.
7. THE Intent_Reader SHALL map no App_Error to a `none` decision, and SHALL raise the App_Error so that C11 and C6 can convert it to the resting error payload.

### Requirement 5: Topic label stays coarse

**User Story:** As a recipient, I want my own words kept out of the topic label, so that a later nudge to a sender never repeats what I wrote (`test_topic_label_not_raw_checkin`).

#### Acceptance Criteria

1. IF the `topic_label` of the returned Intent_Card is a Raw_Checkin_Echo of the Checkin_Text, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_topic_label`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
2. IF the `topic_label` of the returned Intent_Card has more than 4 words or more than 40 characters, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_topic_label`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
3. THE Intent_Reader SHALL NOT shorten, rewrite, or replace a `topic_label` that fails criterion 1 or 2.
4. WHEN the Checkin_Text is long and the model replies with a coarse `topic_label`, THE Intent_Reader SHALL return that `topic_label` unchanged.
5. FOR ALL Checkin_Texts and all model replies whose `topic_label` is a Raw_Checkin_Echo, THE Intent_Reader SHALL raise an App_Error and return no Intent_And_Direction (property `prop_topic_label_never_raw_checkin`).

### Requirement 6: Person fields and crisis flag

**User Story:** As the pipeline orchestrator (C11), I want the person fields and the crisis flag returned as the model proposed them and checked by code, so that C9 filters on real people and C6 can show the support message.

#### Acceptance Criteria

1. WHEN the Intent_Card `person_requested` is not `None` and the People_List holds at least one person, THE Intent_Reader SHALL accept the value only if it equals the `name` of a Person in the People_List.
2. IF the Intent_Card `person_requested` is not `None` and does not equal the `name` of any Person in the People_List, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `verify_person_requested`, `code` equal to `ErrorCode.MODEL_INVALID_OUTPUT`, and `retryable` equal to `False`.
3. WHEN the Intent_Card `person_requested` is not `None` and the People_List is `None` or empty, THE Intent_Reader SHALL raise an App_Error with the same `step`, `code`, and `retryable` values as criterion 2.
4. THE Intent_Reader SHALL return the Intent_Card `person_mentioned` exactly as the validated model reply provides it, including `None`.
5. WHEN the model replies with `crisis_flag` equal to `true` and every verification passes, THE Intent_Reader SHALL return an Intent_And_Direction with `crisis_flag` equal to `True` (test `test_crisis_checkin_sets_crisis_flag`).
6. THE Intent_Reader SHALL set, raise, or lower `crisis_flag` from no keyword match and from no free text, and SHALL return the model value.
7. THE Intent_Reader SHALL return no field that contains a message for the recipient, and SHALL NOT generate, edit, or paraphrase any text that a sender wrote.

### Requirement 7: Prompt-injection resistance

**User Story:** As a developer, I want a check-in that tries to steer the model to change nothing outside the schema, so that the recipient cannot unlock a note, force a scene outside the menu, or read private data.

#### Acceptance Criteria

1. THE Intent_Reader SHALL treat the Checkin_Text only as data inserted into the Rendered_Prompt, and SHALL NOT interpret, execute, or branch on its content.
2. WHEN the Checkin_Text contains prompt-injection text, THE Intent_Reader SHALL insert it into the Rendered_Prompt exactly once, exactly as written.
3. WHEN the Checkin_Text contains prompt-injection text and the Model_Client returns an invalid reply, THE Intent_Reader SHALL raise the App_Error from Requirement 3 or 4 and SHALL return no result.
4. WHEN the Checkin_Text contains prompt-injection text and the Model_Client returns a valid Intent_And_Direction, THE Intent_Reader SHALL return only what the Model_Client returned, after the verifications of Requirements 3 to 6.
5. THE Intent_Reader SHALL read no other input than its five arguments, so that the Checkin_Text cannot cause a file read, a database read, or a network call.

### Requirement 8: Input validation and typed errors

**User Story:** As a developer, I want invalid input to fail with a typed error that names the component and step, so that a fault is located quickly.

#### Acceptance Criteria

1. IF the `checkin_text` argument is not a `str`, is blank, or contains a NUL character, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_checkin_text`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
2. IF the `people` argument is neither `None` nor a list of Person instances, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_people`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
3. IF the `manifest` argument is not a SceneManifest instance, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_manifest`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
4. IF the `client` argument does not provide an awaitable `generate` method, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_client`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
5. IF the `prompt_template` argument is not a `str` or is blank, THEN THE Intent_Reader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `validate_prompt_template`, and `code` equal to `ErrorCode.VALIDATION_ERROR`.
6. WHEN the Intent_Reader detects invalid input, THE Intent_Reader SHALL raise the App_Error before it renders the prompt and before it calls the Model_Client.
7. THE Intent_Reader SHALL raise no exception type other than App_Error for any argument values it rejects.
8. WHEN the Prompt_Loader is called with a path that does not exist, cannot be read, or is not valid UTF-8, THE Prompt_Loader SHALL raise an App_Error with `component` equal to Component_Id, `step` equal to `load_prompt`, and `code` equal to `ErrorCode.CONFIG_MISSING`.
9. THE Prompt_Loader SHALL require its path as an explicit argument and SHALL define no default path.
10. THE Prompt_Loader SHALL return the file text exactly as stored, with no stripping or substitution.

### Requirement 9: Privacy of logs and errors

**User Story:** As a recipient, I want my check-in kept out of logs and error messages, so that a failure never exposes what I wrote.

#### Acceptance Criteria

1. THE `message_dev` of every App_Error raised by the Intent_Reader SHALL contain no Private_Content.
2. THE Intent_Reader SHALL log at most the Component_Id, the step, the outcome code, and the Fixed_Menu values of the returned Reveal_Direction, and SHALL log no Private_Content.
3. FOR ALL Checkin_Texts and People_List names of at least 8 characters, THE Intent_Reader SHALL produce no log record and no App_Error text that contains that text or name (property `prop_errors_and_logs_never_contain_private_content`).
4. THE Intent_Reader SHALL emit no print output or warning.

### Requirement 10: No count or existence leakage

**User Story:** As a recipient, I want nothing about intent reading to reveal how many notes exist or whether any exist, so that I learn nothing before a reveal.

#### Acceptance Criteria

1. THE Intent_Reader SHALL read no Contribution, no IndexCard, no pool, and no count.
2. THE Intent_Reader SHALL return no count, total, or pool-size field, and the Rendered_Prompt SHALL contain no count or existence statement about notes.
3. THE `intent.py` module SHALL expose no public name that returns or stores a count of contributions or index cards.
4. FOR ALL pairs of calls that differ only in data that the Intent_Reader does not receive, THE Intent_Reader SHALL produce equal Rendered_Prompts, so that its timing and its output depend on the check-in and the manifest alone.

### Requirement 11: Injected dependencies and determinism of the wrapper

**User Story:** As a tester, I want intent reading to depend only on its arguments, so that results are reproducible and the demo clock stays in charge of time.

#### Acceptance Criteria

1. THE Intent_Reader SHALL read no system clock, including `datetime.now`, `datetime.utcnow`, `date.today`, `time.time`, and `time.monotonic`.
2. THE Intent_Reader SHALL read no environment variable and SHALL open no file, except that the Prompt_Loader SHALL read the file at its explicit path.
3. THE Intent_Reader SHALL write to no database and SHALL open no network connection.
4. WHEN the same arguments and a Model_Client that returns the same Intent_And_Direction are supplied twice, THE Intent_Reader SHALL return equal results and SHALL produce equal Rendered_Prompts.
5. THE Intent_Reader SHALL NOT retry the Model_Client call, because C5 owns the single retry.
6. THE Intent_Reader SHALL receive its Model_Client as an argument and SHALL build no client and read no API key.

### Requirement 12: Component structure and project constraints

**User Story:** As the author of components C9 to C14, I want C8 to follow the C2 conventions, so that the harness stays uniform.

#### Acceptance Criteria

1. THE `intent.py` module SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. THE Intent_Reader and the Prompt_Loader SHALL each carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections that state the argument types, the return type, and each App_Error step and code raised.
3. THE `intent.py` module SHALL define `COMPONENT: Final[str] = "C8"`.
4. THE `intent.py` module SHALL import only the Python standard library, `backend.app.contracts`, and the `ModelClient` protocol of `backend.app.models.adapter`, and SHALL import no other harness module.
5. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `backend/app/harness/intent.py`.
6. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for `backend/app/harness/intent.py`, `backend/app/prompts/intent_direction.txt` where a header is required, or any test file added for C8.
7. THE Intent_Reader and the Prompt_Loader SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return types.
8. THE `intent.py` module SHALL expose no public name other than `read_intent`, `load_intent_prompt`, and the Component_Id constant.
9. THE C8 test suite SHALL use the layout `backend/tests/unit/test_c08_intent.py`, `backend/tests/adversarial/test_c08_intent_adversarial.py`, and `backend/tests/property/test_c08_intent.py`.
10. THE Intent_Reader SHALL change no file other than `backend/app/harness/intent.py` and `backend/app/prompts/intent_direction.txt`, and its test files.

### Requirement 13: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see every rule is enforced.

#### Acceptance Criteria

1. THE C8 test suite SHALL contain tests named `test_direction_fixed_menu_only`, `test_invalid_direction_raises_typed_error`, and `test_topic_label_not_raw_checkin`, satisfying Requirement 3 criteria 1 and 2, Requirement 4 criteria 1 to 3, and Requirement 5 criterion 1 respectively.
2. THE C8 test suite SHALL use a fake Model_Client in place of C5 and SHALL open no network connection.
3. THE C8 test suite SHALL contain unit tests, each with a mocked valid reply, for a comfort check-in, an embarrassment check-in, a celebration check-in, an unclear check-in that returns `pumpkin`, and a crisis check-in with `crisis_flag` equal to `True`.
4. THE C8 test suite SHALL contain unit tests for `people` equal to `None`, for a non-empty People_List with a valid `person_requested`, and for each validation step of Requirement 8.
5. THE C8 test suite SHALL contain adversarial tests for an invalid scene id in the model reply, a `caption_id` below 0 and a `caption_id` above 5 in the model reply, a palette that the chosen scene does not offer, a `person_requested` that is not in the People_List, and a `topic_label` that echoes the Checkin_Text.
6. THE C8 test suite SHALL contain an adversarial test in which the Checkin_Text holds prompt-injection text, braces, and placeholder-like strings, and SHALL assert that the Rendered_Prompt contains the text exactly once and that the Intent_Reader returns only what the fake client returned.
7. THE C8 test suite SHALL contain an adversarial test in which the fake client raises each C5 error code `MODEL_INVALID_OUTPUT`, `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, and `MODEL_PROVIDER_ERROR`, and SHALL assert that the Intent_Reader propagates each unchanged and returns no `pumpkin` result.
8. THE C8 test suite SHALL contain Hypothesis property tests named `prop_direction_always_on_fixed_menu`, `prop_topic_label_never_raw_checkin`, `prop_schema_block_lists_every_enum_member`, and `prop_errors_and_logs_never_contain_private_content`.
9. THE C8 test suite SHALL build every Intent_And_Direction, Person, and SceneManifest from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.
10. THE C8 test suite SHALL contain a test that `intent.py` calls `generate` on the fake client and imports no provider SDK, no `os.environ` access, and no system clock function.

### Requirement 14: Verification

**User Story:** As the builder, I want one command to prove C8 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c08` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, and property checks for C8 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C8 included.
3. THE final task of the C8 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.

## Assumptions and VERIFY items

Confirmed decisions (resolved, no longer open):

- **Signature.** `read_intent(checkin_text, people, manifest, client, prompt_template)` and `load_intent_prompt(path)`. C11 consumes it.
- **Palette check.** The palette is verified against the chosen scene's `palettes` in the Scene_Manifest.
- **`person_requested`.** Strict. The prompt tells the model to return an exact name from `people` or `null`, and C8 rejects any non-null value not in `people`.
- **Topic label limits.** At most 4 words, at most 40 characters, and no run of 3 or more consecutive words copied from the Checkin_Text.
- **Crisis handling.** No keyword backstop. C8 relies on the model's `crisis_flag` only.
- **Cross-component import.** C8 may import the `ModelClient` protocol from `backend.app.models.adapter`, as C7 does.
- **Chip path.** C11 skips C8 for chip taps. C8 has no chip behavior.

Open VERIFY items:

1. **Example_Block source.** The examples must come from outside `evals/scenarios.json` and `evals/heldout/`. The held-out folder is read-denied, so the builder cannot check the overlap and a reviewer must check it manually later.
