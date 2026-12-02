# Requirements Document

## Introduction

C16 (Scenes Integration) integrates the builder's four pixel scenes (lantern, fog, firefly, pumpkin) into a `SceneHost` component under `frontend/src/scenes/`, with a consolidated manifest `assets/scenes/scenes.json`. The host plays a scene while a check-in result is pending, then resolves to a reveal hand-off (C17), the `none` screen, or the `"demo is resting"` screen. Requirements derive from `design.md` in this folder, `docs/scenes_spec.md`, and the C16 entry in `docs/build_guide.md`. Tier: LIGHT. Rigor: LIGHT.

## Glossary

- **Scene_Host**: the React component `SceneHost` in `frontend/src/scenes/SceneHost.tsx`.
- **Scene_Machine**: the pure reducer in `sceneMachine.ts` with states `idle`, `playing`, `resolving`, `revealed`, `resting`.
- **Scene**: one of the four builder components in `frontend/src/scenes/library/`.
- **Manifest**: `assets/scenes/scenes.json`.
- **Direction**: the `RevealDirection` passed to the Scene_Host.
- **Result**: the `CheckinResult` passed to the Scene_Host, or `null` while pending.
- **Min_Play**: 2000 ms from Scene_Host mount.
- **Hard_Timeout**: 12000 ms from Scene_Host mount.
- **Resting_Screen**: the screen that shows `RESTING_MESSAGE` and a "Try again" button.
- **None_Screen**: the screen that shows `NonePayload.message` and a "Back to check-in" button.
- **Asset_Checker**: `scripts/check_assets.py`.

## Requirements

### Requirement 1: Consolidated manifest and assets

**User Story:** As the backend and the frontend, I want one manifest that both can load, so that scene ids, palettes, and captions have one source of truth.

#### Acceptance Criteria

1. THE Manifest SHALL contain exactly one entry for each of `lantern`, `fog`, `firefly`, and `pumpkin`, and each entry SHALL contain only the keys `id`, `palettes`, `captions`, and `assets`.
2. THE Manifest SHALL list the palettes `warm`, `cool`, and `bright` and exactly 6 captions for every scene.
3. THE Manifest SHALL validate against the C1 `SceneManifest` model and load through C12 `_load_manifest` without error.
4. THE Asset_Checker SHALL exit 0 on the Manifest, and every path in an `assets` list SHALL resolve under `assets/scenes/`.
5. THE assets of one scene SHALL total at most 60 KB, and the assets of all scenes SHALL total at most 250 KB.
6. THE repository SHALL contain no `load_screen_bundles` directory under `assets/scenes/` or `frontend/src/scenes/`.

### Requirement 2: Minimum play time

**User Story:** As a recipient, I want the scene to play for a moment even when the answer is instant, so that the screen does not flash and timing does not reveal whether a note exists.

#### Acceptance Criteria

1. WHEN a Result is present at mount, THE Scene_Host SHALL start the resolve no earlier than Min_Play.
2. THE Scene_Host SHALL NOT call `onReveal` and SHALL NOT show the None_Screen before Min_Play has elapsed.
3. WHEN a Result of kind `reveal`, `crisis`, or `none` is present, THE Scene SHALL start its resolve at the same time for every kind, without waiting for user input.
4. WHEN the user is mid-interaction at resolve time, THE Scene SHALL finish the interaction for at most 300 ms before resolving.

### Requirement 3: State machine

**User Story:** As a developer, I want explicit states, so that the host cannot end in an undefined screen.

#### Acceptance Criteria

1. THE Scene_Machine SHALL move only along `idle -> playing -> resolving -> revealed`, or from `idle` or `playing` to `resting`.
2. WHEN the Scene_Machine is in `revealed` or `resting`, THE Scene_Host SHALL ignore every later event, including a late Result.
3. THE Scene_Machine SHALL hold no clock; THE Scene_Host SHALL supply timer events.
4. WHEN Direction is `null`, THE Scene_Host SHALL render nothing.

### Requirement 4: Resolve outcomes

**User Story:** As a recipient, I want each result to land on the right screen, so that I see my friend's words, a gentle none message, or an honest error.

#### Acceptance Criteria

1. WHEN the Result is `reveal` or `crisis`, THE Scene_Host SHALL call `onReveal` once with that payload unchanged, after the resolve animation.
2. WHEN the Result is `none`, THE Scene_Host SHALL show the None_Screen with `Result.message` unchanged and a "Back to check-in" button that calls `onDone`.
3. THE Scene_Host SHALL NOT show any count, existence hint, or `written_at` on any screen it renders.
4. THE Scene_Host SHALL accept no check-in text and SHALL NOT render any text derived from the check-in.

### Requirement 5: Hard timeout and typed errors

**User Story:** As a recipient, I want an honest "resting" message when something goes wrong, so that I never get a silent wrong answer.

#### Acceptance Criteria

1. WHEN no Result has arrived at Hard_Timeout, THE Scene_Host SHALL show the Resting_Screen.
2. WHEN the Result is of kind `error`, THE Scene_Host SHALL show the Resting_Screen.
3. IF the Direction fails validation against the Manifest and the vocab lists, THEN THE Scene_Host SHALL show the Resting_Screen and SHALL NOT mount any Scene.
4. THE Resting_Screen SHALL show exactly `RESTING_MESSAGE` and no error code or detail, and its button SHALL call `onRetry`.
5. THE Scene_Host SHALL NOT show the None_Screen for a timeout, an `error` Result, or an invalid Direction.
6. THE Scene_Host SHALL NOT show the Resting_Screen for a valid `none` Result.
7. THE Scene SHALL NOT render its own resting screen.

### Requirement 6: Captions

**User Story:** As the app, I want captions from a fixed bank, so that no model or user text appears in the scene.

#### Acceptance Criteria

1. THE Scene SHALL display the caption `Manifest[scene].captions[caption_id]` and no other caption text.
2. WHEN the Direction has a `caption_id` outside 0 to 5, THE Scene_Host SHALL treat the Direction as invalid.
3. THE caption text SHALL come from the Manifest file that the backend also loads.

### Requirement 7: Reduced motion

**User Story:** As a user who prefers reduced motion, I want a calm version, so that the screen is usable without animation.

#### Acceptance Criteria

1. WHILE `prefers-reduced-motion: reduce` matches, THE Scene SHALL complete the resolve in 400 ms.
2. WHILE `prefers-reduced-motion: reduce` matches, THE Scene SHALL offer one simple tap reaction.
3. WHILE `prefers-reduced-motion: reduce` does not match, THE Scene SHALL complete the resolve in 720 ms.

### Requirement 8: Keyboard and pointer input

**User Story:** As a user on keyboard, mouse, or touch, I want to play with the scene, so that the wait feels light.

#### Acceptance Criteria

1. THE Scene SHALL provide at least one interactive element with an accessible name, reachable by keyboard.
2. WHEN that element receives Enter or Space, THE Scene SHALL trigger its toy.
3. WHEN that element receives a pointer event (mouse or touch), THE Scene SHALL trigger its toy.
4. THE requirement SHALL hold for all four Scenes.

### Requirement 9: Styling and performance rules

**User Story:** As a user on a mid-range phone, I want smooth animation, so that the scene runs at 60 fps.

#### Acceptance Criteria

1. THE Scene CSS SHALL use `steps()` for sprite frame stepping.
2. THE Scene CSS SHALL declare `image-rendering: pixelated`.
3. THE `@keyframes` blocks in Scene CSS SHALL animate only `transform`, `opacity`, and `background-position` used with `steps()`.
4. THE Scene library SHALL contain no network fetch and no audio.

### Requirement 10: Toolchain coverage and scope

**User Story:** As the maintainer, I want the new code checked by the normal tools, so that it cannot hide errors.

#### Acceptance Criteria

1. THE `tsc` and `eslint` configurations SHALL check every TypeScript file under `frontend/src/scenes/` and SHALL exclude only `frontend/src/scenes/library/`.
2. THE implementation SHALL NOT edit `RecipientPane`, `ResultView`, `RevealCard`, or any existing test.
3. THE implementation SHALL add 8 to 12 Vitest tests that cover the state machine, Min_Play, reduced motion, and all four scenes.
4. WHEN `python scripts/verify.py` runs, THE run SHALL pass, and its full output SHALL be pasted in the completion report.
