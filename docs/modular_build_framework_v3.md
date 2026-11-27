# The Modular Build Framework

A reusable process for building software from scratch with coding agents when tokens are limited, models are imperfect, and you need to understand every hand-off. It combines a spec-first, component-by-component process (blueprint, contracts, component relay, trust layer, handoff) with an enforcement-first philosophy drawn from teams that ship very high volumes of agent-written code: **make correctness enforceable by code, not by prose.**

**Use it by:** (1) giving this file plus a project description to a strong chat model with the Kickoff Prompt in Section 11, (2) reviewing the contracts and component cards it produces, (3) running the build loop in Section 5.

---

## 1. The core idea: the enforcement pyramid

Agents copy whatever they see and follow whatever is enforced. Prose instructions are advisory and get ignored or over-applied. So invest in your build environment in this order, from most reliable to least:

| Layer | What it is | Examples in this framework |
| --- | --- | --- |
| 1. Constraints in code | Deterministic, run without executing the app | Data contracts and models, strict types, linter, secret scanner, import rules, header checks, typed errors |
| 2. Verification | Executed checks that prove behavior | Self-tests, adversarial tests, dry and live runs, mock-mode UI checks, held-out cases |
| 3. Prose | Judgment-dependent guidance | Shared preamble, agent prompts, handoff file, blueprint |

**Governing rule:** whenever you correct an agent or find a bug, ask "what check would have caught this?" and add that check (layer 1 or 2) before moving on. Add a sentence to the preamble only when no check is possible.

**Why it matters:** agents also copy the patterns already in your codebase. Whatever component 1 looks like, component 8 will imitate. Keep the codebase clean, and enforce the structure you want.

### Fix at the highest level that works

When a mistake repeats, change the project so the next agent cannot make it. Assume every contributor is an agent that sees only the files it opened, copies the nearest example, and takes the shortest path that compiles. Try these levels in order:

1. **Eliminate it with architecture.** Give each piece of state one owner and each task one supported way. Hide internals so the wrong import fails. Replace hand-synced lists with one source of truth. Delete old patterns an agent could copy.
2. **Enforce it with types** so the bad state cannot be written. If bad code still compiles, add a lint or CI check whose error message names the exact file, type, or function to use instead.
3. **Test the behavior** that users can observe. Fix or delete any test that still passes when the behavior breaks, or that fails when only the internals change.
4. **Write prose last,** and only for judgment calls. Nothing fails when an agent skips it.

Prove each new check fails on a real past mistake before relying on it, and run the same command locally and in any automated pipeline. Exceptions go on the offending line with a reason, an expiry date, and a human approval.

---

## 2. The fourteen principles

1. **Spec before code.** Write a blueprint first: problem, requirements, scope, risks. Tag every feature CORE / P1 / OPTIONAL / AFTER, and tag unconfirmed facts VERIFY.
2. **Contracts before components.** Define the exact shape of every piece of data that moves between components, and create fake-but-valid fixtures for each. Components then build and test independently.
3. **One component, one purpose, one self-test, one session.** If you cannot write its self-test, it is too big.
4. **Trace everything, and check the trace.** File headers (purpose, input, output, called by, calls, "if it breaks check"), IN/OUT/FAILS-WITH docstrings, component-tagged logs, and typed errors that name the component and step. A script validates that the headers exist.
5. **Never trust "done."** The agent's report is a claim. Acceptance means the pasted output of one command (`make verify`), then an adversarial test, then real data. Verify against the real artifact (run the feature, read the actual value), not a proxy such as "it compiles" or the agent's own report. When a check fails, suspect your observation method before the system.
6. **Fail loudly, never fall back silently.** No default paths, fake data, or swallowed errors. A lint rule forbids it, and a silent fallback is a bug that waits for the demo.
7. **The model proposes; deterministic code verifies.** Wrap every probabilistic step in cheap deterministic checks (schema validation, existence checks, exact-match checks). Nothing unchecked reaches the user. Treat model output as external data: parse it once at the boundary into a typed contract, and trust the types after that.
8. **Spend strong-model tokens where logic is dense or trust is at stake.** Do config, data, infrastructure, and judgment yourself.
9. **Measured numbers only.** Label everything else "not measured". State exactly where things ran. Before trusting a number, decide what result would change your mind, name what limits it, and rule out that it measured something else.
10. **Keep memory outside the chat.** A handoff file, a state log, snapshots after each passing component, and secrets that never leave `.env`.
11. **Enforce in code, not prose.** If a rule can be a linter rule, a type, a test, or a hook, it must be. Prose is the last resort.
12. **Every failure becomes a permanent check.** Fix the bug, then encode a check so the class of bug cannot return. Fix each class at the highest level that works (Section 1), and prove the new check fails on a real past mistake.
13. **Scale rigor by risk.** Full rigor for contracts, the trust layer, and anything behind a claim you will make publicly. Light checks for UI and glue (see Section 6).
14. **The first component sets the pattern.** Build one component with extra care, and make every later session copy its structure.

---

## 3. Ban what needs nuance

Some tools are easy to misuse, and teaching an agent judgment about them every session is unreliable. If you can, remove the option instead.

- Identify nuanced or fragile features in your stack (for example, global state, raw file path handling, broad exception catching, environment lookups scattered across files).
- Wrap them in one safe, vetted module.
- Forbid direct use everywhere else with a lint rule that gives the agent a helpful error message, such as "use the config accessor; do not read environment variables here."

The same principle applies to structure. Encode architecture boundaries with directory layout plus import restrictions: components may import contracts and shared wrappers, but never each other. The directory name tells the agent where it is, and the tooling makes the wrong move impossible.

---

## 4. The process at a glance

| Phase | Output | Done when |
| --- | --- | --- |
| P0 Intake | Constraints sheet | Deadline, token budget, who builds what, requirements and judging criteria are written down |
| P1 Blueprint | `blueprint.md` | Scope tagged, pipeline described end to end, risks and Day-1 tests listed |
| P2 Build guide | `build_guide.md` | Contracts, fixture specs, component cards with tests, preamble, agent prompts, failure map exist |
| P3 Foundation | Skeleton, config, trace, models, fixtures | Every fixture validates against its model |
| **P3.5 Guardrails** | Linter, type checker, secret scanner, pre-commit hook, import rules, header checker, `make verify` | `make verify` runs on an empty skeleton and passes; a deliberately bad file makes it fail |
| P4 Component loop | One tested component at a time, the first being the golden one | Each passes `make verify`, adversarial tests, and inspection |
| P5 Vertical slice | One real input through the whole pipeline | Dry run, then live run, produce a real saved output |
| P6 Interface | UI built against fixtures in parallel | Mock mode and a smoke test pass before live mode is touched |
| P7 Evaluation | Metrics, baseline, manual review | Ground truth was withheld; every claim has a measured source |
| P8 Package | Replay mode, container, README, submission texts | A clean copy runs with no secrets |
| P9 Handoff | `handoff_state.md`, updated after each milestone | A new chat can continue without you re-explaining |

### Guardrails setup (P3.5)

Before building any component, put these in place and prove they work:

- **Linter and formatter** with rules for: no bare `except`, no swallowed errors, no default values for paths or environment variables, no direct environment reads outside the config module.
- **Strict type checking** on all code, with contracts as typed models.
- **Secret scanner** as a pre-commit hook, and ignore files configured before any export or push.
- **Import rules:** components may import contracts and shared wrappers, not each other.
- **Header checker:** a small script that fails if a file lacks the required header fields.
- **`make verify`:** one command that chains lint, types, secret scan, header check, all self-tests, and the adversarial tests, and prints a clear pass or fail.

Test the guardrails by adding a deliberately bad file (a hard-coded key, a bare `except`, a missing header) and confirming `make verify` fails.

Write lint error messages that name the exact thing to use instead (for example, "read settings through the config accessor"), so the agent can correct itself from the error alone. Prove each new rule fails on a real past mistake, not only a synthetic example.

---

## 5. The build loop (repeat per component)

1. **Snapshot** the project folder (or create a branch).
2. **Write the tests first.** From the component card, have a chat model (ideally a different one from the builder) write the self-test and adversarial cases. These are read-only for the builder.
3. **Open a fresh agent session.** Paste: shared preamble, only the contracts the component touches, the component prompt, and the tests. Nothing else.
4. **The builder loops until `make verify` passes,** then pastes the output. The report is a claim, and the pasted output is the evidence.
5. **Run it yourself** (or via a verifier agent, Section 8). Then run adversarial cases and inspect the files the component wrote.
6. **Run it on real data** as early as possible, starting with a dry run (no external calls) and then a live run.
7. **If something is wrong, send a scoped fix prompt** ("edit ONLY these files"). If the agent fails twice, stop. Write down the assumption both attempts shared and test it directly before a third attempt, then bring the trace lines, the error, and that assumption to a chat.
8. **Convert the failure into a permanent check** and log it in the failure table (Section 9).
9. **Snapshot again and update the state log.**

Order of work: foundation, guardrails, golden component, clients and shared wrappers, data components, trust layer, API, UI (against fixtures in parallel), evaluation, packaging.

### The golden component

The first component is the template for everything after it. Choose a simple but representative one, and review it by hand. Its structure, naming, error style, header, and test layout are what later agents will copy. Refer to it explicitly in later prompts: "follow the structure of component C1."

### Alignment check for heavy components

Before a HEAVY component is built, have the agent restate in its own words the goal, input, output, and invariants, and correct any mismatch. It costs a few lines and catches a misunderstanding before a full build session is spent on it.

### Fixing a bug in an existing component

1. **Reproduce first,** with a failing test or script on the same surface where the bug appeared. Do not guess.
2. **Narrow the cause by elimination.** List candidate hypotheses and rule them out with runtime evidence (logs, trace lines, instrumentation), cutting the largest part of the problem space each pass.
3. **Ship the smallest change the evidence justifies.** A fix that "might help" is a hypothesis, not a fix. When evidence refutes a hypothesis, revert what it motivated.
4. **Verify on the same surface.** The original repro now passes. "Inconclusive" or a different surface is not a pass.
5. **Keep the failing repro and the fix as separate commits,** and paste the failing-then-passing output verbatim as the evidence.

---

## 6. Scale rigor by risk

Not every component deserves the same effort.

| Tier | Applies to | Required checks |
| --- | --- | --- |
| Full rigor | Data contracts, trust and verification layer, anything feeding a public claim | `make verify`, tests written by a different model, adversarial tests kept permanently, held-out cases, manual inspection of output |
| Standard | Data components, API | `make verify`, self-test with failure cases, one adversarial script |
| Light | UI, glue, scripts | Lint, types, mock-mode smoke test |

Write the tier on each component card.

### Token cost: what is cheap and what is not

Deterministic checks (linter, types, secret scan, header check, tests, and adversarial tests run through `make verify`) cost almost no model tokens, so run them on every component. Model-driven checks cost real tokens: verifier agents, multi-reviewer reviews, parallel competing attempts, strong-model test writing, and long prompt prose repeated every session. Spend those only where a miss is most costly.

| Where | Spend |
| --- | --- |
| Every component | `make verify`, tests written first, the paste-the-output rule |
| Contracts and trust layer | One verifier from a different model; a finding counts only with a command and its output |
| Once per project | A hand-built `make verify` and a small feature map, reused by every later component |
| Skip in a short build | Parallel competing attempts, multi-model review panels, long principle indexes, elaborate playbooks |

The savings come from avoiding rework: a late failure costs another build session plus debugging, and a silent bug found at demo time costs more. Returns drop off quickly, because the first checks catch most failures and each extra layer catches fewer. Keep the shared preamble near ten lines and delete any rule an enforced check already covers. Log tokens and fix loops per component, and compare a component built with the harness against one built without it (Section 8) before assuming an extra layer pays off.

---

## 7. Templates

### A. Intake questions (answer before anything is built)

- What is the deadline, and is the exact cutoff confirmed?
- What are the hard requirements and judging criteria (technology, prizes, deliverables)?
- What does the end user do, and what single number would prove value?
- What data exists today, what are its terms, and what is the ground truth?
- What is the token and model budget? What can I do myself?
- What can fail the project outright (access, accounts, endpoints, keys)?
- Where must things run, and what exact wording is true about that?

### B. Blueprint outline

1. Summary and non-goals. 2. Problem gap and solution statement. 3. Requirements mapping (each requirement, how it is met, how it is verified). 4. Scope with tags. 5. Data strategy, sources, split into prediction input and withheld truth. 6. End-to-end pipeline walkthrough on one concrete example. 7. Trust layer (what is verified, how, what is never shown). 8. Interface contract and feature map. 9. Evaluation plan (baseline, ground truth, metrics, manual review). 10. Guardrails list. 11. Day-1 tests with a fallback for each. 12. Risks and mitigations. 13. Instructions for any LLM that reads this file. 14. State log. 15. Decisions made and open questions.

### C. Data contract template

For each shape, list: name, producer, consumer, file location, fields with types, controlled values, and the invariant that must always hold (for example, "only prediction-split passages may appear in a pack"). Implement each shape as a typed model. Then create one fixture per shape whose text fields start with `FIXTURE:` so they can never be mistaken for real data. Every fixture must validate against its model.

### D. Component card

```
ID and name:
Tier: HEAVY / MEDIUM / LIGHT / YOU   (model effort)
Rigor: FULL / STANDARD / LIGHT       (verification effort)
What it is: (one sentence)
Connects to blueprint: (sections)
Input: (files or function arguments, shapes)
Output: (files or return values, shapes)
Hands off to: (next component)
Invariants: (the rules that must never break)
Tests: (self-test cases including failures, adversarial cases)
Fail check: (the one command that tells you if it works)
Agent prompt: (see F)
```

### E. Shared preamble (kept short on purpose)

Paste at the top of every agent prompt. Rules enforced by tooling are listed separately so you know what the agent cannot get away with.

```
You are building ONE component of a modular system.

SCOPE: Create only the files listed. Do not modify other files. Use only listed
dependencies. Do not invent facts about external services; if a fact is missing,
STOP and ask. Do not edit the provided tests.
Follow the structure of the golden component <C1>.

QUALITY: Fix root causes. Do not add workarounds. Do not write comments that
justify shortcuts.

DONE MEANS: `make verify` passes. Paste its output.

REPORTING (max 15 lines): files created, assumptions, anything not done,
and any VERIFY items.
```

**Enforced by tooling (do not rely on the agent obeying prose):** no hard-coded secrets (secret scanner), no swallowed errors or bare `except` (lint), no default paths or environment reads outside the config module (lint), file headers present (header checker), typed errors naming component and step (type checks and tests), no cross-component imports (import rules).

### F. Agent prompt template

```
[Preamble]
TASK: Build component <ID> in <paths>. Dependencies: <list>.
CONTEXT: <what it connects to, input and output shapes>
Implement:
- <function signature, what it takes, what it returns, steps>
HARD RULES: <the invariants this component must never break>
TESTS: <provided, read-only; list the cases, including failures>
```

Always include failure cases: invalid input, empty input, and the one rule that would hurt most if broken.

### G. Verification pack

- **Tests (written first):** self-test cases and adversarial cases, written from the component card by a chat model.
- **Adversarial tests (permanent):** list the five rules that would hurt most if broken, then write tests that break each one on purpose. Keep them in `tests/adversarial/` and run them on every `make verify`. Examples: empty or one-word quotes, a changed word, a quote from the wrong passage, a withheld-split passage in a pack, special characters in a search, identical requests giving identical ids, a tiny budget. Property-based testing (for example Hypothesis in Python) is a good fit for these.
- **Held-out cases:** a few cases the builder never sees, to catch special-casing of the visible tests.
- **Inspection commands:** print counts, ids, and samples; compare against the source by eye.
- **Live-run glue script:** one file that wires the real components together with a dry-run mode (no external calls) and a `--call` mode. When something fails, the trace line names the component.
- **Fix prompt:** scoped ("edit ONLY these files"), numbered changes, new test cases, existing tests must still pass.

**Rules for every check:** prove it against the real artifact rather than a proxy. Prove each new check fails on a real past mistake before trusting it. Paste failing-then-passing output verbatim as the evidence. Script the comparison so it can be rerun rather than looked at once.

### H. Failure localization map

| Symptom | Look at | First check |
| --- | --- | --- |
| (what the user sees) | (component) | (log line, saved file, or command) |

Build this table while building; every component adds at least one row.

### I. Handoff file (update after each milestone)

1. How to work with me (platform, commands, token limits, preferences). 2. Component status table. 3. Data facts and decisions. 4. Latest measured results with run ids. 5. Open issues and queued fixes. 6. Rules that must not be broken. 7. What is unconfirmed. 8. Next actions in order. Mark the newest section and state that higher-numbered sections win.

### J. Claims audit (before any text is published)

List each claim, its evidence (run id, log, saved file), and its label: MEASURED, EXPECTED (not measured), or NOT CLAIMED. Anything that cannot be traced to a file does not go in the README, slides, or video.

For any measured number, also record the run count, the spread, what limits it, and what else it could be measuring (errors, skipped or cached work, code that never ran, noise). Decide before the run what result would change your decision.

### K. Feature map (for the interface)

A one-page "site map" of every feature, described from the user's point of view: screen, element name, what it does, which API call it triggers. It gives you and the agents shared vocabulary, so "the panel on the left" is never ambiguous. Use it in UI prompts and in mock-mode smoke tests.

Treat `make verify` and the feature map as a small verification harness. Give it a read-only doctor check that answers "is this instance worth driving?" (process up, right build, right port, valid credentials), capture evidence that survives cleanup, and run it once end to end (launch, drive one mapped feature, capture evidence, clean up) before relying on it. A harness that was never executed is a draft.

---

## 8. Verifier agents (optional, for high-risk components)

A verifier is a separate fresh session with its own small harness.

- **It receives:** the contract, the component card, the tests, and a verifier instruction (run `make verify`, run adversarial tests, inspect output files, try to break the invariants, report pass or fail with evidence).
- **It does not receive:** the builder's report, so it cannot be swayed by "done."
- **It is read-only on the component code** and may write only to a tests folder or a report. It never fixes things; fixes go back through your scoped fix prompt.
- **Ideally it is a different model** from the builder, since models share blind spots.
- Let the deterministic harness do the heavy lifting. Use the verifier agent for what scripts cannot do: inventing new adversarial cases and judging whether output looks right.

Given token limits, use verifier agents on the trust layer and run `make verify` yourself for everything else.

A verifier finding only counts if it comes with the exact command and the output that shows the failure, and you can rerun it. Opinions, style comments, and risks that need a future change to matter are dropped. "No findings" is a valid result.

### Experiment: does the harness help a weaker builder?

If you have time, test it on one component:

1. Build it with a weaker model plus the full harness, and verify with a stronger model.
2. Repeat with the weaker model and no harness. Optionally repeat with the stronger model and no harness as a reference.
3. Calibrate the verifier by planting known bugs and checking that it catches them.
4. Compare passes, loops needed, tokens spent, and held-out case results. Run each condition a few times, since single runs are noisy.

The gap between harness and no-harness for the same model is the harness's contribution. Keep the tests read-only for the builder so a pass is not gaming. A harness can make a weak model's output safer and more checkable, but it will not supply design judgment, so a failure on a design-heavy component may be a ceiling no harness raises.

---

## 9. Lessons: failures, root causes, and permanent checks

| Example failure from a past build | Root cause | Permanent check |
| --- | --- | --- |
| A verifier accepted empty and one-word quotes (an empty string is a substring of anything) | The builder's own tests missed the case | Adversarial and property-based tests for empty and minimal inputs, kept in `tests/adversarial/` |
| The panel said "insufficient" while the schematic said "mixed" | Two components each derived the same field | The code owns derived fields; a test that asserts consistency between the two outputs |
| Silent fallbacks to a default folder in two components, hidden by a placeholder config | Fallback logic and a permissive test setup | Lint rule banning default paths and environment reads; paths resolved through a single function |
| A config that required every variable broke components that needed only one | One large config accessor | Small, specific accessors; a test that each component runs with only its own settings |
| The live model ignored the schema | Schema was described but not shown | Prompt shows the exact schema and an example; schema validation rejects bad output; code owns fields the model should not write |
| Giving all documents one case id made the retrieval experiment meaningless | A flaw in the data design | Contract invariant: separate case ids for the case, comparison, and guidance; fixture and validation test for it |
| Unstyled UI from asset paths | Relative asset paths | Mock-mode smoke test that loads the page and checks that assets resolve; absolute paths and static mounts |
| Secrets appeared in a shared export (a renamed `.env.off` was included) | No pre-export scan | Pre-commit secret scanner; ignore files set before any export; rotate exposed keys |
| Output claims drifted from evidence in draft text | No audit step | The claims audit (Template J) before publishing |

Add a row here every time something breaks in your build. Place each permanent check at the highest level that works (Section 1), and confirm it fails on the original mistake.

---

## 10. Comment and header policy

Some teams that ship agent-written code at high volume ban nearly all comments because agents use them to justify shortcuts, they go stale, and nothing enforces them. This framework keeps a narrower set because you need to understand every hand-off.

- **Required and machine-checked:** the file header and IN/OUT/FAILS-WITH docstrings. A script fails the build if they are missing, and the "if it breaks check" line is generated from or validated against the failure map so it cannot go stale.
- **Allowed:** comments that explain *why* something non-obvious exists (a business rule, an external API quirk, a hard constraint).
- **Discouraged and lint-flagged where possible:** comments that explain *what* code does or that justify a workaround. Fix the root cause or rename things instead.

---

## 11. Kickoff prompt (paste into any strong chat model, with this file attached)

```
You are my build-process architect. I will give you a project description.
Use the attached "Modular Build Framework" exactly.

Step 1: Ask me the intake questions (Template A) in one numbered list. Wait.
Step 2: Write the blueprint following Template B, with scope tags and VERIFY marks.
        Do not claim anything about external services you have not verified.
Step 3: Write the build guide: data contracts with fixture specs, the relay
        table, component cards with tier and rigor level, the guardrails list,
        the shared preamble (short, with the enforced-by-tooling list), one agent
        prompt per component, and a failure localization map. Every component
        needs tests with failure cases and the single command that checks it.
        Identify the golden component.
Step 4: Stop. Do NOT write application code until I approve the contracts and
        component cards.
Step 5: Write the guardrails (linter config, type config, pre-commit, header
        checker, make verify) and confirm a deliberately bad file fails.
Step 6: For each component, write the tests BEFORE the build prompt is used,
        including 5 adversarial cases for the rules that would hurt most if
        broken. After a failure, write a scoped fix prompt and name the
        permanent check that would have caught it.
Step 7: After each milestone, update the handoff file (Template I).

Rules: be honest about what is unverified; never invent numbers; prefer the
simplest implementation; keep every component independently testable; fail
loudly; prefer enforcing a rule in code over writing it in prose.

Project description: <paste here>
```
