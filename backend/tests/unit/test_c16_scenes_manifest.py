"""C16 manifest tests: the consolidated scene manifest and its asset budgets.
Purpose: Prove assets/scenes/scenes.json matches C1's SceneManifest, loads through C12, passes
    scripts/check_assets.py, and keeps every asset file within the size budgets.
Input: assets/scenes/scenes.json and the asset files it lists.
Output: pytest results.
Called by: python scripts/verify.py (unit suite) and --component c16.
Calls: backend.app.contracts.scenes, backend.app.main._load_manifest, scripts/check_assets.py.
If it breaks check: assets/scenes/scenes.json against docs/scenes_spec.md sections 5, 7, and 11.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from backend.app.contracts.scenes import SceneManifest
from backend.app.contracts.vocab import PaletteId, SceneId
from backend.app.main import _load_manifest

REPO = Path(__file__).resolve().parents[3]
SCENES_DIR = REPO / "assets" / "scenes"
MANIFEST = SCENES_DIR / "scenes.json"
MAX_SCENE_BYTES = 60 * 1024
MAX_TOTAL_BYTES = 250 * 1024
ENTRY_KEYS = {"id", "palettes", "captions", "assets"}


def test_assets_budget_and_manifest() -> None:
    raw = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest = SceneManifest.model_validate({"scenes": raw["scenes"]})
    assert {entry.id for entry in manifest.scenes} == set(SceneId)
    assert _load_manifest(MANIFEST) == manifest

    total = 0
    for entry in manifest.scenes:
        assert set(entry.palettes) == set(PaletteId)
        scene_bytes = 0
        for rel in entry.assets:
            path = SCENES_DIR / rel
            assert path.is_file(), f"{entry.id}: missing asset {rel}"
            scene_bytes += path.stat().st_size
        assert scene_bytes <= MAX_SCENE_BYTES
        total += scene_bytes
    assert total <= MAX_TOTAL_BYTES


def test_manifest_entries_hold_only_contract_keys() -> None:
    raw = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert [set(entry) for entry in raw["scenes"]] == [ENTRY_KEYS] * 4


def test_check_assets_script_passes() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/check_assets.py"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_no_raw_bundle_copies_remain() -> None:
    assert not (SCENES_DIR / "load_screen_bundles").exists()
    assert not (REPO / "frontend" / "src" / "scenes" / "load_screen_bundles").exists()
