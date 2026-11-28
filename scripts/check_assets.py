#!/usr/bin/env python3
"""
Purpose: Validate assets/scenes/scenes.json manifest, file existence, palettes, captions, and size budgets.
Input: assets/scenes/scenes.json and referenced asset files.
Output: Exit code 0 if valid, 1 with violations otherwise.
Called by: scripts/verify.py.
Calls: Python stdlib only (json, pathlib).
If it breaks check: Inspect assets/scenes/scenes.json against scenes_spec.md sections 5, 7, and 11.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENES_DIR = ROOT / "assets/scenes"
MANIFEST_PATH = SCENES_DIR / "scenes.json"

ALLOWED_SCENES = {"lantern", "fog", "firefly", "pumpkin"}
REQUIRED_PALETTES = {"warm", "cool", "bright"}
MAX_SCENE_BYTES = 60 * 1024
MAX_TOTAL_BYTES = 250 * 1024


def main() -> int:
    if not MANIFEST_PATH.exists():
        print(f"FAIL: {MANIFEST_PATH.relative_to(ROOT)} not found.")
        return 1
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])
    errors: list[str] = []
    seen_ids: set[str] = set()
    total_bytes = 0

    for entry in scenes:
        sid = entry.get("id")
        if sid not in ALLOWED_SCENES:
            errors.append(f"Unknown scene id: {sid!r} (allowed: {sorted(ALLOWED_SCENES)})")
            continue
        seen_ids.add(sid)
        palettes = set(entry.get("palettes", []))
        if not REQUIRED_PALETTES.issubset(palettes):
            errors.append(f"Scene {sid}: missing palettes {sorted(REQUIRED_PALETTES - palettes)}")
        captions = entry.get("captions", [])
        if not isinstance(captions, list) or len(captions) != 6:
            errors.append(f"Scene {sid}: expected 6 captions, got {len(captions) if isinstance(captions, list) else 'invalid'}")

        scene_bytes = 0
        for rel_asset in entry.get("assets", []):
            asset_path = SCENES_DIR / rel_asset
            if not asset_path.exists():
                errors.append(f"Scene {sid}: missing asset file {rel_asset}")
                continue
            scene_bytes += asset_path.stat().st_size
        total_bytes += scene_bytes
        if scene_bytes > MAX_SCENE_BYTES:
            errors.append(f"Scene {sid}: {scene_bytes} bytes exceeds {MAX_SCENE_BYTES} byte budget")

    if seen_ids != ALLOWED_SCENES:
        errors.append(f"Manifest scene ids {sorted(seen_ids)} must match contract {sorted(ALLOWED_SCENES)}")
    if total_bytes > MAX_TOTAL_BYTES:
        errors.append(f"Total scene assets {total_bytes} bytes exceeds {MAX_TOTAL_BYTES} byte budget")

    if errors:
        print("FAIL: Asset checks failed:\n  " + "\n  ".join(errors))
        return 1
    print(f"PASS: Scene assets valid ({total_bytes} bytes total).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())