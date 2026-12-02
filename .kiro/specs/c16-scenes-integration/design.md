# Design Document: C16 Scenes Integration

Tier: LIGHT | Rigor: LIGHT

## Overview

C16 turns the builder's four pre-built pixel scenes into one component, `SceneHost`, that sits between a check-in submit and the result screen. It plays a scene for at least 2 seconds, then resolves into the reveal (handed to C17), the `none` screen, or the `"demo is resting"` error screen.

Sources: `docs/scenes_spec.md` (sections 3, 6, 7, 11), `docs/build_guide.md` C16 and section 1.11, the builder bundle at `C:\Users\utente\Downloads\load_screen_bundles` (already copied into this repo, see Findings), and the existing contracts in `backend/app/contracts/scenes.py` and `frontend/src/api/types.ts`.

**Input:** `RevealDirection` (known when the check-in is accepted), `CheckinResult | null` (known when polling finishes), `assets/scenes/scenes.json`, the builder's scene code.
**Output:** callbacks `onReveal(payload)`, `onDone()`, `onRetry()`; the `none` and resting screens render inside the host.

### Out of scope

- Editing `RecipientPane`, `ResultView`, `RevealCard`, or `DemoShell`. C17 owns wiring `SceneHost` into the recipient flow and removing the current 12 s poll timeout there. C16 only publishes the props contract below.
- New art, sound, more than four scenes, or any model call.

## Findings from the builder bundle

The bundle is not drop-in. Each finding below changes the design.

| # | Finding | Evidence | Decision |
|---|---|---|---|
| F1 | The bundle exists twice in the repo, unmodified: `assets/scenes/load_screen_bundles/` and `frontend/src/scenes/load_screen_bundles/`. | `list_directory` | Move the art and code to the final layout, then delete both raw copies. The originals stay in Downloads. |
| F2 | Four separate `scenes.json` files with extra keys (`name`, `mood`, `sprites`, `speeds`, ...) and asset paths prefixed `assets/scenes/`. C1's `SceneEntry` forbids extra keys, `check_assets.py` resolves paths relative to `assets/scenes/`, and C12 reads only `{"scenes": [...]}`. No consolidated `assets/scenes/scenes.json` exists, so C12 start-up currently fails with `CONFIG_MISSING`. | `contracts/scenes.py`, `main._load_manifest`, `check_assets.py` | Write one consolidated manifest with exactly `id`, `palettes`, `captions`, `assets` per scene. The vocab lists the builder code reads (`speeds`, `ghost_moods`, `accessories`) come from a TypeScript module, not from the manifest. |
| F3 | **Existence leak.** On a `none` outcome each scene resolves by itself at 2 s. On a `found` outcome the lantern needs a 720 ms hold, the fog needs a drag, the firefly and pumpkin need a tap. A user who does not touch the scene sees `none` resolve on time and `found` hang until the 12 s timeout, which then shows "resting". This breaks hard rule 2 and shows a wrong answer. | `SceneALantern.jsx` lines 191-252, `SceneDPumpkin.jsx` lines 187-210 | Patch each scene so `found` resolves exactly like `none`: automatically once 2 s have passed (plus at most 300 ms to finish an active tap). The toys stay as play, they no longer gate the result. |
| F4 | Each scene renders its own "The demo is resting" screen with its own copy and runs its own 12 s timer. The product requires the exact text `RESTING_MESSAGE`. | `SceneALantern.jsx` lines 355-370 | `SceneHost` owns the resting screen and the 12 s timer. It validates the direction before mounting a scene, and passes `timeoutMs={Infinity}` so the scene's own resting UI can never show. |
| F5 | `tsconfig.json` excludes `src/scenes` and `eslint.config.js` ignores `src/scenes/**`, so new TypeScript there would go unchecked. | config files | Narrow both to `src/scenes/library/**` (the untyped builder JSX). Host, machine, manifest, and tests are checked. |
| F6 | Builder JSX imports `../../assets/scenes/scenes.json` relative to the bundle. | all four `.jsx` | Replace that one import line with `import scenesManifest from "../sceneSpecs"`, a module that merges the consolidated manifest with the vocab lists (F2). |
| F7 | The SVG files are listed in the manifests but no JSX file loads them; the scenes draw with CSS. | grep for `.svg` in `.jsx` | Keep the SVGs as the manifest's `assets` list (they satisfy `check_assets.py`, about 22 KB total). No loader is added. |

## Architecture

### File layout

```text
assets/scenes/
  scenes.json                       consolidated manifest (F2)
  lantern/ fog/ firefly/ pumpkin/   builder SVGs, moved from the bundle copies
frontend/src/scenes/
  library/                          builder code, patched per F3, F6 (eslint/tsc-excluded)
    SceneALantern.jsx/.css  SceneBFog.jsx/.css  SceneCFirefly.jsx/.css  SceneDPumpkin.jsx/.css
    index.js  index.d.ts            barrel + prop types so TypeScript can import the JSX
  sceneSpecs.ts                     manifest + vocab lists, typed
  sceneMachine.ts                   pure reducer: idle -> playing -> resolving -> revealed | resting
  SceneHost.tsx                     the component
  NoneScreen.tsx                    count-safe none screen with "Back to check-in"
  scenes.css                        host, none, and resting layout only
  index.ts                          exports SceneHost and SceneHostProps
  sceneMachine.test.ts  SceneHost.test.tsx  sceneStyles.test.ts
backend/tests/unit/test_c16_scenes_manifest.py
```

`frontend/src/scenes/load_screen_bundles/` and `assets/scenes/load_screen_bundles/` are deleted once their files are moved.

### Props contract (the hand-off to C17)

```ts
interface SceneHostProps {
  direction: RevealDirection | null;       // null renders nothing (idle)
  result: CheckinResult | null;            // null = still pending
  onReveal: (payload: RevealPayload | CrisisPayload) => void;
  onDone: () => void;                      // "Back to check-in" on the none screen
  onRetry: () => void;                     // "Try again" on the resting screen
  minPlayMs?: number;                      // default 2000, tests only
  timeoutMs?: number;                      // default 12000, tests only
}
```

The parent mounts a new `SceneHost` with a new `key` for every check-in. The host takes no check-in text, so it cannot echo it.

### State machine

```mermaid
stateDiagram-v2
  [*] --> idle
  idle --> playing: direction valid
  idle --> resting: direction invalid
  playing --> resolving: result reveal|crisis|none and play time >= 2s
  playing --> resting: result error
  playing --> resting: no result at 12s
  resolving --> revealed: resolve animation done
  revealed --> [*]
  resting --> [*]
```

`sceneMachine.ts` is a pure reducer `(state, event) => state` with events `DIRECTION(valid | invalid)`, `RESULT(kind)`, `RESOLVE_DONE`, `TIMEOUT`. `resting` and `revealed` are terminal, so a late result after `resting` is ignored. The reducer keeps no clock; `SceneHost` supplies the timer events.

### Outcome mapping

| `result` | Scene `resolveOutcome` | Final screen |
|---|---|---|
| `null` | `pending` | scene keeps playing |
| `reveal` | `found` | `onReveal(payload)` |
| `crisis` | `found` | `onReveal(payload)` (same timing as a reveal; see Assumptions) |
| `none` | `none` | `NoneScreen` with `result.message`, button calls `onDone` |
| `error`, or no result at `timeoutMs` | `pending` | resting screen with `RESTING_MESSAGE`, button calls `onRetry` |

`error` never routes to `NoneScreen`, and `none` never routes to resting. The 12 s timer fires only while no result has arrived. A `reveal` or `none` result received at 11.9 s still finishes its 0.4 to 0.72 s resolve.

### Timing

| Rule | Value | Where enforced |
|---|---|---|
| Minimum play before resolve starts | 2000 ms from mount | scene (`minPlayMs`), asserted by host tests |
| Active tap at resolve time | wait up to 300 ms | scene |
| Resolve animation | 720 ms; 400 ms cross-fade under `prefers-reduced-motion` | scene |
| Patient idle after 6 s | no text, no counts | scene (`patientMs`) |
| Hard timeout with no result | 12000 ms | host timer |

Found and none resolve on the same schedule (F3), so timing carries no existence signal.

### Manifest

```json
{ "scenes": [
  { "id": "lantern",
    "palettes": ["warm", "cool", "bright"],
    "captions": ["Lighting the lantern", "Warming up the room", "Just a moment",
                 "Taking it slow", "Settling in", "Almost there"],
    "assets": ["lantern/room.svg", "lantern/lantern_flame.svg",
               "lantern/ghost_base.svg", "lantern/accessories.svg"] }
] }
```

The real file holds all four scenes, with captions copied verbatim from the builder manifests (they match `scenes_spec.md` section 4). It validates against `SceneManifest` and `check_assets.py`, and `main._load_manifest` loads it. `sceneSpecs.ts` imports the same file, so one file is the source of truth for captions, palettes, and ids on both sides.

`sceneSpecs.ts` also exports `SPEEDS`, `GHOST_MOODS`, `ACCESSORIES` (the C1 vocab values) and a `validateDirection(direction)` that returns a typed error `{ code: "INVALID_REVEAL_DIRECTION", field }`. The host calls it before mounting; the builder's own `validateRevealDirection` stays as a second check.

### Input and accessibility

The builders already provide pointer events, keyboard handlers (Enter/Space), and `aria-label`s on every toy. C16 keeps them and adds tests. `prefers-reduced-motion` is read through `window.matchMedia` in the scene code; the host adds no second reader.

### Styling constraints

The builder CSS is kept. A static test reads each CSS file and asserts: `steps(` is used for sprite frames, `image-rendering: pixelated` appears, and every `@keyframes` block animates only `transform` and `opacity` (plus `background-position` for `steps()` sprite stepping, which `scenes_spec.md` section 7 allows). Any violation is fixed in the CSS, not allow-listed.

## Error handling

| Condition | Result | Never |
|---|---|---|
| Invalid direction (bad enum, `caption_id` outside 0..5, unknown scene) | resting screen, no scene mounted | default scene |
| `result.kind === "error"` | resting screen | `NoneScreen` |
| No result at 12 s | resting screen | `NoneScreen` |
| Valid `none` | `NoneScreen` | resting screen |
| Result arrives after `resting` | ignored | state change |

The resting screen text is `RESTING_MESSAGE` from `frontend/src/api/types.ts`, with no error code or detail. The host reuses `RestingNotice` unchanged (read-only import).

## Testing strategy

Vitest with fake timers (they also mock `Date`, which the scenes read). 11 tests:

| # | File | Test | Covers |
|---|---|---|---|
| 1 | `sceneMachine.test.ts` | legal transitions and terminal states; late result ignored | state machine |
| 2 | `SceneHost.test.tsx` | `test_min_scene_play_time_2s`: result already present at mount, `onReveal` not called before 2 s, called after resolve | min dwell |
| 3 | same | `none` result at mount shows no `none` screen before 2 s, then shows it; "Back to check-in" calls `onDone` | none path |
| 4 | same | found and none finish at the same fake-clock time | no timing leak |
| 5 | same | `test_hard_timeout_12s_shows_resting`: no result, resting text exact, no `none` screen, retry calls `onRetry` | timeout |
| 6 | same | `error` result and invalid direction show resting, never `none` | typed errors |
| 7 | same | `test_scene_captions_from_fixed_bank_only`: for each of the 4 scenes the caption equals `manifest[scene].captions[caption_id]` | captions, all 4 scenes |
| 8 | same | `test_reduced_motion_and_keyboard` (motion half): with `matchMedia` reduced, resolve completes in 400 ms | reduced motion |
| 9 | same | keyboard half: for each of the 4 scenes the main toy has an accessible name and responds to Enter/Space and to pointer events | input, all 4 scenes |
| 10 | same | a user who never touches the scene still gets the reveal at about 2.7 s (F3 regression) | no interaction gate |
| 11 | `sceneStyles.test.ts` | CSS audit described above | performance rules |

Python: `backend/tests/unit/test_c16_scenes_manifest.py` holds `test_assets_budget_and_manifest`. It validates `assets/scenes/scenes.json` with `SceneManifest`, loads it through C12's `_load_manifest`, runs `scripts/check_assets.py` and expects exit 0, and asserts every `assets` path exists and the per-scene and total sizes are under 60 KB and 250 KB.

## Assumptions and VERIFY items

- **Crisis result** follows the `found` timing (2 s minimum), so it cannot be told apart from a reveal by timing. VERIFY: confirm a crisis message may wait 2 to 3 s.
- **C12 `_load_manifest`** is module-private. The test imports it by name because the user asked for C12's validation to be exercised.
- **Wiring** into `RecipientPane` is C17's task. Until then the app still shows the old "ghost is looking" placeholder.
- `verify.py --component c16` runs only `pytest -k c16`, so the frontend tests run in full `verify.py` and in `npm run test`.
- Edits outside the C16 directories, all required by the findings: `frontend/tsconfig.json` and `frontend/eslint.config.js` (F5), plus new `assets/scenes/scenes.json` and the moved SVGs.
