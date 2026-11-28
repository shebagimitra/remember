# Scene A: The Lantern — React Bundle

App-ready React component and spec-compliant asset manifest for **Scene A ("The Lantern")**, stripped of the preview harness.

## Folder Structure (per `scenes_spec.md` Section 11)

```text
assets/
  scenes/
    scenes.json                  # Manifest (single source of truth for Scene A)
    lantern/
      room.svg                   # Room background pixel grid
      lantern_flame.svg          # Hanging lantern & flame
      ghost_base.svg             # Two-tone cute ghost base
      accessories.svg            # Scarf, party_hat, bandage_cap, tiny_cape
src/
  components/
    SceneALantern.jsx            # Scene A React component + RevealDirection validator
    SceneALantern.css            # Scoped 8-color CSS variable palettes & animations
    index.js                     # Barrel export
```

## Usage

```jsx
import { SceneALantern } from './components';

export function BufferScreen({ direction, outcome, onReveal, onRetry }) {
  return (
    <SceneALantern
      direction={direction}          // { scene: 'lantern', palette, speed, accessory, ghost_mood, caption_id }
      resolveOutcome={outcome}       // 'pending' | 'found' | 'none'
      onResolved={(variant) => onReveal(variant)}
      onTimeout={() => console.info('Scene timed out at 12s')}
      onRetry={onRetry}
      onError={(err) => console.error(err)}
    />
  );
}
```

## Spec Behaviors Included

- **Hold-to-reveal (`resolveOutcome="found"`):** Silently arms when a match is ready (zero visual spoilers before resolve). Once the 2-second minimum play window passes and the user holds the lantern to warmth step 3 (or taps once in `prefers-reduced-motion`), it flares gold (720 ms / 400 ms reduced motion) and fires `onResolved('found')`.
- **Gentle no-match (`resolveOutcome="none"`):** Waits for 2 seconds (plus up to 300 ms if mid-hold), settles the flame, waves the ghost, fades gently, and fires `onResolved('none')`.
- **Timing & validation:** Enforces 6 s patient idle loop, 12 s `"The demo is resting"` timeout with Retry, and strict `RevealDirection` validation against `assets/scenes/scenes.json`.
- **Interactive room:** Press-and-hold lantern (pointer + `Space`/`Enter`), clickable window moon toggle, clickable accessories that fall off for the current play, and clickable shelf gourd.
