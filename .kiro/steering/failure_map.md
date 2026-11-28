---
inclusion: manual
---
# Failure Localization Map

Load this file (`#failure_map`) when diagnosing a bug or adding a permanent check. Update this table (and `docs/failure_map.md`) every time a new failure class is fixed.

| Symptom | Look at | First check |
|---|---|---|
| `verify.py` fails on imports, headers, or lint | C0 | Run `python scripts/verify.py --fast` and read offending file/line |
| Pydantic `ValidationError` between modules | C1 | Run `python scripts/verify.py --component c01`; diff payload against contract |
| Locked, unsafe, or wrong-recipient note appears | C2 | Run `pytest backend/tests/property/test_c02_eligibility.py` |
| Startup fails with `CONFIG_MISSING` | C3 | Run `python scripts/verify.py --doctor`; check `.env` against `.env.example` |
| Judge sees another visitor's notes or stale state | C4 | Check `sandboxes/<session_id>.db` creation log and `POST /api/session` |
| Provider timeout, 429, or bad JSON from LLM | C5 | Check dev log for `[C5]` `AppError.code` and run `verify.py --doctor` |
| Hallucinated note ID, wrong none-message, or count leak | C6 | Run `pytest backend/tests/adversarial/test_c06_trust.py` |
| New note missing tags or unsafe note marked safe | C7 | Inspect `contributions.index_card` JSON in sandbox DB and `[C7]` log |
| Wrong buffer scene or invalid `caption_id` | C8 | Inspect `[C8]` `IntentAndDirection` dev log and `prompts/intent_direction.txt` |
| Good candidate missing from fit step | C9 | Log `CandidateShortlist.allowed_ids` from `[C9]` against `IndexCard` enums |
| Wrong note picked on close call (S2 vs S8, J5 vs J4) | C10 | Run `python scripts/verify.py --eval-dev` and inspect `Decision.reason` |
| Chip tap is slow or crisis doesn't short-circuit | C11 | Check `[C11]` trace confirming chip bypassed C8 / crisis bypassed C10 |
| 422/429/500 on HTTP call or broken `/media/` | C12 | Check FastAPI access log and `pytest backend/tests/test_c12_api.py` |
| Interview repeats questions or daily prompt leaks check-in | C13 | Inspect `interview_state` table and `[C13]` prompt inputs |
| Missing seed note or wrong verbatim text | C14 | Run `python scripts/verify.py --component c14` and check `seed/seed.json` |
| Unstyled UI, broken chip click, or missing clock dial | C15 | Run `npm run test` in `frontend/` and check browser console network tab |
| Scene flashes <2s, freezes >12s, or shows `none` on error | C16 | Run `scripts/check_assets.py` and `vitest` `SceneHost` state-machine tests |
| Audio won't play or date shows on reveal card | C17 | Check `GET /media/<file>` status and `RevealCard` props in `vitest` |
| Eval numbers missing repeats or reading held-out on dev | C18 | Check `evals/results/` JSON and `run_eval.py` CLI flags |
| Clean deploy fails or `.kiro/` missing in git | C19 | Run `git status --ignored` and `python scripts/verify.py --doctor` |