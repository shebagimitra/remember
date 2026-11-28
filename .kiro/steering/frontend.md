---
inclusion: fileMatch
fileMatchPattern: "frontend/**"
---
# Frontend Rules & Feature Map

## Design Language & Scenes
- **Theme:** Cute-spooky Halloween (lantern-lit room, sealed notes, skeleton avatars for people, ghost as the app's spirit) where spooky elements serve function—not decoration.
- **UI SDK:** Use UI SDK for interaction behaviors (press/hold, focus, popups, keyboard); apply our own pixel styling and assets.
- **Scenes:** Follow `scenes_spec.md` strictly—fixed-menu captions only, minimum 2 s play time, 12 s hard timeout to `"demo is resting"`, valid `none` resolves to the `none` screen (never errors), honor `prefers-reduced-motion`, and support pointer + keyboard (Enter/Space).
- **Reveal card:** Render sender words verbatim; omit `written_at`.
- **Security:** Never place API keys, prompt text, or model SDKs in client code.

## Feature Map (Shared Vocabulary)
| Screen / Component | Element | Action -> API Call |
|---|---|---|
| `DemoShell` | "Acting as" switcher | Switches active sender in `SenderPane` (local state) |
| `DemoShell` | Moon-dial clock | Fast-forwards demo date -> `POST /api/clock` |
| `DemoShell` | Reset button | Resets visitor sandbox -> `POST /api/sandbox/reset` |
| `RecipientPane` | Check-in box + person filter | Submits check-in -> `POST /api/checkins`, polls `GET /api/checkins/{result_id}` |
| `RecipientPane` | Fixed chip row | Submits pre-written chip -> `POST /api/checkins` |
| `SceneHost` | Interactive pixel toy | Plays `RevealDirection` (≥ 2 s); resolves to `RevealCard`, `none` screen, or `"demo is resting"` |
| `RevealCard` | Note / Audio player | Shows verbatim text or plays `GET /media/{file}` with transcript toggle |
| `SenderPane` | "+ Add person" & Interview | Step-by-step answer/skip/stop -> `POST /api/interview/next` |
| `SenderPane` | Note composer | Saves contribution -> `POST /api/contributions` |
| `SenderPane` | Daily prompt card | Loads sender-only prompt -> `GET /api/prompts/today` |

## Enforced by Tooling
- `tsc`, `eslint`, and `vitest` mock-mode smoke tests (`python scripts/verify.py`).
- `scripts/check_assets.py` validates `assets/scenes/scenes.json`, file existence, palette variants, and size budgets (~60 KB/scene, ~250 KB total).