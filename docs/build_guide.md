# Build Guide: Remember

> Single architectural plan for building **Remember** under the Modular Build Framework and `final_kiro_guide.md`.
> All contracts live in `backend/app/contracts/`. No component may import another component—only `contracts/` and `C3` (shared wrappers).
> Verification command: `python scripts/verify.py` (fast mode: `python scripts/verify.py --fast`).

---

## 1. Data Contracts & Fixture Specs (Template C)

Every contract is implemented as a strict Pydantic v2 model (`extra="forbid"`) in `backend/app/contracts/`.
Every contract has a matching fixture factory in `backend/app/contracts/fixtures.py` whose free-text fields start with `FIXTURE:` and validate against the model.

### 1.1 Controlled Vocabularies (`backend/app/contracts/vocab.py`)
- **Producer:** C1 | **Consumer:** All backend components, `scripts/check_assets.py`, evals.
- **Enums:**
  - `EmotionalJob`: `reassurance`, `recognition`, `celebration`, `comfort`, `humor`, `admiration`, `pride`, `self_belief`, `shared_memory`, `thinking_of_you`, `patience`, `unconditional_love`, `gratitude`, `encouragement`, `reconciliation`, `space_respect`
  - `Situation`: `after_embarrassment`, `after_success`, `hard_day`, `dull_day`, `pre_event_nerves`, `self_doubt`, `loneliness`, `wants_to_reconcile`, `wants_space`, `heartbreak`, `anger_at_sender`, `light_mood`
  - `Tone`: `warm`, `gentle`, `playful`, `serious`, `tender`, `direct`
  - `IntentPreference`: `comfort`, `reconcile`, `space`, `celebrate`, `distraction`, `none`
  - `SceneId`: `lantern`, `fog`, `firefly`, `pumpkin`
  - `PaletteId`: `warm`, `cool`, `bright`
  - `SpeedId`: `slow`, `normal`, `lively`
  - `AccessoryId`: `none`, `scarf`, `party_hat`, `bandage_cap`, `tiny_cape`
  - `GhostMoodId`: `sleepy`, `shy`, `cheerful`, `cheeky`
  - `DecisionTier`: `strong`, `near`, `none`
  - `ContributionType`: `note`, `photo`, `voice`, `memory`, `event_note`
  - `ErrorCode`: `MODEL_INVALID_OUTPUT`, `MODEL_TIMEOUT`, `MODEL_RATE_LIMIT`, `MODEL_PROVIDER_ERROR`, `CONFIG_MISSING`, `SANDBOX_NOT_FOUND`, `VALIDATION_ERROR`, `TRUST_VIOLATION`, `RATE_LIMIT_EXCEEDED`, `DAILY_CAP_EXCEEDED`
- **Invariants:** Single source of truth; `SceneId` must exactly match `assets/scenes/scenes.json` scene IDs.
- **Fixture:** `FIXTURE_ENUMS` dict exercising every enum member.

### 1.2 `AppError` (`backend/app/contracts/errors.py`)
- **Producer:** C3, C5, C6, C8, C10, C12 | **Consumer:** C11, C12, Frontend.
- **Fields:** `component: str`, `step: str`, `code: ErrorCode`, `message_dev: str`, `user_message: Literal["The demo is resting right now. Please try again in a moment."]`, `retryable: bool`.
- **Invariants:** `user_message` is fixed and never leaks secrets, stack traces, or note counts.
- **Fixture:** `AppError(component="C5", step="fit_decide", code=ErrorCode.MODEL_TIMEOUT, message_dev="FIXTURE: provider timeout", retryable=True)`.

### 1.3 `Person` & `Relationship` (`backend/app/contracts/people.py`)
- **Producer:** C4, C14 | **Consumer:** C2, C11, C12, C13.
- **Fields (`Person`):** `id: str`, `name: str` (non-empty), `avatar_key: str | None`.
- **Fields (`Relationship`):** `sender_id: str`, `recipient_id: str`, `label: str`.
- **Invariants:** `sender_id != recipient_id`; adding a person requires only `name`.
- **Fixture:** `Person(id="p_maya", name="FIXTURE: Maya", avatar_key="maya")`, `Relationship(sender_id="p_sam", recipient_id="p_maya", label="FIXTURE: close friend")`.

### 1.4 `IndexCard` (`backend/app/contracts/contributions.py`)
- **Producer:** C7, C14 (precomputed seed) | **Consumer:** C2, C4, C9.
- **Fields:** `contribution_id: str`, `summary: str`, `emotional_jobs: list[EmotionalJob]`, `suits: list[Situation]`, `avoid_when: list[Situation]`, `tone: list[Tone]`, `reveal_safe: bool`, `media_text: str | None`.
- **Invariants:** All tag lists contain only controlled enum values; `summary` is non-empty; never exposed to recipient UI.
- **Fixture:** `IndexCard(contribution_id="c_fix_1", summary="FIXTURE: warm reassurance note", emotional_jobs=[EmotionalJob.COMFORT], suits=[Situation.HARD_DAY], avoid_when=[Situation.WANTS_SPACE], tone=[Tone.WARM], reveal_safe=True, media_text=None)`.

### 1.5 `Contribution` & `ContributionCreate` (`backend/app/contracts/contributions.py`)
- **Producer:** C4, C12, C14 | **Consumer:** C2, C6, C7, C9, C10, C13.
- **Fields (`Contribution`):** `id: str`, `sender_id: str`, `recipient_id: str`, `type: ContributionType`, `text: str` (verbatim sender words or transcript), `media_path: str | None`, `caption: str | None`, `event_id: str | None`, `unlock_at: datetime | None`, `index_card: IndexCard | None`, `reveal_safe: bool`.
- **Fields (`ContributionCreate`):** `sender_id: str`, `recipient_id: str`, `type: ContributionType`, `text: str` (min length 1, stripped), `media_path: str | None`, `caption: str | None`, `event_id: str | None`, `unlock_at: datetime | None`.
- **Invariants:** `text` is immutable once stored; `written_at` is intentionally omitted from reveal flows; `sender_id != recipient_id`.
- **Fixture:** `Contribution(id="c_fix_1", sender_id="p_sam", recipient_id="p_maya", type=ContributionType.NOTE, text="FIXTURE: You did great today.", media_path=None, caption=None, event_id=None, unlock_at=None, index_card=FIXTURE_INDEX_CARD, reveal_safe=True)`.

### 1.6 `IntentCard`, `RevealDirection`, `IntentAndDirection` (`backend/app/contracts/intent.py`)
- **Producer:** C8 (model) or C11 (pre-written chip map) | **Consumer:** C2, C6, C9, C10, C11, C12, C16.
- **Fields (`IntentCard`):** `feeling: list[str]`, `event: str | None`, `tone_wanted: list[Tone]`, `person_mentioned: str | None`, `person_requested: str | None`, `preference: IntentPreference`, `crisis_flag: bool`, `topic_label: str` (short coarse category for nudges, never raw check-in text).
- **Fields (`RevealDirection`):** `scene: SceneId`, `palette: PaletteId`, `speed: SpeedId`, `accessory: AccessoryId`, `ghost_mood: GhostMoodId`, `caption_id: int` (`ge=0, le=5`).
- **Fields (`IntentAndDirection`):** `intent: IntentCard`, `direction: RevealDirection`.
- **Invariants:** `RevealDirection` contains zero free-text fields; `caption_id` must be valid for `scene` in `scenes.json`; unclear intent maps to `scene=SceneId.PUMPKIN` only as valid model output, never as a fallback on invalid JSON.
- **Fixture:** `IntentAndDirection(intent=IntentCard(feeling=["FIXTURE: tired"], event=None, tone_wanted=[Tone.WARM], person_mentioned=None, person_requested=None, preference=IntentPreference.COMFORT, crisis_flag=False, topic_label="FIXTURE: rough day"), direction=RevealDirection(scene=SceneId.LANTERN, palette=PaletteId.WARM, speed=SpeedId.SLOW, accessory=AccessoryId.SCARF, ghost_mood=GhostMoodId.SLEEPY, caption_id=0))`.

### 1.7 `EventContext` & `CandidateShortlist` (`backend/app/contracts/pipeline.py`)
- **Producer:** C2 (eligible list), C9 (shortlist) | **Consumer:** C6, C9, C10, C11.
- **Fields (`EventContext`):** `event_id: str | None`, `sender_filter_id: str | None`.
- **Fields (`CandidateShortlist`):** `candidates: list[Contribution]` (max length 8), `allowed_ids: frozenset[str]`.
- **Invariants:** `len(candidates) <= 8`; `allowed_ids == {c.id for c in candidates}`; every candidate satisfies `reveal_safe is True`; never serialized in any API response.
- **Fixture:** `CandidateShortlist(candidates=[FIXTURE_CONTRIBUTION], allowed_ids=frozenset({"c_fix_1"}))`.

### 1.8 `Decision` (`backend/app/contracts/decision.py`)
- **Producer:** C10 | **Consumer:** C6, C18.
- **Fields:** `decision: DecisionTier` (`strong | near | none`), `contribution_id: str | None`, `reason: str`, `tone_ok: bool`.
- **Invariants:**
  - Strictly NO count or pool-size fields.
  - If `decision == DecisionTier.NONE`, `contribution_id` must be `None`.
  - If `decision in (DecisionTier.STRONG, DecisionTier.NEAR)`, `contribution_id` must be non-empty.
  - If `decision == DecisionTier.NEAR`, `tone_ok` must be `True` to be revealable (enforced in C6).
- **Fixture:** `Decision(decision=DecisionTier.STRONG, contribution_id="c_fix_1", reason="FIXTURE: matches comfort need", tone_ok=True)`.

### 1.9 `CheckinResult` Union (`backend/app/contracts/decision.py`)
- **Producer:** C6 | **Consumer:** C11, C12, C15, C16, C17.
- **Variants (discriminated on `kind`):**
  - `RevealPayload`: `kind: Literal["reveal"]`, `tier: Literal["strong", "near"]`, `framing: str | None` (only set for `"near"`), `sender_name: str`, `type: ContributionType`, `text: str` (verbatim from DB), `media_url: str | None`, `caption: str | None` (Note: `written_at` is intentionally omitted).
  - `NonePayload`: `kind: Literal["none"]`, `message: str` (pool-agnostic, depends only on `IntentCard`), `nudge_eligible: bool`.
  - `CrisisPayload`: `kind: Literal["crisis"]`, `message: str` (fixed human-support message).
  - `ErrorPayload`: `kind: Literal["error"]`, `code: ErrorCode`, `message: Literal["The demo is resting right now. Please try again in a moment."]`, `retryable: bool`.
- **Invariants:** ZERO count, total, or pool-size fields anywhere in any variant; `written_at` absent; `RevealPayload.text` equals the exact stored `Contribution.text`.
- **Fixture:** One fixture per variant (`FIXTURE_REVEAL`, `FIXTURE_NONE`, `FIXTURE_CRISIS`, `FIXTURE_ERROR`).

### 1.10 `Interview`, `DailyPrompt`, `Nudge`, `Clock`, `Chip` (`backend/app/contracts/interactions.py`)
- **Producer:** C3, C11, C12, C13 | **Consumer:** C4, C12, C15.
- **Models:**
  - `InterviewStepRequest`: `person_id: str`, `action: Literal["answer", "skip", "stop"]`, `answer_text: str | None`.
  - `InterviewStepResponse`: `person_id: str`, `question: str | None`, `topic: str | None`, `depth: int`, `done: bool`.
  - `DailyPromptCard`: `person_id: str`, `person_name: str`, `prompt_text: str`, `source_context_id: str | None`.
  - `NudgeRecord`: `id: str`, `sender_id: str`, `recipient_id: str`, `prompt_text: str` (topic-level only).
  - `ClockState`: `now: datetime`.
  - `ChipDefinition`: `id: str`, `label: str`, `emotional_job: EmotionalJob`, `default_scene: SceneId`, `preset_intent: IntentAndDirection`.
- **Invariants:** `InterviewStepResponse.question` never drafts an answer; `NudgeRecord.prompt_text` never contains raw check-in text; `ChipDefinition` menu is fixed and identical regardless of note pool.
- **Fixture:** One `FIXTURE:` instance per model.

### 1.11 API & Scene Manifest Contracts (`backend/app/contracts/api.py`, `backend/app/contracts/scenes.py`)
- **Producer:** C12, C16, `scripts/check_assets.py` | **Consumer:** C12, C15, C16.
- **Models (`api.py`):**
  - `SessionResponse`: `session_id: str`
  - `AppStateResponse`: `people: list[Person]`, `relationships: list[Relationship]`, `now: datetime`, `chips: list[ChipDefinition]` (NO contribution counts).
  - `CheckinRequest`: `recipient_id: str`, `text: str | None`, `chip_id: str | None`, `person_filter_id: str | None` (invariant: exactly one of non-empty `text` or `chip_id` is set).
  - `CheckinAcceptedResponse`: `result_id: str`, `direction: RevealDirection`.
  - `CheckinPollResponse`: `status: Literal["pending", "ready"]`, `result: CheckinResult | None`.
- **Models (`scenes.py`):** `SceneEntry` (`id: SceneId`, `palettes: list[PaletteId]`, `captions: list[str]` (len 6), `assets: list[str]`), `SceneManifest` (`scenes: list[SceneEntry]` covering all 4 `SceneId` values).
- **Invariants:** `CheckinRequest` rejects empty check-ins; `AppStateResponse` never exposes note counts; `SceneManifest` IDs equal `set(SceneId)`.
- **Fixture:** `FIXTURE_CHECKIN_REQUEST`, `FIXTURE_SCENE_MANIFEST`.

### 1.12 Eval Contracts (`backend/app/contracts/evals.py`)
- **Producer:** C18 | **Consumer:** C18, Crew.
- **Models:**
  - `EvalScenario`: `id: str`, `split: Literal["dev", "heldout"]`, `check_in: str`, `recipient_id: str`, `person_filter_id: str | None`, `event_id: str | None`, `acceptable: list[str]` (contribution IDs or `"none"`), `must_not_show: list[str]` (contribution IDs or `"any_other_sender"` or `"all"`).
  - `EvalRunResult`: `scenario_id: str`, `approach: Literal["similarity", "direct_small", "harness", "direct_large"]`, `repeat_index: int`, `chosen_id: str | None`, `verdict: Literal["acceptable", "unsuitable", "pass_correct", "error"]`, `latency_ms: int`.
  - `EvalSummaryReport`: `run_id: str`, `split: str`, `model_name: str`, `repeats: int`, `raw_counts: dict[str, dict[str, int]]`, `consistency_counts: dict[str, int]`.
- **Invariants:** Reports raw counts only; `heldout` files never read by builder agent.
- **Fixture:** `FIXTURE_EVAL_SCENARIO`.

---

## 2. Component Relay Table (Build Order)

We keep the **C0–C19** decomposition from `final_kiro_guide.md` Section 6 intact—every component has a single testable responsibility, clean contract boundaries, and aligns with the Kiro hooks/powers/model ladder. One refinement: **C16** integrates the builder's already-written scene code rather than authoring pixel animations from scratch.

| Order | ID | Component | Tier | Rigor | Produces -> Hands Off To |
|---|---|---|---|---|---|
| 0 | C0 | Guardrails & `scripts/verify.py` | YOU / HEAVY | FULL | Verification runner -> All |
| 1 | C1 | Contracts & Fixtures | HEAVY | FULL | Typed models & fixtures -> All |
| 2 | C2 | **Eligibility (Golden)** | MEDIUM | FULL | `eligible()` -> C11 |
| 3 | C3 | Config, Errors, Logging, Demo Clock | MEDIUM | STANDARD | Accessors, `AppError`, `Clock` -> C4–C14 |
| 4 | C4 | Database & Per-Visitor Sandbox | MEDIUM | STANDARD | SQLite repo & sandboxes -> C11, C12, C13, C14 |
| 5 | C5 | Model Adapter | MEDIUM | STANDARD | `ModelClient` -> C7, C8, C10, C13, C18 |
| 6 | C6 | **Trust Layer** | HEAVY | FULL | `verify_and_build_result()` -> C11, C12 |
| 7 | C7 | Index-Card Writer | MEDIUM | STANDARD | `IndexCard` -> C4, C12, C14 |
| 8 | C8 | Intent Reader & Scene Director | MEDIUM | STANDARD | `IntentAndDirection` -> C11 |
| 9 | C9 | Filter | LIGHT | STANDARD | `CandidateShortlist` -> C10, C11 |
| 10 | C10 | Fit & Decision | HEAVY | STANDARD | `Decision` -> C6, C11 |
| 11 | C11 | Pipeline Orchestrator | MEDIUM | STANDARD | Async check-in & chip flow -> C12, C18 |
| 12 | C12 | FastAPI API Layer | MEDIUM | STANDARD | HTTP endpoints & static mount -> C15–C17 |
| 13 | C13 | Interview Flow & Daily Prompt Card | LIGHT | STANDARD | Sender prompts -> C12 |
| 14 | C14 | Seed Data & Demo Shell Backend | LIGHT | STANDARD | `seed.json` loader -> C4, C12, C18 |
| 15 | C15 | Frontend Shell (React + UI SDK) | LIGHT | LIGHT | Panes, switcher, clock dial -> User |
| 16 | C16 | Scenes Integration (User Code + State Machine) | LIGHT | LIGHT | Buffer scenes, `none` screen, error screen -> C15 |
| 17 | C17 | Reveal Card & Audio Player | LIGHT | LIGHT | Verbatim reveal & audio -> C15 |
| 18 | C18 | **Eval Harness** | HEAVY | FULL | Multi-approach eval reports -> Write-up |
| 19 | C19 | Packaging & Deployment | LIGHT | LIGHT | Container, README, License -> Submission |

---

## 3. Golden Component Choice: C2 (Eligibility)

- **Why C2:** Eligibility is a pure, deterministic function (`eligible(contributions, recipient_id, now, event_context) -> list[Contribution]`) with zero I/O, zero model calls, and clear security invariants. It is the ideal proving ground for file headers, `IN/OUT/FAILS-WITH` docstrings, typed errors, Hypothesis property-based tests, and `mutmut` mutation testing.
- **Pattern set:** Every later backend component (`C3`–`C14`, `C18`) copies C2's module header, docstring structure, contract-only imports, and `unit + adversarial + property` test layout.

---

## 4. Component Cards (Template D)

### C0: Guardrails & `scripts/verify.py`
- **Tier:** YOU / HEAVY | **Rigor:** FULL
- **What it is:** Standard-library verification runner plus lint, type, secret-scan, import-boundary, header, and asset checks.
- **Connects to blueprint:** Sections 12.2, 12.6, 12.8; `final_kiro_guide.md` 7.5.
- **Input:** Repo files.
- **Output:** Pass/fail exit code and diagnostics (`--fast`, full, `--component`, `--eval-dev`, `--eval-heldout`, `--doctor`).
- **Hands off to:** All components and Kiro hooks.
- **Invariants:**
  - Components import only `contracts/` and `C3` wrappers, never each other (`test_import_linter_blocks_cross_component`).
  - No bare `except`, swallowed errors, or env reads outside `C3` (`test_ruff_blocks_banned_patterns`).
  - Every Python module has required header fields (`test_header_checker_fails_missing_header`).
  - Secrets blocked before commit (`test_secret_scan_catches_fake_key`).
- **Tests:** Deliberately bad fixture files (hard-coded key, bare `except`, cross-component import, missing header) must fail `verify.py`.
- **Fail check:** `python scripts/verify.py`

### C1: Contracts & Fixtures
- **Tier:** HEAVY | **Rigor:** FULL
- **What it is:** All Pydantic v2 data contracts, controlled vocabularies, typed errors, and `FIXTURE:` builders.
- **Connects to blueprint:** Sections 7.7, 7.9, 7.10, 12.2.
- **Input:** JSON/dict payloads.
- **Output:** Validated Pydantic models in `backend/app/contracts/`.
- **Hands off to:** All components.
- **Invariants:**
  - `Decision` and `CheckinResult` contain zero count/pool-size fields (`test_no_count_fields_in_contracts`).
  - `RevealPayload` omits `written_at` (`test_reveal_payload_omits_written_at`).
  - Extra/unknown fields are rejected (`extra="forbid"`) (`test_extra_fields_rejected`).
  - Every `FIXTURE:` object validates against its model (`test_all_fixtures_validate`).
- **Tests:** Self-tests for valid/invalid payloads, enum rejection, `Decision(none)` with non-null ID rejected, empty `CheckinRequest` rejected, 5 adversarial schema-bypass tests.
- **Fail check:** `python scripts/verify.py --component c01`

### C2: Eligibility (Golden Component)
- **Tier:** MEDIUM | **Rigor:** FULL
- **What it is:** Pure deterministic filter selecting contributions allowed for a recipient at timestamp `now`.
- **Connects to blueprint:** Sections 5.5, 6.1, 6.2, 7.1, 12.8, 12.9.
- **Input:** `contributions: list[Contribution]`, `recipient_id: str`, `now: datetime`, `event_context: EventContext`.
- **Output:** `list[Contribution]` (eligible subset).
- **Hands off to:** C9 (Filter) via C11.
- **Invariants:**
  - Only contributions addressed to `recipient_id` pass (`prop_wrong_recipient_never_eligible`).
  - Locked contributions (`unlock_at > now`) never pass (`prop_locked_note_never_eligible`).
  - Non-reveal-safe contributions (`reveal_safe is False`) never pass (`prop_unsafe_note_never_eligible`).
  - Sender and event filters are strictly enforced (`prop_sender_and_event_filters_enforced`).
  - Uses injected `now` parameter only; never reads system clock (`test_eligibility_uses_injected_now`).
- **Tests:** Unit + failure cases (empty pool, timezone-naive `now` raises `AppError`), 5 adversarial tests (boundary timestamp `unlock_at == now`, spoofed sender, `reveal_safe=False` with matching event), Hypothesis PBT, `mutmut`.
- **Fail check:** `python scripts/verify.py --component c02`

### C3: Config, Typed Errors, Logging & Demo Clock
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** Single allowed module for environment reads, structured developer-only logging, `AppError` helpers, and demo clock utilities.
- **Connects to blueprint:** Sections 7.7, 12.5, 12.6, 12.9.
- **Input:** `.env` / OS environment variables.
- **Output:** Small per-concern config accessors (`get_model_config()`, `get_limit_config()`, `get_db_config()`), logger factory, clock helpers.
- **Hands off to:** C4–C14.
- **Invariants:**
  - Missing required env var raises `AppError(code=CONFIG_MISSING)` loudly, never silent defaults (`test_missing_env_raises_typed_error`).
  - Each component runs with only its own config accessor (`test_isolated_config_accessors`).
  - Logs never print `MODEL_API_KEY` (`test_logger_redacts_api_key`).
- **Tests:** Missing env var, isolated accessor test, secret redaction test, adversarial empty-string env value.
- **Fail check:** `python scripts/verify.py --component c03`

### C4: Database & Per-Visitor Sandbox
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** SQLite persistence layer that builds `seed.db` and clones isolated per-visitor `sandboxes/<session_id>.db` files with TTL cleanup.
- **Connects to blueprint:** Sections 12.1, 12.3.
- **Input:** `session_id`, `seed.db`, CRUD operations, `now`.
- **Output:** Isolated SQLite DB operations returning C1 contracts.
- **Hands off to:** C11, C12, C13, C14.
- **Invariants:**
  - Visitor A's writes are never visible to Visitor B (`test_sandbox_isolation_between_sessions`).
  - Path-traversal `session_id` is rejected with `AppError` (`test_sandbox_rejects_path_traversal`).
  - Reset cleanly restores exact seed state (`test_sandbox_reset_restores_seed`).
  - Expired sandboxes (`now - last_seen > ttl`) are deleted (`test_sandbox_ttl_cleanup`).
- **Tests:** Create/read/write/reset/cleanup, invalid session ID, concurrent sandbox creation, path traversal adversarial test.
- **Fail check:** `python scripts/verify.py --component c04`

### C5: Model Adapter
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** Swappable async provider interface (Gemma 4 via `google-genai`, Claude Haiku) for structured JSON generation with explicit key passing, 1 retry, timeout, and typed errors.
- **Connects to blueprint:** Sections 12.5, 12.6; `final_kiro_guide.md` 7.8.
- **Input:** Task name, versioned prompt text, Pydantic response model class, config from C3.
- **Output:** Validated Pydantic model instance (or raises `AppError`).
- **Hands off to:** C7, C8, C10, C13, C18.
- **Invariants:**
  - API key passed explicitly from C3 config, never read from env directly (`test_adapter_uses_explicit_key`).
  - Invalid JSON, schema mismatch, timeout, or provider rate-limit after 1 retry raises `AppError`—never silent fallback (`test_adapter_raises_typed_error_on_invalid_json`, `test_adapter_raises_typed_error_on_timeout`).
  - Supports `--doctor` ping without printing secrets (`test_doctor_ping_redacts_key`).
- **Tests:** Mocked provider success, malformed JSON retry-then-fail, timeout, 429 rate-limit, schema-mismatch adversarial test.
- **Fail check:** `python scripts/verify.py --component c05`

### C6: Trust Layer
- **Tier:** HEAVY | **Rigor:** FULL
- **What it is:** Deterministic verification gate that validates every `Decision` against the shortlist, builds verbatim `RevealPayload` from DB records, selects pool-agnostic `NonePayload`, and guards crisis/nudge rules.
- **Connects to blueprint:** Sections 5.5, 7.3–7.8, 11.2.
- **Input:** `Decision | None`, `CandidateShortlist`, `IntentCard`, `people_map`, `error: AppError | None`.
- **Output:** `CheckinResult` (`RevealPayload | NonePayload | CrisisPayload | ErrorPayload`) and optional `NudgeRecord`.
- **Hands off to:** C11, C12.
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
- **Fail check:** `python scripts/verify.py --component c06`

### C7: Index-Card Writer
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** Write-time enrichment module calling C5 to produce a validated `IndexCard` (including `reveal_safe` flag) for new contributions.
- **Connects to blueprint:** Sections 5.5, 7.1, 7.9, 7.10.
- **Input:** `Contribution`, prompt template (`backend/app/prompts/index_card.txt`).
- **Output:** Validated `IndexCard`.
- **Hands off to:** C4, C12, C14.
- **Invariants:**
  - Prompt displays exact schema + example; output validated into `IndexCard` (`test_index_card_schema_enforced`).
  - Unknown enum values rejected with `AppError` (`test_index_card_rejects_unknown_enum`).
  - Sensitive/harsh content flagged `reveal_safe=False` (`test_sensitive_note_flagged_unsafe`).
- **Tests:** Mocked C5 valid/invalid outputs, audio/photo caption enrichment, adversarial unknown-tag output.
- **Fail check:** `python scripts/verify.py --component c07`

### C8: Intent Reader & Scene Director
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** Query-time model step turning a recipient's check-in into an `IntentCard` (with `crisis_flag`) and fixed-menu `RevealDirection`.
- **Connects to blueprint:** Sections 7.1, 7.8, 7.10; `scenes_spec.md` Sections 2, 5.
- **Input:** Check-in text, optional person list, `SceneManifest`, prompt template (`backend/app/prompts/intent_direction.txt`).
- **Output:** Validated `IntentAndDirection`.
- **Hands off to:** C11.
- **Invariants:**
  - `RevealDirection` fields come strictly from fixed enums; `caption_id` within `0..5` (`test_direction_fixed_menu_only`).
  - Invalid model output raises `AppError`, never silently defaults to `pumpkin` (`test_invalid_direction_raises_typed_error`).
  - `topic_label` is a coarse category and does not echo check-in verbatim (`test_topic_label_not_raw_checkin`).
- **Tests:** Mocked C5 valid intents (comfort, embarrassment, celebration, unclear->pumpkin, crisis), invalid scene ID, out-of-range `caption_id`, adversarial prompt-injection check-in.
- **Fail check:** `python scripts/verify.py --component c08`

### C9: Filter
- **Tier:** LIGHT | **Rigor:** STANDARD
- **What it is:** Pure deterministic ranker narrowing eligible contributions to at most 8 candidates by comparing `IntentCard` to `IndexCard` enums.
- **Connects to blueprint:** Sections 7.1, 7.9, 12.8.
- **Input:** Eligible `list[Contribution]`, `IntentCard`.
- **Output:** `CandidateShortlist`.
- **Hands off to:** C10, C11.
- **Invariants:**
  - Never returns more than 8 candidates (`prop_filter_never_exceeds_cap`).
  - Never adds a contribution not in the input eligible list (`prop_filter_subset_of_eligible`).
  - Respects `avoid_when` exclusions unless widening on empty/ambiguous intent, and never drops `wants_space` safety (`test_filter_respects_avoid_when`).
- **Tests:** Empty list, >20 notes cap check, widening behavior, `avoid_when` conflict, Hypothesis PBT.
- **Fail check:** `python scripts/verify.py --component c09`

### C10: Fit & Decision
- **Tier:** HEAVY | **Rigor:** STANDARD
- **What it is:** Core judgment step where the product model reads the full text of the shortlisted candidates and chooses `strong`, `near`, or `none`.
- **Connects to blueprint:** Sections 7.1, 7.3, 7.6, 7.10.
- **Input:** Check-in text, `IntentCard`, `CandidateShortlist`, prompt template (`backend/app/prompts/fit_decide.txt`).
- **Output:** Validated `Decision`.
- **Hands off to:** C6, C11.
- **Invariants:**
  - Sees ONLY candidates in `CandidateShortlist` (`test_fit_prompt_contains_only_shortlist`).
  - Skips model call and returns `Decision(none)` directly if shortlist is empty (`test_empty_shortlist_skips_model`).
  - Model failure raises `AppError`, never silent `Decision(none)` (`test_fit_failure_raises_typed_error`).
- **Tests:** Mocked C5 strong/near/none decisions, empty shortlist, provider failure propagation, adversarial candidate-ID spoofing (caught downstream by C6).
- **Fail check:** `python scripts/verify.py --component c10`

### C11: Pipeline Orchestrator
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** Async coordinator running C2 (eligibility) in parallel with C8 (intent + direction), handling the fast pre-written chip path, then running C9 -> C10 -> C6.
- **Connects to blueprint:** Sections 6.3, 7.1, 12.4, 12.5.
- **Input:** `CheckinRequest`, `now`, DB handle (C4), model client (C5).
- **Output:** Immediate `RevealDirection` + background task resolving to `CheckinResult`.
- **Hands off to:** C12, C18.
- **Invariants:**
  - Chip path skips C8 model call and uses fixed `ChipDefinition.preset_intent` (`test_chip_path_skips_intent_model`).
  - Eligibility (C2) and intent (C8) execute concurrently (`test_eligibility_runs_parallel_with_intent`).
  - Crisis flag short-circuits C9/C10 and returns `CrisisPayload` via C6 (`test_pipeline_crisis_short_circuit`).
  - All exceptions convert to `ErrorPayload` via C6, never silent `NonePayload` (`test_pipeline_error_returns_error_payload`).
- **Tests:** Full dry-run with fake C5 (strong match, none, chip, crisis, timeout error), parallel execution check.
- **Fail check:** `python scripts/verify.py --component c11`

### C12: FastAPI API Layer
- **Tier:** MEDIUM | **Rigor:** STANDARD
- **What it is:** HTTP API endpoints, session cookie/header handling, per-session rate limits, daily call cap, media serving, and static frontend mount.
- **Connects to blueprint:** Sections 7.7, 12.1, 12.4, 12.6.
- **Input:** HTTP requests (`POST /api/session`, `GET /api/state`, `POST /api/checkins`, `GET /api/checkins/{result_id}`, `POST /api/contributions`, `POST /api/interview/next`, `GET /api/prompts/today`, `POST /api/nudges`, `GET/POST /api/clock`, `POST /api/sandbox/reset`, `GET /media/{file}`).
- **Output:** Strict Pydantic JSON responses and static files.
- **Hands off to:** C15–C17.
- **Invariants:**
  - No endpoint or error response ever includes note counts or pool sizes (`test_no_count_fields_in_api_responses`).
  - Rate limit / daily cap returns `ErrorPayload` ("demo is resting"), never crashes (`test_rate_limit_returns_demo_resting`).
  - Empty check-in returns 422 validation error (`test_empty_checkin_rejected`).
  - `GET /media/{file}` blocks directory traversal (`test_media_blocks_path_traversal`).
- **Tests:** FastAPI `TestClient` suite covering all endpoints, rate limit, daily cap, sandbox isolation, traversal attack.
- **Fail check:** `python scripts/verify.py --component c12`

### C13: Interview Flow & Daily Prompt Card
- **Tier:** LIGHT | **Rigor:** STANDARD
- **What it is:** Step-by-step sender interview state machine (answer/skip/stop with depth cap) and sender-only daily prompt card generator.
- **Connects to blueprint:** Sections 5.1, 5.3, 5.4.
- **Input:** `InterviewStepRequest`, sender's own past contributions.
- **Output:** `InterviewStepResponse`, `DailyPromptCard`.
- **Hands off to:** C12.
- **Invariants:**
  - Interview asks questions only; never drafts answers for the sender (`test_interview_never_drafts_answer`).
  - Daily prompt reads ONLY sender's own contributions, never recipient's check-ins (`test_daily_prompt_excludes_recipient_checkins`).
  - Depth cap (max 3 follow-ups per topic) is enforced (`test_interview_depth_cap`).
- **Tests:** Answer/skip/stop transitions, depth cap, adversarial check confirming recipient check-ins are absent from prompt inputs.
- **Fail check:** `python scripts/verify.py --component c13`

### C14: Seed Data & Demo Shell Backend
- **Tier:** LIGHT | **Rigor:** STANDARD
- **What it is:** Seed loader building `seed.db` from `seed/seed.json` (verbatim S1–S13, J1–J5, P1–P2, precomputed index cards, J5 audio metadata, fixed chips) and demo reset/clock helpers.
- **Connects to blueprint:** Sections 8.8, 9.1–9.6.
- **Input:** `seed/seed.json`.
- **Output:** Validated `seed.db` template.
- **Hands off to:** C4, C12, C18.
- **Invariants:**
  - All seed notes match `blueprint.md` Section 9 verbatim, including S3's keyboard smash and S12/S13 (`test_seed_notes_verbatim`).
  - James has zero notes and is absent from senders (`test_james_not_in_seed`).
  - J5's index card includes `thinking_of_you` (`test_j5_has_thinking_of_you`).
- **Tests:** Seed validation against C1 contracts, verbatim text hash check, idempotent rebuild.
- **Fail check:** `python scripts/verify.py --component c14`

### C15: Frontend Shell (React + TypeScript + Vite + UI SDK)
- **Tier:** LIGHT | **Rigor:** LIGHT
- **What it is:** Thin UI shell (`DemoShell`, `RecipientPane`, `SenderPane`, "acting as" switcher, moon-dial demo clock, chip row, reset button) built against mock fixtures first.
- **Connects to blueprint:** Sections 6.3, 12.7, 12.9, 15.
- **Input:** C12 API responses (or mock fixtures).
- **Output:** Static bundle served by FastAPI.
- **Hands off to:** C16, C17, User.
- **Invariants:**
  - Zero API keys or prompt text in client bundle (`test_frontend_has_no_keys`).
  - Request chips are always rendered from the fixed menu regardless of note pool (`test_chips_always_fixed_menu`).
  - Error responses render "demo is resting" with retry, never the `none` screen (`test_error_renders_demo_resting`).
- **Tests:** `tsc`, `eslint`, `vitest` mock-mode smoke test.
- **Fail check:** `python scripts/verify.py --component c15`

### C16: Scenes Integration (`SceneHost`)
- **Tier:** LIGHT | **Rigor:** LIGHT
- **What it is:** Integrates the builder's pre-built pixel scenes with `scenes.json`, the `idle -> playing -> resolving -> revealed` state machine, the `none` screen backup, and the `"demo is resting"` error state.
- **Connects to blueprint:** Section 11.1; `scenes_spec.md` Sections 1–11.
- **Input:** `RevealDirection`, `CheckinResult`, `assets/scenes/scenes.json`, builder's scene code.
- **Output:** Interactive buffer scene resolving into C17 (reveal), the `none` screen (valid `none`), or `"demo is resting"` (error/12s timeout).
- **Hands off to:** C15, C17.
- **Invariants:**
  - Plays at least 2.0 seconds before resolving, masking empty-pool timing (`test_min_scene_play_time_2s`).
  - Hard timeout at 12 seconds shows `"demo is resting"`, never the `none` screen (`test_hard_timeout_12s_shows_resting`).
  - Captions come strictly from `scenes.json` by `caption_id`; never echoes check-in text (`test_scene_captions_from_fixed_bank_only`).
  - Honors `prefers-reduced-motion` and keyboard/pointer input (`test_reduced_motion_and_keyboard`).
  - Assets pass `scripts/check_assets.py` size (~60 KB/scene, ~250 KB total) and schema budgets (`test_assets_budget_and_manifest`).
- **Tests:** `vitest` state-machine timing tests (instant result waits 2s, 12s timeout -> error, valid `none` -> `none` screen + return to check-in), `scripts/check_assets.py`.
- **Fail check:** `python scripts/verify.py --component c16`

### C17: Reveal Card & Audio Player
- **Tier:** LIGHT | **Rigor:** LIGHT
- **What it is:** Displays the attributed verbatim note, photo, or J5 audio player (with optional transcript toggle) after the scene resolves.
- **Connects to blueprint:** Sections 9.5, 11.2.
- **Input:** `RevealPayload`.
- **Output:** Rendered reveal card and accessible audio controls.
- **Hands off to:** C15.
- **Invariants:**
  - Displays `RevealPayload.text` verbatim without modification (`test_reveal_card_renders_verbatim`).
  - Does not display any written date (`test_reveal_card_no_date`).
  - Audio player loads `/media/...` reliably and supports keyboard controls (`test_audio_player_renders_and_toggles_transcript`).
- **Tests:** `vitest` component tests for text note, near-match framing, and voice note (J5).
- **Fail check:** `python scripts/verify.py --component c17`

### C18: Eval Harness
- **Tier:** HEAVY | **Rigor:** FULL
- **What it is:** Script running the 18 dev scenarios (plus held-out split and chip tests) across similarity, direct small model, and full harness with 3 repeats and raw-count reporting.
- **Connects to blueprint:** Section 10; `final_kiro_guide.md` 7.6.
- **Input:** `evals/scenarios.json`, `evals/heldout/` (builder-denied), `seed/seed.json`, C11, C5.
- **Output:** Saved JSON/Markdown `EvalSummaryReport` in `evals/results/`.
- **Hands off to:** Write-up & claims audit (`docs/claims_audit.md`).
- **Invariants:**
  - Same note pool and facts across all compared approaches (`test_eval_uses_identical_pool`).
  - Reports raw counts and repeat consistency, never inflated percentages (`test_eval_reports_raw_counts`).
  - Held-out split runs only via explicit `--eval-heldout` flag (`test_dev_eval_never_reads_heldout`).
- **Tests:** Dry-run eval with deterministic mock model, scoring logic unit tests (`acceptable`, `unsuitable`, `pass_correct`), adversarial held-out isolation test.
- **Fail check:** `python scripts/verify.py --component c18`

### C19: Packaging & Deployment
- **Tier:** LIGHT | **Rigor:** LIGHT
- **What it is:** Dockerfile/start script for single always-on server (FastAPI serving built frontend + SQLite disk), `.env.example`, `README.md`, and open-source `LICENSE`.
- **Connects to blueprint:** Sections 12.1, 12.6, 14.
- **Input:** Built backend + frontend.
- **Output:** Deployable container and submission docs.
- **Hands off to:** Deployment & Kiroween submission.
- **Invariants:**
  - Clean copy boots and passes `--doctor` without secrets committed (`test_clean_boot_no_secrets`).
  - `.kiro/` is NOT in `.gitignore` (`test_kiro_folder_not_gitignored`).
- **Tests:** Build & smoke check in clean environment, `.gitignore` audit.
- **Fail check:** `python scripts/verify.py --doctor`

---

## 5. Blueprint Hard-Rule Traceability Matrix

| Blueprint / Scene Hard Rule | Enforced In | Named Test(s) |
|---|---|---|
| Verbatim sender words from store by ID | C6, C17 | `prop_reveal_text_verbatim`, `test_reveal_card_renders_verbatim` |
| Zero count or existence leakage | C1, C6, C12, C16 | `test_no_count_fields_in_contracts`, `prop_none_response_identical_for_any_pool_size`, `test_no_count_fields_in_api_responses`, `test_min_scene_play_time_2s` |
| AI never writes/speaks as sender | C13, C16 | `test_interview_never_drafts_answer`, `test_scene_captions_from_fixed_bank_only` |
| Model proposes, code verifies | C1, C5, C6 | `prop_chosen_id_in_shortlist`, `test_adapter_raises_typed_error_on_invalid_json` |
| Loud typed errors, no silent fallback | C3, C5, C6, C8, C10, C12, C16 | `test_error_never_becomes_none`, `test_invalid_direction_raises_typed_error`, `test_hard_timeout_12s_shows_resting` |
| Private context (`reveal_safe=False`) never shown | C2, C6 | `prop_unsafe_note_never_eligible`, `test_private_context_never_in_reveal` |
| Strict eligibility & `now` parameter | C2 | `prop_locked_note_never_eligible`, `prop_wrong_recipient_never_eligible`, `test_eligibility_uses_injected_now` |
| Per-visitor sandbox isolation | C4, C12 | `test_sandbox_isolation_between_sessions` |
| Daily prompts exclude recipient check-ins | C13 | `test_daily_prompt_excludes_recipient_checkins` |
| Nudges topic-level only; suppressed on `space` | C6, C8 | `test_nudge_suppressed_on_space_preference`, `test_nudge_never_echoes_checkin_text` |
| Crisis flag short-circuits to support | C6, C11 | `test_crisis_flag_returns_support_message`, `test_pipeline_crisis_short_circuit` |
| `written_at` hidden/omitted from reveal | C1, C6, C17 | `test_reveal_payload_omits_written_at`, `test_reveal_card_no_date` |
| No env reads outside C3; no keys in frontend | C0, C3, C5, C15 | `test_ruff_blocks_banned_patterns`, `test_adapter_uses_explicit_key`, `test_frontend_has_no_keys` |

---

## 6. Failure Localization Map (Template H)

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