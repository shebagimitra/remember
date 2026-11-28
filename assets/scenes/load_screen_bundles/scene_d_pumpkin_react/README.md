# Scene D: The Pumpkin — React Bundle

App-ready React component and spec-compliant asset manifest for **Scene D ("The Pumpkin")**, stripped of the preview harness.

## Folder Structure (per `scenes_spec.md` Section 11)

```text
assets/
  scenes/
    scenes.json                  # Manifest entry for Scene D ("pumpkin")
    pumpkin/
      table_bg.svg               # Dark wooden table & wall frame background
      candle_flame.svg           # Candle & 2-frame flame
      pumpkin_faces.svg          # 5-face big pumpkin
      envelope.svg               # Wax-sealed envelope
      ghost_base.svg             # Cheeky two-tone ghost mailman
      accessories.svg            # Tiny cape, scarf, party hat, bandage cap
src/
  components/
    SceneDPumpkin.jsx            # Scene D React component + RevealDirection validator
    SceneDPumpkin.css            # Scoped 8-color CSS variable palettes & animations
    index.js                     # Barrel export
```

## Usage

```jsx
import { SceneDPumpkin } from './components';

export function BufferScreen({ direction, outcome, onReveal, onRetry }) {
  return (
    <SceneDPumpkin
      direction={direction}          // { scene: 'pumpkin', palette, speed, accessory, ghost_mood, caption_id }
      resolveOutcome={outcome}       // 'pending' | 'found' | 'none'
      onResolved={(variant) => onReveal(variant)}
      onTimeout={() => console.info('Scene timed out at 12s')}
      onRetry={onRetry}
      onError={(err) => console.error(err)}
    />
  );
}
```
