# Scene C: The Firefly Burst — React Bundle

App-ready React component and spec-compliant asset manifest for **Scene C ("The Firefly Burst")**, stripped of the preview harness.

## Folder Structure (per `scenes_spec.md` Section 11)

```text
assets/
  scenes/
    scenes.json                  # Manifest entry for Scene C ("firefly")
    firefly/
      patch_bg.svg               # Starry pumpkin patch background
      fireflies.svg              # 6 blinking fireflies
      confetti.svg               # 3-frame confetti pixels
      ghost_base.svg             # Cheerful two-tone ghost base
      accessories.svg            # Party hat, scarf, bandage cap, tiny cape
src/
  components/
    SceneCFirefly.jsx            # Scene C React component + RevealDirection validator
    SceneCFirefly.css            # Scoped 8-color CSS variable palettes & animations
    index.js                     # Barrel export
```

## Usage

```jsx
import { SceneCFirefly } from './components';

export function BufferScreen({ direction, outcome, onReveal, onRetry }) {
  return (
    <SceneCFirefly
      direction={direction}          // { scene: 'firefly', palette, speed, accessory, ghost_mood, caption_id }
      resolveOutcome={outcome}       // 'pending' | 'found' | 'none'
      onResolved={(variant) => onReveal(variant)}
      onTimeout={() => console.info('Scene timed out at 12s')}
      onRetry={onRetry}
      onError={(err) => console.error(err)}
    />
  );
}
```
