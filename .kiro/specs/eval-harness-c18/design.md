# Design Document: C18 Eval Harness

## Overview

C18 is `evals/run_eval.py` (the `Eval_Runner`, entry function `run_eval(...)`) plus three
baseline modules in `evals/baselines/`: `similarity.py`, `direct_model.py`, and `harness.py`.
It runs every dev (or held-out) scenario through all configured approaches on an identical
candidate pool, scores each run with a pure `score(...)` function, tallies raw counts and
repeat-consistency, and writes an `EvalSummaryReport` as JSON and Markdown.

C18 follows the structure of C2 (`backend/app/harness/eligibility.py`): module header
docstrings, `IN`/`OUT`/`FAILS-WITH` function docstrings, `COMPONENT: Final[str] = "C18"`,
input validation before any work, `AppError` with component and step, no bare `except`.

This design resolves the nine "Open Items (VERIFY)" from requirements.md as directed by the
project owner. Each resolution is called out explicitly in the relevant section below and
summarized in "Open Item Resolutions".

## Architecture

```mermaid
flowchart TD
    CLI["CLI args\n(--split, --eval-heldout, --repeats, --now,\n--include-direct-large, --save-runs, --dry-run)"] --> RE[run_eval]
    RE --> LS[load_scenarios]
    LS --> VS[validate_scenarios]
    VS --> LC[load_chips]
    RE --> LP[load_pool per scenario/repeat]
    LP -->|Pool, now, EventContext| ELIG[C2 eligible]
    ELIG --> SIM[Similarity_Approach]
    ELIG --> DIR[Direct_Small/Large_Approach]
    LP -->|Pool, now, check_in| HARN[Harness_Approach -> C11 start_checkin]
    SIM --> SCORE[score]
    DIR --> SCORE
    HARN --> SCORE
    SCORE --> AGG[aggregate raw_counts + consistency_counts]
    AGG --> REPORT[EvalSummaryReport]
    REPORT --> WRITE["write .json + .md to evals/results/"]
```

Process boundary: `run_eval(...)` is a single-process, async-driven script. Each
`(scenario, approach, repeat)` cell is one awaited call. There is no subprocess or worker pool;
Repeats are sequential per `(scenario, approach)` so the "fresh sandbox copy of the Pool per
repeat" rule (Requirement 8.7) is satisfied by re-loading/cloning the Pool from `seed/seed.json`
rather than by reusing mutable state.

### Module layout

```text
evals/
  run_eval.py                 # Eval_Runner: CLI, load/validate, orchestration, aggregation, I/O
  baselines/
    __init__.py
    similarity.py              # Similarity_Approach (local TF-IDF, no model call)
    direct_model.py            # Direct_Small_Approach / Direct_Large_Approach (via C5)
    harness.py                 # Harness_Approach (via C11 start_checkin)
    prompt.py                  # loads the prompt file + builds the candidate payload
backend/app/prompts/
  c18_direct_choice.md         # prompt file for Direct_Small/Large (schema + worked example)
```

`evals/baselines/` holds only pure-ish approach functions (`async def choose(...)`), each
taking the Pool, `check_in`, `now`, and (for the model approaches) a `ModelClient`. None of
the three modules import `evals/run_eval.py`; `run_eval.py` imports all three. This keeps the
dependency graph a simple tree, which matters for the import-linter scoping decision below.

## Components and Interfaces

### `evals/run_eval.py`

```python
COMPONENT: Final[str] = "C18"

async def run_eval(
    *,
    split: Literal["dev", "heldout"],
    repeats: int,
    now: datetime,
    model_client: ModelClient,
    embedder: Callable[[str], list[float]],
    timer: Callable[[], int],
    output_dir: Path,
    scenarios_path: Path,
    seed_path: Path,
    resources: PipelineResources,
    include_direct_large: bool = False,
    direct_large_client: ModelClient | None = None,
    save_runs: bool = False,
) -> EvalRunOutcome: ...
```

`EvalRunOutcome` is a small frozen dataclass (`summary: EvalSummaryReport`,
`chip_summary: EvalSummaryReport`, `run_results: tuple[EvalRunResult, ...]`,
`exit_status: int`) returned to the CLI wrapper, which turns `exit_status` into `sys.exit(...)`.
Everything the Dry_Run needs (`model_client`, `embedder`, `timer`, `now`, `output_dir`) is a
parameter, per Requirement 15.6 — `run_eval` reads no module-level mutable state.

Internal functions (all pure except where noted), named by their `step` in `AppError`:

- `_load_scenarios(scenarios_path, split) -> tuple[EvalScenario, ...]` — step `load_scenarios`.
- `_validate_scenarios(scenarios, seed) -> None` — step `validate_scenarios`.
- `_validate_split_args(split, eval_heldout) -> None` — step `validate_split`.
- `_validate_repeats(repeats) -> int` — step `validate_repeats`.
- `_validate_now(raw_now) -> datetime` — step `validate_now` (CLI parsing only; the library
  entry point takes `now: datetime` directly and is already validated by the caller).
- `_load_pool(seed, scenario) -> tuple[Contribution, ...]` — reads `seed/seed.json` once per
  process via C14 `load_seed`, then filters to the scenario's `recipient_id`; returns a fresh
  tuple (new list object, same immutable `Contribution` instances — see "Identical pool" below).
- `_verify_identical_pool(pool_a, pool_b) -> None` — step `verify_identical_pool`.
- `score(scenario, chosen_id, sender_of) -> Verdict` — pure, no I/O (Requirement 7).
- `_run_one(scenario, approach_name, repeat_index, pool, now, timer, ...) -> EvalRunResult`.
- `_aggregate(run_results) -> tuple[dict[str, dict[str, int]], dict[str, int]]` — `raw_counts`,
  `consistency_counts`.
- `_render_markdown(report: EvalSummaryReport) -> str` — pure function (Requirement 9.10).
- `_write_reports(report, markdown, output_dir) -> None` — step `write_report`, atomic
  (write to a temp file in `evals/results/` then `os.replace`).
- `_run_chip_tests(resources, pool_by_recipient, ...) -> EvalSummaryReport` — Chip_Test loop.
- `_load_chip_resources(seed) -> tuple[ChipDefinition, ...]` — step `load_chips`.

### `evals/baselines/similarity.py` — resolves Open Item 1

**Decision (Open Item 1 — embedder route): the similarity baseline uses a local, pure-Python
TF-IDF + cosine-similarity embedder. C5 is not modified. No product model call is made for the
`similarity` approach.**

```python
def tfidf_embed(texts: Mapping[str, str]) -> Callable[[str], list[float]]: ...

async def choose(
    *, check_in: str, candidates: Sequence[Contribution], embedder: Callable[[str], list[float]]
) -> str | None: ...
```

`tfidf_embed` is built once per `(scenario, repeat)` from the check-in text plus every eligible
candidate's `text` (and `caption`, if present), producing the shared vocabulary; this is the
"injected embedder callable" of Requirement 4.2 — `similarity.py` itself never reads
`index_card` fields marked `reveal_safe=False` beyond what C2 already excluded (Requirement
4.7), because it only ever sees `text`/`caption` of the candidates C2 already filtered.
`choose` computes cosine similarity between the check-in vector and each candidate vector,
picks the arg-max (first in list order on a tie, Requirement 4.4), and returns `None` when
`candidates` is empty (Requirement 4.3) or when the arg-max score is 0.0 (no overlapping terms
— configured cut-off). Any exception from `embedder` is caught at exactly one point and
re-raised as `AppError(component="C18", step="similarity_embed", ...)` (Requirement 4.6); no
other exception type escapes `choose`.

### `evals/baselines/direct_model.py`

```python
class DirectChoice(ContractModel):
    """model_config extra='forbid', frozen — the one shape the model may reply with."""
    chosen_id: Id | None

async def choose(
    *, check_in: str, candidates: Sequence[Contribution], client: ModelClient, prompt: str
) -> str | None: ...
```

Calls `client.generate(task="c18_direct_choice", prompt=rendered_prompt,
response_model=DirectChoice)` — the only call into C5 (Requirement 5.1). The prompt is
rendered from `backend/app/prompts/c18_direct_choice.md`, which embeds the literal JSON schema
of `DirectChoice` and one worked example drawn from a note outside `evals/scenarios.json` and
`evals/heldout/` (a short synthetic example written directly into the prompt file, satisfying
Requirement 5.5 without touching the held-out split). If `DirectChoice.chosen_id` is not
`None` and not in the id set of `candidates`, `choose` raises `AppError(step=
"direct_small_verify_choice", ...)` (Requirement 5.3). `direct_model.choose` is reused for
`direct_large` with a different `client` (Requirement 5.7); the approach name, not the module,
distinguishes them in `EvalRunResult.approach`.

### `evals/baselines/harness.py`

```python
async def choose(
    *, scenario: EvalScenario, pool: Sequence[Contribution], now: datetime,
    client: ModelClient, resources: PipelineResources, chip_id: str | None = None,
) -> str | None: ...
```

Builds a `CheckinRequest` (`text=scenario.check_in, chip_id=None` or the reverse for a
Chip_Test, per Requirement 6.7), calls C11 `start_checkin(request, now, store, client,
resources, checkin_id)`, and `await`s `result`. On a `RevealPayload`, it scans `pool` for
exactly one `Contribution` whose `(sender_name-resolved sender, text, caption, media_url)`
matches the payload's `(sender_name, text, caption, media_url)` verbatim; zero or more than
one match raises `AppError(step="harness_identify_choice", ...)` (Requirement 6.3). A
`NonePayload` returns `None`. An `ErrorPayload` or `CrisisPayload` is translated by the caller
(`run_eval._run_one`) into `verdict="error"` with `chosen_id=None` (Requirement 6.5) —
`harness.choose` itself raises nothing for these two payload kinds; it returns a small
discriminated result (`HarnessOutcome`) that `_run_one` maps to a Verdict, so `harness.py`
never has to invent an `AppError` for a payload C11 already validated.

**Decision (Open Item 2 — `RevealPayload` carries no contribution id): accepted as specified
in Requirement 6.2/6.3.** No C1 change is made. Matching is verbatim-field based; the "zero or
two matches" case is treated as a harness-identification failure (`error`), never as a guess.

### CLI wrapper (`if __name__ == "__main__":` block of `run_eval.py`)

Parses the arguments of Requirement 17.1, resolves `now` via `_validate_now` (Requirement
13.1/13.2, default `demo_start_date` from the loaded `SeedData.initial_now`), builds the real
`ModelClient` from C5 using `get_model_config()` from C3, builds the production embedder
(`tfidf_embed`, see Open Item 1), builds `PipelineResources` from the C14-loaded
`SeedData.chips` plus the two prompt files C11 already needs, and calls `run_eval(...)`.
Unknown CLI arguments are rejected by `argparse` itself (`parser.parse_args()` with no
`allow_abbrev`), satisfying Requirement 17.4 with no additional code.

### `scripts/verify.py` — resolves Open Item 6

**Decision (Open Item 6 — approved): `scripts/verify.py` is edited.** The `--eval-heldout`
branch changes from invoking `run_eval.py --split heldout` to invoking it with the explicit
flag only:

```python
if args.eval_dev:
    return 0 if run_cmd("eval-dev", [sys.executable, "evals/run_eval.py", "--split", "dev"]) else 1
if args.eval_heldout:
    return 0 if run_cmd("eval-heldout", [sys.executable, "evals/run_eval.py", "--eval-heldout"]) else 1
```

`--split heldout` is no longer passed by `verify.py`; the Eval_Runner's own CLI validation
(Requirement 2.4) means a bare `--split heldout` invocation (from anywhere else) still fails
loudly. This is a one-line change to a file outside C18's own module list; it is called out
here because the project owner approved it explicitly, and the C18 task list's final
verification step exercises it.

## Data Models

C18 defines no new C1 contract. It uses, unmodified:

- `EvalScenario`, `EvalRunResult`, `EvalSummaryReport` (`backend/app/contracts/evals.py`).
- `Contribution`, `Person`, `EventContext` (eligibility input).
- `ChipDefinition`, `CheckinRequest`, `RevealPayload`, `NonePayload`, `ErrorPayload`,
  `CrisisPayload` (consumed, not produced).
- `AppError`, `ErrorInfo`, `ErrorCode`.

Two new, C18-local, frozen `extra="forbid"` Pydantic models, both subclassing `ContractModel`
per Requirement 16.5:

```python
class DirectChoice(ContractModel):
    chosen_id: Id | None


class HarnessOutcome(ContractModel):
    """Internal mapping of a CheckinResult payload to a Verdict-shaped outcome."""
    chosen_id: Id | None
    verdict_override: Literal["error"] | None
```

No new dataclass is added to the public contract surface; `EvalRunOutcome` (the `run_eval`
return value) is a plain `@dataclass(frozen=True)` in `evals/run_eval.py`, like C11's
`CheckinStart`, because it is purely an internal/test-facing carrier, not a cross-boundary
contract.

### `run_id` format — resolves Open Item 7

**Decision (Open Item 7 — accepted, conservative): `run_id` and `EvalSummaryReport.split` both
satisfy the C1 `Id` type (`^\S+$`, no NUL, non-empty) as already defined — no change to C1.**
`run_id` is built as `f"{split}-{now:%Y%m%dT%H%M%SZ}"` (e.g. `dev-20240115T093000Z`,
`heldout-20240115T093000Z`, or `dev_chips-20240115T093000Z` for the Chip_Test report), using
`now.astimezone(UTC)` before formatting so two runs with different `now` values never collide
(Requirement 10.2) and the string always matches `\S+` (no spaces, colons, or NUL). The
Chip_Test's `EvalSummaryReport.split` is the run split with `_chips` appended (Requirement
11.5), e.g. `dev_chips` — this is still a valid `Id`/`Label` since `Id` permits underscores.

### Import-linter scope for `evals/` — resolves Open Item 8

**Decision (Open Item 8 — accepted, conservative): `evals/` is added to import-linter as an
additional root package, with its own independence contract, rather than folding it into
`backend.app`.** `pyproject.toml` gains:

```toml
[tool.importlinter]
root_packages = ["backend.app", "evals"]

[[tool.importlinter.contracts]]
name = "C18 eval harness imports only contracts, C3, C14 loader, C5 client types, and C11 types"
type = "forbidden"
source_modules = ["evals"]
forbidden_modules = [
    "backend.app.harness.pipeline_internal",
    "backend.app.harness.fit",
    "backend.app.harness.filter",
    "backend.app.harness.intent",
    "backend.app.harness.trust",
    "backend.app.harness.index_card",
]
```

This is the conservative, fail-loud option: rather than widen `backend.app`'s own contract (and
risk silently permitting some other out-of-tree package to import harness internals), `evals`
gets its own named root package and an explicit forbidden-modules list naming every harness
module C18 must not reach into. C18 may still import `backend.app.contracts.*`,
`backend.app.config` (C3), `backend.app.demo.seed_loader` (C14), `backend.app.models.adapter`
(C5's `ModelClient` type only, never a concrete SDK client), `backend.app.harness.eligibility`
(C2 — explicitly allowed by Requirement 3.4), and `backend.app.harness.pipeline` (C11's
`start_checkin`/`PipelineResources`/`CheckinStart`), matching Requirement 16.4 verbatim.

## Chip tests — resolves Open Items 4 and 5

**Decision (Open Item 4 — accepted, conservative): the Chip_Test runs the Harness_Approach
only.** The Similarity_Approach and Direct_Small/Large_Approach have no chip concept in their
own contract (they take `check_in: str`), and inventing a text stand-in for a chip for those
two approaches would silently compare "a baseline answering free text" against "the harness
answering a chip," which is not a fair or meaningful comparison and was flagged in the
requirements as unconfirmed. Restricting the Chip_Test to the one approach that has a real
`chip_id` path (Requirement 6.7) is the conservative reading of Requirement 11: it tests the
thing the hard rule is about (one-tap request chips produce a fitting note or the none-message)
without fabricating baseline inputs. `EvalSummaryReport.raw_counts` for the chip report
therefore has a single approach key, `"harness"`.

**Decision (Open Item 5 — accepted, conservative): `preset_intent` for the eval's chip
resources comes from the same C14 `load_seed(...).chips` tuple C11 already uses in
production**, built by `seed_loader._parse_chips` from the fixed `_CHIP_PRESETS` table (visible
at `backend/app/demo/seed_loader.py:252`). C18 defines no chip of its own (Requirement 11.6)
and performs no separate preset derivation — `_load_chip_resources` is a thin wrapper that
calls `load_seed(seed_path).chips` and returns it unchanged. If a chip id in
`seed/seed.json["chips"]` cannot be parsed into a `ChipDefinition` (i.e. `load_seed` itself
raises), that error is re-raised with `step="load_chips"` (Requirement 11.7) by catching the
single `AppError` from `load_seed` and re-raising a new `AppError` with the C18 step name,
preserving `message_dev` content but attributing the step to C18's own loading stage.

## Held-out ids reference seed contributions — resolves Open Item 9

**Decision (Open Item 9 — accepted, conservative, fail-loud): C18 validates held-out
scenarios' id references (`recipient_id`, `person_filter_id`, `event_id`, `acceptable`,
`must_not_show` ids) against `seed/seed.json` exactly as it does for dev scenarios (Requirement
1.6/1.7), using only the already-public `seed/seed.json`, never `evals/heldout/` content beyond
the one scenario file being validated.** If a held-out scenario names a contribution id that
does not exist in `seed/seed.json`, `_validate_scenarios` raises `AppError(step=
"validate_scenarios", ...)` exactly as it would for a dev scenario — there is no special-cased
leniency for the held-out split. This is conservative because it treats "unknown id" as a hard
validation failure rather than silently skipping the scenario or guessing a fallback; a human
or Crew operator who adds a held-out scenario is responsible for only referencing ids that
exist in the public seed, and a mismatch is surfaced immediately rather than producing a
confusing downstream `error` verdict.

## Missed-pass scoring — resolves Open Item 3

**Decision (Open Item 3 — accepted): answering `none` on a scenario that has `acceptable`
contribution ids (i.e. not a Pass_Scenario) scores `unsuitable`, per Requirement 7.7, matching
the existing C1 `EvalRunResult.verdict` enum (`acceptable | unsuitable | pass_correct |
error`) with no new verdict added.** No C1 change is made. This is recorded in the Scorer
design (Requirement 7) and in the updated requirements.md Open Items section.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions
of a system — essentially, a formal statement about what the system should do. Properties serve
as the bridge between human-readable specifications and machine-verifiable correctness
guarantees.*

### Property 1: Scorer verdict matches the precedence rules

For all Scenarios (with a non-empty `acceptable` list) and all chosen ids drawn from
`acceptable ∪ must_not_show ∪ {None} ∪ {ids not referenced by either list}`, `score(scenario,
chosen_id, sender_of)` returns exactly the verdict dictated by: `unsuitable` if `chosen_id` is
in `must_not_show`, or `must_not_show` contains `"all"` and `chosen_id` is not `None`, or
`must_not_show` contains `"any_other_sender"` and the sender of `chosen_id` differs from every
sender in `acceptable`; else `acceptable` if `chosen_id` is in `acceptable`; else `pass_correct`
if the Scenario is a Pass_Scenario and `chosen_id` is `None`; else `unsuitable`.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 7.9, 7.13**

### Property 2: Scorer domain errors

For all Scenarios and all `chosen_id` values that are not `None` and not the id of any
Contribution in the Pool, `score(...)` raises `AppError` with `step="score_run"` and never
returns a Verdict.

**Validates: Requirements 7.11**

### Property 3: Similarity approach returns the arg-max in-domain id

For all non-empty candidate lists and embeddings produced by any embedder (including one that
assigns tied scores), `similarity.choose(...)` returns an id that is a member of the candidate
id set, and that id's score is greater than or equal to every other candidate's score, with
the first list-order candidate chosen among ties; for an empty candidate list it returns
`None`.

**Validates: Requirements 4.1, 4.3, 4.4, 4.5**

### Property 4: Direct-choice parsing round trip and domain check

For all `DirectChoice`-shaped JSON replies, parsing then re-serializing through the C5 contract
boundary preserves the chosen id; and for all candidate sets and all ids not in that set,
`direct_model.choose(...)` raises `AppError` with `step="direct_small_verify_choice"` when the
parsed `chosen_id` is one of those out-of-domain ids.

**Validates: Requirements 5.2, 5.3**

### Property 5: Harness choice identification is unique-match-or-error

For all Pools with distinct `(sender_name, text, caption, media_url)` tuples, matching a
`RevealPayload` built verbatim from one Pool member's fields returns that member's id; for all
Pools containing an injected duplicate of those fields, matching the corresponding payload
raises `AppError` with `step="harness_identify_choice"`.

**Validates: Requirements 6.2, 6.3**

### Property 6: Identical pool and payload across approaches

For all Scenarios and repeats, the Pool, `check_in`, `recipient_id`, `person_filter_id`, and
`now` objects handed to every configured Approach for that (Scenario, repeat) are identical
(the same Contribution objects, by equality and, for the Pool list, by element identity), and
no Approach payload contains the Scenario's `acceptable` list, `must_not_show` list, or a
Scorer result.

**Validates: Requirements 3.1, 3.2, 3.3, 3.7, 5.6**

### Property 7: Approach independence

For all subsets of the configured Approaches run together, the `EvalRunResult`s of the
Approaches common to two different subsets are identical (given the same Scenarios, repeats,
Now, and mocked approach behavior).

**Validates: Requirements 3.8**

### Property 8: Repeats produce exactly the expected run grid

For all non-empty lists of Scenarios, non-empty lists of Approaches, and integers `repeats >=
1`, running the grid produces exactly `len(scenarios) * len(approaches) * repeats` Run_Results,
with `repeat_index` values `0` to `repeats - 1` appearing exactly once per (Scenario, Approach).

**Validates: Requirements 8.1**

### Property 9: Raw counts sum to runs (named: `prop_counts_sum_to_runs`)

For all finite lists of `EvalRunResult`, grouping by `approach` and summing `raw_counts[approach]`
over all Verdicts equals the number of Run_Results with that `approach`.

**Validates: Requirements 8.8, 9.1, 9.2, 9.6**

### Property 10: Consistency count matches identical-verdict scenarios

For all mappings from Scenario to a list of per-repeat Verdicts (including `error` as a
possible Verdict), the computed Consistency_Count for an Approach equals the number of
Scenarios whose Verdict list has exactly one distinct value, and a Scenario with `error` in any
repeat is never counted as consistent unless every repeat is `error`.

**Validates: Requirements 8.4, 8.5**

### Property 11: Report round trip (named: `prop_report_round_trip`)

For all valid `EvalSummaryReport` instances, writing the JSON Report_File and reading it back
with `EvalSummaryReport.model_validate_json(...)` produces a model equal to the original.

**Validates: Requirements 9.9**

### Property 12: Scenario-file round trip

For all lists of valid `EvalScenario` instances serialized to the `evals/scenarios.json` shape,
loading that JSON with `_load_scenarios` reproduces the same list of `EvalScenario` instances
in the same order.

**Validates: Requirements 1.1**

### Property 13: Markdown rendering is pure, deterministic, and rate-free

For all `EvalSummaryReport` instances, `_render_markdown(report)` called twice returns
byte-identical text; the text contains, for every `(approach, verdict)` pair present in
`raw_counts`, the substring `f"{count} of {total}"` where `total` is the sum over that
approach's verdicts; the text contains the Consistency_Count sentence in the form `"n of m
scenarios with identical verdicts across r repeats"`; and the text contains no `%` character
and no case-insensitive occurrence of `"rate"`, `"ratio"`, `"rank"`, `"score"`, or `"average"`.

**Validates: Requirements 9.3, 9.4, 9.5, 9.10, 9.11**

### Property 14: Pool-size independence

For all Scenarios and all Pools, adding any number of additional Contributions that C2
`eligible(...)` excludes (e.g. wrong `recipient_id`, or excluded by the Scenario's
`EventContext`) leaves the Scorer's `(scenario, chosen_id)` input and resulting Verdict
unchanged, for every chosen id the original Pool already permitted.

**Validates: Requirements 14.5, 18.10**

### Property 15: Approach failures always become Verdict `error`, never a default

For all Approaches replaced by a mock that raises either an `AppError` or an arbitrary
`Exception` subtype, `_run_one(...)` records an `EvalRunResult` with `verdict="error"`,
`chosen_id=None`, a non-negative `latency_ms`, and execution continues to the next run without
raising out of `run_eval`.

**Validates: Requirements 12.1, 12.2**

### Property 16: Latency is a non-negative deterministic function of the Timer

For all pairs of injected monotonic-nanosecond Timer readings `(start, end)` with `end >=
start`, the computed `latency_ms` equals `(end - start) // 1_000_000`, is a non-negative
integer, and repeating the same `(start, end)` pair always yields the same `latency_ms`.

**Validates: Requirements 13.4, 13.5**

### Property 17: `run_id` is collision-resistant in `now` and well-formed

For all pairs of distinct aware `datetime` values with the same `split`, the derived `run_id`
values differ; for the same `(split, now)` pair, the derived `run_id` is always the same
string; and every derived `run_id` matches the C1 `Id` pattern (`^\S+$`, non-empty, no NUL).

**Validates: Requirements 10.2**

### Property 18: No Pool-size or private-content leakage in error messages and reports

For all `AppError` instances raised anywhere in C18 during a run constructed from Scenarios and
Pools containing arbitrary `text`, `caption`, and `index_card` content, the `message_dev`
string contains none of the Scenario's `check_in`, `acceptable`/`must_not_show` ids, or any
Contribution's `text`/`caption`/`index_card` content, and contains no integer that equals the
size of any Pool built for that run; and no `EvalSummaryReport` or rendered Markdown text
contains a field or substring equal to a Pool's size or to `"0 of 0"`-style zero/non-zero
existence phrasing tied to Pool size.

**Validates: Requirements 12.8, 14.1, 14.2, 14.3, 14.4**

### Property 19: Chip verdict matches emotional-job membership

For all chips and all chosen notes' index-card `emotional_jobs` sets, the Chip_Test verdict is
`acceptable` iff the chip's `emotional_job` is a member of that set, `pass_correct` iff the
chosen id is `None`, and `unsuitable` otherwise.

**Validates: Requirements 11.2, 11.3, 11.4**

### Reflection on redundancy

Several properties were merged during prework to avoid redundancy: the "chosen id must be in
the eligible set" check for the Similarity_Approach (4.5) is folded into Property 3 rather than
tested alone, since Property 3's arg-max characterization already implies domain membership.
The three scorer sub-rules for `must_not_show` forms (`"all"`, `"any_other_sender"`, plain id
list) are one property (Property 1) rather than three, since they are branches of the same
precedence function and a single Hypothesis strategy that generates all three forms exercises
all branches. The "no acceptable/must_not_show/scorer leakage to approaches" checks of
Requirements 3.7 and 5.6 are one property (Property 6) rather than two, since both describe the
same payload-construction invariant applied to different approach call sites. The pool-size
independence checks of Requirements 14.5 and 18.10 are the same property (Property 14) by
construction, since 18.10 names the test coverage for the property already required by 14.5.
Markdown "format" and "determinism" and "no rate" checks (9.3, 9.4, 9.5, 9.10, 9.11) are one
property (Property 13) because they are all assertions about the single pure function
`_render_markdown`, and Hypothesis can check all five assertions against the same generated
report in one test. The `message_dev` leakage check (12.8) and the Pool_Size_Information leakage
checks (14.1-14.4) are merged into Property 18 because both describe "no forbidden content in
any outward-facing string," differing only in which strings are scanned.

## Error Handling

- Every raised exception in C18 code is `AppError` with `component="C18"` and a `step` drawn
  from the fixed list above (`load_scenarios`, `validate_scenarios`, `validate_split`,
  `validate_repeats`, `validate_now`, `verify_identical_pool`, `similarity_embed`,
  `direct_small_verify_choice`, `harness_identify_choice`, `score_run`, `write_report`,
  `load_chips`, `run_approach`). A non-`AppError` exception raised by an Approach is caught at
  exactly one point (`_run_one`) and wrapped with `step="run_approach"` (Requirement 12.2); it
  is never allowed to propagate out of `run_eval`.
- Per-run failures (Approach `AppError`, wrapped non-`AppError`, scorer `AppError` on a
  malformed chosen id) all become `verdict="error"` for that one `EvalRunResult` and the loop
  continues; they never abort the whole run and never fall back to a default choice.
- Startup failures (bad scenario file, bad CLI args, missing `evals/results/`, duplicate
  `run_id`) abort `run_eval` before any run is recorded, by raising `AppError` out of `run_eval`
  itself.
- The CLI wrapper catches `AppError` at the top level, prints `RESTING_MESSAGE` to the user,
  logs `component`/`step`/`code` (never `message_dev` verbatim content — `message_dev` is
  already private-content-free per Property 18) via the existing `devlog` logger, and exits
  non-zero.
- `evals/results/` writes are atomic: content is written to `evals/results/.<run_id>.tmp` and
  moved into place with `os.replace`, so a crash mid-write leaves no partially-named
  `<run_id>.json`/`.md` file (Requirement 10.5). A pre-existing `evals/results/<run_id>.json`
  or `.md` is detected before either temp file is written, and raises instead of overwriting
  (Requirement 10.3).

## Testing Strategy

PBT applies to C18: the Scorer, the aggregation functions, the similarity ranking, the report
round trip, and the Markdown renderer are all pure functions over a large structured input
space, which is exactly where property-based testing earns its cost.

**Library:** `Hypothesis`, already a project dependency, configured for a minimum of 100
examples per property test (`@settings(max_examples=100)` or the project's existing Hypothesis
profile, whichever is higher).

**Test layout** (Requirement 16.9):

- `backend/tests/unit/test_c18_eval.py` — Scorer unit examples for each named verdict form
  (`none`, `"all"`, `"any_other_sender"`, plain ids), CLI argument example tests, `run_id`/
  `model_name`/`repeats`-recorded example tests, `--include-direct-large` example, Chip_Test
  naming/split-suffix example, `.runs.json` field-presence example, atomic-write example
  (simulated failure leaves no partial file), prompt-file schema/example smoke test.
- `backend/tests/adversarial/test_c18_eval_adversarial.py` — `--split heldout` without
  `--eval-heldout`; `--eval-heldout` with `--split dev`; a scenario file naming a path inside
  `evals/heldout/`; a held-out scenario in the dev file; a `.runs.json`/report that would
  contain held-out text (constructed with synthetic temp-dir fixtures only, never real
  `evals/heldout/` content, per Requirement 18.13); missing `evals/results/`; duplicate
  `run_id`; malformed `--now`; `--repeats 0`/negative/non-integer; embedder-raises;
  model-client-raises; out-of-domain model reply; duplicate verbatim text/sender in a Pool;
  missing `ChipDefinition` for a seed chip id; source-rule tests (no bare `except`, no env read
  outside C3, no system-clock call, no direct model SDK import, no literal `"evals/heldout"`
  string outside the one guarded loader).
- `backend/tests/property/test_c18_eval.py` — the eighteen properties above plus the chip-test
  property and the scenario-round-trip property, each tagged:
  `# Feature: eval-harness-c18, Property N: <property text>`.
- `backend/tests/integration/test_c18_eval_dry_run.py` — the full Dry_Run (`test_dry_run_
  completes_offline`, `test_dry_run_is_deterministic`, counts equal `18 * repeats` per
  approach), `test_dev_eval_never_reads_heldout` (instrumented `Path`/`os` calls recording every
  access attempted during a Dry_Run and asserting none targets `evals/heldout/`, satisfying
  both Requirement 2.2 and 15.5), `test_eval_uses_identical_pool` (spies on each Approach's
  received Pool and asserts identity), `test_eval_reports_raw_counts`, and the `verify.py
  --eval-heldout` wiring check (asserts the subprocess argument list, without actually
  contacting `evals/heldout/`).

Mutation testing is explicitly out of scope for C18 (Requirement 18.14) — `scripts/verify.py
--component c18` does not invoke `mutmut`.

**Unit vs. property balance:** unit tests cover the discrete/flag-driven behaviors (CLI
combinations, defaults, named-file checks, atomic-write failure injection) where enumerating a
handful of cases is clearer than generating random ones; property tests cover every function
whose correctness depends on a combinatorially large input space (verdict precedence, pool-size
independence, aggregation arithmetic, round trips, rendering).

## Open Item Resolutions (summary)

| # | Item | Resolution |
|---|------|------------|
| 1 | Embedder route | Local pure-Python TF-IDF + cosine similarity; C5 untouched. |
| 2 | `scripts/verify.py` edit | Approved; `--eval-heldout` now passes the explicit flag, not `--split heldout`. |
| 3 | Missed-pass scoring | `none` on a non-pass scenario scores `unsuitable`, per the existing contract. |
| 4 | Chip tests across approaches | Harness_Approach only; no fabricated baseline chip input. |
| 5 | Chip `preset_intent` source | Reused unchanged from C14 `load_seed(...).chips`. |
| 6 | `run_id`/`Id` fit | No C1 change; `run_id` built as `f"{split}-{now:%Y%m%dT%H%M%SZ}"`. |
| 7 | Import-linter scope | `evals` added as its own root package with an explicit forbidden-modules contract. |
| 8 | Held-out ids in seed | Validated against `seed/seed.json` exactly like dev scenarios; unknown id is a hard `AppError`. |
| 9 | `RevealPayload` lacks a contribution id | Accepted as specified; verbatim-field match, zero/multiple matches is an `error` verdict. |

(Numbering above follows the order resolutions are discussed in this document; it matches the
"Open Items (VERIFY)" list in requirements.md items 1-9.)
