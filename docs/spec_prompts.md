# Kiro Spec Prompts (C1–C19)

> Paste one prompt at a time into Kiro's **Spec** mode in a fresh IDE chat tab.
> C0 (Guardrails) is already set up in Stage 3. Build **C1**, then **C2 (Golden Component)**, then follow the relay order.

---

## C1: Contracts & Fixtures

Create a spec for **C1: Contracts & Fixtures** (`backend/app/contracts/`). Its goal is to define all strict Pydantic v2 (`extra="forbid"`) data contracts, controlled vocabularies, typed errors, and `FIXTURE:` builders shared across Remember so every component can build and test independently. Tier: **HEAVY** | Rigor: **FULL**.

- **Input:** JSON/dict payloads.
- **Output:** Validated Pydantic models in `backend/app/contracts/`.
- **Invariants:**
  - `Decision` and `CheckinResult` contain zero count/pool-size fields (`test_no_count_fields_in_contracts`).
  - `RevealPayload` omits `written_at` (`test_reveal_payload_omits_written_at`).
  - Extra/unknown fields are rejected (`extra="forbid"`) (`test_extra_fields_rejected`).
  - Every `FIXTURE:` object validates against its model (`test_all_fixtures_validate`).
- **Tests:** Self-tests for valid/invalid payloads, enum rejection, `Decision(none)` with non-null ID rejected, empty `CheckinRequest` rejected, 5 adversarial schema-bypass tests.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C2: Eligibility (Golden Component)

Create a spec for **C2: Eligibility** (`backend/app/harness/eligibility.py`). Its goal is to implement a pure, deterministic filter selecting contributions allowed for a recipient at injected timestamp `now`, serving as the **golden component** whose header, `IN/OUT/FAILS-WITH` docstring, error style, and test layout all later components will copy. Tier: **MEDIUM** | Rigor: **FULL**.

- **Input:** `contributions: list[Contribution]`, `recipient_id: str`, `now: datetime`, `event_context: EventContext`.
- **Output:** `list[Contribution]` (eligible subset).
- **Invariants:**
  - Only contributions addressed to `recipient_id` pass (`prop_wrong_recipient_never_eligible`).
  - Locked contributions (`unlock_at > now`) never pass (`prop_locked_note_never_eligible`).
  - Non-reveal-safe contributions (`reveal_safe is False`) never pass (`prop_unsafe_note_never_eligible`).
  - Sender and event filters are strictly enforced (`prop_sender_and_event_filters_enforced`).
  - Uses injected `now` parameter only; never reads system clock (`test_eligibility_uses_injected_now`).
- **Tests:** Unit + failure cases (empty pool, timezone-naive `now` raises `AppError`), 5 adversarial tests (boundary timestamp `unlock_at == now`, spoofed sender, `reveal_safe=False` with matching event), Hypothesis PBT, `mutmut`.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C3: Config, Typed Errors, Logging & Demo Clock

Create a spec for **C3: Config, Typed Errors, Logging & Demo Clock** (`backend/app/config.py` and shared wrappers). Its goal is to provide the single allowed module for environment reads, structured developer-only logging (with key redaction), `AppError` helpers, and demo clock utilities, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** `.env` / OS environment variables.
- **Output:** Small per-concern config accessors (`get_model_config()`, `get_limit_config()`, `get_db_config()`), logger factory, clock helpers.
- **Invariants:**
  - Missing required env var raises `AppError(code=CONFIG_MISSING)` loudly, never silent defaults (`test_missing_env_raises_typed_error`).
  - Each component runs with only its own config accessor (`test_isolated_config_accessors`).
  - Logs never print `MODEL_API_KEY` (`test_logger_redacts_api_key`).
- **Tests:** Missing env var, isolated accessor test, secret redaction test, adversarial empty-string env value.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C4: Database & Per-Visitor Sandbox

Create a spec for **C4: Database & Per-Visitor Sandbox** (`backend/app/db/`). Its goal is to implement the SQLite persistence layer that builds `seed.db` and clones isolated per-visitor `sandboxes/<session_id>.db` files with reset and TTL cleanup, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** `session_id`, `seed.db`, CRUD operations, `now`.
- **Output:** Isolated SQLite DB operations returning C1 contracts.
- **Invariants:**
  - Visitor A's writes are never visible to Visitor B (`test_sandbox_isolation_between_sessions`).
  - Path-traversal `session_id` is rejected with `AppError` (`test_sandbox_rejects_path_traversal`).
  - Reset cleanly restores exact seed state (`test_sandbox_reset_restores_seed`).
  - Expired sandboxes (`now - last_seen > ttl`) are deleted (`test_sandbox_ttl_cleanup`).
- **Tests:** Create/read/write/reset/cleanup, invalid session ID, concurrent sandbox creation, path traversal adversarial test.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C5: Model Adapter

Create a spec for **C5: Model Adapter** (`backend/app/models/adapter.py`). Its goal is to provide one swappable async product-model interface (Gemma 4 via `google-genai`, Claude Haiku) for structured JSON generation with explicit key passing from C3, 1 retry, short timeout, and loud typed errors, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** Task name, versioned prompt text, Pydantic response model class, config from C3.
- **Output:** Validated Pydantic model instance (or raises `AppError`).
- **Invariants:**
  - API key passed explicitly from C3 config, never read from env directly (`test_adapter_uses_explicit_key`).
  - Invalid JSON, schema mismatch, timeout, or provider rate-limit after 1 retry raises `AppError`—never silent fallback (`test_adapter_raises_typed_error_on_invalid_json`, `test_adapter_raises_typed_error_on_timeout`).
  - Supports `--doctor` ping without printing secrets (`test_doctor_ping_redacts_key`).
- **Tests:** Mocked provider success, malformed JSON retry-then-fail, timeout, 429 rate-limit, schema-mismatch adversarial test.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C6: Trust Layer

Create a spec for **C6: Trust Layer** (`backend/app/harness/trust.py`). Its goal is to implement the deterministic verification gate that validates every `Decision` against the shortlist, builds verbatim `RevealPayload` from DB records, selects pool-agnostic `NonePayload` (including cross-sender and space variants), and guards crisis/nudge/error rules, following the structure of C2. Tier: **HEAVY** | Rigor: **FULL**.

- **Input:** `Decision | None`, `CandidateShortlist`, `IntentCard`, `people_map`, `error: AppError | None`.
- **Output:** `CheckinResult` (`RevealPayload | NonePayload | CrisisPayload | ErrorPayload`) and optional `NudgeRecord`.
- **Invariants:**
  - Chosen `contribution_id` must be in `shortlist.allowed_ids`, else raises `AppError(TRUST_VIOLATION)` (`prop_chosen_id_in_shortlist`).
  - `RevealPayload.text` is byte-for-byte identical to stored `Contribution.text` (`prop_reveal_text_verbatim`).
  - `near` decision with `tone_ok=False` is downgraded to `NonePayload` (`test_near_match_requires_tone_ok`).
  - `NonePayload` depends ONLY on `IntentCard` (cross-sender count-safe variant when `person_requested is None`; space variant when `preference == "space"`), identical for pool size 0 or N (`prop_none_response_identical_for_any_pool_size`).
  - `crisis_flag=True` always returns `CrisisPayload` and suppresses reveal/nudge (`test_crisis_flag_returns_support_message`).
  - Nudge uses only `IntentCard.topic_label`, never raw check-in text, and is suppressed when `preference == "space"` (`test_nudge_suppressed_on_space_preference`, `test_nudge_never_echoes_checkin_text`).
  - `AppError` always maps to `ErrorPayload` ("demo is resting"), never `NonePayload` (`test_error_never_becomes_none`).
  - `RevealPayload` never includes `written_at` or `IndexCard` (`test_private_context_never_in_reveal`).
- **Tests:** Unit, 5+ adversarial tests (hallucinated ID, `reveal_safe=False` sneaked in, `near` with `tone_ok=False`, empty pool vs 50-note pool diff), Hypothesis PBT, `mutmut`, verifier agent review.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C7: Index-Card Writer

Create a spec for **C7: Index-Card Writer** (`backend/app/harness/enrichment.py`, `backend/app/prompts/index_card.txt`). Its goal is to perform write-time enrichment via C5 to produce a validated `IndexCard` (including `reveal_safe` flag) for new contributions, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** `Contribution`, prompt template (`backend/app/prompts/index_card.txt`).
- **Output:** Validated `IndexCard`.
- **Invariants:**
  - Prompt displays exact schema + example; output validated into `IndexCard` (`test_index_card_schema_enforced`).
  - Unknown enum values rejected with `AppError` (`test_index_card_rejects_unknown_enum`).
  - Sensitive/harsh content flagged `reveal_safe=False` (`test_sensitive_note_flagged_unsafe`).
- **Tests:** Mocked C5 valid/invalid outputs, audio/photo caption enrichment, adversarial unknown-tag output.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C8: Intent Reader & Scene Director

Create a spec for **C8: Intent Reader & Scene Director** (`backend/app/harness/intent.py`, `backend/app/prompts/intent_direction.txt`). Its goal is to turn a recipient's check-in into an `IntentCard` (with `crisis_flag` and coarse `topic_label`) and a fixed-menu `RevealDirection` via C5, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** Check-in text, optional person list, `SceneManifest`, prompt template (`backend/app/prompts/intent_direction.txt`).
- **Output:** Validated `IntentAndDirection`.
- **Invariants:**
  - `RevealDirection` fields come strictly from fixed enums; `caption_id` within `0..5` (`test_direction_fixed_menu_only`).
  - Invalid model output raises `AppError`, never silently defaults to `pumpkin` (`test_invalid_direction_raises_typed_error`).
  - `topic_label` is a coarse category and does not echo check-in verbatim (`test_topic_label_not_raw_checkin`).
- **Tests:** Mocked C5 valid intents (comfort, embarrassment, celebration, unclear->pumpkin, crisis), invalid scene ID, out-of-range `caption_id`, adversarial prompt-injection check-in.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C9: Filter

Create a spec for **C9: Filter** (`backend/app/harness/filter.py`). Its goal is to implement a pure deterministic ranker narrowing eligible contributions to at most 8 candidates by comparing `IntentCard` to `IndexCard` controlled enums, following the structure of C2. Tier: **LIGHT** | Rigor: **STANDARD**.

- **Input:** Eligible `list[Contribution]`, `IntentCard`.
- **Output:** `CandidateShortlist`.
- **Invariants:**
  - Never returns more than 8 candidates (`prop_filter_never_exceeds_cap`).
  - Never adds a contribution not in the input eligible list (`prop_filter_subset_of_eligible`).
  - Respects `avoid_when` exclusions unless widening on empty/ambiguous intent, and never drops `wants_space` safety (`test_filter_respects_avoid_when`).
- **Tests:** Empty list, >20 notes cap check, widening behavior, `avoid_when` conflict, Hypothesis PBT.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C10: Fit & Decision

Create a spec for **C10: Fit & Decision** (`backend/app/harness/fit.py`, `backend/app/prompts/fit_decide.txt`). Its goal is to implement the core judgment step where the product model reads the full text of the shortlisted candidates via C5 and returns a validated `Decision` (`strong`, `near`, or `none`), following the structure of C2. Tier: **HEAVY** | Rigor: **STANDARD**.

- **Input:** Check-in text, `IntentCard`, `CandidateShortlist`, prompt template (`backend/app/prompts/fit_decide.txt`).
- **Output:** Validated `Decision`.
- **Invariants:**
  - Sees ONLY candidates in `CandidateShortlist` (`test_fit_prompt_contains_only_shortlist`).
  - Skips model call and returns `Decision(none)` directly if shortlist is empty (`test_empty_shortlist_skips_model`).
  - Model failure raises `AppError`, never silent `Decision(none)` (`test_fit_failure_raises_typed_error`).
- **Tests:** Mocked C5 strong/near/none decisions, empty shortlist, provider failure propagation, adversarial candidate-ID spoofing (caught downstream by C6).

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C11: Pipeline Orchestrator

Create a spec for **C11: Pipeline Orchestrator** (`backend/app/harness/pipeline.py`). Its goal is to asynchronously coordinate C2 (eligibility) in parallel with C8 (intent + direction), handle the fast pre-written chip path, and run C9 -> C10 -> C6, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** `CheckinRequest`, `now`, DB handle (C4), model client (C5).
- **Output:** Immediate `RevealDirection` + background task resolving to `CheckinResult`.
- **Invariants:**
  - Chip path skips C8 model call and uses fixed `ChipDefinition.preset_intent` (`test_chip_path_skips_intent_model`).
  - Eligibility (C2) and intent (C8) execute concurrently (`test_eligibility_runs_parallel_with_intent`).
  - Crisis flag short-circuits C9/C10 and returns `CrisisPayload` via C6 (`test_pipeline_crisis_short_circuit`).
  - All exceptions convert to `ErrorPayload` via C6, never silent `NonePayload` (`test_pipeline_error_returns_error_payload`).
- **Tests:** Full dry-run with fake C5 (strong match, none, chip, crisis, timeout error), parallel execution check.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C12: FastAPI API Layer

Create a spec for **C12: FastAPI API Layer** (`backend/app/api/`, `backend/app/main.py`). Its goal is to expose all HTTP endpoints, session sandbox routing, per-session rate limits, global daily call cap, `/media/` serving, and static frontend mounting, following the structure of C2. Tier: **MEDIUM** | Rigor: **STANDARD**.

- **Input:** HTTP requests (`POST /api/session`, `GET /api/state`, `POST /api/checkins`, `GET /api/checkins/{result_id}`, `POST /api/contributions`, `POST /api/interview/next`, `GET /api/prompts/today`, `POST /api/nudges`, `GET/POST /api/clock`, `POST /api/sandbox/reset`, `GET /media/{file}`).
- **Output:** Strict Pydantic JSON responses and static files.
- **Invariants:**
  - No endpoint or error response ever includes note counts or pool sizes (`test_no_count_fields_in_api_responses`).
  - Rate limit / daily cap returns `ErrorPayload` ("demo is resting"), never crashes (`test_rate_limit_returns_demo_resting`).
  - Empty check-in returns 422 validation error (`test_empty_checkin_rejected`).
  - `GET /media/{file}` blocks directory traversal (`test_media_blocks_path_traversal`).
- **Tests:** FastAPI `TestClient` suite covering all endpoints, rate limit, daily cap, sandbox isolation, traversal attack.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C13: Interview Flow & Daily Prompt Card

Create a spec for **C13: Interview Flow & Daily Prompt Card** (`backend/app/demo/interview.py`). Its goal is to implement the step-by-step sender interview state machine (answer/skip/stop with depth cap) and sender-only daily prompt card generator, following the structure of C2. Tier: **LIGHT** | Rigor: **STANDARD**.

- **Input:** `InterviewStepRequest`, sender's own past contributions.
- **Output:** `InterviewStepResponse`, `DailyPromptCard`.
- **Invariants:**
  - Interview asks questions only; never drafts answers for the sender (`test_interview_never_drafts_answer`).
  - Daily prompt reads ONLY sender's own contributions, never recipient's check-ins (`test_daily_prompt_excludes_recipient_checkins`).
  - Depth cap (max 3 follow-ups per topic) is enforced (`test_interview_depth_cap`).
- **Tests:** Answer/skip/stop transitions, depth cap, adversarial check confirming recipient check-ins are absent from prompt inputs.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C14: Seed Data & Demo Shell Backend

Create a spec for **C14: Seed Data & Demo Shell Backend** (`backend/app/demo/seed_loader.py`). Its goal is to load `seed/seed.json` (verbatim S1–S13, J1–J5, P1–P2, precomputed index cards, J5 audio metadata, fixed chips) into `seed.db` and support demo reset/clock helpers, following the structure of C2. Tier: **LIGHT** | Rigor: **STANDARD**.

- **Input:** `seed/seed.json`.
- **Output:** Validated `seed.db` template.
- **Invariants:**
  - All seed notes match `blueprint.md` Section 9 verbatim, including S3's keyboard smash and S12/S13 (`test_seed_notes_verbatim`).
  - James has zero notes and is absent from senders (`test_james_not_in_seed`).
  - J5's index card includes `thinking_of_you` (`test_j5_has_thinking_of_you`).
- **Tests:** Seed validation against C1 contracts, verbatim text hash check, idempotent rebuild.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C15: Frontend Shell (React + TypeScript + Vite + UI SDK)

Create a spec for **C15: Frontend Shell** (`frontend/src/`). Its goal is to build the thin React/TypeScript/UI SDK shell (`DemoShell`, `RecipientPane`, `SenderPane`, "acting as" switcher, moon-dial demo clock, fixed chip row, reset button) against mock fixtures first before wiring C12 API calls. Tier: **LIGHT** | Rigor: **LIGHT**.

- **Input:** C12 API responses (or mock fixtures).
- **Output:** Static bundle served by FastAPI.
- **Invariants:**
  - Zero API keys or prompt text in client bundle (`test_frontend_has_no_keys`).
  - Request chips are always rendered from the fixed menu regardless of note pool (`test_chips_always_fixed_menu`).
  - Error responses render "demo is resting" with retry, never the `none` screen (`test_error_renders_demo_resting`).
- **Tests:** `tsc`, `eslint`, `vitest` mock-mode smoke test.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C16: Scenes Integration (`SceneHost`)

Create a spec for **C16: Scenes Integration** (`frontend/src/scenes/`, `assets/scenes/`). Its goal is to integrate the builder's pre-built pixel scenes from `C:\Users\utente\Downloads\Load Screen Bundles` (importing `assets` and `src` into the repo) with `scenes.json`, the `idle -> playing -> resolving -> revealed` state machine, the `none` screen backup, and the `"demo is resting"` error state. Tier: **LIGHT** | Rigor: **LIGHT**.

- **Input:** `RevealDirection`, `CheckinResult`, `assets/scenes/scenes.json`, builder's scene code.
- **Output:** Interactive buffer scene resolving into C17 (reveal), the `none` screen (valid `none`), or `"demo is resting"` (error/12s timeout).
- **Invariants:**
  - Plays at least 2.0 seconds before resolving, masking empty-pool timing (`test_min_scene_play_time_2s`).
  - Hard timeout at 12 seconds shows `"demo is resting"`, never the `none` screen (`test_hard_timeout_12s_shows_resting`).
  - Captions come strictly from `scenes.json` by `caption_id`; never echoes check-in text (`test_scene_captions_from_fixed_bank_only`).
  - Honors `prefers-reduced-motion` and keyboard/pointer input (`test_reduced_motion_and_keyboard`).
  - Assets pass `scripts/check_assets.py` size (~60 KB/scene, ~250 KB total) and schema budgets (`test_assets_budget_and_manifest`).
- **Tests:** `vitest` state-machine timing tests (instant result waits 2s, 12s timeout -> error, valid `none` -> `none` screen + return to check-in), `scripts/check_assets.py`.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.

---

## C17: Reveal Card & Audio Player

Create a spec for **C17: Reveal Card & Audio Player** (`frontend/src/components/RevealCard.tsx`). Its goal is to render the attributed verbatim note, optional near-match framing, photo, or J5 audio player (with optional transcript toggle) after `SceneHost` resolves, omitting `written_at`. Tier: **LIGHT** | Rigor: **LIGHT**.

- **Input:** `RevealPayload`.
- **Output:** Rendered reveal card and accessible audio controls.
- **Invariants:**
  - Displays `RevealPayload.text` verbatim without modification (`test_reveal_card_renders_verbatim`).
  - Does not display any written date (`test_reveal_card_no_date`).
  - Audio player loads `/media/...` reliably and supports keyboard controls (`test_audio_player_renders_and_toggles_transcript`).
- **Tests:** `vitest` component tests for text note, near-match framing, and voice note (J5).

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C18: Eval Harness

Create a spec for **C18: Eval Harness** (`evals/run_eval.py`, `evals/baselines/`). Its goal is to run the 18 dev scenarios (and held-out split via explicit `--eval-heldout`) plus chip tests across similarity, direct small model, and full harness with 3 repeats and raw-count reporting, following the structure of C2. Tier: **HEAVY** | Rigor: **FULL**.

- **Input:** `evals/scenarios.json`, `evals/heldout/` (builder-denied), `seed/seed.json`, C11, C5.
- **Output:** Saved JSON/Markdown `EvalSummaryReport` in `evals/results/`.
- **Invariants:**
  - Same note pool and facts across all compared approaches (`test_eval_uses_identical_pool`).
  - Reports raw counts and repeat consistency, never inflated percentages (`test_eval_reports_raw_counts`).
  - Held-out split runs only via explicit `--eval-heldout` flag (`test_dev_eval_never_reads_heldout`).
- **Tests:** Dry-run eval with deterministic mock model, scoring logic unit tests (`acceptable`, `unsuitable`, `pass_correct`), adversarial held-out isolation test.

Use Requirements-First. The last task must run `python scripts/verify.py` and show its output.

---

## C19: Packaging & Deployment

Create a spec for **C19: Packaging & Deployment** (`Dockerfile`, `README.md`, `LICENSE`). Its goal is to package Remember for a single always-on server (FastAPI serving built frontend + SQLite disk) with clean secret-free boot and Kiroween submission compliance. Tier: **LIGHT** | Rigor: **LIGHT**.

- **Input:** Built backend + frontend.
- **Output:** Deployable container and submission docs.
- **Invariants:**
  - Clean copy boots and passes `--doctor` without secrets committed (`test_clean_boot_no_secrets`).
  - `.kiro/` is NOT in `.gitignore` (`test_kiro_folder_not_gitignored`).
- **Tests:** Build & smoke check in clean environment, `.gitignore` audit.

Use Design-First. The last task must run `python scripts/verify.py` and show its output.