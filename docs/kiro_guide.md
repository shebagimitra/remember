# Kiro Guide: From the Ground Up

> A plain-language guide to Kiro's features. It is independent of any particular project; examples use a made-up app where friends leave each other messages that get revealed later, just to keep things concrete.
>
> **Sources:** official Kiro docs (kiro.dev/docs) and related articles, read in November 2026. Kiro changes fast, so where I couldn't confirm something it is marked **(verify)**. A checklist of those items is at the end.
>
> Last updated: November 22, 2026.

---

## 1. What is Kiro, in one picture

Think of Kiro as an **AI developer you've just hired**. Like any new hire, they need answers to a few questions. Each Kiro feature answers one of them:

| Feature | The question it answers | Analogy |
|---|---|---|
| **Specs** | What exactly are we building, and in what order? | The project brief and plan |
| **Steering** | What should you always know about this project? | The onboarding handbook |
| **Hooks** | What should happen automatically when X occurs? | Standing orders |
| **Custom agents** | Which specialist does this job, with which tools and permissions? | Role-specific team members |
| **MCP** | How do you reach tools outside the editor? | Plugging in outside systems |
| **Skills** | How do you do this specific task well? | A how-to card the person opens when needed |
| **Powers** | Can I install tools plus instructions as one package? | An app store for capabilities |
| **Property-based testing** | Does the code obey the rules we wrote down? | A stress-tester for your rules |

The overall idea: most AI coding tools are about *generating code in a session*. Kiro is about **process**: requirements captured in specs, automation in hooks, memory in steering, and verification through testing.

---

## 2. Where you can use Kiro (the "surfaces")

Kiro comes in several forms. They share the same configuration folder (`.kiro/`, explained in section 3), but differ in what they can do.

| Surface | What it is | Good for |
|---|---|---|
| **IDE** | The full desktop editor with a visual interface | Core building, the visual spec flow, and property-based testing (currently IDE-only) |
| **CLI** | Kiro in the terminal | Scripting, automation, custom agents |
| **Web** | Kiro in the browser, connected to your repositories | Working from anywhere; runs specs and agents, but doesn't run hook triggers |
| **Mobile** | Kiro on your phone | Light use; built-in agents only |
| **Crew** | An open-source workspace for managing long-running, background agents | Work that continues beyond one chat session |

### Feature support by surface (from the docs)

| Capability | IDE | CLI | Web | Mobile |
|---|---|---|---|---|
| Feature specs, bugfix specs, quick spec | Yes | Yes | Yes | Yes |
| Parallel task execution | Yes | Yes | Yes | Yes |
| Analyze Requirements | Yes | Yes | No | No |
| Correctness (property-based testing) | Yes | No | No | No |

### What is Kiro Crew?

Crew is an **open-source workspace that lets you hand tasks to coordinated agents that work in the background**. It runs on top of the Kiro CLI and **reads your existing `.kiro` configuration**, so your steering, skills, and custom agents carry over. Features listed in the Crew docs:

- **Subagents:** spawn parallel background agents to research or prototype; results flow back.
- **Scheduling:** recurring jobs, reactive monitoring, external triggers.
- **Task Runner:** give it a spec and walk away; it plans, executes, validates, retries, and checkpoints. *(verify how it consumes a Kiro spec)*
- **Workflows:** orchestrate many agents with fan-out, pipelines, and judge-and-verify stages via a Python script.
- **Browser:** the agent drives a real browser while you watch live, and you can take over for a sign-in.
- **Memory** and **Knowledge:** automatic memory from conversations, and a library of documents you feed the agent.
- **Artifacts:** persistent outputs with version history and one-click deploy to your own AWS account.
- **Agent backends:** choose the engine that runs sessions (Kiro CLI, Claude Code, and others).
- **Multi-instance, Snapshot & restore, Computer Use:** manage several Crew instances, back up everything, drive desktop apps.

**Caveats:** sources report Crew uses tokens noticeably faster than the CLI alone, and it needs extra setup. Test it on one small task before depending on it.

### Which surface when? (a sensible hybrid)

- **IDE** for the main build: specs, steering, and property-based testing.
- **Crew** for what the IDE can't do: background workflows, scheduled runs, browser-driven checks.

Parallelism inside a spec is built into every surface (section 4.5), so Crew isn't needed just to run tasks in parallel. Crew's real edge is **continuity and orchestration**.

---

## 3. The `.kiro/` directory: where everything lives

When you use Kiro, your configuration lives in a folder called `.kiro/` at the root of your project. It is committed with your code, so teammates (or judges) can see exactly how you set Kiro up.

```
your-project/
└── .kiro/
    ├── steering/          project-wide handbook (product.md, tech.md, structure.md, ...)
    ├── specs/             one subfolder per feature
    │   └── eligibility-filter/
    │       ├── requirements.md
    │       ├── design.md
    │       └── tasks.md
    ├── hooks/             automations, one JSON file per hook
    ├── agents/            custom agents (JSON or markdown files)
    ├── skills/            skills, each in its own folder with a SKILL.md
    └── settings/
        └── mcp.json       MCP server connections for this project
```

| Folder | What goes in it | Scope |
|---|---|---|
| `steering/` | Standing rules and context | Whole project |
| `specs/` | Plans for individual features | One folder per feature |
| `hooks/` | "When X happens, do Y" automations | Project-wide |
| `agents/` | Specialist agent definitions | Project-wide, used when selected |
| `skills/` | On-demand how-to instructions | Loaded only when relevant |
| `settings/mcp.json` | Connections to external tools | Project-wide |

**Also worth knowing:**
- There is a **global** location too, in your home folder (`~/.kiro/`), for things you want in *every* project. Project settings and global settings can both exist.
- **Powers** are installed through the Powers panel, so they may not live in your project's `.kiro/` folder. *(verify where installed powers are stored)*
- The docs also describe a **permissions** system (section 11); where its files live was not verified. *(verify)*
- `AGENTS.md`, a separate plain-markdown instruction file, can sit at the project root (section 5.4).

> **Hackathon note:** if you submit to a hackathon that checks for Kiro usage, the `.kiro/` folder is your visible proof. Never add it to `.gitignore`, or you risk losing that evidence (Kiroween 2026 says it can disqualify a submission).

---

## 4. Specs: plan before you code

### 4.1 What a spec is

A **spec** (specification) turns a vague idea into three markdown files. Per the docs: a requirements document (what to build), a design document (how it's built technically), and a task list (the steps). They live in `.kiro/specs/<feature-name>/`.

| File | Answers | Example |
|---|---|---|
| `requirements.md` | *What* must it do? | "A recipient only ever sees messages written for them." |
| `design.md` | *How* will we build it? | "A function takes the recipient and date and returns a shortlist, using a database query plus an unlock check." |
| `tasks.md` | *In what steps?* | "1. Create the messages table. 2. Write the shortlist function. 3. Add tests." |

You make **one spec per feature**, not one per project.

### 4.2 Requirements and EARS notation

Requirements are written as **user stories with acceptance criteria**. Kiro uses a structured style called **EARS** (Easy Approach to Requirements Syntax), which follows the pattern:

> **WHEN** *[something happens]* **THE SYSTEM SHALL** *[do this]*

Example:

> WHEN a recipient asks to open a message, THE SYSTEM SHALL only consider messages addressed to that recipient.

This structure matters because each line becomes something you can *test*, which is also how Kiro connects specs to property-based testing (section 10).

### 4.3 Two ways to start a feature spec

- **Requirements-First:** you describe the behavior, Kiro derives the design. Good for product-led work.
- **Design-First:** you start from a technical design or constraints, then derive requirements. Good when you have strict technical constraints or an existing design.

### 4.4 Other spec modes

- **Quick Spec:** generates requirements, design, and tasks in one pass **with no approval gates**. Faster, but you skip the review checkpoints.
- **Bugfix Specs:** for diagnosing and fixing bugs. Produces a `bugfix.md` (current, expected, and unchanged behavior) instead of requirements, then design and tasks.
- **Analyze Requirements:** checks your requirements for inconsistencies, ambiguities, and gaps *before* design (IDE and CLI only).
- **Markdown Review (IDE):** a floating Review button lets you comment on exact passages and send all comments to Kiro at once.
- **Plan mode:** exists in the docs navigation; not studied here. *(verify)*

**Spec vs "vibe" coding:** "vibe" mode is conversational with no saved documents. Specs leave an audit trail you can review, edit, and re-use. Using both and noticing the difference is useful.

**Living documents:** if requirements change, edit `requirements.md` and ask Kiro to refine the design and tasks to match.

### 4.5 Parallel task execution (waves)

When you run all tasks in a spec, Kiro builds a **dependency graph** from `tasks.md` (which tasks need which others) and groups independent tasks into **waves**:

- **Wave 1:** all tasks with no dependencies. Run at the same time.
- **Wave 2:** tasks whose dependencies finished in Wave 1. Run at the same time.
- And so on. Waves run one after another; tasks *within* a wave run together.

Example: "Create database table" must come first. "Write the unlock check" and "Write the sender-allowed check" don't depend on each other, so they run in parallel in Wave 2.

**Is the grouping deterministic?** The docs don't say whether this is a fixed algorithm or model judgment. Treat it as **best effort**: read `tasks.md` before running. If two tasks edit the same file but land in the same wave, reorder or merge them. *(verify)*

---

## 5. Steering: the project handbook

### 5.1 What steering is

Without steering, you would re-explain your project in every chat. **Steering** is a set of markdown files in `.kiro/steering/` that Kiro reads automatically. They hold knowledge that stays true across the whole project.

- **Workspace steering** lives in the project's `.kiro/steering/`.
- **Global steering** lives in your home folder and applies to all projects.

### 5.2 The three foundation files

Kiro can generate these for you:

| File | Holds | Example content |
|---|---|---|
| `product.md` | What the app is, who it's for, goals, tone | "A private app where friends leave each other messages. The friend's own words are never rewritten." |
| `tech.md` | The tools and technical rules | "TypeScript, SQLite, all model calls return structured JSON." |
| `structure.md` | How files are organized and named | "Matching logic lives in `src/matching/`." |

### 5.3 Inclusion modes: *when* a steering file loads

| Mode | Meaning | Example use |
|---|---|---|
| `always` | Loaded in every interaction | The core tone rules |
| `fileMatch` | Loaded only when working on files that match a pattern | Database rules when editing `*.sql` |
| `manual` | Loaded only when you reference it (e.g. `#file-name`) | A rarely needed checklist |

*(Mode names are from the steering docs as I read them; verify exact spelling before use.)*

### 5.4 AGENTS.md

`AGENTS.md` is an open convention: a **plain markdown file** that coding tools read for project instructions. In Kiro it is picked up from the workspace root or the global steering folder and is **always included** (no inclusion modes). No required format; people usually write short sections: what the project is, how to build and test (exact commands), code style, do's and don'ts.

Use steering for Kiro-specific content, and `AGENTS.md` only if you want instructions shared with other tools. Avoid duplicating the same content in both.

### 5.5 Steering vs specs (the confusion everyone has)

| | Steering | Specs |
|---|---|---|
| Question | "What's always true here?" | "What are we building *now*?" |
| Scope | The whole project | One feature |
| Lifespan | Long-lived | One per feature, then it's history |
| Example | `tech.md`: "We use SQLite." | `design.md`: "The shortlist function takes X and returns Y." |

**`tech.md` vs `design.md`:** `tech.md` is the standing rule about *tools* ("we build with these"). `design.md` is the blueprint for *one feature* ("here's how this piece works"). Likewise `product.md` describes the whole product, while `requirements.md` lists what *one feature* must do.

---

## 6. Hooks: automation on events

A **hook** runs something automatically when an event happens. Per the docs, hooks run shell commands or agent prompts on events such as the agent modifying a file, calling a tool, or finishing a task. They are JSON files in `.kiro/hooks/`.

### 6.1 Triggers (when it fires)

Documented examples include: session start, before a tool is used, after a tool is used, prompt submitted, agent stopped, file created/saved/deleted, and before/after a spec task. The exact trigger names vary by version. *(verify the file-save trigger's exact name on the hooks page)*

### 6.2 Actions (what it does)

- **`command`:** run a shell command (a linter, a test run, a script).
- **`agent`:** send a prompt to the AI (e.g. "check this file against the design").

### 6.3 Example use case

You keep a script that runs 10 test scenarios against an AI feature and prints how many pass.

1. You ask Kiro: "Improve handling of mixed-feelings messages."
2. Kiro edits the matching code.
3. A hook watching that folder fires and runs your test script.
4. The result appears: "9 of 10 pass; scenario 6 now fails."
5. Kiro sees the failure and fixes it before you look.

Without the hook you'd have to remember to rerun it. A hook definition has these verified fields (from the agent config docs): `name`, `trigger`, an optional `matcher` (which tools or files it applies to), and an `action`:

```json
{
  "name": "Rerun scenario test",
  "trigger": "PostToolUse",
  "matcher": "^(fs_write|str_replace)$",
  "action": { "type": "command", "command": "npm run eval" }
}
```

*(This example fires after any file-writing tool; a stricter file-path match may use a different trigger. Confirm the standalone `.kiro/hooks/*.json` file layout in the hooks docs.)*

### 6.4 Gotchas

- **File triggers fire only on changes the *agent* makes**, not your manual edits.
- **Surface support differs:** hooks run in the IDE and CLI. Web can store hook configs but doesn't run them. Crew has its own hook system, and some events are documented as stored but not yet firing.

---

## 7. Custom agents: specialists

A **custom agent** is a configuration file that defines a specialist: what it knows, which tools it can use, and what it's allowed to do. Place it in `.kiro/agents/` as JSON or as markdown (front matter holds the settings; the body is the instructions).

### 7.1 Example (markdown format)

`.kiro/agents/safety-reviewer.md`:

```markdown
---
name: safety-reviewer
description: Reviews code for safe handling of sensitive user messages
model: claude-sonnet-4.6
tools: ["read"]
resources:
  - file://.kiro/steering/safety-rules.md
permissions:
  rules:
    - capability: shell
      match: ["rm -rf *"]
      effect: deny
---

You are a careful reviewer. You never edit files. You check whether any
code path could show a message to someone it wasn't written for.
```

### 7.2 Key fields

| Field | Meaning |
|---|---|
| `name`, `description` | Identification |
| `prompt` (or the markdown body) | The agent's instructions; can point to a file with `file://` |
| `model` | Which model it uses |
| `tools` | Which tools it can see: `read`, `write`, `shell`, `web`, `@mcp`, `@builtin`, `*`, or a specific MCP server like `@git` |
| `permissions` | What those tools are allowed to do (section 11) |
| `resources` | Files, skills, or knowledge bases loaded for the agent |
| `mcpServers`, `includeMcpJson` | Which MCP connections it can use |
| `includePowers` | Whether to include IDE-installed powers |
| `hooks` | Agent-specific hooks (CLI) |
| `welcomeMessage` | A greeting when you switch to it |

### 7.3 Giving each agent its own "mini-handbook"

Use the `resources` field to point at specific files. A "ui-builder" agent loads design rules; a "safety-reviewer" loads safety rules.

**Catch:** by default, custom agents *also* inherit the default steering files, skills, and `AGENTS.md`. A setting (`chat.disableInheritingDefaultResources`) can turn that off. To make a file exclusive to one agent, don't mark it `always` in `steering/`; use manual inclusion or store it elsewhere and reference it only in that agent's `resources`. Resource loading is capped (about **32 files and 100,000 characters** per agent), so keep these files small.

### 7.4 Sub-agents

A custom agent can be **invoked as a sub-agent** so a main agent delegates a task and gets the result back, possibly in parallel. A sub-agent is also checked against the parent session's permissions, and the stricter result wins.

### 7.5 Where agents work

Selectable as the main agent in the IDE and CLI. Web can only invoke them as sub-agents.

---

## 8. MCP: connecting Kiro to the outside world

### 8.1 What MCP is

**MCP (Model Context Protocol)** is an open standard that lets Kiro talk to external **servers**. A server here is not a website or an API itself; it is a **small program that exposes tools the agent can call**, such as `run_eval` or `search_docs`. It often *wraps* an API, but it can wrap anything: a database, a script, a browser.

- **Local servers:** Kiro launches them on your machine.
- **Remote servers:** Kiro connects to a URL (sometimes with sign-in via OAuth).

### 8.2 Configuration

Servers are declared in `.kiro/settings/mcp.json` (project) or `~/.kiro/settings/mcp.json` (global). Common settings: `command` and `args` for local servers, `url` for remote ones, `env` for secrets (using `${VAR}` placeholders so secrets stay out of the file), and timeouts.

```json
{
  "mcpServers": {
    "fetch": { "command": "fetch3.1", "args": [] }
  }
}
```

### 8.3 MCP serves Kiro while *you build*, not your app's users

This is the most common confusion. Your app calls whatever services it needs directly. MCP gives the **Kiro agent** extra abilities *during development*.

**Example, "wrapping a database":** your app uses its own SQLite database, which your app's code creates and uses. That's separate from MCP. An MCP server wrapping that database simply gives the agent a tool such as `query_messages`. Without it, you'd open a database viewer, copy rows, and paste them into the chat. With it, the agent looks up the rows itself. If you do this, point it at read-only demo data.

### 8.4 Use it only when it helps

Connecting many servers for the sake of it adds noise. The goal is the right context and capabilities for the task. A small server you write yourself (e.g. exposing a test suite and sample data to the agent) is often more meaningful than a generic third-party one.

---

## 9. Skills and Powers

### 9.1 Skills: on-demand how-to instructions

A **skill** is a folder with a `SKILL.md` file that teaches the agent how to do one kind of task. It begins with front matter:

```markdown
---
name: sealed-note-component
description: How to build the sealed-note UI component. Use when creating or editing note cards.
---

# Sealed note component
Step 1: ...
```

**Key difference from steering:** steering is ongoing context. A skill is **loaded on demand**: only its name and description are read at startup, and the full content is loaded when the agent decides the task calls for it. That keeps context lean, so write specific descriptions. Skills may also include `scripts/` (executable helpers) and `references/` (supporting documents). They live in `.kiro/skills/` and are attached to agents via `skill://` entries in `resources`.

### 9.2 Powers: installable bundles

A **power** packages tools and instructions so Kiro can add a capability **only when you need it**. Powers load when your conversation mentions their trigger keywords, then deactivate when you move on, which avoids overloading the agent's context.

**Current format (Agent Plugins spec):** a power is a folder containing:

```
my-power/
├── plugin.json        required manifest: name, version, description, author, keywords
├── mcp.json           optional: MCP server connections
└── skills/            optional: skills, each with a SKILL.md
    └── setup/
        └── SKILL.md
```

- **Plugin** = the packaging format (`plugin.json` and its folder). A power *is* a plugin.
- **Skills** = the task-specific instruction packages inside it.
- **`keywords`** in `plugin.json` decide when it activates. Example: a "database" power with keywords `["database","postgres"]` activates when you say "Let's set up the database."

**Legacy format:** older powers used a `POWER.md` file plus steering files. They still work, but new powers should use the plugin format. A "Power Builder" helper can convert them.

**What happens on activation:** the power's MCP tools and skills load into context. The power provides **tools and knowledge**; the agent still does the coding.

**Installing:** through the Powers panel, either from the curated registry (examples named in the docs: Datadog, Figma, Neon, Netlify, Postman, Supabase, Stripe) or **Add Custom Power**, importing from a local folder or a public GitHub repo. To share your own, push it to a public repo.

**Example idea:** package an SDK or design system as a power. Skills like "button patterns" and "animation rules" load only when you're doing UI work.

---

## 10. Property-based testing (PBT) and evals

### 10.1 Property-based testing

**Ordinary tests** check a few hand-picked examples: "this locked birthday note isn't shown to Maya."

**Property-based testing** checks a **rule** that must *always* hold: "a locked note is **never** shown, for **any** combination of notes, dates, and recipients." The tool invents hundreds or thousands of random cases trying to break the rule.

In Kiro, PBT is tied to specs: Kiro extracts testable properties from your EARS requirements and writes the tests (commonly with Hypothesis for Python or fast-check for TypeScript).

- **Where:** currently the IDE only (the "Correctness" feature).
- **Optional** by default.
- **Good for:** rules with clear "always/never" invariants (permissions, unlock rules, data validation).
- **Caveats:** weak or wrong properties can pass while behavior is still wrong; requirements depending on external or non-deterministic services (like an AI model) may need mocking or example-based tests.

### 10.2 Evals (a general concept, not a Kiro feature)

For AI features whose answers vary or have several acceptable results, use an **eval**: a fixed list of situations, each with what counts as acceptable, run through your feature and scored.

| Situation | Acceptable | Chosen | Result |
|---|---|---|---|
| "I froze halfway" | Reassurance note | Reassurance note | Pass |
| "It went fine, nobody cared" | Recognition note | Celebration note | Fail |

**Rule of thumb:** PBT for deterministic rules; evals for AI judgment calls. Hooks can rerun an eval automatically whenever the relevant code changes.

---

## 11. Permissions

Agents can only do what they're permitted to. A permission rule has:

| Field | Meaning |
|---|---|
| `capability` | What's controlled: `fs_read`, `fs_write`, `shell`, `web_fetch`, `web_search`, `mcp`, `subagent`, `skill`, `power`, and others |
| `match` | Patterns scoping the rule (file paths, command prefixes, tool names) |
| `effect` | `allow` (proceed silently), `ask` (prompt you), or `deny` (always block) |

**Deny overrides:** a `deny` anywhere wins over any `allow`. Start restrictive and expand as needed. Be careful with `shell` and `write`: an agent with write access can change any file the tools can reach, including Kiro's own config.

---

## 12. How it all fits together

**The thread connecting everything is the `.kiro/` folder.** Most Kiro configuration lives there, which is why it is evidence of your process.

| Group | What's in it | Scope |
|---|---|---|
| **Project configuration** | Steering, hooks, custom agents, MCP settings, skills | Project-wide, independent of one another |
| **Per-feature planning** | Specs | One folder per feature |
| **Installable extras** | Powers (skills and/or MCP tools) | Optional, activated by keywords |
| **A testing method** | PBT | Derived from spec requirements; IDE only |

**A typical flow:**
1. Write steering once (what the project is, how it's built).
2. For each feature, create a spec: requirements, then design, then tasks.
3. Run the tasks (Kiro groups independent ones into parallel waves).
4. Hooks automatically run checks when the agent edits code.
5. Specialist agents handle specific roles, each with its own instructions and permissions.
6. MCP and powers extend what the agent can reach or know.
7. PBT verifies the rules; evals check the AI's judgment.

---

## 13. Glossary

- **Agent:** an AI that can take actions (read files, write code, run commands), not just chat.
- **Custom agent:** an agent you configure with its own instructions, tools, and permissions.
- **Dependency graph:** a map of which tasks must finish before others can start.
- **EARS:** a structured requirement style: "WHEN [event] THE SYSTEM SHALL [response]."
- **Eval:** a scored list of test scenarios for AI behavior.
- **Hook:** an automatic action triggered by an event.
- **MCP server:** a small program exposing tools the agent can call.
- **Plugin / Agent Plugins spec:** the open packaging format powers use.
- **Power:** an installable bundle of skills and/or MCP tools activated by keywords.
- **Property-based testing:** testing a rule against many randomly generated cases.
- **Skill:** an on-demand instruction package in a `SKILL.md`.
- **Spec:** requirements + design + tasks for one feature.
- **Steering:** persistent project-wide guidance files.
- **Sub-agent:** an agent called by another agent to do a delegated task.
- **Wave:** a group of independent tasks that run in parallel.

---

## 14. Things to verify before relying on them

1. Whether Kiro's dependency-graph grouping is deterministic or model-driven.
2. Exact hook trigger names (especially file save) and the standalone `.kiro/hooks/*.json` file layout.
3. Exact steering inclusion-mode names.
4. Where installed powers are stored, and where permissions files live.
5. How Crew's Task Runner consumes a Kiro spec, and Crew's stability and token cost in practice.
6. What Kiro Web offers beyond what's listed here.
7. Plan mode (listed in the docs; not studied).
8. Whether PBT is still IDE-only at the time you use it.

---

## 15. Sources

- Specs: https://kiro.dev/docs/specs/ (feature specs, quick spec, correctness pages under it)
- Custom agents: https://kiro.dev/docs/custom-agents/configuration-reference/
- Powers: https://kiro.dev/docs/powers/ and https://kiro.dev/docs/powers/create/
- Crew: https://kiro.dev/docs/crew/features/
- Steering, hooks, MCP: https://kiro.dev/docs/steering/, https://kiro.dev/docs/hooks/, https://kiro.dev/docs/mcp/
- Property-based testing: https://kiro.dev/docs/specs/correctness/ and https://kiro.dev/blog/property-based-testing/
- Guided tutorial: https://kiro.dev/docs/guides/learn-by-playing/
