---
name: pixel-scene
description: Wire the builder's pre-built pixel-art buffer scenes into SceneHost (C16). Use when working on scenes, sprites, or scenes.json.
---
# Pixel Scene Integration (C16)

1. **Locate pre-built scene bundles:** Inspect `C:\Users\utente\Downloads\Load Screen Bundles` for the builder's existing `assets` and `src` folders. (If workspace permissions block reading outside the repo, STOP and ask the builder to copy them into `assets/scenes/` and `frontend/src/scenes/`.)
2. **Import into repo:** Place sprite/background assets and `scenes.json` under `assets/scenes/`, and scene React/TS components under `frontend/src/scenes/`.
3. **Wire state machine (`idle -> playing -> resolving -> revealed`):**
   - Enforce a **2-second minimum** play time before resolving (masks empty-pool timing).
   - Valid `none` decision resolves to the scene loader's **`none` screen** with a count-safe message and return-to-check-in action.
   - Any error or **12-second hard timeout** shows `"The demo is resting right now. Please try again in a moment."` with retry—never the `none` screen.
4. **Verify:** Run `python scripts/check_assets.py` (schema, 3 palettes/scene, 6 captions/scene, ~60 KB/scene, ~250 KB total) and `vitest` reduced-motion/keyboard tests.