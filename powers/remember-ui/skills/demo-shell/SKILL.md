---
name: demo-shell
description: Build DemoShell (split panes, acting-as switcher, moon-dial clock, sandbox reset). Use when working on C15.
---
# Demo Shell (C15)

1. Build against mock fixtures first and pass a `vitest` smoke test before wiring live API calls.
2. Include: split `RecipientPane` / `SenderPane`, an "acting as" sender switcher (Sam, Jordan, Priya; never James), a spooky moon-dial demo clock (`POST /api/clock`), and a "Reset demo" button (`POST /api/sandbox/reset`).
3. Use skeleton avatars for people and keep the ghost exclusively as the app's spirit in `SceneHost`.
4. Never include API keys, prompt text, or model SDKs in `frontend/`.