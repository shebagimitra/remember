"""C12 dry run: the whole API over the real C4, C11, C8, C10, C6, C7 and C2 with a fake C5 client.
Purpose: Prove one visitor journey end to end with the shipped prompt templates: a strong match, a
    none followed by a nudge, a contribution with enrichment, a clock change, and a reset.
Input: A seeded sandbox with one eligible note, a scripted fake model, and fake clocks.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c12`, `python scripts/verify.py`.
Calls: `backend.app.main.create_app`, `backend.app.harness.*` loaders, `backend.tests.c12_helpers`.
If it breaks check: `.kiro/specs/c12-api-layer/design.md` (Integration dry run). Do not edit this
    file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.harness flips once C12 exists; keep lint stable)
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from backend.app.contracts.fixtures import make_index_card, make_scene_manifest
from backend.app.contracts.vocab import DecisionTier
from backend.app.harness.enrichment import load_index_card_prompt
from backend.app.harness.fit import load_fit_prompt
from backend.app.harness.intent import load_intent_prompt
from backend.app.harness.pipeline import PipelineResources
from backend.tests.c11_helpers import CHIP_ID, RECIPIENT, SENDER, ROOT, chip, verdict
from backend.tests.c12_helpers import NOW, FakeModel, make_deps, running, wait_for

PROMPTS = ROOT / "backend" / "app" / "prompts"
NEW_NOTE = {
    "sender_id": SENDER, "recipient_id": RECIPIENT, "type": "note", "text": "FIXTURE: dry run new words",
    "media_path": None, "caption": None, "event_id": None, "unlock_at": None,
}  # fmt: skip


def test_dry_run_visitor_journey(tmp_path: Path) -> None:
    created: dict[str, Any] = {}
    model = FakeModel(
        fit=verdict(cid="c_pool_0"),
        card=lambda _prompt: make_index_card(contribution_id=created["id"], reveal_safe=True),
    )
    deps, model, flow, clocks, sleeper, manager = make_deps(
        tmp_path / "dry", pool=1, model=model, dwell=2.0
    )
    real = PipelineResources(
        manifest=make_scene_manifest(),
        chips=(chip(),),
        intent_prompt=load_intent_prompt(PROMPTS / "intent_direction.txt"),
        fit_prompt=load_fit_prompt(PROMPTS / "fit_decide.txt"),
    )
    deps = replace(
        deps, resources=real, index_card_prompt=load_index_card_prompt(PROMPTS / "index_card.txt")
    )

    with running(tmp_path / "dry", deps_parts=(deps, model, flow, clocks, sleeper, manager)) as env:
        h = env.session()
        assert env.client.get("/api/state", headers=h).status_code == 200

        strong = env.run_checkin(h)["result"]  # strong match: verbatim words, no written_at
        assert (strong["kind"], strong["text"]) == (
            "reveal",
            "FIXTURE: pool words 0",
        ) and "written_at" not in strong
        assert sleeper.calls and all(
            0 < s <= 2.0 for s in sleeper.calls
        )  # the dwell went through the injected sleeper

        model.fit = verdict(DecisionTier.NONE)  # none, then a nudge for the sender
        none_id = env.checkin(h, chip_id=CHIP_ID).json()["result_id"]
        none = env.ready(h, none_id)["result"]
        assert none["kind"] == "none" and none["nudge_eligible"] is True
        assert env.nudge_rows(h) == 0
        assert (
            env.client.post(
                "/api/nudges", headers=h, json={"result_id": none_id, "sender_id": SENDER}
            ).status_code
            == 200
        )
        assert env.nudge_rows(h) == 1

        model.gate("index_card")  # a contribution, enriched in the background
        resp = env.client.post("/api/contributions", headers=h, json=NEW_NOTE)
        assert resp.status_code == 202
        created["id"] = resp.json()["contribution_id"]
        model.release["index_card"].set()

        def enriched() -> bool:
            with env.store(h) as repo:
                return repo.get_contribution(created["id"]).index_card is not None

        wait_for(enriched)

        later = NOW + timedelta(
            days=4
        )  # the demo clock moves, the wall clock does not decide `now`
        assert (
            env.client.post("/api/clock", headers=h, json={"now": later.isoformat()}).status_code
            == 200
        )
        assert (
            datetime.fromisoformat(env.client.get("/api/clock", headers=h).json()["now"]) == later
        )

        assert env.client.post("/api/sandbox/reset", headers=h).json() == {"status": "reset"}
        assert datetime.fromisoformat(env.client.get("/api/clock", headers=h).json()["now"]) == NOW
        assert env.nudge_rows(h) == 0
        with env.store(h) as repo:
            assert [c.id for c in repo.list_contributions_by_sender(SENDER)] == ["c_pool_0"]
        assert env.poll(h, none_id).status_code == 404
