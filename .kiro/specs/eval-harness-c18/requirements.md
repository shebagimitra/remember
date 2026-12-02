# Requirements Document

## Introduction

C18 (Eval Harness) is the script `evals/run_eval.py` plus the approach modules in `evals/baselines/`. It runs the eval scenarios against three approaches on the same note pool and the same facts: similarity ranking alone, the same small model choosing directly from the candidates, and the same small model through the full harness (C11). It repeats every scenario 3 times by default, scores each run, and saves an `EvalSummaryReport` as JSON and Markdown in `evals/results/`. The report holds raw counts and repeat consistency only. Tier: HEAVY. Rigor: FULL.

C18 follows the structure of the golden component C2 (`.kiro/specs/c2-eligibility/requirements.md`, `backend/app/harness/eligibility.py`): module header docstring, `IN` / `OUT` / `FAILS-WITH` function docstrings, a `COMPONENT: Final[str] = "C18"` constant, argument validation before any work, `AppError` with component and step, no bare `except`, and the unit / adversarial / property test layout. The requirements derive from `docs/build_guide.md` section C18 and section 1.12, `docs/blueprint.md` section 10, `docs/final_kiro_guide.md` section 7.6, and the product, tech, and harness steering rules.

Inputs: `evals/scenarios.json` (18 dev scenarios), `evals/heldout/` (read only on an explicit `--eval-heldout` run, by a human or Crew, never by a builder agent), `seed/seed.json` (people, relationships, events, chips, contributions, `demo_start_date`), C11 (`start_checkin`), and C5 (`ModelClient`). The input and output types are the existing C1 contracts `EvalScenario`, `EvalRunResult`, and `EvalSummaryReport` in `backend/app/contracts/evals.py`.

Semantics fixed by these requirements:

- Every run is identified by `(scenario_id, approach, repeat_index)`. `repeat_index` runs from 0 to `repeats - 1`.
- Verdicts are `acceptable`, `unsuitable`, `pass_correct`, and `error`. A scenario whose `acceptable` list contains `"none"` is a pass scenario.
- The `acceptable` list holds contribution ids or `"none"`. The `must_not_show` list holds contribution ids, `"any_other_sender"`, or `"all"`.
- An approach failure (provider error, timeout, invalid model output) is recorded as verdict `error`. It is never converted to `unsuitable`, `pass_correct`, or a default choice.
- Approaches choose from the same recipient pool. C18 reads the pool from the seed once per run and hands the identical objects to every approach.
- The eval measures judgment. It never writes or edits sender words. A chosen note is identified by id; revealed text is not generated or compared as model output.
- The `--eval-heldout` flag is the only way the held-out split runs. The dev run never opens, lists, stats, or globs `evals/heldout/`.
- The open items in "Open Items (VERIFY)" are reported by the builder, not resolved by it.

## Glossary

- **Eval_Runner**: the script `evals/run_eval.py` and its entry function `run_eval(...)`.
- **Approach**: one of `similarity`, `direct_small`, `harness`, or the optional `direct_large`, matching `EvalRunResult.approach`.
- **Similarity_Approach**: the baseline in `evals/baselines/` that ranks the pool by embedding similarity to the check-in text and chooses the top-ranked note, or chooses none when the top score is below the configured cut-off.
- **Direct_Small_Approach**: the baseline in `evals/baselines/` that gives the same small model the check-in text and the same candidate notes and asks it to choose one note id or none, through C5 only.
- **Harness_Approach**: the approach that runs C11 `start_checkin` and awaits its result task.
- **Direct_Large_Approach**: the optional baseline that behaves like the Direct_Small_Approach with a larger model. It runs only WHERE the `--include-direct-large` flag is supplied.
- **Scenario**: the frozen C1 model `EvalScenario`.
- **Dev_Split**: the scenarios in `evals/scenarios.json`, each with `split` equal to `dev`.
- **Heldout_Split**: the paraphrased scenarios in `evals/heldout/`, each with `split` equal to `heldout`.
- **Heldout_Flag**: the CLI flag `--eval-heldout`.
- **Pool**: the list of `Contribution` objects for the scenario's `recipient_id`, loaded from `seed/seed.json`, together with the people, relationships, and events from the same file.
- **Run_Result**: the frozen C1 model `EvalRunResult`.
- **Verdict**: the `verdict` field of a Run_Result.
- **Pass_Scenario**: a Scenario whose `acceptable` list contains `"none"`.
- **Repeats**: the number of times each (Scenario, Approach) pair runs. The default is 3.
- **Raw_Counts**: the `raw_counts` mapping of the C1 model `EvalSummaryReport`, keyed by approach and then by verdict, holding integer tallies of Run_Results.
- **Consistency_Count**: for one Approach, the number of Scenarios whose Run_Results across all Repeats carry the same Verdict. The `consistency_counts` mapping of `EvalSummaryReport` is keyed by approach.
- **Summary_Report**: the frozen C1 model `EvalSummaryReport`.
- **Report_Files**: the pair of files `evals/results/<run_id>.json` and `evals/results/<run_id>.md`.
- **Chip_Test**: a check that one fixed chip from the seed `chips` list returns a note whose index card `emotional_jobs` contains the chip's `emotional_job`, or returns the none-message.
- **Scorer**: the pure function `score(scenario, chosen_id, sender_of)` in `evals/run_eval.py` that returns a Verdict for a chosen id or `None`.
- **Model_Client**: the C5 `ModelClient` protocol, the only route to a product model.
- **Mock_Model_Client**: a deterministic test double of Model_Client that returns scripted replies with no network access.
- **Dry_Run**: a run of the Eval_Runner with the Mock_Model_Client and a deterministic mock embedder, with no network access and no key.
- **Now**: the timezone-aware `datetime` passed to every pipeline call. It is never read from the system clock.
- **Timer**: an injected callable returning monotonic nanoseconds, used only to compute `latency_ms`.
- **Pool_Size_Information**: any value, field, message, log entry, or observable behavior that reveals how many Contributions exist for a recipient or whether any exist.
- **Private_Content**: the `text`, `caption`, and `index_card` content of every Contribution, every check-in text, every prompt, and every raw model reply.
- **App_Error**: the C1 exception `AppError`, carrying `component`, `step`, `code`, `message_dev`, and `retryable`.
- **Component_Id**: the string `"C18"`, used as the `component` of every App_Error raised by the Eval_Runner.
- **Resting_Message**: the fixed string `"The demo is resting right now. Please try again in a moment."`.
- **File_Header_Checker**: the script `scripts/check_headers.py`.
- **Import_Linter**: the `import-linter` tool configured for component import isolation.
- **Verify_Runner**: the command `python scripts/verify.py`.

## Requirements

### Requirement 1: Scenario loading and validation

**User Story:** As an evaluator, I want scenarios loaded and validated once at the start, so that a malformed scenario file fails loudly before any model call is paid for.

#### Acceptance Criteria

1. WHEN the Eval_Runner starts a dev run, THE Eval_Runner SHALL load `evals/scenarios.json` and validate every entry into a Scenario.
2. IF an entry of `evals/scenarios.json` is not a valid Scenario, THEN THE Eval_Runner SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `load_scenarios`, `code` equal to `ErrorCode.VALIDATION_ERROR`, and `retryable` equal to `False`.
3. IF `evals/scenarios.json` is missing or is not valid JSON, THEN THE Eval_Runner SHALL raise an App_Error with `component` equal to Component_Id and a `step` of `load_scenarios`.
4. IF two Scenarios in one load share the same `id`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `load_scenarios`.
5. IF a dev run loads a Scenario whose `split` is not `dev`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `load_scenarios`.
6. IF a Scenario `recipient_id`, `person_filter_id`, or `event_id` does not exist in `seed/seed.json`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `validate_scenarios` before any approach runs.
7. IF an id in `acceptable` or `must_not_show` is neither `"none"`, `"any_other_sender"`, `"all"`, nor the id of a Contribution in `seed/seed.json`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `validate_scenarios` before any approach runs.
8. THE Eval_Runner SHALL raise no exception type other than App_Error for any scenario file content it rejects.
9. THE Eval_Runner SHALL use no default file path, and SHALL raise an App_Error naming the missing path WHEN a required path argument is absent.

### Requirement 2: Held-out isolation

**User Story:** As the project owner, I want the held-out split to run only when I ask for it explicitly, so that builders and dev runs can never see or tune against it.

#### Acceptance Criteria

1. WHEN the Eval_Runner runs without the Heldout_Flag, THE Eval_Runner SHALL run only the Dev_Split.
2. WHEN the Eval_Runner runs without the Heldout_Flag, THE Eval_Runner SHALL perform no open, read, list, stat, or glob operation on `evals/heldout/` or any path inside it (test `test_dev_eval_never_reads_heldout`).
3. WHEN the Heldout_Flag is supplied, THE Eval_Runner SHALL run only the Heldout_Split and SHALL NOT run the Dev_Split in the same invocation.
4. IF `--split heldout` is supplied without the Heldout_Flag, THEN THE Eval_Runner SHALL raise an App_Error with `component` equal to Component_Id, a `step` of `validate_split`, and `code` equal to `ErrorCode.VALIDATION_ERROR`, before it touches `evals/heldout/`.
5. IF the Heldout_Flag is supplied together with `--split dev`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `validate_split`.
6. IF a Scenario loaded under the Heldout_Flag has a `split` other than `heldout`, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `load_scenarios`.
7. THE Eval_Runner SHALL write no held-out check-in text, `acceptable` ids, or `must_not_show` ids to a log entry, a Report_File, or an error message.
8. THE Eval_Runner SHALL write the Summary_Report of a held-out run with `split` equal to `heldout`, and SHALL NOT overwrite or merge into a Report_File of a dev run.
9. THE Eval_Runner SHALL use no module-level code, import-time code, or path constant that opens `evals/heldout/`.
10. THE Heldout_Flag SHALL have no environment variable, config value, or default that enables it.

### Requirement 3: Identical pool and facts across approaches

**User Story:** As a reader of the write-up, I want every approach to see exactly the same notes and facts, so that the comparison is fair.

#### Acceptance Criteria

1. THE Eval_Runner SHALL load the Pool for each Scenario once per repeat and SHALL pass the identical Contribution objects to every Approach for that Scenario and repeat (test `test_eval_uses_identical_pool`).
2. THE Eval_Runner SHALL pass the same Scenario `check_in`, `recipient_id`, `person_filter_id`, Now, and the same C2-eligible candidate set to the Similarity_Approach and the Direct_Small_Approach.
3. THE Eval_Runner SHALL pass to the Harness_Approach the same Pool, the same Now, and the same `check_in`, and SHALL let C11 apply C2 to the Pool itself.
4. THE Eval_Runner SHALL apply C2 `eligible` with the same Now and the same `EventContext` to the Pool before the Similarity_Approach and Direct_Small_Approach rank or choose.
5. IF an Approach receives a Pool that differs from the Pool given to another Approach for the same Scenario and repeat, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `verify_identical_pool` before it records a Run_Result for that Scenario and repeat.
6. THE Eval_Runner SHALL give every Approach the same Model_Client configuration, including the model name from C3, for the Direct_Small_Approach and the Harness_Approach.
7. THE Eval_Runner SHALL give the Approaches no `acceptable` list, `must_not_show` list, or Scorer result.
8. WHEN an Approach is added or removed from the run list, THE Eval_Runner SHALL leave the Run_Results of the other Approaches unchanged.

### Requirement 4: Similarity baseline

**User Story:** As a reader of the write-up, I want a plain similarity baseline, so that I can see what the harness adds beyond ranking by closeness.

#### Acceptance Criteria

1. THE Similarity_Approach SHALL rank the eligible candidates by the similarity score between the embedding of the check-in text and the embedding of each candidate.
2. THE Similarity_Approach SHALL obtain embeddings only through an injected embedder callable and SHALL import no model SDK.
3. WHEN the eligible candidate set is empty, THE Similarity_Approach SHALL return `None` as the chosen id.
4. THE Similarity_Approach SHALL break score ties by the order of the candidate list, so that equal inputs give equal outputs.
5. THE Similarity_Approach SHALL return only an id that exists in the eligible candidate set it received.
6. IF the embedder raises an error, THEN THE Similarity_Approach SHALL raise an App_Error with `component` equal to Component_Id and a `step` of `similarity_embed`, and THE Eval_Runner SHALL record the Verdict `error` for that run.
7. THE Similarity_Approach SHALL read no `index_card` field marked `reveal_safe` equal to `False` as a ranking input beyond what C2 already excluded.

### Requirement 5: Direct small model baseline

**User Story:** As a reader of the write-up, I want the same small model choosing directly, so that the harness is compared with the model alone.

#### Acceptance Criteria

1. THE Direct_Small_Approach SHALL call the product model only through the C5 Model_Client.
2. THE Direct_Small_Approach SHALL parse the model reply once into a Pydantic contract with `extra="forbid"` that holds a chosen contribution id or a none choice.
3. IF the model reply names a contribution id that is not in the eligible candidate set it received, THEN THE Direct_Small_Approach SHALL raise an App_Error with a `step` of `direct_small_verify_choice`, and THE Eval_Runner SHALL record the Verdict `error` for that run.
4. IF the Model_Client raises an App_Error, THEN THE Eval_Runner SHALL record the Verdict `error` for that run and SHALL NOT substitute a none choice or any default choice.
5. THE Direct_Small_Approach SHALL use a prompt file in `backend/app/prompts/` or `evals/baselines/` that shows the exact target JSON schema and a concrete example drawn from outside the eval set.
6. THE Direct_Small_Approach SHALL send the model no `acceptable` list, `must_not_show` list, or Scorer result.
7. WHERE the `--include-direct-large` flag is supplied, THE Eval_Runner SHALL run the Direct_Large_Approach with the same candidate set, prompt, and contract as the Direct_Small_Approach and a model name supplied by the caller.

### Requirement 6: Full harness approach

**User Story:** As a reader of the write-up, I want the harness measured through the real pipeline, so that the numbers describe the product and not a copy of it.

#### Acceptance Criteria

1. THE Harness_Approach SHALL call C11 `start_checkin` and await the `result` task of the returned Checkin_Start, with the Scenario `check_in` as `text` and the Scenario `person_filter_id`.
2. WHEN C11 returns a `RevealPayload`, THE Harness_Approach SHALL identify the chosen contribution id by matching the verbatim `text` and `sender_name` of the payload to exactly one Contribution in the Pool.
3. IF a `RevealPayload` matches zero or more than one Contribution in the Pool, THEN THE Harness_Approach SHALL raise an App_Error with a `step` of `harness_identify_choice`, and THE Eval_Runner SHALL record the Verdict `error` for that run.
4. WHEN C11 returns a `NonePayload`, THE Harness_Approach SHALL return `None` as the chosen id.
5. WHEN C11 returns an `ErrorPayload` or a `CrisisPayload`, THE Eval_Runner SHALL record the Verdict `error` for that run with `chosen_id` equal to `None`.
6. THE Harness_Approach SHALL modify no prompt, threshold, shortlist, or payload that C11 produced.
7. WHEN the Chip_Test runs the Harness_Approach, THE Harness_Approach SHALL call C11 with `chip_id` set and `text` unset.

### Requirement 7: Scoring

**User Story:** As an evaluator, I want each run scored by a small pure function against the stated answers, so that the verdicts are explainable and testable.

#### Acceptance Criteria

1. WHEN the chosen id is in the Scenario `acceptable` list and is not excluded by `must_not_show`, THE Scorer SHALL return `acceptable`.
2. WHEN the Scenario is a Pass_Scenario and the chosen id is `None`, THE Scorer SHALL return `pass_correct`.
3. WHEN the chosen id is in the Scenario `must_not_show` list, THE Scorer SHALL return `unsuitable`.
4. WHEN `must_not_show` contains `"all"` and the chosen id is not `None`, THE Scorer SHALL return `unsuitable`.
5. WHEN `must_not_show` contains `"any_other_sender"` and the chosen id belongs to a Contribution whose `sender_id` differs from the sender of every id in `acceptable`, THE Scorer SHALL return `unsuitable`.
6. WHEN the chosen id is not `None`, is not in `acceptable`, and is not excluded by `must_not_show`, THE Scorer SHALL return `unsuitable`.
7. WHEN the Scenario is not a Pass_Scenario and the chosen id is `None`, THE Scorer SHALL return `unsuitable`.
8. WHEN the Scenario is a Pass_Scenario and the chosen id is not `None`, THE Scorer SHALL return `unsuitable`.
9. THE Scorer SHALL return exactly one of `acceptable`, `unsuitable`, or `pass_correct` for every valid input, and SHALL NOT return `error`.
10. THE Scorer SHALL be a pure function with no I/O, no model call, and no clock read.
11. IF the chosen id is not `None` and is not the id of a Contribution in the Pool, THEN THE Scorer SHALL raise an App_Error with `component` equal to Component_Id and a `step` of `score_run`.
12. WHEN the Scenario `acceptable` list is empty, THE Eval_Runner SHALL raise an App_Error with a `step` of `validate_scenarios`.
13. FOR ALL Scenarios and chosen ids, THE Scorer SHALL return `acceptable` or `pass_correct` only WHEN no `must_not_show` rule excludes the chosen id (property `prop_forbidden_never_scores_acceptable`).

### Requirement 8: Repeats and consistency

**User Story:** As a reader of the write-up, I want each scenario run several times with the agreement counted, so that a lucky single run is not mistaken for a reliable one.

#### Acceptance Criteria

1. THE Eval_Runner SHALL run every (Scenario, Approach) pair exactly Repeats times, with `repeat_index` values 0 to Repeats minus 1.
2. WHERE the `--repeats` argument is not supplied, THE Eval_Runner SHALL use Repeats equal to 3.
3. IF `--repeats` is not an integer of at least 1, THEN THE Eval_Runner SHALL raise an App_Error with `component` equal to Component_Id and a `step` of `validate_repeats`.
4. THE Eval_Runner SHALL compute the Consistency_Count of each Approach as the number of Scenarios whose Run_Results have one identical Verdict across all Repeats.
5. THE Eval_Runner SHALL treat a Scenario with Verdict `error` in any Repeat as inconsistent for that Approach.
6. THE Eval_Runner SHALL record `repeats` in the Summary_Report equal to the Repeats actually run.
7. THE Eval_Runner SHALL run each Repeat with a fresh sandbox copy of the Pool, so that no Repeat reads state written by another Repeat or by another Approach.
8. FOR ALL sets of Run_Results, the sum of the Raw_Counts of one Approach SHALL equal the number of Scenarios times Repeats (property `prop_counts_sum_to_runs`).

### Requirement 9: Raw-count reporting

**User Story:** As the author of the write-up, I want only raw tallies in the report, so that no public claim rests on an inflated or rounded percentage.

#### Acceptance Criteria

1. THE Eval_Runner SHALL build the Summary_Report with `raw_counts` mapping each Approach to the integer count of Run_Results per Verdict, including Verdict `error` (test `test_eval_reports_raw_counts`).
2. THE Eval_Runner SHALL include in `raw_counts` an entry for every Verdict of every Approach that ran, with the value 0 for a Verdict that did not occur.
3. THE Eval_Runner SHALL write no percentage, rate, ratio, rank, score, or average in the JSON Report_File or the Markdown Report_File.
4. THE Eval_Runner SHALL write in the Markdown Report_File each tally as a whole number together with the number of runs it is out of, in the form `n of m`.
5. THE Eval_Runner SHALL write the Consistency_Count in the Markdown Report_File in the form `n of m scenarios with identical verdicts across r repeats`.
6. THE Eval_Runner SHALL report the Verdict `error` as its own tally and SHALL NOT fold `error` into `unsuitable`, into the total of another Verdict, or into a denominator that excludes it.
7. THE Eval_Runner SHALL set `model_name` in the Summary_Report to the model name from the C3 model config.
8. THE Summary_Report SHALL contain no Scenario `check_in`, no contribution text, no index card content, and no chosen id.
9. FOR ALL runs, the JSON Report_File SHALL parse back with `EvalSummaryReport.model_validate_json` into a model equal to the one written (round-trip property `prop_report_round_trip`).
10. THE Eval_Runner SHALL render the Markdown Report_File from the Summary_Report by a pure function, and the same Summary_Report SHALL always render the same Markdown text.
11. THE Eval_Runner SHALL include in the Markdown Report_File the sentence stating that the counts are raw tallies out of the stated number of runs and are not rates.

### Requirement 10: Result persistence

**User Story:** As a reviewer, I want each run saved under a unique name, so that earlier results are never lost or silently replaced.

#### Acceptance Criteria

1. WHEN a run finishes, THE Eval_Runner SHALL write the Report_Files into `evals/results/`.
2. THE Eval_Runner SHALL derive `run_id` from the run split and the injected Now so that two runs with different Now values do not share a `run_id`.
3. IF a Report_File with the same `run_id` already exists, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `write_report` and SHALL NOT overwrite it.
4. IF `evals/results/` does not exist, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `write_report` and SHALL NOT create a different directory.
5. THE Eval_Runner SHALL write each Report_File completely or not at all, so that a failed write leaves no partial file.
6. WHERE the `--save-runs` flag is supplied, THE Eval_Runner SHALL also write the list of Run_Results as `evals/results/<run_id>.runs.json`, containing `scenario_id`, `approach`, `repeat_index`, `chosen_id`, `verdict`, and `latency_ms`.
7. THE Eval_Runner SHALL leave `evals/results/` free of held-out check-in text.

### Requirement 11: Chip tests

**User Story:** As a product owner, I want each request chip tested, so that a one-tap request returns a fitting note or the none-message.

#### Acceptance Criteria

1. WHEN the Eval_Runner runs a split, THE Eval_Runner SHALL also run one Chip_Test for each chip in the `chips` list of `seed/seed.json` for the recipient `p_maya`, with the same Repeats and the same Pool.
2. THE Eval_Runner SHALL score a Chip_Test as `acceptable` WHEN the chosen note has an index card whose `emotional_jobs` contains the `emotional_job` of the chip.
3. THE Eval_Runner SHALL score a Chip_Test as `pass_correct` WHEN the chosen id is `None`.
4. THE Eval_Runner SHALL score a Chip_Test as `unsuitable` WHEN the chosen note has an index card whose `emotional_jobs` does not contain the `emotional_job` of the chip.
5. THE Eval_Runner SHALL write the Chip_Test tallies into a second Summary_Report whose `split` is the run split followed by `_chips`, in its own Report_Files.
6. THE Eval_Runner SHALL read the chip list from `seed/seed.json` and SHALL define no chip of its own.
7. IF a chip in `seed/seed.json` has no matching `ChipDefinition` available to C11, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `load_chips`.

### Requirement 12: Typed failures and no silent fallbacks

**User Story:** As a developer, I want every eval failure to be loud, typed, and counted, so that a broken run cannot look like a good result.

#### Acceptance Criteria

1. IF an Approach raises an App_Error for one run, THEN THE Eval_Runner SHALL record a Run_Result with Verdict `error`, `chosen_id` equal to `None`, and the measured `latency_ms`, and SHALL continue with the next run.
2. IF an Approach raises an exception that is not an App_Error, THEN THE Eval_Runner SHALL wrap it in an App_Error with `component` equal to Component_Id and a `step` of `run_approach`, and record Verdict `error`.
3. WHEN at least one Run_Result has Verdict `error`, THE Eval_Runner SHALL still write the Report_Files and SHALL exit with a non-zero status.
4. THE Eval_Runner SHALL print the Resting_Message to the user for a provider error, and SHALL print the `component`, `step`, and `code` of the App_Error to the developer log.
5. THE Eval_Runner SHALL contain no bare `except`, no swallowed exception, and no default or fallback value that replaces a missing model reply, a missing file, or a missing argument.
6. THE Eval_Runner SHALL read no environment variable and SHALL obtain the model name and API key only through the C3 config accessors.
7. THE Eval_Runner SHALL call no product model SDK and SHALL reach every product model only through C5.
8. THE `message_dev` of every App_Error raised by the Eval_Runner SHALL contain no Private_Content and no Pool_Size_Information.

### Requirement 13: Injected time and latency

**User Story:** As a tester, I want time to be a parameter, so that runs are reproducible and the demo clock drives the date.

#### Acceptance Criteria

1. THE Eval_Runner SHALL use the `--now` argument as Now, or the `demo_start_date` of `seed/seed.json` WHEN `--now` is not supplied.
2. IF `--now` is not an ISO-8601 timestamp with a timezone offset, THEN THE Eval_Runner SHALL raise an App_Error with a `step` of `validate_now`.
3. THE Eval_Runner SHALL contain no call to `datetime.now`, `datetime.utcnow`, `date.today`, or `time.time`.
4. THE Eval_Runner SHALL compute `latency_ms` as a non-negative integer from the injected Timer.
5. WHEN a Dry_Run supplies a deterministic Timer, THE Eval_Runner SHALL record the same `latency_ms` values on every execution.

### Requirement 14: No count or existence leakage

**User Story:** As a recipient, I want the eval tooling to reveal nothing about how many notes exist for me, so that the hard rule holds in every tool the project ships.

#### Acceptance Criteria

1. THE Summary_Report SHALL contain no field that reports the number of Contributions in a Pool or whether a Pool is empty.
2. THE Eval_Runner SHALL emit no log entry, print output, or Markdown text that contains Pool_Size_Information.
3. THE Eval_Runner SHALL keep the number of Scenarios and the number of Repeats in the Markdown Report_File separate from any statement about Contribution counts.
4. THE Eval_Runner SHALL record no Run_Result field and no report field that names a contribution id other than in the optional `.runs.json` file of Requirement 10, criterion 6.
5. WHEN the same Scenario is run against two Pools that differ only in additional ineligible Contributions, THE Eval_Runner SHALL produce the same Verdict for the Scorer input, so that scoring is independent of Pool size.

### Requirement 15: Dry-run with a deterministic mock

**User Story:** As a builder, I want the whole eval to run offline with scripted replies, so that the harness is tested without keys, cost, or flakiness.

#### Acceptance Criteria

1. WHEN the Eval_Runner runs with the Mock_Model_Client and the mock embedder, THE Eval_Runner SHALL complete a full Dry_Run of the Dev_Split with no network access and no API key.
2. WHEN the Dry_Run executes twice with the same inputs, THE Eval_Runner SHALL produce equal Summary_Reports and equal Markdown text.
3. THE Dry_Run SHALL run every Approach for every dev Scenario for every Repeat, and the sum of `raw_counts` for each Approach SHALL equal 18 times Repeats.
4. THE Mock_Model_Client SHALL answer by scripted reply keyed on the call, and SHALL include at least one scripted invalid reply so that the Verdict `error` path is exercised.
5. THE Dry_Run SHALL read no file in `evals/heldout/` (test `test_dev_eval_never_reads_heldout`).
6. THE Eval_Runner SHALL accept the Model_Client, the embedder, the Timer, Now, and the output directory as arguments of `run_eval(...)`, so that the Dry_Run needs no patching of module state.

### Requirement 16: Golden-component structure and project constraints

**User Story:** As the author of later components, I want C18 to copy the C2 conventions, so that the eval code reads like the rest of the codebase.

#### Acceptance Criteria

1. THE `evals/run_eval.py` module and every module in `evals/baselines/` SHALL begin with the module header docstring required by the File_Header_Checker, containing the fields `Purpose`, `Input`, `Output`, `Called by`, `Calls`, and `If it breaks check`.
2. EVERY public function of C18 SHALL carry a docstring with `IN`, `OUT`, and `FAILS-WITH` sections.
3. THE Eval_Runner SHALL define `COMPONENT: Final[str] = "C18"`.
4. THE Eval_Runner SHALL import only the Python standard library, `backend.app.contracts`, the C3 config accessors, the C4 or C14 seed and sandbox loaders, the C5 `ModelClient`, and the C11 `start_checkin` and `PipelineResources` types, and SHALL import no other component module.
5. WHERE a new Pydantic model is defined in C18, THE Eval_Runner SHALL define it with `extra="forbid"` and frozen semantics, based on the C1 `ContractModel`.
6. WHEN the Import_Linter runs, THE Import_Linter SHALL report no violation for `evals/run_eval.py` or `evals/baselines/`.
7. WHEN the File_Header_Checker runs, THE File_Header_Checker SHALL report no violation for any C18 source file or test file.
8. THE C18 source files SHALL pass `ruff` and strict `mypy` or `pyright` type checking with fully annotated parameters and return types.
9. THE C18 test suite SHALL use the layout `backend/tests/unit/test_c18_eval.py`, `backend/tests/adversarial/test_c18_eval_adversarial.py`, `backend/tests/property/test_c18_eval.py`, and `backend/tests/integration/test_c18_eval_dry_run.py`.
10. THE C18 test suite SHALL build every Scenario, Contribution, and Summary_Report from C1 fixture builders or Hypothesis strategies that produce valid C1 models, and SHALL NOT define fields that C1 does not define.

### Requirement 17: CLI and verify integration

**User Story:** As an operator, I want one command line for dev and held-out runs, so that hooks and humans run the same code.

#### Acceptance Criteria

1. THE Eval_Runner SHALL accept the arguments `--split`, `--eval-heldout`, `--repeats`, `--now`, `--include-direct-large`, `--save-runs`, and `--dry-run`.
2. WHEN `python evals/run_eval.py --split dev` runs, THE Eval_Runner SHALL run the Dev_Split exactly as `python scripts/verify.py --eval-dev` does.
3. WHEN `python evals/run_eval.py --eval-heldout` runs, THE Eval_Runner SHALL run the Heldout_Split as defined in Requirement 2.
4. IF an unknown argument is supplied, THEN THE Eval_Runner SHALL exit with a non-zero status and an error that names the unknown argument.
5. THE Eval_Runner SHALL return exit status 0 only WHEN all Run_Results have a Verdict other than `error` and both Report_Files were written.
6. THE `scripts/verify.py --eval-heldout` option SHALL invoke the Eval_Runner with the Heldout_Flag, and SHALL NOT invoke it with `--split heldout` alone.

### Requirement 18: Test coverage and invariant mapping

**User Story:** As a reviewer, I want each invariant tied to a named test, so that I can see at a glance that every rule is enforced.

#### Acceptance Criteria

1. THE C18 test suite SHALL contain a test named `test_eval_uses_identical_pool` that satisfies Requirement 3, criterion 1.
2. THE C18 test suite SHALL contain a test named `test_eval_reports_raw_counts` that satisfies Requirement 9, criteria 1 to 6.
3. THE C18 test suite SHALL contain a test named `test_dev_eval_never_reads_heldout` that satisfies Requirement 2, criterion 2 and Requirement 15, criterion 5, by recording every file-system access attempted during a Dry_Run and asserting that none targets `evals/heldout/`.
4. THE C18 test suite SHALL contain unit tests of the Scorer for the verdicts `acceptable`, `unsuitable`, and `pass_correct`, covering Requirement 7, criteria 1 to 8, including the `"none"`, `"all"`, and `"any_other_sender"` forms.
5. THE C18 test suite SHALL contain an integration test that runs a full Dry_Run with the Mock_Model_Client and checks Requirement 15, criteria 1 to 4.
6. THE C18 test suite SHALL contain adversarial tests that cover: `--split heldout` without the Heldout_Flag; the Heldout_Flag together with `--split dev`; a scenario file that names a path inside `evals/heldout/`; a held-out scenario placed in the dev file; and a `.runs.json` or report that would contain held-out text.
7. THE C18 test suite SHALL contain a Hypothesis property test `prop_forbidden_never_scores_acceptable` for Requirement 7, criterion 13.
8. THE C18 test suite SHALL contain a Hypothesis property test `prop_counts_sum_to_runs` for Requirement 8, criterion 8.
9. THE C18 test suite SHALL contain a Hypothesis property test `prop_report_round_trip` for Requirement 9, criterion 9, and a round-trip test for the parse of `evals/scenarios.json` into Scenarios.
10. THE C18 test suite SHALL contain a property test that adding ineligible Contributions to the Pool leaves the Scorer input and Verdict unchanged (Requirement 14, criterion 5).
11. THE C18 test suite SHALL contain tests that an approach error becomes Verdict `error` and a non-zero exit status (Requirement 12, criteria 1 to 3), and that no Run_Result is `unsuitable` or `pass_correct` because of an error.
12. THE C18 test suite SHALL contain a source-rule test that `evals/run_eval.py` and `evals/baselines/` contain no environment read, no bare `except`, no system clock call, no direct model SDK import, and no string `evals/heldout` outside the single guarded loader function.
13. THE C18 test suite SHALL NOT read the contents of `evals/heldout/`, and every held-out test SHALL use a temporary directory with synthetic scenario files.
14. THE C18 verification SHALL NOT include mutation testing.

### Requirement 19: Verification

**User Story:** As the builder, I want one command to prove C18 is done, so that completion is checked and not claimed.

#### Acceptance Criteria

1. WHEN `python scripts/verify.py --component c18` runs, THE Verify_Runner SHALL run the lint, type, header, secret, import, unit, adversarial, property, and integration checks for C18 and exit with status 0.
2. WHEN `python scripts/verify.py` runs, THE Verify_Runner SHALL exit with status 0 with C18 included.
3. THE final task of the C18 task list SHALL run `python scripts/verify.py` and record its complete output verbatim in the completion report.

## Open Items (VERIFY) — resolved in design.md

These items were not requirements. They have been resolved by the project owner and recorded
in `design.md` ("Open Item Resolutions"). Acceptance criteria and numbering above are
unchanged; this section records the resolution reached for each item.

1. **Embedder route — resolved.** The Similarity_Approach uses a local, pure-Python TF-IDF and
   cosine-similarity embedder. C5 is not modified, and no product model call is made for the
   `similarity` approach. See design.md, "evals/baselines/similarity.py".
2. **`RevealPayload` carries no contribution id — resolved, accepted as specified.** Requirement
   6 identifies the choice by verbatim `text` and `sender_name` (and `caption`/`media_url`). A
   zero-match or multi-match result is recorded as Verdict `error`, never a guess. No C1 change
   is made. See design.md, "evals/baselines/harness.py".
3. **A missed pass — resolved, accepted as specified.** Requirement 7, criterion 7 stands: a
   `none` answer on a scenario with `acceptable` ids scores `unsuitable`, matching the existing
   `EvalRunResult.verdict` enum. No C1 change is made.
4. **Chip tests across approaches — resolved.** The Chip_Test runs the Harness_Approach only,
   since it is the only approach with a real `chip_id` path (Requirement 6, criterion 7). The
   Similarity_Approach and Direct_Small/Large_Approach are not run against chips. See
   design.md, "Chip tests".
5. **Chip contract mismatch — resolved.** `preset_intent` for the eval's `ChipDefinition`
   objects comes unchanged from the C14 `load_seed(...).chips` tuple, the same one C11 uses in
   production. C18 defines no chip of its own. See design.md, "Chip tests".
6. **`scripts/verify.py` edit — approved.** The `--eval-heldout` branch now invokes
   `evals/run_eval.py --eval-heldout` instead of `evals/run_eval.py --split heldout`. See
   design.md, "scripts/verify.py".
7. **`run_id` format and `Id` type — resolved.** No C1 change is made. `run_id` is built as
   `f"{split}-{now:%Y%m%dT%H%M%SZ}"` (UTC), which satisfies the existing `Id` pattern
   (`^\S+$`, non-empty, no NUL). See design.md, "run_id format".
8. **Import-linter scope — resolved.** `evals` is added to import-linter as its own root
   package, with an explicit forbidden-modules contract naming the C18-internal harness
   modules it must not import. See design.md, "Import-linter scope for evals/".
9. **Held-out sandbox path — resolved.** Held-out scenario id references are validated against
   `seed/seed.json` exactly as dev scenario ids are (Requirement 1, criteria 6-7); an unknown id
   is a hard `AppError` with no special-cased leniency for the held-out split. See design.md,
   "Held-out ids reference seed contributions".
