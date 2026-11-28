---
inclusion: always
---
# Repository Structure & Boundaries

## Layout
```text
/
├─ .kiro/            steering/, specs/, hooks/, agents/, skills/, settings/  (NEVER gitignore)
├─ backend/          app/ (api, contracts, harness, models, db, demo, prompts), tests/
├─ frontend/         src/, public/
├─ assets/           audio/, scenes/
├─ evals/            scenarios.json, heldout/, baselines/, run_eval.py, results/
├─ seed/             seed.json
├─ powers/           modular-build/, remember-harness/, remember-ui/, remember-eval/
├─ docs/             build_guide.md, failure_map.md, handoff_state.md, kiro_log.md, claims_audit.md
├─ scripts/          verify.py, check_headers.py, check_assets.py
└─ README.md  LICENSE  .env.example