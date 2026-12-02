"""C12 Task 11 tests: build_dependencies wiring, the C13 sender flow, and main(argv).
Purpose: Prove the production assembly in backend/app/main.py without a live model or a real server.
Input: A temporary repository root built from the shipped seed and prompts, a fake C5 client patched
    over create_model_client, and a patched uvicorn.run.
Output: pytest results.
Called by: python scripts/verify.py (unit suite) and --component c12.
Calls: backend.app.main, backend.tests.c12_helpers (FakeModel), backend.app.contracts.fixtures.
If it breaks check: backend/app/main.py (build_dependencies, DemoSenderFlow, main). Every synthetic
    text starts with FIXTURE:.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import main as app_main
from backend.app.api.deps import ApiDependencies
from backend.app.contracts.errors import AppError
from backend.app.contracts.fixtures import make_scene_manifest
from backend.app.contracts.vocab import ErrorCode
from backend.app.demo.seed_loader import EXPECTED_CHIP_IDS, load_seed
from backend.tests.c12_helpers import HEADER, FakeModel, assert_resting

REPO = Path(__file__).resolve().parents[3]
ENV_VALUES = {
    "MODEL_PROVIDER": "fixture_provider",
    "MODEL_NAME": "fixture-model",
    "MODEL_API_KEY": "FIXTURE-not-a-real-key",
    "DEMO_MODE": "true",
    "DAILY_CALL_CAP": "321",
    "PER_SESSION_RATE": "1000",
    "SANDBOX_TTL_HOURS": "3",
}
PERSON = "p_maya"
SENDER = "p_sam"
ANSWER = "FIXTURE: private answer text"


def make_root(tmp_path: Path, *, manifest: bool = True, frontend: bool = True) -> Path:
    """A repository root with the real seed and prompts and a fixture manifest."""
    root = tmp_path / "repo"
    (root / "seed").mkdir(parents=True)
    shutil.copy(REPO / "seed" / "seed.json", root / "seed" / "seed.json")
    shutil.copytree(REPO / "backend" / "app" / "prompts", root / "backend" / "app" / "prompts")
    (root / "assets" / "audio").mkdir(parents=True)
    if manifest:
        scenes = [e.model_dump(mode="json") for e in make_scene_manifest().scenes]
        (root / "assets" / "scenes").mkdir()
        (root / "assets" / "scenes" / "scenes.json").write_text(
            json.dumps({"version": "FIXTURE", "scenes": scenes}), encoding="utf-8"
        )
    if frontend:
        (root / "frontend" / "dist").mkdir(parents=True)
        (root / "frontend" / "dist" / "index.html").write_text("<html>FIXTURE</html>")
    return root


class Created:
    """Records what build_dependencies passed to create_model_client."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, float]] = []
        self.model = FakeModel()


@pytest.fixture
def created(monkeypatch: pytest.MonkeyPatch) -> Created:
    """Fake C5 factory and a fixed process environment; no network, no provider SDK."""
    record = Created()

    def fake_create(config: Any, *, timeout_s: float) -> FakeModel:
        record.calls.append((config, timeout_s))
        return record.model

    monkeypatch.setattr(app_main, "create_model_client", fake_create)
    for key, value in ENV_VALUES.items():
        monkeypatch.setenv(key, value)
    return record


@pytest.fixture
def api(tmp_path: Path, created: Created) -> Callable[[], tuple[TestClient, ApiDependencies]]:
    return lambda: (
        TestClient(app_main.create_app(deps := app_main.build_dependencies(make_root(tmp_path)))),
        deps,
    )


def session_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/session")
    assert resp.status_code == 201, resp.text
    return {HEADER: resp.json()["session_id"]}


def interview(client: TestClient, headers: dict[str, str], action: str) -> Any:
    body = {
        "person_id": PERSON,
        "action": action,
        "answer_text": ANSWER if action == "answer" else None,
    }
    return client.post("/api/interview/next", headers=headers, json=body)


def test_build_dependencies_wires_every_component(tmp_path: Path, created: Created) -> None:
    root = make_root(tmp_path)
    deps = app_main.build_dependencies(root)
    seed = load_seed(root / "seed" / "seed.json")
    prompts = root / "backend" / "app" / "prompts"

    assert (root / "seed" / "seed.db").is_file()
    assert (root / "sandboxes").is_dir()
    assert deps.client is created.model
    assert [c.id for c in deps.resources.chips] == list(EXPECTED_CHIP_IDS)
    assert deps.resources.chips == seed.chips
    assert deps.resources.manifest == make_scene_manifest()
    assert deps.resources.intent_prompt == (prompts / "intent_direction.txt").read_text("utf-8")
    assert deps.resources.fit_prompt == (prompts / "fit_decide.txt").read_text("utf-8")
    assert deps.index_card_prompt == (prompts / "index_card.txt").read_text("utf-8")
    assert isinstance(deps.sender_flow, app_main.DemoSenderFlow)
    settings = deps.settings
    assert settings.media_dir == root / "assets" / "audio"
    assert settings.frontend_dir == root / "frontend" / "dist"
    assert (settings.limits.daily_call_cap, settings.limits.per_session_rate) == (321, 1000)
    assert settings.limits.demo_mode is True
    assert deps.wall_clock().utcoffset() is not None
    assert deps.ticker() <= deps.ticker()
    assert created.calls[0][0].provider == "fixture_provider"
    app_main.create_app(deps)  # the assembled dependencies pass C12's own validation


@pytest.mark.parametrize("timeout_s", [app_main.MODEL_TIMEOUT_S, 12.5])
def test_min_dwell_is_at_least_the_model_call_timeout(
    tmp_path: Path, created: Created, monkeypatch: pytest.MonkeyPatch, timeout_s: float
) -> None:
    monkeypatch.setattr(app_main, "MODEL_TIMEOUT_S", timeout_s)
    deps = app_main.build_dependencies(make_root(tmp_path))
    passed = created.calls[0][1]
    assert passed == timeout_s
    assert deps.settings.min_dwell_s >= passed
    assert deps.settings.min_dwell_s >= app_main.BASE_DWELL_S


def test_build_dependencies_fails_loudly_before_creating_the_client(
    tmp_path: Path, created: Created
) -> None:
    with pytest.raises(AppError) as missing_root:
        app_main.build_dependencies(tmp_path / "nowhere")
    assert (missing_root.value.step, missing_root.value.code) == (
        "validate_root",
        ErrorCode.CONFIG_MISSING,
    )
    with pytest.raises(AppError) as no_manifest:
        app_main.build_dependencies(make_root(tmp_path, manifest=False))
    assert no_manifest.value.component == "C12"
    assert no_manifest.value.step == "load_scene_manifest"
    assert no_manifest.value.code is ErrorCode.CONFIG_MISSING
    assert created.calls == []


def test_interview_next_progresses_with_state_per_session(
    api: Callable[[], tuple[TestClient, ApiDependencies]],
) -> None:
    client, _ = api()
    with client:
        a, b = session_headers(client), session_headers(client)
        seen = [interview(client, a, "answer").json() for _ in range(6)]
        assert [(s["depth"], s["done"]) for s in seen[:4]] == [
            (0, False),  # the first call opens the interview; the answer is not stored
            (1, False),
            (2, False),
            (3, False),
        ]
        assert {s["topic"] for s in seen[:4]} == {"a shared laugh"}
        assert len({s["question"] for s in seen[:4]}) == 4
        assert seen[4]["depth"] == 0 and seen[4]["topic"] != "a shared laugh"  # depth cap moved on
        assert seen[5]["depth"] == 1 and seen[5]["topic"] == seen[4]["topic"]
        assert ANSWER not in json.dumps(seen)

        fresh = interview(
            client, b, "skip"
        ).json()  # another session starts at the opening question
        assert (fresh["depth"], fresh["topic"]) == (0, "a shared laugh")

        ended = interview(client, a, "stop").json()
        assert (ended["done"], ended["question"], ended["topic"]) == (True, None, None)
        restarted = interview(client, a, "skip").json()  # a finished interview starts again
        assert (restarted["depth"], restarted["topic"], restarted["done"]) == (
            0,
            "a shared laugh",
            False,
        )


def test_interview_failed_step_keeps_state_and_unknown_person_is_typed(
    api: Callable[[], tuple[TestClient, ApiDependencies]],
) -> None:
    client, _ = api()
    with client:
        h = session_headers(client)
        assert interview(client, h, "skip").json()["depth"] == 0
        assert interview(client, h, "answer").json()["depth"] == 1

        bad = client.post(
            "/api/interview/next",
            headers=h,
            json={"person_id": PERSON, "action": "answer", "answer_text": None},
        )
        assert_resting(bad, 400, "VALIDATION_ERROR")
        assert (
            interview(client, h, "answer").json()["depth"] == 2
        )  # the failed step changed nothing

        unknown = client.post(
            "/api/interview/next",
            headers=h,
            json={"person_id": "p_nobody", "action": "skip", "answer_text": None},
        )
        assert_resting(unknown)


def test_prompts_today_returns_sender_only_card(
    api: Callable[[], tuple[TestClient, ApiDependencies]],
) -> None:
    client, deps = api()
    with client:
        h = session_headers(client)
        card = client.get("/api/prompts/today", params={"sender_id": SENDER}, headers=h)
        assert card.status_code == 200, card.text
        body = card.json()
        assert body["person_id"] == PERSON
        assert body["person_name"] in body["prompt_text"]
        with deps.manager.open(h[HEADER], deps.wall_clock()) as repo:
            own = {c.id: c for c in repo.list_contributions_by_sender(SENDER)}
        assert body["source_context_id"] in own
        assert not [c for c in own.values() if c.text in body["prompt_text"]]  # never quotes a note
        assert (
            client.get("/api/prompts/today", params={"sender_id": SENDER}, headers=h).json() == body
        )

        assert_resting(
            client.get("/api/prompts/today", params={"sender_id": "p_nobody"}, headers=h),
            400,
            "VALIDATION_ERROR",
        )


def test_main_builds_the_app_and_starts_uvicorn(
    tmp_path: Path,
    created: Created,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = make_root(tmp_path)
    env_file = tmp_path / "fixture.env"
    env_file.write_text("\n".join(f"{k}={v}" for k, v in ENV_VALUES.items()), encoding="utf-8")
    for key in ENV_VALUES:
        monkeypatch.delenv(key)  # only the env file supplies configuration
    started: dict[str, Any] = {}

    def fake_run(app: FastAPI, *, host: str, port: int) -> None:
        started.update(app=app, host=host, port=port)

    monkeypatch.setattr(app_main.uvicorn, "run", fake_run)

    code = app_main.main(["--root", str(root), "--env-file", str(env_file), "--port", "9001"])

    assert code == 0
    assert isinstance(started["app"], FastAPI)
    assert (started["host"], started["port"]) == (app_main.DEFAULT_HOST, 9001)
    assert created.calls[0][0].name == "fixture-model"
    assert "FIXTURE-not-a-real-key" not in capsys.readouterr().err


def test_main_reports_typed_startup_failures_without_serving(
    tmp_path: Path,
    created: Created,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    served: list[object] = []
    monkeypatch.setattr(app_main.uvicorn, "run", lambda *a, **k: served.append(a))

    no_manifest = make_root(tmp_path / "a", manifest=False)
    assert app_main.main(["--root", str(no_manifest)]) == 1
    err = capsys.readouterr().err
    assert "component=C12 step=load_scene_manifest code=CONFIG_MISSING" in err

    no_frontend = make_root(tmp_path / "b", frontend=False)
    assert app_main.main(["--root", str(no_frontend)]) == 1
    assert "step=validate_frontend_dir code=CONFIG_MISSING" in capsys.readouterr().err
    assert created.model.closed is True  # a client built for a failed app is closed

    monkeypatch.delenv("MODEL_API_KEY")
    assert app_main.main(["--root", str(make_root(tmp_path / "c"))]) == 1
    assert "component=C3" in capsys.readouterr().err

    with pytest.raises(SystemExit) as usage:
        app_main.main([])  # --root is required
    assert usage.value.code == 2
    assert served == []
