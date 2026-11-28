# Scene B: The Fog — React Bundle

App-ready React component and spec-compliant asset manifest for **Scene B ("The Fog")**, stripped of the preview harness.

## Folder Structure (per `scenes_spec.md` Section 11)

```text
assets/
  scenes/
    scenes.json                  # Manifest entry for Scene B ("fog")
    fog/
      graveyard_bg.svg           # Moonlit graveyard path background
      fog_layers.svg             # 2-layer parallax fog
      props.svg                  # Flower, bat, and mini pumpkin
      ghost_base.svg             # Two-tone shy ghost base
      accessories.svg            # Bandage cap, scarf, party hat, tiny cape
src/
  components/
    SceneBFog.jsx                # Scene B React component + RevealDirection validator
    SceneBFog.css                # Scoped 8-color CSS variable palettes & animations
    index.js                     # Barrel export
```

## Usage

```jsx
import { SceneBFog } from './components';

export function BufferScreen({ direction, outcome, onReveal, onRetry }) {
  return (
    <SceneBFog
      direction={direction}          // { scene: 'fog', palette, speed, accessory, ghost_mood, caption_id }
      resolveOutcome={outcome}       // 'pending' | 'found' | 'none'
      onResolved={(variant) => onReveal(variant)}
      onTimeout={() => console.info('Scene timed out at 12s')}
      onRetry={onRetry}
      onError={(err) => console.error(err)}
    />
  );
}
```
