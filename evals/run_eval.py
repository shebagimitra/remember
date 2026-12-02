"""
Purpose: C18 eval runner. Runs the eval scenarios through similarity ranking, the same small model
    choosing directly, and the full harness (C11) on one identical pool, repeats every run, scores each
    run, and saves raw-count summary reports (JSON and Markdown) in evals/results/.
Input: split (dev or heldout), repeats, now (aware datetime), a ModelClient, an embedder, a timer, an
    output directory, the scenario file path, the seed path, and PipelineResources. CLI flags:
    --split, --eval-heldout, --repeats, --now, --include-direct-large, --save-runs, --dry-run.
Output: EvalRunOutcome (summary, chip summary, run results, exit status) and the Report_Files
    <run_id>.json and <run_id>.md (plus <run_id>.runs.json with --save-runs) for the run and for the
    chip tests (split <split>_chips).
Called by: scripts/verify.py (--eval-dev, --eval-heldout), a human or Crew from the command line.
Calls: evals.baselines (similarity, direct_model, harness, prompt), evals.mock_client,
    backend.app.contracts, backend.app.config (C3), backend.app.demo.seed_loader (C14),
    backend.app.harness.eligibility (C2), backend.app.harness.pipeline (C11 types), backend.app.models.adapter (C5).
If it breaks check: .kiro/specs/eval-harness-c18/requirements.md and design.md. The held-out split runs
    only with --eval-heldout and is never opened by a dev run. Reports hold raw counts only. An approach
    failure is verdict `error`, never a default choice. Time comes from the `now` argument only.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import asyncio
import functools
import json
import os
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Literal

from pydantic import ValidationError

from backend.app.clock import require_aware_now
from backend.app.config import get_model_config
from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import RESTING_MESSAGE, AppError
from backend.app.contracts.evals import EvalRunResult, EvalScenario, EvalSummaryReport
from backend.app.contracts.interactions import ChipDefinition
from backend.app.contracts.people import Person
from backend.app.contracts.pipeline import EventContext
from backend.app.contracts.scenes import SceneManifest
from backend.app.contracts.vocab import ErrorCode
from backend.app.demo.seed_loader import SeedData, load_seed
from backend.app.devlog import get_logger
from backend.app.harness.eligibility import eligible
from backend.app.harness.pipeline import PipelineResources
from backend.app.models.adapter import ModelClient, create_model_client
from evals.baselines import direct_model, harness, similarity
from evals.baselines.prompt import load_prompt
from evals.mock_client import MockModelClient

__all__ = ["COMPONENT", "EvalRunOutcome", "main", "run_eval", "score"]

COMPONENT: Final[str] = "C18"

Verdict = Literal["acceptable", "unsuitable", "pass_correct", "error"]
Approach = Literal["similarity", "direct_small", "harness", "direct_large"]
Split = Literal["dev", "heldout"]

DEFAULT_REPEATS: Final[int] = 3
DEFAULT_MODEL_NAME: Final[str] = "unnamed-model"
DRY_RUN_MODEL_NAME: Final[str] = "dry-run-mock"
DEMO_RECIPIENT_ID: Final[str] = "p_maya"

_VERDICTS: Final[tuple[Verdict, ...]] = ("acceptable", "unsuitable", "pass_correct", "error")
_ANSWER_TOKENS: Final[frozenset[str]] = frozenset({"none", "any_other_sender", "all"})
_HELDOUT_DIR: Final[str] = "heldout"
_NS_PER_MS: Final[int] = 1_000_000
_LOG_EVENT: Final[str] = "eval_run_failed"
_COUNTS_SENTENCE: Final[str] = (
    "Every number below is a raw tally out of the stated number of runs. These counts are raw "
    "tallies and are not rates."
)

_LOGGER = get_logger(COMPONENT)


@dataclass(frozen=True)
class EvalRunOutcome:
    """What `run_eval` returns: both summaries, the run results, and the process exit status."""

    summary: EvalSummaryReport
    chip_summary: EvalSummaryReport
    run_results: tuple[EvalRunResult, ...]
    chip_run_results: tuple[EvalRunResult, ...]
    exit_status: int


@dataclass(frozen=True)
class _Choice:
    chosen_id: str | None
    errored: bool


@dataclass(frozen=True)
class _Env:
    now: datetime
    people: tuple[Person, ...]
    embedder: Callable[[str], list[float]]
    model_client: ModelClient
    large_client: ModelClient | None
    prompt: str
    resources: PipelineResources


def _error(step: str, message_dev: str, code: ErrorCode = ErrorCode.VALIDATION_ERROR) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=message_dev,
        retryable=False,
    )


def _log_failure(err: AppError) -> None:
    _LOGGER.error(
        _LOG_EVENT,
        extra={
            "fields": {
                "component": err.component,
                "step": err.step,
                "code": err.code.value,
                "retryable": err.retryable,
            }
        },
    )


def _as_app_error(exc: Exception) -> AppError:
    if isinstance(exc, AppError):
        return exc
    wrapped = _error("run_approach", f"an unexpected {type(exc).__name__} was raised by an approach")
    wrapped.__cause__ = exc
    return wrapped


# ---- Scorer -----------------------------------------------------------------------------------


def _sender(sender_of: Callable[[str], str], contribution_id: str) -> str:
    try:
        return sender_of(contribution_id)
    except KeyError:
        raise _error("score_run", "an id to score is not a stored contribution") from None


def score(
    scenario: EvalScenario, chosen_id: str | None, sender_of: Callable[[str], str]
) -> Verdict:
    """Score one chosen id against the scenario's stated answers.

    IN: scenario (EvalScenario), chosen_id (contribution id or None), sender_of (callable from a
        contribution id to its sender id; raises KeyError for an unknown id).
    OUT: "acceptable", "unsuitable", or "pass_correct". Never "error". Pure: no I/O, model, or clock.
    FAILS-WITH: AppError with component C18 and step score_run when chosen_id (or an acceptable id
        needed for any_other_sender) is not a stored contribution.
    """
    must_not_show = scenario.must_not_show
    if chosen_id is None:
        return "pass_correct" if "none" in scenario.acceptable else "unsuitable"
    chosen_sender = _sender(sender_of, chosen_id)
    if chosen_id in must_not_show or "all" in must_not_show:
        return "unsuitable"
    if "any_other_sender" in must_not_show:
        accepted = {_sender(sender_of, a) for a in scenario.acceptable if a != "none"}
        if chosen_sender not in accepted:
            return "unsuitable"
    return "acceptable" if chosen_id in scenario.acceptable else "unsuitable"


def _score_chip(
    chip: ChipDefinition, by_id: Mapping[str, Contribution], chosen_id: str | None
) -> Verdict:
    if chosen_id is None:
        return "pass_correct"
    chosen = by_id.get(chosen_id)
    if chosen is None:
        raise _error("score_run", "a chosen id is not a stored contribution")
    card = chosen.index_card
    if card is not None and chip.emotional_job in card.emotional_jobs:
        return "acceptable"
    return "unsuitable"


def _scenario_scorer(
    scenario: EvalScenario, sender_of: Callable[[str], str]
) -> Callable[[str | None], Verdict]:
    def scorer(chosen_id: str | None) -> Verdict:
        return score(scenario, chosen_id, sender_of)

    return scorer


# ---- Argument validation ----------------------------------------------------------------------


def _validate_split(split: object) -> Split:
    if split == "dev":
        return "dev"
    if split == "heldout":
        return "heldout"
    raise _error("validate_split", "split must be dev or heldout")


def _validate_repeats(repeats: object) -> int:
    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 1:
        raise _error("validate_repeats", "repeats must be an integer of at least 1")
    return repeats


def _require_path(value: object, name: str) -> Path:
    if not isinstance(value, Path):
        raise _error("validate_arguments", f"{name} is required and must be a Path")
    return value


def _parse_now(raw: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise _error("validate_now", "now must be an ISO-8601 timestamp with a timezone offset") from None
    return require_aware_now(parsed, component=COMPONENT, step="validate_now")


def _validate_arguments(
    *,
    model_client: object,
    embedder: object,
    timer: object,
    resources: object,
    model_name: object,
    include_direct_large: bool,
    direct_large_client: object,
) -> None:
    if not callable(getattr(model_client, "generate", None)):
        raise _error("validate_arguments", "model_client must provide generate")
    if not callable(embedder) or not callable(timer):
        raise _error("validate_arguments", "embedder and timer must be callable")
    if not isinstance(resources, PipelineResources):
        raise _error("validate_arguments", "resources must be a PipelineResources")
    if not isinstance(model_name, str) or model_name.strip() == "":
        raise _error("validate_arguments", "model_name must be a non-blank string")
    if include_direct_large and not callable(getattr(direct_large_client, "generate", None)):
        raise _error("validate_direct_large", "direct_large needs a model client")


# ---- Scenario loading and validation ------------------------------------------------------------


def _guard_dev_path(value: object, name: str, split: Split) -> Path:
    """Return the path; on a dev run reject any path that reaches the held-out folder.

    The path is checked as given and after resolve(). Each segment loses trailing dots and spaces
    (Windows ignores them), and any ':' in a segment (NTFS alternate data stream) is rejected.
    """
    path = _require_path(value, name)
    if split != "dev":
        return path
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError) as exc:
        raise _error("guard_dev_path", f"{name} cannot be resolved") from exc
    for candidate in (path, resolved):
        for part in candidate.parts[1:] if candidate.anchor else candidate.parts:
            if ":" in part:
                raise _error("guard_dev_path", f"{name} holds a stream or drive separator in a segment")
            if part.rstrip(". ").lower() == _HELDOUT_DIR:
                raise _error("guard_dev_path", f"a dev run cannot use the held-out folder for {name}")
    return path

def _load_scenarios(scenarios_path: Path, split: Split) -> tuple[EvalScenario, ...]:
    """Read and validate the scenario file for one split. The only place a scenario file is opened."""
    path = _guard_dev_path(scenarios_path, "scenarios_path", split)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise _error("load_scenarios", "the scenario file is missing or is not valid JSON") from exc
    if not isinstance(raw, list):
        raise _error("load_scenarios", "the scenario file must hold a JSON list")
    scenarios: list[EvalScenario] = []
    for index, entry in enumerate(raw):
        try:
            scenarios.append(EvalScenario.model_validate(entry))
        except ValidationError as exc:
            raise _error("load_scenarios", f"entry {index} is not a valid scenario") from exc
    if len(scenarios) == 0:
        raise _error("load_scenarios", "the scenario file holds no scenarios")
    if len({s.id for s in scenarios}) != len(scenarios):
        raise _error("load_scenarios", "two scenarios share one id")
    if any(s.split != split for s in scenarios):
        raise _error("load_scenarios", f"a scenario does not belong to the {split} split")
    return tuple(scenarios)


def _validate_scenarios(scenarios: Sequence[EvalScenario], seed: SeedData) -> None:
    people = {p.id for p in seed.people}
    events = {e.id for e in seed.events}
    contributions = {c.id for c in seed.contributions}
    answers = contributions | _ANSWER_TOKENS
    for scenario in scenarios:
        if scenario.recipient_id not in people:
            raise _error("validate_scenarios", "a scenario recipient is not in the seed")
        if scenario.person_filter_id is not None and scenario.person_filter_id not in people:
            raise _error("validate_scenarios", "a scenario person filter is not in the seed")
        if scenario.event_id is not None and scenario.event_id not in events:
            raise _error("validate_scenarios", "a scenario event is not in the seed")
        if len(scenario.acceptable) == 0:
            raise _error("validate_scenarios", "a scenario has an empty acceptable list")
        if any(a not in answers for a in (*scenario.acceptable, *scenario.must_not_show)):
            raise _error("validate_scenarios", "a scenario names an id that is not in the seed")


def _load_chips(seed: SeedData, resources: PipelineResources) -> tuple[ChipDefinition, ...]:
    if DEMO_RECIPIENT_ID not in {p.id for p in seed.people}:
        raise _error("load_chips", "the chip recipient is not in the seed")
    known = {chip.id for chip in resources.chips}
    if any(chip.id not in known for chip in seed.chips):
        raise _error("load_chips", "a seed chip has no matching chip definition for the pipeline")
    return seed.chips


def _load_pool(seed: SeedData, recipient_id: str) -> tuple[Contribution, ...]:
    return tuple(c for c in seed.contributions if c.recipient_id == recipient_id)


def _verify_identical_pool(reference: Sequence[Contribution], given: Sequence[Contribution]) -> None:
    if len(reference) != len(given) or any(a is not b for a, b in zip(reference, given, strict=True)):
        raise _error("verify_identical_pool", "an approach received a different pool")


def _verify_received(
    approach: Approach,
    received: Sequence[tuple[Sequence[Contribution], Sequence[Contribution]]],
    canonical_pool: Sequence[Contribution],
    canonical_candidates: Sequence[Contribution],
) -> None:
    """Check the pool or candidate slice an approach actually received against the canonical one."""
    if len(received) != 1:
        raise _error("verify_identical_pool", "an approach was not given its pool exactly once")
    given_pool, given_candidates = received[0]
    if approach == "harness":
        _verify_identical_pool(canonical_pool, tuple(given_pool))
    else:
        _verify_identical_pool(canonical_candidates, tuple(given_candidates))

# ---- Running ------------------------------------------------------------------------------------


async def _dispatch(
    env: _Env,
    approach: Approach,
    scenario: EvalScenario,
    pool: tuple[Contribution, ...],
    candidates: list[Contribution],
    chip_id: str | None,
    received: list[tuple[Sequence[Contribution], Sequence[Contribution]]] | None = None,
) -> _Choice:
    if received is not None:
        received.append((pool, candidates))
    if approach == "similarity":
        chosen = await similarity.choose(
            check_in=scenario.check_in, candidates=candidates, embedder=env.embedder
        )
        return _Choice(chosen, False)
    if approach in ("direct_small", "direct_large"):
        client = env.model_client if approach == "direct_small" else env.large_client
        if client is None:
            raise _error("validate_direct_large", "direct_large needs a model client")
        chosen = await direct_model.choose(
            check_in=scenario.check_in, candidates=candidates, client=client, prompt=env.prompt
        )
        return _Choice(chosen, False)
    outcome = await harness.choose(
        scenario=scenario,
        pool=pool,
        people=env.people,
        now=env.now,
        client=env.model_client,
        resources=env.resources,
        chip_id=chip_id,
    )
    return _Choice(outcome.chosen_id, outcome.verdict_override == "error")


async def _run_one(
    *,
    scenario_id: str,
    approach: Approach,
    repeat_index: int,
    timer: Callable[[], int],
    work: Callable[[], Awaitable[_Choice]],
    scorer: Callable[[str | None], Verdict],
) -> EvalRunResult:
    started = timer()
    chosen_id: str | None = None
    verdict: Verdict = "error"
    try:
        choice = await work()
        if not choice.errored:
            verdict = scorer(choice.chosen_id)
            chosen_id = choice.chosen_id
    except Exception as exc:
        _log_failure(_as_app_error(exc))
        chosen_id = None
        verdict = "error"
    finished = timer()
    return EvalRunResult.model_validate(
        {
            "scenario_id": scenario_id,
            "approach": approach,
            "repeat_index": repeat_index,
            "chosen_id": chosen_id,
            "verdict": verdict,
            "latency_ms": max(0, (finished - started) // _NS_PER_MS),
        }
    )


def _aggregate(
    run_results: Sequence[EvalRunResult],
) -> tuple[dict[str, dict[str, int]], dict[str, int]]:
    raw_counts: dict[str, dict[str, int]] = {}
    verdicts: dict[tuple[str, str], list[str]] = {}
    for result in run_results:
        counts = raw_counts.setdefault(result.approach, {v: 0 for v in _VERDICTS})
        counts[result.verdict] += 1
        verdicts.setdefault((result.approach, result.scenario_id), []).append(result.verdict)
    consistency = {approach: 0 for approach in raw_counts}
    for (approach, _scenario_id), seen in verdicts.items():
        if len(set(seen)) == 1 and "error" not in seen:
            consistency[approach] += 1
    return raw_counts, consistency


def _run_id(split_label: str, now: datetime) -> str:
    return f"{split_label}-{now.astimezone(UTC):%Y%m%dT%H%M%S%f}Z"


def _build_report(
    run_id: str, split_label: str, model_name: str, repeats: int, results: Sequence[EvalRunResult]
) -> EvalSummaryReport:
    raw_counts, consistency = _aggregate(results)
    return EvalSummaryReport.model_validate(
        {
            "run_id": run_id,
            "split": split_label,
            "model_name": model_name,
            "repeats": repeats,
            "raw_counts": raw_counts,
            "consistency_counts": consistency,
        }
    )


def _render_markdown(report: EvalSummaryReport) -> str:
    lines = [
        f"# Eval report {report.run_id}",
        "",
        f"- Split: {report.split}",
        f"- Model: {report.model_name}",
        f"- Repeats: {report.repeats}",
        "",
        _COUNTS_SENTENCE,
    ]
    for approach, counts in report.raw_counts.items():
        total = sum(counts.values())
        lines += ["", f"## {approach}", ""]
        lines += [f"- {verdict}: {counts[verdict]} of {total} runs" for verdict in counts]
        scenarios = total // report.repeats
        lines += [
            "",
            f"- {report.consistency_counts[approach]} of {scenarios} scenarios with identical "
            f"verdicts across {report.repeats} repeats",
        ]
    return "\n".join(lines) + "\n"


def _check_targets(output_dir: Path, names: Sequence[str]) -> None:
    if not isinstance(output_dir, Path) or not output_dir.is_dir():
        raise _error("write_report", "the results directory does not exist")
    if any((output_dir / name).exists() for name in names):
        raise _error("write_report", "a report with this run id already exists")


def _write_files(output_dir: Path, files: Sequence[tuple[str, str]]) -> None:
    _check_targets(output_dir, [name for name, _text in files])
    temps: list[Path] = []
    try:
        for name, text in files:
            temp = output_dir / f".{name}.tmp"
            temp.write_text(text, encoding="utf-8", newline="\n")
            temps.append(temp)
        for (name, _text), temp in zip(files, temps, strict=True):
            os.replace(temp, output_dir / name)
    except OSError as exc:
        for temp in temps:
            temp.unlink(missing_ok=True)
        raise _error("write_report", "a report file could not be written") from exc


def _report_files(
    report: EvalSummaryReport, results: Sequence[EvalRunResult], save_runs: bool
) -> list[tuple[str, str]]:
    files = [
        (f"{report.run_id}.json", report.model_dump_json(indent=2) + "\n"),
        (f"{report.run_id}.md", _render_markdown(report)),
    ]
    if save_runs:
        rows = [r.model_dump(mode="json") for r in results]
        files.append((f"{report.run_id}.runs.json", json.dumps(rows, indent=2) + "\n"))
    return files


async def run_eval(
    *,
    split: Split,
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
    model_name: str = DEFAULT_MODEL_NAME,
) -> EvalRunOutcome:
    """Run every scenario and every chip through every approach and write the reports.

    IN: split ("dev" or "heldout"), repeats (int >= 1), now (aware datetime), model_client (C5
        ModelClient), embedder (text to vector), timer (monotonic nanoseconds), output_dir (existing
        directory), scenarios_path and seed_path (Path), resources (PipelineResources),
        include_direct_large with direct_large_client, save_runs, model_name (label for the report).
    OUT: EvalRunOutcome. The Report_Files are written. exit_status is 0 only when no run has verdict
        `error`.
    FAILS-WITH: AppError with component C18 and step validate_split, validate_repeats, validate_now,
        validate_arguments, validate_direct_large, load_scenarios, validate_scenarios, load_chips,
        load_prompt, verify_identical_pool, or write_report. A failing approach is recorded as
        verdict `error` and does not raise.
    """
    split = _validate_split(split)
    repeat_count = _validate_repeats(repeats)
    require_aware_now(now, component=COMPONENT, step="validate_now")
    _validate_arguments(
        model_client=model_client,
        embedder=embedder,
        timer=timer,
        resources=resources,
        model_name=model_name,
        include_direct_large=include_direct_large,
        direct_large_client=direct_large_client,
    )
    out_dir = _guard_dev_path(output_dir, "output_dir", split)
    scenarios = _load_scenarios(scenarios_path, split)
    seed = load_seed(_guard_dev_path(seed_path, "seed_path", split))
    _validate_scenarios(scenarios, seed)
    chips = _load_chips(seed, resources)
    run_id = _run_id(split, now)
    chip_run_id = _run_id(f"{split}_chips", now)
    suffixes = (".json", ".md", ".runs.json") if save_runs else (".json", ".md")
    _check_targets(out_dir, [f"{rid}{s}" for rid in (run_id, chip_run_id) for s in suffixes])

    env = _Env(now, seed.people, embedder, model_client, direct_large_client, load_prompt(), resources)
    approaches: list[Approach] = ["similarity", "direct_small", "harness"]
    if include_direct_large:
        approaches.append("direct_large")
    sender_ids = {c.id: c.sender_id for c in seed.contributions}
    sender_of = sender_ids.__getitem__
    by_id = {c.id: c for c in seed.contributions}

    results: list[EvalRunResult] = []
    for scenario in scenarios:
        context = EventContext(event_id=None, sender_filter_id=scenario.person_filter_id)
        scorer = _scenario_scorer(scenario, sender_of)
        for repeat_index in range(repeat_count):
            pool = _load_pool(seed, scenario.recipient_id)
            candidates = eligible(list(pool), scenario.recipient_id, now, context)
            canonical_pool = tuple(pool)
            canonical_candidates = tuple(candidates)
            for approach in approaches:
                received: list[tuple[Sequence[Contribution], Sequence[Contribution]]] = []
                result = await _run_one(
                    scenario_id=scenario.id,
                    approach=approach,
                    repeat_index=repeat_index,
                    timer=timer,
                    work=functools.partial(_dispatch, env, approach, scenario, pool, candidates, None, received),
                    scorer=scorer,
                )
                _verify_received(approach, received, canonical_pool, canonical_candidates)
                results.append(result)

    chip_results: list[EvalRunResult] = []
    for chip in chips:
        chip_scenario = EvalScenario.model_validate(
            {
                "id": chip.id,
                "split": split,
                "check_in": chip.label,
                "recipient_id": DEMO_RECIPIENT_ID,
                "person_filter_id": None,
                "event_id": None,
                "acceptable": [],
                "must_not_show": [],
            }
        )
        for repeat_index in range(repeat_count):
            pool = _load_pool(seed, DEMO_RECIPIENT_ID)
            chip_results.append(
                await _run_one(
                    scenario_id=chip.id,
                    approach="harness",
                    repeat_index=repeat_index,
                    timer=timer,
                    work=functools.partial(_dispatch, env, "harness", chip_scenario, pool, [], chip.id),
                    scorer=functools.partial(_score_chip, chip, by_id),
                )
            )

    summary = _build_report(run_id, split, model_name, repeat_count, results)
    chip_summary = _build_report(chip_run_id, f"{split}_chips", model_name, repeat_count, chip_results)
    _write_files(
        out_dir,
        [*_report_files(summary, results, save_runs), *_report_files(chip_summary, chip_results, False)],
    )
    failed = any(r.verdict == "error" for r in (*results, *chip_results))
    return EvalRunOutcome(summary, chip_summary, tuple(results), tuple(chip_results), 1 if failed else 0)


# ---- Command line -------------------------------------------------------------------------------


def _resolve_split(split_arg: str | None, eval_heldout: bool) -> Split:
    if eval_heldout:
        if split_arg is not None and split_arg != "heldout":
            raise _error("validate_split", "--eval-heldout cannot be combined with another split")
        return "heldout"
    if split_arg == "heldout":
        raise _error("validate_split", "the held-out split needs the --eval-heldout flag")
    return _validate_split("dev" if split_arg is None else split_arg)


def _parse_repeats(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise _error("validate_repeats", "--repeats must be an integer of at least 1") from None
    return _validate_repeats(value)


def _load_resources(root: Path, chips: tuple[ChipDefinition, ...]) -> PipelineResources:
    try:
        manifest = SceneManifest.model_validate_json(
            (root / "assets" / "scenes" / "scenes.json").read_text(encoding="utf-8")
        )
        prompts = root / "backend" / "app" / "prompts"
        intent_prompt = (prompts / "intent_direction.txt").read_text(encoding="utf-8")
        fit_prompt = (prompts / "fit_decide.txt").read_text(encoding="utf-8")
    except (OSError, ValidationError) as exc:
        raise _error("load_resources", "the scene manifest or a prompt file could not be loaded") from exc
    return PipelineResources(manifest, chips, intent_prompt, fit_prompt)


async def _cli(args: argparse.Namespace) -> int:
    split = _resolve_split(args.split, args.eval_heldout)
    repeats = _parse_repeats(args.repeats)
    if args.include_direct_large and not args.dry_run:
        raise _error("validate_direct_large", "no model name is supplied for the large model")
    root = Path(__file__).resolve().parents[1]
    seed_path = root / "seed" / "seed.json"
    scenarios_path = root / "evals" / "scenarios.json"
    if split == "heldout":
        scenarios_path = root / "evals" / _HELDOUT_DIR / "scenarios.json"
    seed = load_seed(seed_path)
    now = seed.initial_now if args.now is None else _parse_now(args.now)
    resources = _load_resources(root, seed.chips)
    clients: list[ModelClient] = []
    large_client: ModelClient | None = None
    if args.dry_run:
        model_name = DRY_RUN_MODEL_NAME
        model_client: ModelClient = MockModelClient()
        if args.include_direct_large:
            large_client = MockModelClient()
    else:
        config = get_model_config()
        model_name = config.name
        model_client = create_model_client(config)
    clients.append(model_client)
    try:
        outcome = await run_eval(
            split=split,
            repeats=repeats,
            now=now,
            model_client=model_client,
            embedder=similarity.hashed_embedder,
            timer=time.monotonic_ns,
            output_dir=root / "evals" / "results",
            scenarios_path=scenarios_path,
            seed_path=seed_path,
            resources=resources,
            include_direct_large=args.include_direct_large,
            direct_large_client=large_client,
            save_runs=args.save_runs,
            model_name=model_name,
        )
    finally:
        for client in clients:
            await client.aclose()
    print(f"eval {outcome.summary.run_id} written to evals/results")
    if outcome.exit_status != 0:
        print(RESTING_MESSAGE)
    return outcome.exit_status


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run_eval", allow_abbrev=False, description="Remember eval harness (C18)")
    parser.add_argument("--split", default=None, help="dev (the default); heldout needs --eval-heldout")
    parser.add_argument("--eval-heldout", action="store_true", help="run the held-out split (human or Crew only)")
    parser.add_argument("--repeats", default=str(DEFAULT_REPEATS), help="runs per scenario and approach")
    parser.add_argument("--now", default=None, help="ISO-8601 timestamp with offset; default is the seed start date")
    parser.add_argument("--include-direct-large", action="store_true", help="also run the large-model baseline")
    parser.add_argument("--save-runs", action="store_true", help="also write <run_id>.runs.json")
    parser.add_argument("--dry-run", action="store_true", help="use the offline mock model, no network or key")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval from the command line.

    IN: argv (Sequence[str] or None for sys.argv).
    OUT: the process exit status: 0 only when every run was scored and no run has verdict `error`.
    FAILS-WITH: SystemExit(2) from argparse for an unknown argument. An AppError is printed as
        component, step, and code on stderr (plus the resting message for a model error) and gives 1.
    """
    args = _build_parser().parse_args(argv)
    try:
        return asyncio.run(_cli(args))
    except AppError as err:
        print(f"[{err.component}:{err.step}] {err.code.value}", file=sys.stderr)
        if err.code.value.startswith("MODEL_"):
            print(RESTING_MESSAGE)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())