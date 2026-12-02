"""C18 test support: synthetic seed and eval world, fake model client, embedder, timer, run helper.
Purpose: Give every C18 test file one offline way to call `run_eval` with a scripted model client,
    a deterministic embedder and timer, a temp directory layout, and valid C1 scenarios.
Input: C1 fixture builders, the repo seed, and
    scripted replies or errors.
Output: `World`, `FakeModelClient`, `fake_embedder`, `Timer`, `scenario`, `make_world`, `run`.
Called by: The C18 unit, property, adversarial, and integration tests.
Calls: `evals.run_eval`, `backend.app.demo.seed_loader.load_seed`, `backend.app.contracts.*`,
    `backend.tests.c11_helpers`, and the standard library.
If it breaks check: `.kiro/specs/eval-harness-c18/requirements.md` and `design.md`. Every synthetic
    text starts with `FIXTURE:`. The seed copy keeps ids and structure and rewrites every text field.
    Ids named `X_*` are fixture-only contributions that C2 must exclude (`reveal_safe` false).
"""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from backend.app.contracts.contributions import Contribution
from backend.app.contracts.errors import AppError
from backend.app.contracts.evals import EvalScenario
from backend.app.contracts.fixtures import FIXTURE_NOW, make_eval_scenario
from backend.app.contracts.people import Person, Relationship
from backend.app.contracts.vocab import DecisionTier, ErrorCode
from backend.app.demo.seed_loader import SeedData, load_seed
from backend.tests.c11_helpers import intent_reply, resources, verdict
from evals.run_eval import run_eval

ROOT = Path(__file__).resolve().parents[2]
REAL_SEED = ROOT / "seed" / "seed.json"
NOW = FIXTURE_NOW
RESTING = "The demo is resting right now. Please try again in a moment."
APPROACHES = ("similarity", "direct_small", "harness")
VERDICTS = ("acceptable", "unsuitable", "pass_correct", "error")
PRIVATE_ID = "X_priv"
RECIPIENT = "p_maya"


def provider_error(code: ErrorCode = ErrorCode.MODEL_PROVIDER_ERROR) -> AppError:
    return AppError(
        component="C5",
        step="call_model",
        code=code,
        message_dev="FIXTURE: provider said no",
        retryable=code is ErrorCode.MODEL_TIMEOUT,
    )


def scenario(
    sid: str = "e_fix_a",
    *,
    check_in: str = "FIXTURE: magnet",
    acceptable: Sequence[str] = ("S1",),
    must_not_show: Sequence[str] = (),
    split: str = "dev",
    recipient: str = RECIPIENT,
    person_filter_id: str | None = None,
    event_id: str | None = None,
) -> EvalScenario:
    return make_eval_scenario(
        id=sid,
        split=split,
        check_in=check_in,
        recipient_id=recipient,
        person_filter_id=person_filter_id,
        event_id=event_id,
        acceptable=list(acceptable),
        must_not_show=list(must_not_show),
    )


def three_scenarios() -> list[EvalScenario]:
    """One plain, one pass, one any-other-sender scenario. All ids exist in the seed."""
    return [
        scenario("e_fix_a", acceptable=("S1",)),
        scenario("e_fix_b", check_in="FIXTURE: pass please", acceptable=("none",), must_not_show=("all",)),
        scenario("e_fix_c", check_in="FIXTURE: other", acceptable=("S2",), must_not_show=("any_other_sender",)),
    ]


_SYNTHETIC: dict[Path, SeedData] = {}


def build_seed(dest: Path, *, extra_ineligible: int = 0) -> Path:
    """Copy the real seed to `dest` and register a synthetic SeedData for it.

    The file is a byte copy, so C14's SHA-256 checks still pass on it. `call_run_eval` serves the
    synthetic SeedData (every text rewritten to start with `FIXTURE:`, plus `X_*` contributions that
    are not reveal_safe) in place of `load_seed(dest)` for the duration of one run.
    """
    real = load_seed(REAL_SEED)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REAL_SEED, dest)
    _SYNTHETIC[dest] = _synthetic_seed(real, extra_ineligible)
    return dest


def _synthetic_seed(real: SeedData, extra_ineligible: int) -> SeedData:
    people = tuple(
        Person.model_validate({**p.model_dump(mode="json"), "name": f"FIXTURE: {p.name}"})
        for p in real.people
    )
    relationships = tuple(
        Relationship.model_validate({**r.model_dump(mode="json"), "label": f"FIXTURE: {r.label}"})
        for r in real.relationships
    )
    events = tuple(replace(e, title=f"FIXTURE: {e.title}") for e in real.events)
    rewritten = [_rewrite(c.model_dump(mode="json")) for c in real.contributions]
    template = next(c for c in rewritten if c["id"] == "S1")
    for n in range(extra_ineligible + 1):
        cid = PRIVATE_ID if n == 0 else f"{PRIVATE_ID}{n}"
        extra = json.loads(json.dumps(template))
        extra.update({"id": cid, "reveal_safe": False})
        extra["index_card"]["contribution_id"] = cid
        extra["index_card"]["reveal_safe"] = False
        _rewrite(extra)
        extra["text"] = f"FIXTURE: words of {cid} magnet"
        rewritten.append(extra)
    contributions = tuple(Contribution.model_validate(c) for c in rewritten)
    return SeedData(real.initial_now, people, relationships, events, real.chips, contributions)


def _rewrite(item: dict[str, Any]) -> dict[str, Any]:
    cid = item["id"]
    item["text"] = f"FIXTURE: words of {cid}"
    if item.get("caption") is not None:
        item["caption"] = f"FIXTURE: caption of {cid}"
    card = item.get("index_card")
    if card is not None:
        card["summary"] = f"FIXTURE: summary of {cid}"
        if card.get("media_text") is not None:
            card["media_text"] = f"FIXTURE: media of {cid}"
    return item

@dataclass
class World:
    root: Path
    seed_path: Path
    scenarios_path: Path
    heldout_path: Path
    results_dir: Path
    pool_size: int
    seed_ids: tuple[str, ...]


def write_scenarios(path: Path, scenarios: Sequence[EvalScenario | dict[str, Any]]) -> None:
    rows = [s.model_dump(mode="json") if isinstance(s, EvalScenario) else s for s in scenarios]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")


def make_world(
    root: Path,
    scenarios: Sequence[EvalScenario | dict[str, Any]] | None = None,
    *,
    heldout: Sequence[EvalScenario | dict[str, Any]] | None = None,
    extra_ineligible: int = 0,
) -> World:
    seed_path = build_seed(root / "seed" / "seed.json", extra_ineligible=extra_ineligible)
    scenarios_path = root / "evals" / "scenarios.json"
    heldout_path = root / "evals" / "heldout" / "scenarios.json"
    results = root / "evals" / "results"
    results.mkdir(parents=True, exist_ok=True)
    write_scenarios(scenarios_path, three_scenarios() if scenarios is None else scenarios)
    if heldout is not None:
        write_scenarios(heldout_path, heldout)
    contributions = _SYNTHETIC[seed_path].contributions
    ids = tuple(c.id for c in contributions)
    pool = sum(1 for c in contributions if c.recipient_id == RECIPIENT)
    return World(root, seed_path, scenarios_path, heldout_path, results, pool, ids)


Reply = Any  # a chosen id, None, or an Exception; or a callable (call_index, prompt) -> one of those


class FakeModelClient:
    """Scripted C5 stand-in. Records `(task, prompt)`. No network, no key.

    `direct`: reply for task `c18_direct_choice`. `fit`: reply for `fit_decide`: None (a none
    decision), "first" (the first seed id that appears in the prompt), an id, or an Exception.
    """

    def __init__(self, seed_ids: Sequence[str], *, direct: Reply = "S1", fit: Reply = None) -> None:
        self.ids = [i for i in seed_ids if not i.startswith("X_")]
        self.direct = direct
        self.fit = fit
        self.calls: list[tuple[str, str]] = []
        self.direct_calls = 0
        self.fit_calls = 0
        self.fit_choices: list[str | None] = []

    def prompts(self, task: str) -> list[str]:
        return [p for t, p in self.calls if t == task]

    async def generate(self, task: str, prompt: str, response_model: type[Any]) -> Any:
        self.calls.append((task, prompt))
        if task == "c18_direct_choice":
            reply = self._resolve(self.direct, self.direct_calls, prompt)
            self.direct_calls += 1
            if isinstance(reply, Exception):
                raise reply
            return response_model.model_validate({"chosen_id": reply})
        if task == "intent_direction":
            return intent_reply()
        if task == "fit_decide":
            reply = self._resolve(self.fit, self.fit_calls, prompt)
            self.fit_calls += 1
            if isinstance(reply, Exception):
                raise reply
            if reply == "first":
                reply = self._first_id(prompt)
            self.fit_choices.append(reply)
            if reply is None:
                return verdict(DecisionTier.NONE)
            return verdict(DecisionTier.STRONG, reply)
        raise AssertionError(f"unexpected model task {task!r}")

    @staticmethod
    def _resolve(reply: Reply, index: int, prompt: str) -> Any:
        return reply(index, prompt) if callable(reply) and not isinstance(reply, Exception) else reply

    def _first_id(self, prompt: str) -> str:
        pattern = "|".join(re.escape(i) for i in sorted(self.ids, key=len, reverse=True))
        hit = re.search(rf"(?<![A-Za-z0-9_])({pattern})(?![A-Za-z0-9_])", prompt)
        assert hit is not None, "no seed id appears in the fit prompt"
        return hit.group(1)


def fake_embedder(text: str) -> list[float]:
    """Deterministic 3-dim embedder keyed on fixture keywords."""
    return [float("magnet" in text), float("words of" in text), 0.1]


class Timer:
    """Monotonic nanosecond timer that advances a fixed step per call."""

    def __init__(self, step_ns: int = 3_000_000) -> None:
        self.now = 0
        self.step = step_ns

    def __call__(self) -> int:
        self.now += self.step
        return self.now


@dataclass
class Ran:
    outcome: Any
    client: FakeModelClient
    world: World
    kwargs: dict[str, Any] = field(default_factory=dict)

    @property
    def results(self) -> list[Any]:
        return list(self.outcome.run_results)

    def verdicts(self, approach: str, scenario_id: str | None = None) -> list[str]:
        return [
            r.verdict
            for r in sorted(self.results, key=lambda r: (r.scenario_id, r.repeat_index))
            if r.approach == approach and (scenario_id is None or r.scenario_id == scenario_id)
        ]

    def report_text(self, suffix: str = ".json") -> str:
        return (self.world.results_dir / f"{self.outcome.summary.run_id}{suffix}").read_text(encoding="utf-8")


def run_kwargs(world: World, client: FakeModelClient, **overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "split": "dev",
        "repeats": 2,
        "now": NOW,
        "model_client": client,
        "embedder": fake_embedder,
        "timer": Timer(),
        "output_dir": world.results_dir,
        "scenarios_path": world.scenarios_path,
        "seed_path": world.seed_path,
        "resources": resources(*load_seed(world.seed_path).chips),
    }
    kwargs.update(overrides)
    return kwargs


async def _call(kwargs: dict[str, Any]) -> Any:
    result = run_eval(**kwargs)
    return await result if inspect.isawaitable(result) else result


def _serve_seed(path: Path) -> SeedData:
    synthetic = _SYNTHETIC.get(path)
    return load_seed(path) if synthetic is None else synthetic


def call_run_eval(kwargs: dict[str, Any]) -> Any:
    """Call `run_eval(**kwargs)` to completion, whether it is sync or async."""
    with patch("evals.run_eval.load_seed", _serve_seed):
        return asyncio.run(_call(kwargs))


def run(world: World, client: FakeModelClient | None = None, **overrides: Any) -> Ran:
    client = FakeModelClient(world.seed_ids) if client is None else client
    kwargs = run_kwargs(world, client, **overrides)
    return Ran(call_run_eval(kwargs), client, world, kwargs)


def expect_app_error(step: str, kwargs: dict[str, Any]) -> AppError:
    try:
        call_run_eval(kwargs)
    except AppError as err:
        assert (err.component, err.step) == ("C18", step), f"got {err.component}:{err.step}"
        return err
    raise AssertionError(f"expected AppError at step {step}, but run_eval returned")
