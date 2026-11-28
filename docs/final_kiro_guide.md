# Final Kiro Guide: Setting Up and Running the Remember Build

> **What this file is.** The single instruction sheet for setting up Kiro and running the build of **Remember** using the **Modular Build Framework**. It tells you (1) what the workflow is, (2) how to prepare an external LLM and in what order, (3) exactly which files to generate for Kiro (steering, specs, agents, hooks, powers, guardrails, evals), (4) how to install and connect them in Kiro, and (5) how each component is then built, verified, and logged for the Kiroween write-up.
>
> **Companion files (the "context pack"):** `modular_build_framework_v3.md` (the process), `blueprint.md` (the product), `kiro_guide.md` (how each Kiro feature works), `scenes_spec.md` (the pixel-scene spec).
>
> **Precedence:** where this guide and `blueprint.md` conflict, **this guide wins on process and tooling**, and **the blueprint wins on product behavior**. Section 15 lists the specific overrides.
>
> **Tags:** **[LOCKED]** decided with the builder. **[PROPOSED]** suggested, to be refined in generation. **[VERIFY]** a Kiro detail not confirmed in the docs; test it before relying on it.
>
> Kiro is documented as of November 2026 and changes fast. Section 14 collects every [VERIFY] item.

---

## 1. The workflow in plain terms (read this first)

**Is the framework a replacement for a build plan?** No. There are three layers, and each does a different job:

| Layer | What it is | Where it lives |
|---|---|---|
| **The process** (how to build) | The Modular Build Framework | Packaged as a Kiro **power** (`modular-build`) so agents can follow it on demand |
| **The product rules** (what to build, what must never break) | Blueprint, steering files | `.kiro/steering/` and `docs/` |
| **The plan** (which components, what shapes of data, what each must do) | The **build guide**: contracts plus **component cards** | `docs/build_guide.md`, then turned into **specs** |

The framework itself says to stop before writing code until the contracts and component cards are approved. So a component plan *is* required. It is produced once, at the start (Stage 1, section 5), reviewed by you, and then each component card becomes a **spec** in Kiro.

**What you do NOT do:** paste giant build prompts into IDE tabs. Instead, you paste a short **component card** into Kiro's *Spec* mode; Kiro generates `requirements.md`, `design.md`, and `tasks.md`; you review each; then agents run the tasks.

**The overall sequence:**

1. **Prepare** the repo and an external LLM with the context pack (section 4).
2. **Generate** the Kiro setup files with the LLM, stage by stage, reviewing each stage (section 5).
3. **Install** them into the repo and Kiro (section 8).
4. **Prove the guardrails** work on an empty skeleton (section 9).
5. **Build the golden component** (eligibility) with extra care.
6. **Loop** through the remaining components, one new IDE tab each (section 10).
7. **Run** the vertical slice, UI, eval, adversarial checks, and Crew jobs.
8. **Package** and write up, using the log you kept along the way (section 13).

No calendar is prescribed here; you set the pace.

---

## 2. Decisions locked in this planning **[LOCKED]**

| Topic | Decision |
|---|---|
| Process | Modular Build Framework, applied in full, phased in (nothing from the framework is permanently skipped) |
| Fresh sessions | **Each component is built in a new IDE chat tab.** The verifier is another new IDE tab with the verifier agent. The CLI is not used for tabs |
| Surfaces | **IDE** is the main build. **CLI** exists only as the engine Crew runs on. **Crew** runs background work (adversarial checks, scheduled evals, browser smoke tests). **Web** is evaluated and not used (hook triggers don't run there); say so in the write-up |
| Specs | One spec per component, created from the component card in Spec mode, with approval gates (no Quick Spec for core components) |
| Steering | Short; judgment calls only. Everything enforceable is enforced by code |
| Hooks | **Light checks on every agent edit, full checks when the agent finishes.** Git pre-commit covers human edits |
| Custom agents | `builder`, `test-writer`, `verifier` (section 7.3) |
| MCP | **Not used** unless a real need appears. Shell scripts are sufficient. Say so in the write-up |
| Powers | Four project powers (section 7.4), including the framework itself |
| Property-based testing | Hypothesis, IDE-driven, on the hard rules |
| Models | A **model ladder** with escalation (section 11) |
| Two separate model layers | **Kiro coding models** (build the app; chosen in Kiro) vs. **product models** (Gemma 4 or Haiku, called by the app through the model adapter). Never confuse them |

---

## 3. Glossary (short)

- **Contract:** the exact shape of data passed between components, written as typed models (Pydantic).
- **Fixture:** fake-but-valid sample data for a contract; text starts with `FIXTURE:`.
- **Component card:** a one-page description of one component (input, output, invariants, tests, fail check).
- **Golden component:** the first component, built with extra care; later ones copy its structure.
- **The verify command** (`python scripts/verify.py`): one command chaining lint, types, secret scan, header check, and all tests. It is a plain Python script that needs no extra installs, which is why it replaces a Makefile.
- **Adversarial test:** a test written to deliberately break an important rule.
- **Held-out cases:** tests the builder never sees (to catch cheating or special-casing).
- **Trust layer:** the code that checks model output before anything reaches the user.
- **Scoped fix prompt:** a repair request that says "edit ONLY these files."
- **Power / skill / steering / hook / agent / spec:** see `kiro_guide.md`.

---

## 4. Preparing the external LLM

Use a **strong, long-context chat model** (separate from Kiro). Its job is to *draft* the setup files; you review and install them.

### 4.1 What to give it, in this order

| Order | File | Why this position |
|---|---|---|
| 1 | `modular_build_framework_v3.md` | Sets the rules of the game before any product detail |
| 2 | `blueprint.md` | The product, decisions, and demo |
| 3 | `kiro_guide.md` | Gives it the Kiro vocabulary and file locations |
| 4 | `final_kiro_guide.md` (this file) | The exact task list and constraints |
| 5 | `scenes_spec.md` | Only when generating the UI power and component C16 |

If the model has a file limit or short context, paste them in this order across messages and ask for a short summary after each.

### 4.2 The opening prompt (the framework's "alignment check")

```
You are my build-process architect for a project called Remember.
I will give you five files in this order: the Modular Build Framework, the
product blueprint, a Kiro feature guide, a final Kiro setup guide, and a scene
spec. Treat the setup guide's "Precedence" rule as binding.

Do not generate any files yet. After you have read everything, reply with:
1. A 5-line summary of each file.
2. The goal, input, output, and invariants of the whole system in your own words.
3. A list of ambiguities or conflicts you noticed (including between the
   blueprint and the framework).
4. Anything about Kiro you would need to guess. List it as VERIFY.
Then wait.
```

Correct anything it misread before moving on. This costs a few lines and prevents building on a misunderstanding.

### 4.3 Standing rules for every stage (paste with each stage prompt)

```
RULES: Never invent facts about Kiro or external services. If a Kiro file format
or setting is not stated in the provided files, mark it VERIFY and give your
best guess separately. Do not write application code in the setup stages, except
guardrail scripts, config files, and power scripts. Prefer enforcing a rule in
code over writing it in prose. Keep prose files short. For each file output:
the exact path, the full content, and a 3-line "review focus" telling me what to
check. Stop at the end of each stage and wait for my approval.
```

---

## 5. Generation stages (with review gates)

For each stage, paste the stage prompt, review the output against the "check before approving" list, fix it with the LLM, then save the files into the repo (section 8).

| Stage | Output | Check before approving |
|---|---|---|
| **1. Build guide** | `docs/build_guide.md`: data contracts (with fixture specs and invariants), the component relay table, **component cards** (with tier and rigor), the failure localization map, the golden-component choice | Every component has tests including failure cases; each hard rule from the blueprint appears as an invariant somewhere; no component imports another |
| **2. Steering** | The steering files in section 7.1 | Short; no feature lists; each line is a judgment call or a hard rule |
| **3. Guardrails** | `scripts/verify.py` (standard library only), plus lint, type, secret-scan, import-rule, and header-check configs and scripts | `python scripts/verify.py` runs on an empty skeleton; a deliberately bad file fails it |
| **4. Agents** | The three agent files in section 7.3 | Permissions match the table; the verifier cannot write app code |
| **5. Hooks** | The hook definitions in section 7.2 | Light vs. full split is clear; no hook rewrites files |
| **6. Powers** | The four power folders in section 7.4 | Scripts do real work; skills are short; keywords are specific |
| **7. Evals and seed** | `evals/scenarios.json`, `evals/heldout/`, `seed/seed.json` | Notes copied verbatim from the blueprint; the 18 eval rows are present; held-out variants are paraphrases, not copies |
| **8. Spec prompts** | One **spec prompt** per component, ready to paste into Kiro's Spec mode | Each prompt is the component card plus the Requirements-First or Design-First instruction |

### 5.1 Stage prompts (templates)

**Stage 1**
```
Stage 1. Using the Framework (Templates C, D, G, H) and the blueprint, write
docs/build_guide.md. Include: (a) every data contract as a typed model spec with
producer, consumer, fields, controlled values, and invariants, plus a fixture
spec per contract; (b) the relay table of components in build order; (c) one
component card per component, using the proposed list in section 6 of the setup
guide as a starting point (you may split or merge, and must say why); (d) tier
and rigor per card; (e) the failure localization map; (f) the golden component
and why. Every hard rule in the blueprint must appear as an invariant with a
named test. Stop for approval.
```

**Stage 2** (steering)
```
Stage 2. Write the steering files listed in section 7.1 of the setup guide.
Keep product.md, tech.md, structure.md, and preamble.md very short. Put all
enforceable rules into a separate "enforced by tooling" list rather than prose.
Mark inclusion modes and any front-matter keys as VERIFY.
```

**Stages 3 to 7** follow the same pattern: name the section of this guide that lists the files, and ask for exact paths, full content, review focus, and VERIFY marks.

**Stage 8** (spec prompts)
```
Stage 8. For each component card, write a spec prompt I can paste into Kiro's
Spec mode: one paragraph stating the goal and tier, then the card's input,
output, invariants, and tests verbatim, then "Use Requirements-First" or
"Use Design-First", then "The last task must run `python scripts/verify.py` and show its
output." Do not generate the spec files themselves.
```

### 5.2 Spec files: two ways to get them **[PROPOSED]**

- **Recommended:** paste each spec prompt into Kiro's Spec mode so Kiro generates the files in its native format, and use its approval gates.
- **Optional experiment:** have the LLM draft `requirements.md` directly and place it in `.kiro/specs/<id>-<name>/`. Whether Kiro accepts hand-placed spec files is **[VERIFY]**; try it once on a low-risk component.

---

## 6. The component list **[PROPOSED; Stage 1 will refine it]**

Tier = how strong a model the builder needs. Rigor = how much verification. These come from the blueprint's modules (section 7.11) and the framework's tiers.

| ID | Component | Tier | Rigor | Notes |
|---|---|---|---|---|
| C0 | Guardrails (not a component): `scripts/verify.py`, lint, types, secret scan, import rules, header check, pre-commit | YOU / strong | Full | Built and proven first |
| C1 | Contracts and fixtures (Pydantic models, vocabularies, error types) | Strong | Full | Everything depends on it |
| C2 | **Eligibility** (pure function, `now` as a parameter) | Medium | Full | **Golden component**; property tests; mutation testing |
| C3 | Config and shared wrappers (small config accessors, typed errors, logging, demo clock) | Medium | Standard | The only place env reads are allowed |
| C4 | Database and per-visitor sandbox (SQLite, seed loader, copy, reset, expiry) | Medium | Standard | |
| C5 | Model adapter (providers, structured output, retries, timeouts, typed errors) | Medium | Standard | Product models only |
| C6 | **Trust layer** (decision verification, reveal builder, none-message chooser, no-count guard) | Strong | Full | Verifier agent applies here |
| C7 | Index-card writer (enrichment, vocabulary validation, reveal-safe flag) | Medium | Standard | |
| C8 | Intent reader and scene director | Medium | Standard | Prompt design is judgment-heavy |
| C9 | Filter (pure code) | Light | Standard | |
| C10 | Fit and decision | Strong | Standard | The product's core prompt |
| C11 | Pipeline orchestrator (parallel eligibility and intent; chip path) | Medium | Standard | |
| C12 | API (endpoints, response schemas with no counts, rate limits, caps, sessions) | Medium | Standard | |
| C13 | Interview flow and daily prompt card | Light | Standard | |
| C14 | Seed data and demo shell backend | Light | Standard | |
| C15 | Frontend shell (React, UI SDK, panes, switcher, clock dial) | Light | Light | Built against fixtures |
| C16 | Scenes (library, manifest, state machine) | Light | Light | See `scenes_spec.md`. Input: `assets/scenes/` plus `scenes.json`; built first against **placeholder fixtures**; `check_assets.py` validates the real assets when they arrive |
| C17 | Reveal card and audio player (date tap, hidden by default) | Light | Light | |
| C18 | **Eval harness** (scenarios, baselines, runner, held-out, repeats, report) | Strong | Full | Feeds public claims |
| C19 | Packaging (README, license, container, optional explicit replay mode) | Light | Light | |

---

## 7. The files to generate

### 7.1 Steering (`.kiro/steering/`)

Inclusion-mode names and front-matter keys are **[VERIFY]** (the steering docs describe always-included, file-matched, and manual modes).

| File | Mode | Must contain | Must NOT contain |
|---|---|---|---|
| `product.md` | always | What Remember is, in a few lines; the **hard rules**: (1) the sender's words are shown verbatim and come from the store by id, never from model output; (2) never reveal or imply how many notes exist; (3) the AI never writes or speaks as a sender; (4) the model proposes, code verifies (every model output is parsed into a contract; the chosen note id must be in the shortlist); (5) fail loudly with typed errors, never silently fall back; (6) private context is never shown; plus the demo decisions (no auth, per-visitor sandbox, the date passed as a parameter) | Feature lists, the demo script |
| `tech.md` | always | The stack; the two commands (`python scripts/verify.py --fast`, `python scripts/verify.py`); the banned-things list (environment reads outside the config module, bare `except`, default paths, swallowed errors); "product models are called only through the model adapter" | Anything a linter can enforce, written as a rule only |
| `structure.md` | always | The repo tree (section 8.1); the import rule (components import contracts and shared wrappers only, never each other); "follow the structure of C2" | Per-component detail |
| `preamble.md` | always | The 10-line shared preamble adapted from the framework's Template E (scope, "done means `python scripts/verify.py` passes and you paste the output," 15-line report, stop and ask on missing facts) | More than about 10 lines |
| `blueprint.md` | manual | A copy of the blueprint, loaded only when referenced | |
| `failure_map.md` | manual | The failure localization table | |
| `handoff_state.md` | manual | The framework's Template I handoff | |
| `harness.md` | file-match `backend/app/harness/**` | Pure functions; `now` is a parameter; controlled vocabularies; schema plus example shown in every model prompt; parse once at the boundary | |
| `frontend.md` | file-match `frontend/**` | The feature map; the design language; "scenes follow `scenes_spec.md`"; no keys or prompts in the client; reduced-motion support | |
| `tests.md` | file-match `tests/**` | Layout; `FIXTURE:` prefix; adversarial folder; "never edit provided tests" | |

Create the three foundation files with Kiro's own steering generator if you like, then replace their content. Where to find it in the IDE: the ghost icon in the activity bar opens a panel with Specs, Hooks, Steering, and MCP sections **[VERIFY exact labels]**. The file paths are the reliable part.

### 7.2 Hooks (`.kiro/hooks/`)

Trigger names and the JSON layout are **[VERIFY]** on the hooks docs page. Hook intents:

| Hook | When it fires | What it runs |
|---|---|---|
| **H1 light** | After the agent edits files under `backend/` or `frontend/` | `python scripts/verify.py --fast` (lint, types, header check, secret scan; seconds) |
| **H2 full** | When the agent stops | `python scripts/verify.py` (everything, including tests and property tests) |
| **H3 task** | After a spec task completes | The component's own tests, for example `python scripts/verify.py --component c02` |
| **H4 eval** | After the agent edits `backend/app/harness/**` or `backend/app/prompts/**` | `python scripts/verify.py --eval-dev` (the dev set only, never held-out) |

File-edit triggers fire on **agent** edits only, so the **git pre-commit hook** (secret scan, lint, header check) covers your own edits. They are two different mechanisms.

### 7.3 Custom agents (`.kiro/agents/`)

Field names come from the custom-agent configuration reference (name, description, model, tools, permissions, resources, prompt); the exact permission-pattern syntax is **[VERIFY]**.

| Agent | Model (see section 11) | Can write | Cannot | Gets as context |
|---|---|---|---|---|
| **builder** | Cheap rung of the ladder | `backend/app/**`, `frontend/src/**`, the spec's own files | `tests/**`, `evals/**`, `.kiro/**`; cannot read `evals/heldout/**` | `preamble.md`, `contracts/`, the current spec only |
| **test-writer** | Strong | `tests/**` only | Reading the component's implementation | The spec's requirements and design, `contracts/`, `tests.md` |
| **verifier** | Strong, **a different model than the builder** | `tests/adversarial/`, `reports/` only | Editing app code; seeing the builder's report | The contracts, the spec, the tests |

Each agent's prompt is short and role-specific (section 12 has the prompts). Remember that custom agents also inherit default steering unless you turn that off with the setting for inheriting default resources **[VERIFY]**; for the verifier, turn it off if you want a cleaner context.

### 7.4 Powers (`powers/` in the repo, installed through the Powers panel)

Current format: a `plugin.json` manifest (name, version, description, author, keywords), optional `mcp.json`, and `skills/<name>/SKILL.md` (with a name and description in its front matter), optionally with `scripts/` and `references/`. Installation is through **Add Custom Power** from a local folder or a GitHub repo. Where installed powers are stored is **[VERIFY]**.

**Design principle (from the framework's enforcement pyramid):** put **scripts, templates, and golden examples** in the power, not long prose. Skills stay short.

| Power | Skills | Scripts and references | Keywords (examples) |
|---|---|---|---|
| **modular-build** (the framework) | scoped-fix, alignment-check, add-permanent-check, claims-audit, handoff-update | `check_headers.py`, `append_failure.py`, prompt templates | verify, fix, regression, handoff, audit |
| **remember-harness** | new-component, add-contract, model-call, hard-rules | `scaffold_component.py` (generates the file with header, docstring, and test stubs), contract and fixture templates, the golden component C2 as the reference | component, contract, harness, eligibility, intent, fit |
| **remember-ui** | pixel-scene, chip-row, reveal-card, demo-shell | UI SDK usage notes, the `scenes.json` schema, scene snippets, `scenes_spec.md` | scene, sprite, chip, reveal, lantern, UI |
| **remember-eval** | add-scenario, run-eval, held-out-rules, repeat-reporting, adversarial-triage | `run_eval.py` wrapper, the scenario schema | eval, scenario, baseline, held-out, regression |

**Why powers help cheaper models:** they load only when relevant (saving context on models with smaller windows), they hand the agent templates and scripts instead of asking it to invent structure, and they put the golden pattern in front of it.

**Day-one test with a fallback:** ask an agent for a chip row. If the `remember-ui` power doesn't activate on its keywords, move its notes into the `frontend.md` file-match steering.

### 7.5 Guardrails (the framework's P3.5)

Candidate tools are **[VERIFY]** as current choices:

| Check | Python | Frontend |
|---|---|---|
| Lint and format | `ruff` (with rules: no bare `except`, no swallowed errors, no default paths or env reads outside config) | `eslint` |
| Types | `mypy` or `pyright` (strict) | `tsc` |
| Secrets | `detect-secrets` or `gitleaks`, as pre-commit | same |
| Import rules | `import-linter` (components import contracts and wrappers only) | an ESLint boundary rule |
| Headers | `scripts/check_headers.py` (purpose, input, output, called by, calls, "if it breaks check") | same idea |
| Assets | n/a | `scripts/check_assets.py` (manifest schema, files exist, size budget, palette variants, scene ids match the contract) |
| Tests | `pytest`, `hypothesis`, `tests/adversarial/` | `vitest` |
| Mutation | `mutmut` on C2 and C6 only | none |

**The verify command** is `scripts/verify.py`, a standard-library Python script (no `make`, no extra installs; it works on Windows, Mac, and Linux). Options: `--fast` (lint, types, header check, secret scan), no option (everything, including tests and property tests), `--component cNN` (one component's tests), `--eval-dev` (the dev eval), `--eval-heldout` (run by you or Crew, never by the builder), and `--doctor` (is the app up, the build right, keys present, never printing them). Lint error messages must **name what to use instead** (for example, "read settings through the config accessor"). **Prove the guardrails work** by adding a deliberately bad file (hard-coded key, bare `except`, missing header) and confirming the verify command fails.

### 7.6 Evals and seed data

- `evals/scenarios.json`: the 18 rows from blueprint section 10, each with `id`, `check_in`, `acceptable`, `must_not_show`, and `split` (`dev`).
- `evals/heldout/`: **paraphrased variants** of key rows (not copies), readable only by you and Crew. Builders are denied read access.
- `evals/baselines/`: similarity ranking, direct small model; plus the harness path.
- `evals/run_eval.py`: each scenario three times; raw counts; consistency; a generated report.
- `seed/seed.json`: people, relationships, and notes S1 to S13, J1 to J5, P1, P2 **verbatim from the blueprint**, with dates and the J5 audio file reference.

### 7.7 Docs (written and updated as you go)

`docs/build_guide.md` (Stage 1 output), `docs/failure_map.md`, `docs/handoff_state.md`, `docs/kiro_log.md` (section 13), `docs/claims_audit.md`.

### 7.8 Secrets and model credentials (Gemma 4 or Haiku)

**Getting a Gemma 4 key (product model):** in Google AI Studio, open the API keys page (sign in, "Get API key," "Create API key") and copy the key once. The Gemini API hosts `gemma-4-31b-it` and `gemma-4-26b-a4b-it`. Whether the small E2B/E4B variants are hosted there is **[VERIFY]**, as are free-tier rate limits, data-use terms, and whether Gemma supports structured (JSON-schema) output through that API. If it doesn't, the adapter still works: every prompt shows the schema and an example, and the output is validated against the contract.

**Where the key lives:**

| Place | How |
|---|---|
| Your machine | A local `.env` file at the repo root (**git-ignored**; never add `.kiro/` to `.gitignore`, only `.env`). Commit a `.env.example` that lists names only |
| The demo server | The host's environment-variable settings, never a file in the repo |
| Never | The frontend, a Kiro chat, a steering or spec file, or the write-up |

**Names** (from the blueprint): `MODEL_PROVIDER` (for example `gemma_gemini`), `MODEL_NAME` (for example `gemma-4-26b-a4b-it`), `MODEL_API_KEY`, `DEMO_MODE`, `DAILY_CALL_CAP`, `PER_SESSION_RATE`, `SANDBOX_TTL_HOURS`.

**How the code uses it:** the framework bans environment reads outside the config module. So **only the config accessor reads `MODEL_API_KEY`**, and the model adapter (C5) passes it explicitly to the SDK client (the Python `google-genai` package) instead of letting the SDK read the environment itself. Use small, specific accessors.

**Kiro-side protection:** deny the builder agent reads of `.env` (add it to the permission rules), let the secret scanner run as pre-commit, and rotate the key at once if it ever appears in a chat, export, or commit.

**Prove it works (a C5 task):** `python scripts/verify.py --doctor` checks that the key is present (never printing it), and a tiny ping script sends one short request to the model and prints only the model name and a success line. A provider rate-limit or auth failure is a **typed error**.

**Using Haiku instead:** same pattern with that provider's key and a second provider class in the adapter.

---

## 8. Installing and orchestrating in Kiro

### 8.1 Repo layout **[PROPOSED]**

```
/
├─ .kiro/            steering/, specs/, hooks/, agents/, skills/, settings/
├─ backend/          app/ (api, contracts, harness, models, db, demo, prompts), tests/
├─ frontend/         src/, public/
├─ assets/           audio/, scenes/
├─ evals/            scenarios.json, heldout/, baselines/, run_eval.py
├─ seed/             seed.json
├─ powers/           modular-build/, remember-harness/, remember-ui/, remember-eval/
├─ docs/
├─ scripts/          verify.py, check_headers.py, check_assets.py, ...
├─ README.md  LICENSE
```

**Never add `.kiro/` or its subfolders to `.gitignore`** (the hackathon can disqualify a submission for it). Keep the license file visible in the repo's About section.

### 8.2 Installation order

1. **Create the repo** (public GitHub, with an open-source license) and the folder skeleton.
2. **Save the steering files** from Stage 2, then open the project in the Kiro IDE (`kiro .` from the project folder) and confirm steering is picked up in the panel.
3. **Save and run the guardrails** from Stage 3. Prove `python scripts/verify.py` passes on the empty skeleton and fails on a deliberately bad file.
4. **Install the powers**: Powers panel, Add Custom Power, local folder, one at a time. Run the day-one activation test.
5. **Create the agents** (files in `.kiro/agents/`) and check that each one's permissions behave: try to make the builder write to `tests/`; it must be refused.
6. **Add the hooks** and test them: edit a file with the agent and watch `verify-fast` fire; let the agent stop and watch `verify` fire.
7. **Install the git pre-commit hook.**
8. **Commit** (snapshot), then start the first component.

---

## 9. Proving the setup before building

The framework requires proof, not belief. Before any component:
- `python scripts/verify.py` passes on the skeleton and fails on a bad file.
- The builder agent is refused when writing to `tests/**` and when reading `evals/heldout/**`.
- A hook fires on an agent edit, and the pre-commit hook fires on your own commit.
- A power activates on its keywords (or the fallback steering works).
- Record the results in `docs/kiro_log.md`.

---

## 10. The component loop (one new IDE tab per step)

Repeat per component, starting with **C2 (the golden component)**. Take a git snapshot first.

1. **Tab A: spec (strong model).** Paste the component's spec prompt in Spec mode. Review `requirements.md` (each hard rule is an EARS line), then `design.md`, then `tasks.md`. Approve each gate. For Full-rigor components, enable the optional property-test tasks.
2. **Tab B: test-writer.** Fresh tab, test-writer agent. It writes the self-tests, 5 adversarial cases, and property tests from the requirements, **not from code**. Commit them. They are now read-only for the builder.
3. **Tab C: builder (ladder model).** Fresh tab, builder agent. Run the spec's tasks. Hooks run the light then full checks. The builder pastes the `python scripts/verify.py` output; that output, not its report, is the evidence.
4. **You run it** (`python scripts/verify.py`, then inspect the files it wrote). Run on real data early: dry run, then live.
5. **Tab D: verifier (Full-rigor components, and C6 always).** Fresh tab, verifier agent, no builder report. It tries to break the invariants and reports only findings that come with a command and its output.
6. **If something fails:** reproduce first; send a **scoped fix prompt**. If the builder fails twice, **stop, name the assumption both attempts shared, and escalate the model** rather than trying a third time.
7. **Convert the failure into a permanent check** and add a row to `docs/failure_map.md`.
8. **Snapshot, update `docs/handoff_state.md`, and log credits** (section 13).

**The golden component C2:** review it by hand. Its header, naming, error style, and test layout are what every later builder will copy. Later spec prompts say "follow the structure of C2."

**Heavy components** (C6, C10, C18): run the framework's **alignment check** first (have the agent restate the goal, input, output, and invariants, and correct any mismatch).

---

## 11. The model ladder (Kiro coding models, not product models)

Multipliers from Kiro's model pages as of November 2026 (relative to Auto at 1.0x); several are labeled experimental, and open-weight models may be rate-limited. **[VERIFY in your IDE's selector]**; update the IDE so newer models appear.

| Use | Model | Multiplier (approx.) |
|---|---|---|
| Specs, contracts, harness prompt design (C1, C6, C8, C10), test-writer, verifier | Sonnet 5.5 (or Auto); Opus 5.5 for the hardest review | 1.3x (Sonnet), 2.0x (Opus) |
| Builder, standard components | Qwen3 Coder Next | 0.05x |
| Builder, UI components (C15 to C17) | MiniMax M2.1 (community suggestion; not official) | 0.15x |
| Debugging a stubborn failure | DeepSeek 3.2 | 0.25x |
| Cheap Claude option | Haiku 5.5 (the multiplier depends on request size) | about 0.06x |

**Rules:**
- The verifier must be a **different model** than the builder.
- **Escalate after two failed builder attempts.**
- The product's fit-step prompt (C10) is design-heavy and central; use a stronger model there.
- **Run the framework's experiment once:** build one Standard component with a cheap model plus the full harness, and one with the same model and no harness. Log loops, credits, and results. That evidence feeds your write-up and mirrors the product's thesis (small model plus harness).

---

## 12. Prompt library

**Spec prompt (per component, from its card)**
```
Create a spec for <ID and name>. Tier: <tier>. Rigor: <rigor>. Use
<Requirements-First | Design-First>.
Input: ... Output: ... Hands off to: ...
Invariants: ... (each as a testable EARS requirement)
Tests: ... (including failure cases and the adversarial cases)
The final task must run `python scripts/verify.py` and show its output.
```

**test-writer prompt**
```
You write tests only, from the spec's requirements and design. You may not read
the implementation. Write self-tests with failure cases, 5 adversarial tests for
the rules that would hurt most if broken, and property tests for each "always"
rule. Tests must fail for the right reason. Do not edit anything outside tests/.
```

**builder prompt (short; the preamble supplies the rest)**
```
Implement only the tasks listed in the current spec, in the files it names.
Do not edit tests. Follow the structure of C2. When `python scripts/verify.py` passes, paste
its output, then report in at most 15 lines: files created, assumptions,
anything not done, VERIFY items.
```

**verifier prompt**
```
You have the contracts, the spec, and the tests. You do not have the builder's
report. Run `python scripts/verify.py` and the adversarial tests, inspect the files the
component wrote, and try to break each invariant. Report each finding with the
exact command and its output. Skip style comments. "No findings" is valid.
```

**Scoped fix prompt**
```
Edit ONLY these files: <list>. Reproduce the failure first with <command>. Make
the smallest change the evidence justifies. The original failing test must pass,
and all existing tests must still pass. Then name the permanent check that would
have caught this and add it.
```

**Alignment check (heavy components)**
```
Before writing code, restate in your own words the goal, input, output, and
invariants of <component>. I will correct any mismatch.
```

**Claims audit (before any public text)**
```
List every claim in <draft>. For each: its evidence (run id, log, saved file),
and a label: MEASURED, EXPECTED (not measured), or NOT CLAIMED. Anything you
cannot trace to a file must be removed.
```

---

## 13. Crew, tests, and the write-up log

### 13.1 Getting Crew

1. Install the **Kiro CLI** (`curl -fsSL https://cli.kiro.dev/install | bash`; Windows PowerShell: `irm 'https://cli.kiro.dev/install.ps1' | iex`), then `kiro-cli login`. Crew has no sign-in of its own and uses the CLI's.
2. Install **Crew**: the desktop app (macOS `.dmg`, Linux AppImage; a community guide describes a Windows installer), or the one-liner `curl -fsSL https://download.crew.kiro.dev/cli.sh | sh`, then open `http://localhost:5476`. On Windows the docs describe a Python source install (`python -m kiro_crew gateway`).
3. Expect a large first-start model download and a 0.x product; **[VERIFY]** how workflows are authored and which models Crew can use.

### 13.2 What runs in Crew (not in IDE tabs)

- **Adversarial check-in workflow:** generator agents (fan-out, different attack styles: sarcasm, mixed feelings, ambiguous names, "space" vs. "make up," typos, empty or very long text) produce tricky check-ins; the matcher runs on them; **deterministic code** judges each result against the hard rules; failures are reported with the exact input and output. Good failures are promoted by hand into the dev set as regression tests. Generated cases never go into `evals/heldout/`.
- **Scheduled evals:** the dev set and the held-out set, repeated, with a generated report.
- **Browser smoke tests:** load the UI in mock mode, check that assets resolve, and drive the film's six live moments.

### 13.3 Tests adopted (from your test-taxonomy picture)

| Decision | Tests |
|---|---|
| **Adopt** | Unit, component, contract, property-based, static analysis, lint, regression, smoke, acceptance (the film's six live moments), integration |
| **Adopt, interesting** | Mutation testing (C2 and C6 only), chaos-lite (force model timeouts and confirm failures are loud, never silent), a lightweight threat model (list the ways counts could leak: API, errors, timing, logs) |
| **Adopt, light** | Fuzz (Hypothesis text strategies), config tests (each component runs with only its own settings), UI smoke, a small measured-latency report, claims audit, developer-only logs and tracing, A/B (the three-approach eval) |
| **Skip** | Formal verification, soak, canarying, traffic shaping, teeing, profiling, real-user monitoring, on-call, penetration testing beyond secret scanning and sandbox isolation |

### 13.4 The write-up log (`docs/kiro_log.md`)

Keep it as you build; the Kiroween write-up is assembled from it. Record:

| Kiro feature | What you record |
|---|---|
| IDE / CLI / Web / Crew | What each was used for, and what you saw; why Web was dropped; CLI as Crew's engine |
| Specs vs. vibe | The comparison from the cheap-model experiment: loops, credits, outcomes |
| Steering | Which files, and the one strategy that made the biggest difference |
| Hooks | Light vs. full, and what each caught |
| Custom agents | The three roles, their permissions, and what the permission walls prevented |
| Property-based testing | The properties, and anything they found that example tests would have missed |
| MCP | "Evaluated, not needed" with the reason |
| Powers | The four powers, activation results, and the effect on cheap models |
| Credits | A table: component, model, credits before and after, loops |
| Failures | Mirror of `failure_map.md`: failure, root cause, permanent check |

Every number in the write-up must be traceable to this log (the claims audit).

---

## 14. Things to verify in Kiro before relying on them

1. Steering inclusion-mode names and front-matter keys.
2. The exact hook trigger names and the `.kiro/hooks/*.json` layout.
3. Custom-agent permission pattern syntax, and the setting that stops default-resource inheritance.
4. Whether hand-placed spec files work, or only Spec-mode-generated ones.
5. Whether property-test tasks appear as optional tasks in `tasks.md`, and where the generated tests land.
6. That the builder agent can actually be denied reads of `evals/heldout/**`.
7. Power activation by keywords, where installed powers are stored, and how the UI SDK power behaves.
8. How the spec's tasks scope the agent's context.
9. Crew workflow authoring, supported models, and token behavior.
10. Which models appear in your IDE's selector and their current multipliers.
11. That PBT is still IDE-only when you use it.
12. Gemma 4 through the Gemini API: structured-output support, E2B/E4B availability, free-tier limits and data terms.

---

## 15. Overrides to the blueprint (this guide wins)

> **Status: applied** to `blueprint.md` and `scenes_spec.md` (the scene spec had the same silent-fallback wording).

1. **Failure handling:** replace "fall back to the default scene" and "return none on fit failure" with **typed errors shown as a friendly "demo is resting" state**. The framework forbids silent fallbacks, and "none" on an error would be a silent wrong answer.
2. **Logs and hidden counts:** logs are **developer-only**; no API response, error message, or timing path may expose counts.
3. **MCP:** replace "candidate small custom MCP server" with "evaluated; not used unless a real need appears."
4. **Kiro strategy (blueprint section 16):** add the framework, the model ladder, the four powers, and the held-out split.
5. **Repo layout (blueprint 12.8):** add `powers/`, `docs/`, and `scripts/`.
6. **Eval split:** designate which scenario rows are dev and create paraphrased held-out variants of the key rows (the film's three live moments and the breakup ladder).
7. **Two model layers:** Kiro coding models and product models are separate; the blueprint's model discussion refers to **product** models only.

---

## 16. Where you are now

You have the product blueprint, the process framework, and this setup guide. Next:
1. Give the LLM the context pack in order (section 4) and correct its summary.
2. Run Stages 1 to 8 (section 5), reviewing each.
3. Install per section 8 and prove the setup per section 9.
4. Build C2, then the loop.
