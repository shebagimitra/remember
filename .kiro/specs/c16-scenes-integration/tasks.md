# Implementation Plan: C16 Scenes Integration

## Overview

Implement `SceneHost` and its scene library under `frontend/src/scenes/` and `assets/scenes/`, following `design.md`. Do not edit `RecipientPane`, `ResultView`, `RevealCard`, `DemoShell`, or any existing test. The only files allowed outside the C16 directories are `frontend/tsconfig.json` and `frontend/eslint.config.js` (design F5). Stop and ask if a contract fact is missing.

## Tasks

- [x] 1. Write the tests first
  - [x] 1.1 Create `backend/tests/unit/test_c16_scenes_manifest.py` with the required file header
    - `test_assets_budget_and_manifest`: validate with `SceneManifest`, load with C12 `_load_manifest`, run `scripts/check_assets.py` (exit 0), check every asset path exists and size budgets
    - _Requirements: 1.1 to 1.5_
  - [x] 1.2 Create `frontend/src/scenes/sceneMachine.test.ts` (test 1 of the design table)
    - _Requirements: 3.1 to 3.4_
  - [x] 1.3 Create `frontend/src/scenes/SceneHost.test.tsx` (tests 2 to 10) with `vi.useFakeTimers()` and a `matchMedia` stub
    - Cover: Min_Play, `none` screen and return, found/none same timing, 12 s resting, error and invalid direction resting, captions for all four scenes, reduced motion 400 ms, keyboard and pointer for all four scenes, no-interaction reveal
    - _Requirements: 2, 4, 5, 6, 7, 8_
  - [x] 1.4 Create `frontend/src/scenes/sceneStyles.test.ts` (test 11): read the four CSS files and assert `steps(`, `image-rendering: pixelated`, and keyframes limited to `transform`, `opacity`, `background-position`
    - _Requirements: 9.1 to 9.4_

- [x] 2. Consolidate assets and manifest
  - Move the 20 SVGs from `assets/scenes/load_screen_bundles/*/assets/scenes/<scene>/` to `assets/scenes/<scene>/`
  - Write `assets/scenes/scenes.json` with only `id`, `palettes`, `captions`, `assets` per scene (paths like `lantern/room.svg`), captions copied verbatim from the builder manifests
  - Run `python scripts/check_assets.py` and `pytest -k c16`; fix the manifest, not the checker
  - _Requirements: 1.1 to 1.5_

- [x] 3. Move and patch the builder code
  - Move the four `.jsx` and `.css` files to `frontend/src/scenes/library/` and add `index.js` plus `index.d.ts` (prop types per design)
  - Replace each `scenes.json` import with `import scenesManifest from "../sceneSpecs"` (F6)
  - Patch each scene so a `found` outcome resolves automatically at Min_Play, like `none`, including the 300 ms mid-interaction wait (F3). Leave the toys unchanged otherwise
  - Confirm `timeoutMs={Infinity}` disables each scene's own resting UI (F4); change the scene only if it does not
  - Fix any CSS rule that fails test 11 at the root
  - Delete `assets/scenes/load_screen_bundles/` and `frontend/src/scenes/load_screen_bundles/` after the move
  - _Requirements: 1.6, 2.3, 2.4, 5.7, 6.1, 7, 8, 9_

- [x] 4. Implement the host
  - [x] 4.1 `sceneSpecs.ts`: typed manifest import, vocab lists, `validateDirection` returning a typed error
    - _Requirements: 5.3, 6.2, 6.3_
  - [x] 4.2 `sceneMachine.ts`: pure reducer and event types
    - _Requirements: 3_
  - [x] 4.3 `NoneScreen.tsx` and `scenes.css`
    - _Requirements: 4.2, 4.3_
  - [x] 4.4 `SceneHost.tsx` and `index.ts`: validate direction, mount the matching scene with `resolveOutcome`, own the 12 s timer, map results per design, reuse `RestingNotice`
    - _Requirements: 2, 3, 4, 5_

- [x] 5. Widen the toolchain to the new code
  - In `frontend/tsconfig.json` change the exclude to `src/scenes/library`; in `frontend/eslint.config.js` change the ignore to `src/scenes/library/**`
  - _Requirements: 10.1_

- [x] 6. Checkpoint: frontend and component checks
  - Run in `frontend/`: `npm run typecheck`, `npm run lint`, `npm run test`
  - Run `python scripts/verify.py --fast` and `python scripts/verify.py --component c16`
  - Fix failures at the root cause without editing tests to fit the code. Ask the user if a test and a requirement disagree

- [ ] 7. Run the full verification and report
  - Run `python scripts/verify.py`
  - Paste its complete output verbatim in the completion report (max 15 lines of reporting plus the output): files created and edited, assumptions, anything not done, and the VERIFY items from the design (crisis timing, C17 wiring)
  - Include the pass/fail summary for typecheck, lint, Vitest, and `verify.py --fast`
  - _Requirements: 10.2 to 10.4_

## Notes

- Tests are written before the implementation. Do not modify a test to make the implementation pass.
- Task 7 must be last. Deferred by the user while C18 runs in parallel; run python scripts/verify.py after C18 lands.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3", "1.4"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3", "4.1", "4.2", "4.3"] },
    { "id": 3, "tasks": ["4.4", "5"] },
    { "id": 4, "tasks": ["6"] },
    { "id": 5, "tasks": ["7"] }
  ]
}
```
