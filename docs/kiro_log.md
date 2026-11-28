\# Kiro Setup \& Build Log: Remember



> Measured record of Kiro features, setup proofs, credit usage, and failures



\## Setup Proof (Before building components)



| Kiro Feature | Setup \& Proof Result |

|---|---|

| \*\*Guardrails (`C0`)\*\* | `python scripts/verify.py` passed on the empty skeleton and failed on a deliberately bad file. Pre-commit (`gitleaks`, `ruff`, `check\_headers.py`) installed and passed (`Detect hardcoded secrets` passed; `ruff` and `check\_headers` skipped with no app files yet). |

| \*\*Steering\*\* | Workspace steering loaded after trusting the folder (exiting Restricted Mode). |

| \*\*Powers\*\* | Installed all 4 custom powers (`modular-build`, `remember-harness`, `remember-ui`, `remember-eval`). Caught and fixed two manifest issues: added `$schema` + object `author` in `plugin.json`, and renamed skill folders from `snake\_case` to `kebab-case`. Day-one test: `remember-ui` activated on `chip` and loaded `chip-row` (0.08 credits, 16s). |

| \*\*Custom Agents\*\* | Configured `builder`, `test-writer`, and `verifier` in `.kiro/agents/` (omitted `model:` line to select models manually per task). Fixed YAML escaping/indentation so all 3 loaded cleanly. \*\*Permission proof (`builder`):\*\* refused `fs\_write` to `backend/tests/test\_dummy.py` (0.09 credits, 28s) and refused `fs\_read`/`shell` on `evals/heldout/scenarios.json` and `.env`. |

| \*\*Hooks\*\* | Configured H1 (`PostFileSave` `--fast`), H2 (`Stop` full), H3 (`PostTaskExec`), and H4 (`PostFileSave` `--eval-dev`, disabled until C18). \*\*Proof:\*\* agent created and cleaned up `tmp\_hook\_test.py`; H2 fired automatically on agent stop and `verify.py` passed secrets + headers. |

| \*\*MCP / Web\*\* | Evaluated and not used (shell scripts sufficient; Web does not run hook triggers). |



\## Component Build Log



| Component | Model(s) | Credits | Loops | Outcome \& Notes |

|---|---|---|---|---|

| C1 Contracts \& Fixtures | — | — | — | Next |

