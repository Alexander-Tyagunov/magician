![magician: plan, build, verify, and ship software with Claude Code](assets/banner.svg)

magician is a Claude Code plugin for the software lifecycle: research, design, planning, test-first building, verification, review and release. It adds 23 skills, 7 agents and a few command-line helpers. Two optional plugins in the same marketplace add a status band and Jira and Confluence tools ([The three plugins](#the-three-plugins)). A skill is a set of instructions Claude follows for one kind of task, and you start one with its slash command.

magician sizes each request and stops for you only as often as the size warrants ([How it asks](#how-it-asks)). It asks for your approval before it first pushes a change, opens or merges a pull request, or deploys; when CI then fails, `/land` pushes its fixes under that same approval, and Claude Code still prompts for each push outside auto mode. Local commits happen as steps of work you have already approved, such as an agreed plan or the `/setup` setup.

When a session starts, magician looks at the project and names the short guidance, called [lore](#lore), it has for the languages, frameworks and databases it finds. A guide joins the conversation the first time you mention its stack. Everything it runs, stores and sends is listed in [What runs on your machine](#what-runs-on-your-machine).

## Install

### Requirements

- Claude Code 2.1.330 or later, in the terminal, the desktop app or an IDE, for everything magician does. The manifest states this floor in `engines`: an older client either ignores it and gets a one-line notice at session start (2.1.76 to 2.1.322), or refuses the plugin. Claude chat and Cowork can install it too, with the limits in [Claude chat and Cowork](#claude-chat-and-cowork).
- bash 3.2 or later for the hooks. On Windows, run Claude Code with Git Bash installed or inside WSL.
- Python 3 for the bundled commands and the status line. The hooks don't use it.
- git. The GitHub CLI (`gh`), or `glab` for GitLab, is optional.
- Node.js 18 or later, optional, for the `/spec` design preview and the `/breakdown` plan page in your browser, where a click continues the run. Without it, they use a Claude Artifact page where the session has one, or stay in chat.

### Add the plugin

```text
/plugin marketplace add Alexander-Tyagunov/magician
/plugin install magician@magician
```

Claude Code may ask for the plugin's options during install. All of them are optional and are described in [Options](#options). Restart Claude Code if it asks.

Install Claude Code itself only from Anthropic: the native installer at `claude.ai/install.sh` (macOS, Linux, WSL) or `claude.ai/install.ps1` (Windows), Homebrew, WinGet or the package feeds listed in the Claude Code setup documentation. Fake "Claude Code installers" and third-party "Claude access" resellers have been used to spread malware and to harvest API keys; magician is a plugin for the real client and never asks you to download a client, run an installer or buy access from anyone else.

The first time you open a code project, magician shows a one-line hint suggesting `/setup`. To check that it loaded, type `/` and look for its skills, or run `/hooks` to see its hooks.

### Claude chat and Cowork

In the Claude desktop or web app, you can add magician for Claude chat and Cowork as well:

- Claude chat uses the skills only. It runs no hooks or agents and has none of the bundled commands, so `/knowledge-graph` and `/remember` tell you they need Claude Code or Cowork, `/status-bar` that it needs Claude Code, and `/jira` and `/confluence` suggest a connector. Other skills skip the steps that use a command.
- Cowork doesn't ask for the plugin's options, so `/jira` and `/confluence` can't be set up there, and it may not reach a site on a private network. Use a Jira or Confluence connector instead.

### Codex / ChatGPT

The Codex package lives on the [codex-plugin branch](https://github.com/Alexander-Tyagunov/magician/tree/codex-plugin). Add it with `codex plugin marketplace add Alexander-Tyagunov/magician --sparse .agents/plugins`, then `codex plugin add magician@magician`.

The package is built from this tree. To build it yourself, run `bash scripts/build-codex.sh`. It writes the plugin to `dist/codex/magician/` and its marketplace file to `dist/codex/.agents/plugins/marketplace.json`, and then checks the result. The `dist/` folder is not committed. The package differs from the Claude Code plugin in these ways:

- It has the 23 skills and one review-lens skill for each of the 7 agents, such as `reviewer-lens`. You start a skill with `$name` in Codex and `@name` in ChatGPT.
- It has no hooks, so there is no safety guard, no stack guidance at session start and no status line. The Codex sandbox (`--sandbox workspace-write`) limits where commands can write.
- Each skill ends with an "On Codex" section. It maps the Claude Code features that the skill names, such as `/goal`, `Workflow`, subagents and `AskUserQuestion`.
- `/setup` can write an `AGENTS.md`, which Codex reads, and import it from `CLAUDE.md`.
- There are no plugin options. The `jira` and `confluence` commands read their settings from the environment that Codex starts in:

| Variable | Value |
|---|---|
| `MAGICIAN_JIRA_BASE_URL`, `MAGICIAN_JIRA_EMAIL`, `MAGICIAN_JIRA_API_TOKEN` | The Jira site URL, the account email (Cloud only) and the token |
| `MAGICIAN_CONFLUENCE_BASE_URL`, `MAGICIAN_CONFLUENCE_EMAIL`, `MAGICIAN_CONFLUENCE_API_TOKEN` | The Confluence URL with `/wiki` on Cloud, the email (Cloud only) and the token |

### Updates

Claude Code updates marketplace plugins on its own. To update right away, run:

```text
/plugin marketplace update
/plugin update magician@magician
```

Start a new session afterwards so the hooks reload. In Codex, run `codex plugin marketplace upgrade magician`, then `codex plugin add magician@magician`.

## Quick start

In a project, set up the workspace once, then describe a feature:

```text
/setup
/deliver add CSV export to the reports page
```

`/setup` says what it found and asks its setup choices in one call: whether to share the workspace with your team or keep it private, which instruction files to write, the review contract and the extras. It then creates `.workspace/`, a folder where skills save specs and plans, updates `.gitignore`, writes a short `CLAUDE.md`, and an `AGENTS.md` if you choose one, and, in Shared mode, commits those files. Permission rules and MCP servers are only suggested in chat; your Claude Code settings are not changed.

`/deliver` first measures the size of the request and says so in one line. A small fix is made and verified at once. A medium feature such as this one gets a design brief, a plan, the build, verification, review and release. How often it stops for each size is in [How it asks](#how-it-asks). To run the stages one at a time, use the skills in [How it works](#how-it-works).

## Examples

### Review a branch

```text
/critique review my current branch against main
```

Claude picks the review depth from the diff size and risk and says which one it took. It returns findings ranked by severity, each with its impact and a suggested fix. It fixes them or posts pull request comments only if you ask.

### Port a feature

```text
/migrate port the saved-searches feature in ../admin-app into apps/customer
```

magician first reads the existing feature and writes down how it behaves as a parity contract, then plans the port against it. You approve the contract and the plan before any code changes.

### Debug a failure

```text
/diagnose the checkout total test fails on CI but passes locally
```

Claude reads the trace, reproduces the failure and states its hypothesis with the evidence before it changes any code. It asks only when it can't reproduce the failure or two causes stay tied. It then fixes the confirmed cause and adds a regression test.

### Work with Jira

```text
/jira what's assigned to me in the current sprint?
```

The bundled `jira` command reads your issues from the site you set up in [Jira and Confluence](#jira-and-confluence), and Claude summarizes them. Creating, commenting on or moving an issue always shows the full change first and waits for your yes.

## How it works

Each stage has its own skill, and `/deliver` runs the ones the size of the work needs, in order. Claude can also pick a skill when your request matches its description, except `/deliver`, `/migrate`, `/ci-pipeline`, `/postmortem`, `/setup` and `/make-skill`, which run only when you type them.

| Stage | Skill | What you get |
|---|---|---|
| Research | `/research` | Findings in `.workspace/shared/research/` |
| Design | `/spec` | An approved design brief or spec in `.workspace/shared/specs/`, with a mockup when there is UI. It is the feature's PRD: the problem, non-goals, and numbered requirements (`R1 (must)`, `R2 (should)`) with acceptance criteria in EARS form (`WHEN … THE SYSTEM SHALL …`) |
| Plan | `/breakdown` | A test-first plan in `.workspace/shared/plans/`. Every task names the requirements it covers, and the plan ends with a requirement coverage table. A large plan also gets a review page: a step table with the selected step's detail beside it, which you review live in your browser or as a Claude Artifact |
| Build | `/build`, `/tdd` | Code and tests, one behaviour at a time |
| Verify | `/check` | Test, type, lint and build results; a check that already passed on the same commit and working tree is reused, not run again |
| Review | `/critique`, `/critique --fix` | Findings ranked by severity; with `--fix`, the Important ones fixed |
| Ship | `/land` | A pull request watched through CI |

The design preview and the plan page are plain review pages: flat, light or dark by your system setting, usable from the keyboard and printable. Approaches appear as a comparison table with the recommendation stated above it, and an "Ask Claude" button in the header opens a docked panel. On the plan page, select a step with a click or `J`/`K`; `P` opens Present mode, which walks the plan step by step.

Between two gates magician does not stop. After each stage `/deliver` prints one line, `Stage n/N <name>: <result> → <next>`, and starts the next stage in the same turn; it never asks whether to continue. The run's state is in `.workspace/local/run.json`, so `/deliver resume`, a new session or a compaction continues where it stopped ([the progression lore](lore/progression.md)).

### How it asks

A gate is a stop that needs you: an approval, a question or a choice on a page. A permission prompt from Claude Code is not a gate. magician measures the size of the work, states it in one line and doesn't ask you to confirm it; say "treat it as small" or "full process" to override.

| Size | What it is | Gates before code / in total |
|---|---|---|
| XS | One source file plus its test file, 30 changed lines or fewer in total | 0 / 0 |
| S | 3 files or fewer and 300 changed lines or fewer | 0 / 1 |
| M | One feature above that | 2 / 3 |
| L | Several items or subsystems | 3 / 4 |

Work that touches auth, payments, a migration, data deletion or a public API moves up one size, and UI work adds one gate, the mockup. The gates are the scope (L only), the design brief (M) or the spec (L), the plan, and the ship summary before the first push. One batched clarifying call of up to four questions can come before them, only when something only you know is still open after magician has read the code. Each thing is approved once: the plan approval carries the branch or worktree line, and an approved plan starts without a second go. A push, a pull request, a merge, a ticket write and a destructive action keep their own confirmation at every size.

When the design preview or the plan page is open in your browser, the page is the gate: you click **Send choice**, **Approve** or **Approve plan**, the page says "Sent to Claude, continuing", and the run goes on without anything typed. The plan page also has **Approve, stay on this branch**, which builds on the current branch instead of a new worktree. A skill you run on its own offers the next stage as a choice of its approval: **Approve and plan the tasks** at the `/spec` gate (**Send choice and plan the tasks** on the decision screen) and **Approve and build** on a standalone `/breakdown` plan. You can always answer in the terminal instead: the page then shows "Answered in the terminal". The first answer wins, and a later click gets "Already answered in the terminal". Without Node.js, in a `-p` run, on an artifact page and in the skills-only edition the gate is a question in chat.

Every question follows one standard: it is asked only when the answer changes the work and the request, the repository and your preferences don't already give it; it has two to four concrete options with the recommended one first; and no option only means "I'll type more". Cheap, reversible choices, such as review depth, viewports and where to save, are stated as defaults you can change in a word. Don't use plan mode with `/deliver`, `/spec` or `/breakdown`: they write the spec and plan files, and plan mode blocks writes. The rules are in [the gates lore](lore/gates.md) and [the question standard](lore/questions.md).

### What skills run without asking

magician adds no permission rules and doesn't change your permission mode. Each skill lists the tools it needs in the `allowed-tools` line of its `SKILL.md`, and while that skill is active Claude Code lets it use them without a prompt. Anything else follows your own permission settings. These grants go beyond reading files:

| Skill | Runs without asking |
|---|---|
| `/check` | Your project's test, lint and build commands as `/check` writes them, such as `npm run build`, `go test ./...` and `mvn test`. `npm test`, `pytest`, `mypy` and `cargo test` accept any arguments, including ones that update test snapshots, install type stubs, load a plugin or run another program. Test commands run the project's own code. Also `evidence check`, `evidence record`, `ctx signal verify-cmd` and `ctx learn line`, which read and write only `.workspace/local/evidence.jsonl` and the learning signals |
| `/land` | `git commit -m` (the safety guard asks first on `-a`, `--all`, `--amend`, `--no-verify` or `-n`), `gh pr create`, `git add` of a path under `.workspace/shared/` (the safety guard asks first on `-f` or `--force`), `git check-ignore -q`, and edits to `CLAUDE.md` and `README.md`. Any other `git add`, the push and the merge are not pre-approved: Claude Code asks for each. It shows one summary and asks before the first push, pull request or merge. Also `evidence check` and `ctx learn line` (read-only) |
| `/setup` | `git add .workspace/shared/ CLAUDE.md .gitignore` exactly, the files it sets up, and `git add` of exactly `AGENTS.md`, `REVIEW.md`, `.claude/skills/verify/SKILL.md` and `.claude/skills/simplify/SKILL.md`, the files its instructions and review steps write after you choose them. `/postmortem`, `/make-skill` and `/research` ask before staging the file they wrote; `/spec` stages and commits nothing |
| `/setup`, `/postmortem`, `/make-skill`, `/research` | `git commit -m` with any message. The grant also matches further arguments, so the [safety guard](#safety-guard) asks you first when the command adds `-a`, `--all`, `--amend`, `--no-verify` or `-n` |
| `/worktree` | `git worktree add` with any arguments, `git add` of a path under `.workspace/shared/` (the safety guard asks first on `-f` or `--force`), `git check-ignore -q`, `git commit -m` for the feature's documents (spec, plan, design files, decision records) on its own branch, `git switch -` back. Creating the branch (`git switch -c`) prompts once |
| `/security-scan` | Dependency auditors in report mode only: `npm audit`, `pip-audit`, `safety check`, `govulncheck ./...` and `cargo audit` |
| `/ci-pipeline` | Edits to CI configuration in `.github/workflows/`, `.gitlab-ci.yml` and `.circleci/` |
| `/spec` | Starting and stopping its local preview server, the `wait-event` reader that waits for your click on it, and `ctx recall`. Opening the preview in your browser, drawing `/design` artboards, rendering a diagram with `mmdc` and running its screenshot diff all ask first. It never runs `/design-sync` |
| `/deliver` | `run-state` (the run record in `.workspace/local/run.json`), `evidence check` and `ctx learn line` |
| `/tdd`, `/diagnose` | `/tdd` runs `evidence record` after a full suite run; `/diagnose` runs `evidence check` and `ctx recall`; both run `ctx learn line` |
| `/breakdown` | `plan-render`, which checks the plan it wrote and renders `plan.md`, `plan.html` and `plan.workflow.js` from it; `kg blast`; `ctx recall`; `git check-ignore -q`; starting and stopping the local plan page server; and the `wait-event` reader that waits for your click on the page. Opening the page in your browser, Claude Code's `Monitor` tool and publishing the page as an artifact ask first |

`/knowledge-graph` and `/build` also run `kg refresh`, which builds or updates the code index in `~/.claude/magician/knowledge-graph/`, and `kg query` and `kg blast` save their results to a cache in that folder. `/critique` runs `ctx recall`, `ctx signal finding` and `ctx learn line`; `/build` runs `ctx learn line`. The remaining grants are read-only commands, such as `kg check` and `kg neighbors`, the read commands of `jira` and `confluence`, and `gh` views; creating and editing files inside `.workspace/`, `.claude/skills/` or magician's data folder; and `/setup`'s edits to `CLAUDE.md`, `AGENTS.md`, `.gitignore` and `REVIEW.md`.

## Skills

| Skill | Use it to |
|---|---|
| `/setup` | Set up a project workspace, once per project, with one call for the setup choices: an optional `AGENTS.md` for Codex and other agents, an optional `REVIEW.md` review contract and pre-commit `verify` and `simplify` skills |
| `/deliver` | Run the lifecycle sized to the work: a small fix is made at once, a feature gets a design brief and a plan, an epic adds a scope step and a full spec; `/deliver resume` continues an open run |
| `/research` | Research a question across documentation, the web and local files; asks at most one question and hands a broad web question to Claude Code's `/deep-research` when the session has it |
| `/spec` | Agree on a design before writing code, following the app's current design and the platform's guidelines: one decision screen that compares the approaches and sketches the recommended architecture, and one mockup when there is UI. Shown in a local preview, on an artifact page or in chat (`--text`); the architecture is always saved as Mermaid |
| `/breakdown` | Turn an approved spec into a test-first plan you approve once; a large plan, or `--page`, gets a review page (step table, step detail, architecture map, requirement coverage) you review live in the browser or as a Claude Artifact, and change requests from the page come back to the same session |
| `/worktree` | Isolate a feature in its own git worktree |
| `/build` | Build an approved plan, or deliver a batch of similar items. The size picks the engine: inline for a small change, waves of parallel agents up to 8 tasks, one tracked workflow above that or for a batch |
| `/tdd` | Build one behaviour at a time, test first |
| `/diagnose` | Debug from the evidence to a stated hypothesis, then add a regression test |
| `/check` | Check tests, types, lint and build before calling work done, with screenshots as evidence for a UI; reuses a passing run on the same commit and tree, and `--force` reruns |
| `/critique` | Review a change or pull request, at a depth chosen from the diff size and risk tier; findings are bugs and rule violations tagged Important, Nit or Pre-existing; reads `REVIEW.md` at the root of the default branch and in folders above changed files. With `--fix`, or when you ask it to fix, it fixes the Important findings in at most three rounds with a round ledger |
| `/security-scan` | Scan a codebase for security issues without changing it; for a check of the branch diff only, Claude Code's bundled `/security-review` is the lighter choice when the session has it |
| `/perf` | Profile and optimize against a measured baseline |
| `/land` | Commit, open a pull request, watch CI and merge, after one ship summary; uses the project's `verify` and `simplify` skills before the commit when they exist |
| `/ci-pipeline` | Create, fix or monitor CI/CD pipelines |
| `/postmortem` | Write a blameless post-incident review |
| `/migrate` | Understand an existing feature, then port it or change it in place behind one parity-contract approval; a short router with the process in its references |
| `/knowledge-graph` | Build and query the local code index |
| `/remember` | Save and recall project memory pages, act on a repeat magician noticed, review session history and saved references |
| `/status-bar` | Turn the status line on or off, set the voice and turn STE-lite on or off |
| `/jira` | Read, search, create and update Jira issues |
| `/confluence` | Read, search, create and update Confluence pages |
| `/make-skill` | Write a new reusable skill for the current repository |

## Agents

Skills start these agents, and you rarely call them yourself. Most are read-only: `fixer` can edit files and run shell commands, and `gatekeeper` can run shell commands. `reviewer`, `sentinel` and `simplifier` keep a memory file in `.claude/agent-memory/<agent>/` in your project, which Claude Code lets them write. They record a finding class only after it recurs twice, and never code or secrets. Every review agent tags each finding Important, Nit or Pre-existing and cites `file:line`.

| Agent | Role |
|---|---|
| `reviewer` | Finds bugs, logic errors and missed edge cases; keeps project memory |
| `sentinel` | Finds vulnerabilities and attack surfaces; keeps project memory |
| `simplifier` | Finds unnecessary complexity; keeps project memory |
| `verifier` | Checks that the tests actually prove the change |
| `guardian` | Audits agent-specific risks such as prompt injection and over-broad tool access |
| `fixer` | Makes the smallest change that resolves a confirmed finding, then reruns the check; for parallel fixes `/critique --fix` runs it in a temporary git worktree and gets a branch name back |
| `gatekeeper` | Runs the release checks and returns go or no-go with evidence |

## Bundled commands

The commands ship in the plugin's `tools/` folder. At session start, a hook writes a small launcher for each one into a folder for the running version in magician's data folder and puts that folder first on the PATH of the shell Claude uses, not your own terminal. In Claude's shell these names win over other commands with the same name, and a permission rule you wrote for such a command, like `Bash(jira:*)`, applies to magician's. Disabling magician takes effect in new sessions; the current one keeps the launchers on its PATH. Skills call them for you, and use the full path when a launcher is missing. To run one yourself, ask Claude, for example "run magician-ui status".

| Command | What it does | Network |
|---|---|---|
| `kg` | Builds a local SQLite index of your code and answers queries with `file:line` results and change impact. An optional helper that keeps the index loaded starts only when you agree and exits after 15 idle minutes | None |
| `kg-mcp` | Optional MCP server that answers `kg` queries for MCP clients such as Codex. It only reads the index, and magician does not register it | None |
| `ctx` | Project memory (`memory`, `recall`), the learning ledger (`signal`, `learn`, `stats`) and the context readout, which reads only token counts and the model name from this session's transcript file | None |
| `jira` | REST client for your Jira site | Your Jira site only, over HTTPS |
| `confluence` | REST client for your Confluence site | Your Confluence site only, over HTTPS |
| `magician-ui` | Turns the status line, voice, STE-lite and lore on or off, and removes settings earlier versions added | None |
| `magician-statusline` | Draws the status line from the data Claude Code passes to it | None |
| `magician-scan` | Scans a folder for security issues and prints each match with its file, line and a short snippet; credential values are redacted | None |
| `ste-lint` | Checks the prose of a Markdown file against the STE-lite rules and prints each finding with its line, for example a sentence over the word limit; skips code, tables and quoted text | None |
| `plan-render` | Checks a `plan.json` written by `/breakdown` (schema `magician.plan/2`; `/1` plans still render) and renders `plan.md`, a self-contained `plan.html` review page (step table and detail; a Present mode walks it step by step) and a `plan.workflow.js` workflow from it; keeps earlier versions in `history/`. For `/2` it also reads the requirement ids from the spec and refuses a plan in which a `must` requirement has no task, a change task covers nothing, a task cites an unknown id, or the spec's requirement lines changed since planning. `plan-render stamp` records the spec again after you re-approve it | None |
| `evidence` | Records which checks passed on which commit and working tree, in `.workspace/local/evidence.jsonl`, so a later step does not run the same suite again. It never runs a command itself. In a linked git worktree it uses the main checkout's record and hashes the worktree's own commit and files | None |
| `run-state` | Records the state of one `/deliver` run in `.workspace/local/run.json` (stages, passed approvals, artifact paths) and prints the status line and the resume summary. In a linked git worktree it uses the main checkout's record, so a run goes on there without a flag | None |

`tools/companion/` holds the local review server and `wait-event`, the reader that hands a click on a review page to the session. They need Node.js, get no launcher, and skills call them by path. `wait-event` reads the page's local events file and makes no network call.

The knowledge graph also works as an MCP server. magician does not add it to your sessions, because each MCP tool definition costs context in every session. To use it from Codex, or from Claude Code with MCP permission rules, register `tools/kg-mcp` yourself as the [knowledge graph MCP server guide](skills/knowledge-graph/references/mcp-server.md) shows. It has four read-only tools (`kg_query`, `kg_blast`, `kg_neighbors`, `kg_status`), works with legacy and 2026-07-28 MCP clients and makes no network connections.

## Configuration

### Jira and Confluence

1. Run `/plugin configure magician` and fill in the site URL, the token and, for Cloud, your account email. Site URLs must start with `https://`, except for a site on your own computer.
2. Start a new session, because the values load at session start.
3. Check the connection with `/jira` or `/confluence`, or ask Claude to run `jira myself` or `confluence whoami`.

Claude Code keeps the two tokens in your system keychain, or in its credentials file where no keychain is available, and saves the other values in its settings. Leave the options empty if you don't use Jira or Confluence.

At session start, a hook copies the base URLs and emails into the session environment file that Claude Code loads before each shell command, and writes each token to its own file in magician's data folder (`conn/jira.token` and `conn/confluence.token`), in a folder and file only your user account can read. The token is plain text in that file. The `jira` and `confluence` commands read it from there, so it is no longer in the environment of every command Claude runs; any program running as you can still read the file. The hook empties the file when you clear the option, and Claude Code deletes the data folder when you uninstall the plugin. Use a token with the narrowest access your site allows, or leave the options empty if that exposure is not acceptable.

### Options

| Option | Default | What it does |
|---|---|---|
| `jira_base_url` | empty | Your Jira site, for example `https://your-site.atlassian.net` |
| `jira_email` | empty | Account email for Jira Cloud; leave it empty for Server or Data Center |
| `jira_api_token` | empty | Cloud API token, or a personal access token for Server or Data Center; kept in the keychain, with a copy written to magician's data folder at session start |
| `confluence_base_url` | empty | Your Confluence site; Cloud URLs end in `/wiki` |
| `confluence_email` | empty | Account email for Confluence Cloud; leave it empty for Server or Data Center |
| `confluence_api_token` | empty | Cloud API token or Server/Data Center personal access token; kept in the keychain, with a copy written to magician's data folder at session start. Leave it empty on the same Cloud site to reuse the Jira token |
| `auto_format` | off | After Claude writes or edits a file, runs ruff (or black), gofmt, rustfmt or shfmt if already installed |
| `auto_format_prettier` | off | Also runs prettier, which loads the project's config and plugins and so can run code from the repository |
| `desktop_notifications` | off | Shows a desktop notification when a background session finishes or needs input |
| `session_history` | on | Keeps a short record of each session: time, folder, branch, commit count, changed file names and a one-line summary |
| `learning` | on | When the same correction, review finding, obstacle or check command repeats across sessions, magician shows one line that offers a rule to add. It stores fixed keys and counts in the project's `.workspace/local/memory/`, never prompt text. Off: no signal is written and nothing is proposed |

### Voice

Voice is the output-brevity level, meaning how much prose Claude writes around the facts. `warrior` gives the shortest complete answer, `scribe` (the default) is leaner than usual, and `bard` leaves Claude at its normal length. Code, commands, paths and error text are never shortened.

Set it with `/status-bar`, by asking Claude to run `magician-ui voice warrior` (or another name), with a `.magician/voice` file in the project, or with the `MAGICIAN_VOICE` environment variable. The environment variable wins, then the project file, then the saved setting. A change applies from the next session.

### STE-lite

STE-lite is a second, independent switch. The voice sets how much Claude writes. STE-lite sets how each sentence is built, in a simplified technical English: a descriptive sentence has 25 words or fewer, a step has 20 or fewer and one instruction, steps are imperative, the condition comes before the command, and prose uses the active voice and simple tenses with no semicolons, contractions or Latin abbreviations. Code, identifiers, numbers and error text stay verbatim. The rules are STE-inspired and paraphrased. They make no claim of ASD-STE100 compliance, and magician ships no STE dictionary.

It is off by default. Turn it on by asking Claude to run `magician-ui ste on`, with a `.magician/ste` file in the project that contains `on`, or with `MAGICIAN_STE=1`. The environment variable wins, then the project file, then the saved setting. When it is on, the session start hook adds one short note with the rules after the voice note. For one session, `/output-style magician:ste` switches the response style without the flag. The rule layer is in [lore/ste.md](lore/ste.md), with the word list in [lore/deep/ste.md](lore/deep/ste.md).

### Status line

The status line stays off until you turn it on with `/status-bar`. It shows how full the context is, with a warning as it fills and a small chart of recent use, plus the model, git branch and cost, the active skill, the reasoning effort, and the lore and voice state. Turning it on edits one key in your settings, as described in [Settings it can change](#settings-it-can-change).

The bash status line (`magician-statusline`, switched with `magician-ui`) is the default. The [optional HUD plugin](#optional-hud-plugin) shows the same context, rot warning, model, effort, branch and cost fields in a band above the prompt. The status line is the one to use with `--safe-mode` and on surfaces that don't draw mods.

## The three plugins

The marketplace lists three plugins at one version. Only the first is needed.

| Plugin | Install | What it is |
|---|---|---|
| `magician` | `/plugin install magician@magician` | The core: skills, agents, hooks and bundled commands. Everything else in this file describes it |
| `magician-hud` | `/plugin install magician-hud@magician` | Optional, experimental status band and workflow pane (a Claude Code mod) |
| `magician-atlassian` | `/plugin install magician-atlassian@magician` | Optional Jira and Confluence tools from a local MCP server, with no token file on disk |

### Optional HUD plugin

The core plugin loads no Claude Code mod. The status band and the workflow pane are the separate plugin `magician-hud`.

It is experimental, because mods are a research preview, and needs Claude Code 2.1.330 or later. The band above the prompt shows the context fill, a rot warning from 80 %, the effort, the model, the git branch and the cost; the pane shows the phase, the wave and the running workers. It runs one command, `git branch --show-current`, reads `.workspace/local/session-state.md`, makes no network request, writes no file and never answers for a tool call. The confirm for risky shell commands that the 5.0 mod carried is now the [safety guard](#safety-guard)'s own ask, on every surface. `MAGICIAN_MODS` is no longer read: to turn the HUD off, disable or uninstall it. Details are in [the HUD plugin's README](extras/magician-hud/README.md).

### Optional Atlassian plugin

`magician-atlassian` gives Claude eight Jira and Confluence tools through a local MCP server: five read tools and three write tools (add a comment, transition an issue), which Claude Code asks about each time. Install it, then run `/plugin configure magician-atlassian`. Claude Code hands the API token to that server process only; it is not written to a file and is not in the environment of commands that Claude runs. The server sends requests only to the Jira and Confluence base URLs you enter, over HTTPS, and stores nothing. The core's `/jira` and `/confluence` skills keep working without it; if you use only this plugin, leave the core's Jira and Confluence options empty, because the core still writes its own token file when they are set. See [extras/magician-atlassian/README.md](extras/magician-atlassian/README.md). It has not been run against a live Atlassian site yet.

A third distribution, the skills-only edition for the Claude plugin directory, is built from this tree by `bash scripts/build-directory.sh`: 17 skills and 5 read-only agents, with no hooks, guard, bundled commands, memory, evidence record or browser gate.

## What runs on your machine

### Hooks

Hooks are scripts Claude Code runs on session events. They make no network calls and don't read your conversation transcript, with one exception: when one of magician's own agents finishes, `subagent-stop.sh` reads the last 4 KiB of that agent's transcript to look for its final status line (blocked, degraded or done), and keeps nothing else from it. All of them, the safety guard included, are plain bash.

| Event | Script | What it does | How to turn it off |
|---|---|---|---|
| Session start | `session-start.sh` | Detects the stack and adds the security lore, one line naming the other matching lore guides, the voice note, the STE-lite note when that flag is on, a note from the last session in this folder, one line with the number of project-memory pages and stale ones (no page, learning or reference text), one line naming an open `/deliver` run from `.workspace/local/run.json` (its id, size and stage; never the request text), a code-index hint and the detected log platform. Keeps the list of guides not yet added in a file per session, for the prompt hook. With `MAGICIAN_LORE=eager` it adds every matching guide at once and runs the detection fresh. Reads the manifests and keeps the detected stack in its data folder, keyed by the git commit and the manifest files, so later sessions skip the detection until one of them changes. Shows you one line when Claude Code is older than 2.1.330. With `CLAUDE_CODE_REMOTE=1` it adds one line saying the bundled commands run by full path Shows you one line, once per key, when a repeat is ready as a proposal, and one line, once per project, that the skills were renamed in 6.0 (it leaves the empty marker `.workspace/local/renamed-6.0`) | Turn off lore, voice, STE-lite or `session_history`; the hook itself only by disabling the plugin; the `learning` option for the proposal line |
| Session start | `userconfig-env.sh` | Copies the non-empty Jira and Confluence base URLs and emails into the session environment, with the path of magician's data folder and a marker showing the hook ran. Writes each API token to its own file, `conn/jira.token` or `conn/confluence.token` in magician's data folder, readable only by you, and empties that file when the option is empty. In a cloud session (`CLAUDE_CODE_REMOTE` is `1` or `true`) it reads and writes nothing | Leave those options empty; the folder path and marker are always written |
| Session start | `tools-path.sh` | Writes a launcher for each [bundled command](#bundled-commands) into a folder for the running version in magician's data folder, removes everything else in that folder and the folders of versions no longer installed, and adds one line to the session environment that puts that folder first on the PATH; runs none of the commands. With `CLAUDE_CODE_REMOTE=1` it writes nothing | Disable the plugin |
| `claude --init` | `setup-init.sh` | At the top of a git repository with no `.workspace/` yet, creates `.workspace/shared/` and `.workspace/local/` and adds the `.workspace/local/` line to `.gitignore`, the part of `/setup` that needs no answers; reads nothing from the event | Disable the plugin |
| Before compaction | `pre-compact.sh` | Prints a short list of what the compaction summary should keep (the goal, items done and remaining, decisions, blockers, artifact paths, checks run, the next step), which Claude Code hands to the summary as instructions, and says whether `.workspace/local/session-state.md` exists; reads nothing from the event, writes nothing | Disable the plugin |
| After compaction | `compact-context.sh` | Restates the branch, uncommitted files, this session's commits and shared workspace files, each cut to 120 characters with control and invisible characters, backquotes and links removed, and the first 1,500 characters of `.workspace/local/session-state.md` when it exists, with control and invisible characters removed. Both parts are labelled as untrusted reference data; writes nothing | Disable the plugin |
| Each prompt | `pattern-detect.sh` | Adds at most one line naming a matching skill. Adds a lore guide the first time a prompt names its stack (the guide's name, its title words or the programs on its `Commands:` line) or starts `/tdd`, `/diagnose`, `/check` or `/perf`, each guide once per session, and removes it from the per-session list; runs no stack detection and stores nothing from the prompt. A prompt that reads like a repeated correction gets one line naming the `ctx signal correction` command, and a prompt that starts with a 5.x skill name gets one line naming the new one; the hook stores nothing | Disable the plugin; `MAGICIAN_LORE=eager` moves the guides to session start |
| Before shell commands | `destructive-guard.sh` | Blocks a fixed list of catastrophic commands, asks you before a short list of wide-reaching ones and refuses credential reads, see [Safety guard](#safety-guard); a command with none of the words the lists look for passes in a few milliseconds | Not possible, by design |
| After writes and edits | `ste-lint-hook.sh` | When STE-lite is on and the file is a Markdown deliverable under `.workspace/shared/`, or matches a glob in the project's `.magician/ste-paths` list, runs the bundled `ste-lint` on it and hands Claude its first findings, so the prose is fixed in the same turn. Reads the file path from the event; writes nothing; never blocks. With STE-lite off it exits at once and starts no process | Off by default (STE-lite) |
| After writes and edits | `format.sh` | Runs an installed formatter on the edited file, in the background; keeps a per-file time stamp in its data folder so a second write within 2 seconds is left alone | Off by default (`auto_format`) |
| A magician agent finishes | `subagent-stop.sh` | Reads the last 4 KiB of that agent's transcript, named by the event, and when it holds `STATUS: BLOCKED` or `STATUS: DEGRADED` appends one line (time, agent, status, the rest of that line, at most 1 KB, control characters removed), or for `STATUS: DONE` a `CLEAN` line with no text, to `.workspace/local/obstacles.jsonl`; only in a project that has a `.workspace/` folder; keeps nothing else from the transcript. For a blocked or degraded run it also adds one learning signal: agent name, status and an 8-character hash of the status line; no text | Disable the plugin |
| After a model switch | `post-model-switch.sh` | Adds one line naming the old and new model. When Claude Code switched on its own (an automatic safety fallback), the line says so and that nothing held the switch, and the hook appends one line to `.workspace/local/model-switches.log` if that folder exists. Prints nothing when a session resumes | Disable the plugin |
| Notifications | `notify.sh` | Shows a desktop notification when a background session finishes or needs input, or a plugin posts a notice, through your terminal | Off by default (`desktop_notifications`) |
| Session stop | `chronicle-stop.sh` | Saves a short session record from git and adds decision-style commit subjects to project learnings as plain text, 120 characters at most, with links and backquotes removed; runs in the background. In a project with a `.workspace/` folder it also counts the session once for the learning ledger (a row with the session id and the date) | Turn off `session_history` (the record) or `learning` (the count) |

At session start magician also shows you notices of its own, beside the two in the table: a one-time hint to run `/setup` in a new project, and, if 4.14 or earlier recorded adding permission rules or auto mode, a weekly reminder that repeats until you run `magician-ui cleanup`. It records each session's start time in its data folder, and writes status markers only when the status line is on. If cli-ui.json can't be read, magician leaves it as is and session start keeps reading its old values, so the reminder and the markers continue until you fix or delete the file.

Known limit: Claude Code's cloud sessions set `CLAUDE_CODE_REMOTE=true`, and only `userconfig-env.sh` treats that value as a cloud session. `session-start.sh` and `tools-path.sh` test for `1`, so in such a session the launchers are still written and the cloud line is not added.

### Background monitors

A monitor is a script Claude Code starts the first time you run a given skill in an interactive session and reads line by line until it exits. magician's are plain bash.

| Monitor | Starts with | What it does |
|---|---|---|
| `ci-watch` | `/ci-pipeline` | Checks GitHub Actions every 90 seconds, for up to three hours, for new failed runs on the current branch. It uses your installed `gh` login, prints only the run ID and stores nothing. It stays silent when `gh`, a git repository, an `origin` remote or a branch is missing |
| `gate-watch-breakdown`, `gate-watch-spec` | `/breakdown`, `/spec` | One script, `scripts/gate-watch.sh`. Follows the newest open review page's local events file (`.workspace/local/<kind>/<feature>/state/events.jsonl`) and prints `gate-watch: listening` once, then each new answer or change request once as one whole line with control characters removed (it checks every 2 seconds), so a click on the page reaches the session without typing. It starts once per session and serves every later page; exits after three hours. It makes no network calls |

### Files it writes

Claude Code gives each plugin a data folder, usually `~/.claude/plugins/data/magician-<marketplace>/`, where the last part is the name of the marketplace you installed from. It deletes that folder when you uninstall the plugin. If Claude Code provides no data folder, magician uses `~/.local/share/magician/` instead.

| Location | Contents | Kept for |
|---|---|---|
| Data folder | Session records: time, folder, branch, commit count, changed file names and a one-line summary | Newest 50 |
| Data folder | Session start times and, per session, the names of lore guides not yet added | 30 days |
| Data folder | Legacy project learnings (kept and still searched by `ctx recall` in 6.x), the detected log platform and references you save with `/remember` | Until you remove them or uninstall |
| Data folder | `conn/jira.token` and `conn/confluence.token`: the API tokens you entered, as plain text, in a folder and files only your user account can read | Rewritten each session; emptied when you clear the option; deleted when you uninstall |
| Data folder | Jira and Confluence memory: names of the people, projects, boards, epics, spaces and pages you work with | Until you edit the file or uninstall |
| Data folder | One launcher per bundled command in `tools/`, in a folder per installed version: a two-line script that runs the command from the installed plugin | Rewritten each session; a version's folder is deleted once that version is no longer installed, the rest when you uninstall |
| Data folder | Integration opt-outs, your `/setup` workspace choice, the pull request versions `/critique` has reviewed, a 30-second Jira and Confluence cache, pacing and marker files, `learning.off` while the `learning` option is off, and per project `session-start.chars` (two numbers), `learn-shown` (the key of the last proposal line shown) and `since-6` (an empty file for a project first opened on 6.x) | Until you uninstall |
| Data folder | Per project, the detected stack (archetype, technologies, log SDKs) with the git commit and manifest sizes it was read at, and, with `auto_format` on, one time stamp per formatted file path | The stack until the next detection or uninstall; the stamps one hour |
| `.workspace/local/` in your project | `obstacles.jsonl`, one line per finished magician agent run (blocked, degraded or clean); `session-state.md`, the running state skills write for compaction; `model-switches.log`, one line (time, old model, new model) per automatic model switch; `evidence.jsonl`, the check commands the session ran with exit code, a summary of at most 200 characters, the commit id and a content hash (rows go after 7 days); `run.json`, the state of the current `/deliver` run (its id, the first 200 characters of your request, the size, the stages, which approvals passed and when, artifact paths, the last status line); `memory/` (learning signals as fixed keys and counts, the proposal ledger, recall counts; no prompt text); and the empty marker `renamed-6.0` | Until you delete them |
| `.workspace/local/plans/<date>-<feature>/state/` in your project | The plan page's review state while `/breakdown` serves it: `events.jsonl` (the requests you typed on the page, step ids and timestamps), `state.json` (what Claude wrote back: versions, step marks, its replies) `server.json` (port and token of the local server) `gate.json` and `resolved-<gate>` (which approval is open and how it was answered, on the page or in the terminal) and `cursor` (the ids of the events already handed to the session). The `/spec` design preview keeps the same files under `.workspace/local/designs/`. Gitignored | Until you delete them |
| `~/.claude/magician/` | Preferences in `cli-ui.json` (status line, voice, STE-lite and lore), the status line renderer, status markers, the code index | Status markers 7 days; the rest until you delete it |
| `~/.claude/settings.json.bak-magician-ui-*` | Backups taken before `magician-ui` edits your settings | Newest 3 |
| `.workspace/` in your project | Specs, plans, research, decisions, project memory (`.workspace/shared/memory/`: `INDEX.md` and one page per decision, system, convention, team or pitfall, which you commit and review like code), post-mortems, `/spec` designs and mockups, the design preview's chat log, `/critique` review diffs and round ledgers, and `/migrate` session state | Until you delete it |
| `.claude/agent-memory/<agent>/` in your project | `MEMORY.md` for `reviewer`, `sentinel` and `simplifier`: finding classes seen twice, with `file:line`, never code or secrets. Tracked by git unless you switch a project copy of the agent to `memory: local`, which uses `.claude/agent-memory-local/`. Off when Claude Code's auto memory is off | Until you delete it |
| `AGENTS.md`, `REVIEW.md`, `.claude/skills/verify/SKILL.md`, `.claude/skills/simplify/SKILL.md` in your project | Written by `/setup` only when you choose them: the instructions for Codex and other agents, the review contract, and two short skills that run `/check` and the simplification lens before each commit | Until you delete them |
| `.workspace/shared/plans/<date>-<feature>/` in your project | `plan.json`, the plan `/breakdown` wrote, with a SHA-256 of the spec's requirement lines (`spec_sha256`), computed locally; `plan.md`, `plan.html` and `plan.workflow.js`, rendered from it; and `history/`, one `plan.v<n>.json` per earlier version. `plan.html` opens from the file, loads nothing from the network and, when served locally, talks only to the local server. `plan.workflow.js` is run by `/build` through Claude Code's Workflow tool, which asks first; nothing is copied into `.claude/workflows/` | Until you delete it |
| `.magician/` in your project | Optional `voice`, `ste`, `ste-paths` (globs of Markdown files the STE-lite check also covers), `ste-terms` (words it must not flag) and `lore.off` files you create | Until you delete it |

The `/jira` and `/confluence` skills add to their memory files, `jira-memory.md` and `confluence-memory.md`, without asking, and say "Remembered" when they do. Edit or delete those files to clear them.

### What leaves your machine

- The manifest declares the hosts magician's own commands and the CLIs it calls reach: `*.atlassian.net`, `api.github.com`, `github.com`, `gitlab.com`, `localhost` and `127.0.0.1`. A Jira or Confluence Server or Data Center host is the one you configure, and it can't be listed in the manifest.
- `jira` and `confluence` send requests only to the site URLs you configure, over HTTPS, and don't follow redirects. On Atlassian Cloud they call `/rest/api/3/search/jql` and Confluence REST v2 (`/wiki/api/v2/`); Server and Data Center calls are unchanged. The optional `magician-atlassian` plugin sends to the same two sites and nowhere else.
- `/land`, `/ci-pipeline`, `/critique`, `/postmortem`, `/jira` and the CI monitor use your own `gh` login, and `/critique` can use `glab`, to talk to GitHub or GitLab. `/land` also pushes to your git remote.
- Research skills use Claude Code's web tools, which follow your permission settings. If you added the Context7 documentation MCP server, `/research`, `/critique` and `/migrate` may query it without a prompt. `/research` can hand a broad web question to Claude Code's bundled `/deep-research` workflow, with a question made from the public topic only; Claude Code shows its own prompt before that workflow starts.
- `/migrate` can open pages on hosts you name in your Chrome browser, through the Claude in Chrome tools, and read their text and network requests into the conversation. Each browser action goes through your normal permission prompt, the skill is told to stay read-only and mask secrets, and it asks in chat before typing into a page.
- The plan page `/breakdown` serves, for a large plan, on request or when the spec gates were answered on the page, uses the same local server as the `/spec` design preview: it listens on `127.0.0.1` only, on a random port, under a path that holds a per-run token, and serves the plan folder. The page loads nothing from the network; the requests you make on it go to that server, which appends them to the local events file. A click on the page reaches the session without typing: Claude waits with the bundled `wait-event` reader, started through its `Monitor` tool (which asks first), as a background command, or by the `gate-watch` monitor. You can always answer in the terminal instead; the first answer wins and the other side is told. Nothing leaves your machine. In artifact mode, which `/breakdown` uses only when you pass `--artifact` or when Node is missing and the session has the Artifact tool, it uploads `plan.html` and `plan.json` to claude.ai as a private artifact and reads your review from the artifact's database; it tells you so in the "Plan ready" line.
- The `/spec` preview server listens on `127.0.0.1` only. Its address holds a per-run token, and it accepts a write only from its own page with a single-use code for the open approval. A mockup Claude writes is shown inside a sandboxed frame: scripts in it cannot read the page, cannot approve anything and cannot store data. The Approve and feedback controls are in the page around it. Its page loads nothing from the network: diagrams are inline SVG and the fonts are system fonts, unless you ask for a hosted web font in a mockup. When it designs, `/spec` may fetch guideline pages from m3.material.io, developer.apple.com, fluent2.microsoft.design and figma.com; each fetch goes through Claude Code's normal WebFetch prompt, and the pages are only read. `/spec` can also use a Playwright MCP server, if you have one, to screenshot its design pages; opening a page in that browser asks first. The screenshots go to `.workspace/local/screens/`, and its `screen-diff.cjs` compares two versions on your machine with Node alone. Without Node, `/spec` shows its decision screen on a plain Claude Artifact page where the session has one, and when Claude Code's bundled `/design` skill is available it can draw the mockup as artboards; the files in `.workspace/shared/designs/` stay the copy of record.
- `/security-scan` may run a dependency auditor: `npm audit` sends the dependency list to the npm registry; `pip-audit` sends package names and versions to PyPI (or OSV, if you choose it); `safety check` downloads Safety's vulnerability database and, when you use a Safety API key, sends the package list to Safety's servers; `govulncheck` asks the Go vulnerability database at vuln.go.dev about the modules you use, and the go command downloads any module missing from its cache from your module proxy (proxy.golang.org by default); and `cargo audit` downloads the RustSec advisory database from GitHub and, to spot yanked versions, fetches the crates.io index entry of each crate in Cargo.lock.
- `/research`, `/spec`, `/postmortem`, `/perf` and `/critique` can offer to publish a result as a Claude Artifact, and do so only if you accept. `/breakdown` publishes its plan page as an artifact only in artifact mode, described above.

Nothing goes to the author, and there is no telemetry. Text magician adds to your session is part of your conversation, so Claude Code sends it to your model provider like any other text.

### Settings it can change

magician never changes Claude Code settings on its own. These commands edit `~/.claude/settings.json` only when you or `/status-bar` run them, and each one saves a backup first.

| Command | Change | Undo |
|---|---|---|
| `magician-ui enable` | Points the `statusLine` key at magician's renderer, replacing any status line you had | `magician-ui disable`, then restore your earlier status line from the backup |
| `magician-ui disable` | Removes `statusLine` if it runs magician; a status line of your own is left alone | `magician-ui enable` |
| `magician-ui cleanup` | Removes the permission rules, auto-mode setting and old data files that 4.14 and earlier recorded adding | Add rules yourself with `/permissions` |

`/setup` edits `.gitignore`, `CLAUDE.md` and `.workspace/` in your project. It writes `AGENTS.md`, `REVIEW.md` and the `verify` and `simplify` skills when you choose them, never overwrites an existing `AGENTS.md`, and, in Shared mode, commits them. It writes no Claude Code settings. A project skill named `verify` or `simplify` replaces Claude Code's bundled command of the same name, and Claude Code runs it before each commit.

## Safety guard

Before each Bash or PowerShell command runs, a hook checks the command text against a fixed list of catastrophic forms:

- recursive deletion of the filesystem root, system folders or your home folder, also when the command word is spelled with quotes or a backslash or produced by `echo` in a substitution, when a `cd` to that folder comes first and the delete names `.` or `*`, or when the hook event's own working directory is that folder
- emptying a file under a system folder or your home folder with `truncate`
- raw writes to disk devices, and formatting a filesystem
- overwriting critical system files such as the password database
- recursive permission or ownership changes on system folders
- a fork bomb: a shell function that pipes into itself and runs in the background
- piping downloaded or base64-decoded content into a shell or interpreter, or evaluating a downloaded script
- a forced git clean that also deletes ignored files (`-x` or `-X` with `-f` or `--force`, also after git options such as `-C`), such as local secrets files
- in PowerShell, a forced recursive delete of any drive root, anything under `C:\Windows`, or a home folder or its whole contents, and disk-wiping cmdlets

Wrappers such as sudo, env, timeout and nice, full program paths, quote characters and a leading backslash inside the command word, and an `echo` substitution around it, are removed before this check. The checks for piping a download into a shell and for fork bombs ignore text inside quotes, so a commit message that only mentions them passes. The other rules, except the environment rules below, split the command at every `;`, `|` and `&`, quoted or not, and at line breaks outside quotes, so a quoted message that holds one of those separators followed by one of the commands above is refused. A match is blocked before Claude Code evaluates permission rules, so no allow rule or permission mode overrides it.

For Bash commands, a second list reads quoted parts too, and has two outcomes. A command that matches both is refused.

- **Asks you first** (you see the reason and choose): a recursive forced delete of a path written from `/`, of the whole working directory (`.`, `./*` or `*`) or of whatever `xargs` feeds it; a `find` or `bfs` command with an action that deletes, runs a command or writes a file (`-delete`, `-exec`, `-execdir`, `-ok`, `-okdir`, `-fprint`, `-fprint0`, `-fprintf`, `-fls`); `rg --pre` or `--pre-glob`, which runs a command on every file searched; `truncate` of a file outside the working directory; `git push --force` or `-f` without `--force-with-lease`; `git reset --hard`; `git commit` with `-a`, `--all`, `--amend`, `--no-verify` or `-n`; `git add` with `-f` or `--force`; reading `~/.ssh/config`; and a download that writes a file which the same command line then runs (`curl -o x … && bash x`, or `chmod +x x && ./x`). In `claude -p` and other runs where nobody can answer, an ask is a refusal.
- **Refuses**: a download piped into a shell; eval of quoted, variable or backquoted content; reading SSH keys, AWS, gcloud or Azure credentials, a `.env` or `.env.*` file anywhere in a path, or magician's own token files with `cat`, `head`, `tail`, `less`, `more`, `sed`, `awk`, `cp`, `base64`, `xxd` or `strings`, or searching them with `grep`, `rg`, `ugrep`, `find` or `bfs` (templates such as `.env.example` excepted; a public key `*.pub` and `known_hosts` pass; the Azure and AWS folder rules match the folders in a home folder only, so a repository's own `.azure/` pipeline files read normally); and a command that mentions a secret such as a token or password, uses a network tool and pipes into an interpreter.

Bash commands are also refused when they name magician's saved options, expand or print the session environment file variable, read another process's environment through the proc filesystem (quoted paths included), or print the whole environment with `env`, `set` or one of the other listing commands the guard checks, including behind a wrapper such as `sudo` or `timeout` or inside `( )` or `{ }`. The two environment rules read quoted text as text, so a search pattern or a commit message that only holds one of those words passes.

Each line of a multi-line command is checked on its own, and so is a quoted script passed to `sh -c`, `bash -c` or another shell's `-c`, with or without other shell options before it. A command over 50,000 bytes as JSON-escaped in the hook event is refused rather than checked in part: a non-ASCII character counts 2 to 4 bytes, a quote, backslash, tab or line break 2, and another control character 6. The check's running time grows in step with the command's length and stays within a few seconds at that limit, under the hook's 5-second limit; past that limit the command is refused, not run.

The guard is one bash script, `scripts/destructive-guard.sh`. It reads the command text and never runs it. It is a denylist and does not sandbox anything. Its only answers are a block, an ask or a refusal; it never approves a command. The credential rule covers the listed shell readers only, so a read through an editor, a language runtime or Claude Code's own file tools is not seen by it (`/setup` suggests `permissions.deny` rules for those paths). It doesn't block deleting a folder inside your home folder, such as `~/Documents`, or a fork bomb written without both the pipe and the `&`. It can also miss new obfuscations, deletion done from inside a language runtime, and actions taken through tools other than the shell. The hook is registered to fail closed with a 5-second limit: if the script crashes or runs out of time, Claude Code refuses the command instead of running it unchecked. A command the script can read but that holds none of the words the list looks for passes in a few milliseconds, before any of the checks run; an event the script can't parse at all passes, so a broken hook event never locks up your shell. Keep Claude Code's sandbox and permission prompts on.

## Lore

Lore is magician's bundled guidance for specific technologies: a short core file per topic, with a longer deep-dive file for many of them. At session start magician detects the languages, frameworks, databases and log platform in the project, adds the security core, and lists the other matching cores by name in one line. A listed core joins the conversation the first time a prompt names its stack or starts `/tdd`, `/diagnose`, `/check` or `/perf`, once per session, so a session that never touches a stack pays nothing for its guide. Set `MAGICIAN_LORE=eager` to add every matching core at session start instead, within a fixed size budget; when that budget runs short, the security, language, framework and database engine cores are kept ahead of the general guides. Deep dives are read only when the work needs them, and your repository's own conventions always take priority.

| Category | Topics |
|---|---|
| Languages and runtimes | 9, including Python, Go, Rust, Java, Kotlin, Swift and TypeScript |
| Frameworks and libraries | 70, from web frameworks and ORMs to UI styling, data and machine learning |
| Databases | 30: 29 engines across relational, analytics, document, key-value, vector, graph and search, plus a shared guide |
| Logging and observability | 8: 7 platforms with their query languages, plus a general logging guide |
| Infrastructure | 4: Docker, Kubernetes, Terraform and GitHub Actions |
| Working practices | 22, including security, verification, test-driven development, git, models, gates and questions, design principles and STE-lite |

The [lore folder](lore/) holds all 143 core files, and the [deep-dive folder](lore/deep/) holds 113 deep dives. Turn lore off by asking Claude to run `magician-ui lore off`, with a `.magician/lore.off` file in the project, or with `MAGICIAN_LORE=0`.

## Workspace

The workspace is a `.workspace/` folder in your project where skills save specs, plans, research and decisions, so later sessions and teammates can pick them up. `/setup` creates two parts:

| Folder | In git | Contents |
|---|---|---|
| `shared/` | Committed | Team context and roadmap, specs from `/spec`, plans from `/breakdown`, research from `/research`, decision records and reviews from `/postmortem` |
| `local/` | Always ignored | Per-machine preferences and the last session's state |

Teammates share `shared/` through git, and each machine keeps its own `local/`. If you choose Private when `/setup` asks, it ignores the whole `.workspace/` folder instead, so nothing is shared.

## Model support

magician works with the models Claude Code offers, and nothing in it requires a particular model. Skills check what the session's model supports, such as the available effort levels, and keep the earlier behaviour on older models. The model facts they rely on are in [lore/models.md](lore/models.md).

## Troubleshooting

### Jira or Confluence says it is not configured

Follow the steps in [Jira and Confluence](#jira-and-confluence), and start a new session after saving the options. A site URL that starts with `http://` fails unless the site runs on your own computer.

### The status line does not appear

It is off by default. Run `/status-bar`, then send a message or two. After an update, ask Claude to run `magician-ui enable` again to refresh the renderer copy. It keeps the components you chose.

### A bundled command is not found

The launchers are written at session start, so start a new session after you install or update magician. If the path of the plugin data folder contains a colon, or on Windows when Git Bash has no `cygpath`, magician can't put it on the PATH, and skills run the commands by their full path instead. The same happens when the launcher folder is a link or belongs to another user, which magician leaves alone.

### Files are not formatted

Auto-format is off by default. Turn on `auto_format`, and `auto_format_prettier` for prettier, in the plugin options. The formatter must already be on your `PATH`, because magician never installs one.

### No desktop notifications

Notifications are off by default; turn on `desktop_notifications`. iTerm2, WezTerm, Kitty, Ghostty, Warp and Windows Terminal show them. Terminals without a notification escape, such as Terminal.app, the VS Code and JetBrains terminals, Alacritty, plain tmux and many Linux terminals, show none, because the hook only sends a terminal escape sequence and doesn't start a desktop notifier program.

### The safety guard blocked a command

When the guard asks, you see the reason and choose. When it blocks or refuses, the message names the rule that matched, and there is no override: if you intend the command, run it yourself in a terminal outside Claude Code. If the block looks wrong, open an issue with the command text so the pattern can be fixed.

### Leftover permission rules from older versions

Ask Claude to run `magician-ui status` to list what 4.14 and earlier added, then `magician-ui cleanup` to remove it. Cleanup removes a rule only if it is on the fixed list those versions used and magician's records show they added their list. A rule on that list that you also added yourself, such as `Bash(git status:*)`, can't be told apart and is removed too, so add it back with `/permissions` if you want it. The exceptions are `Bash(jira:*)` and `Bash(confluence:*)`: 4.4 and later removed those on every update, so if the record comes from one of those versions, cleanup keeps them. Without that record, cleanup keeps every rule and names the ones that match the list. Run cleanup before `magician-ui disable --purge`, which deletes the record. Purge refuses while the record still lists entries for cleanup to remove; `magician-ui disable --purge --force` deletes it anyway and leaves those entries in your settings.

### Hooks do not run or show errors

The hooks need bash 3.2 or later. On Windows, run Claude Code with Git Bash installed or inside WSL. Run `/hooks` to confirm magician's entries are listed, check that no settings file sets `disableAllHooks`, and start Claude Code with `--debug` to see each hook's output.

## Upgrading to 6.0

The skill names below changed, and the old names are removed. Type the new name.

| 5.x name | 6.0 name |
|---|---|
| `/manifest` | `/deliver` |
| `/almanac` | `/setup` |
| `/magic` | `/research` |
| `/conjure` | `/spec` |
| `/blueprint` | `/breakdown` |
| `/portal` | `/worktree` |
| `/ward` | `/tdd` |
| `/certify` | `/check` |
| `/seal` | `/land` |
| `/unravel` | `/diagnose` |
| `/accelerate` | `/perf` |
| `/autopsy` | `/postmortem` |
| `/deploy` | `/ci-pipeline` |
| `/inscribe` | `/make-skill` |
| `/chronicle` | `/remember` |
| `/transmute` | `/migrate` |
| `/statusline` | `/status-bar` |
| `/sentinel` | `/security-scan` |
| `/divine` | `/critique` |
| `/orchestrate` | `/build` |
| `/weave` | `/build` |
| `/scrutinize` | `/critique --fix` |

`/scrutinize` and `/weave` were merged, not renamed. `/critique` reports by default and fixes the Important findings with `--fix` or when you ask it to. `/build` picks its engine from the size of the plan: inline up to 3 files and 300 changed lines, waves of agents up to 8 tasks, one Workflow above that or for a batch of similar items. A prompt that starts with an old name gets a one-line hint with the new one, and a project magician worked in before shows one notice at its first 6.0 session.

6.0 also carries everything that was prepared as 5.1, which was never released:

- **Fewer stops.** Work is sized first (XS, S, M, L) and stops only at the gates for its size: none for a small fix, design brief and plan for a feature, plus scope for a multi-part delivery and a mockup for UI. `/spec` no longer asks for a design mode, a surface or viewports; use `--text` or `--design-only` to choose. See [How it asks](#how-it-asks).
- **No "continue?" questions.** Between two gates the run prints one status line per stage and goes on. `/deliver resume` continues an open run.
- **PRD and coverage.** The spec is a PRD with numbered `must` and `should` requirements and EARS acceptance criteria, and every plan task names the requirements it covers. Plans written by 5.x (`magician.plan/1`) keep working unchanged. New plans are `magician.plan/2` and need requirement ids in the spec; a 5.x spec without `R1 (must)` lines makes `plan-render` report `spec: no requirement lines`.
- **Click to continue.** On the design preview and the plan page a click answers the gate and the run continues; a typed answer still works, and the first one wins. The design preview link changes at every start and includes a token; a bookmarked `http://localhost:<port>/magician/<project>/v1/` no longer opens. A `plan.html` rendered by 5.x is refused by the 6.0 page server with a message that says to render it again (`plan-render all <plan.json>`). The `plan-watch` monitor is now `gate-watch`.
- **Memory.** Session start no longer adds learnings or your reference list to the context. It adds at most two lines (the counts, and a pending learning proposal once per key), and Claude runs `ctx recall <topic>` when a task needs a fact. Your `learnings.jsonl` and `references.md` are kept and still searched for this major, labelled legacy. `/magician:remember migrate` lists the learnings as candidates for project-memory pages; it deletes nothing.
- **Project memory is a folder you commit:** `.workspace/shared/memory/` (`INDEX.md` and one page per decision, system, convention, team or pitfall). Review it like code.
- **Learning.** When the same thing repeats at least 3 times across at least 2 sessions within 30 days, magician adds one line to a completion message of `/deliver`, `/build`, `/critique`, `/land`, `/tdd`, `/check` or `/diagnose`. Nothing is asked and nothing changes until you run `/magician:remember lessons` and say yes. Turn it off with the `learning` option.
- **Verify once per commit.** `/check` records each passing check, and `/tdd`, `/build`, `/deliver` and `/land` reuse it while the commit and the working tree are unchanged (24 hours at most; a High-risk ship and `/check --force` run everything again).
- **Shipping prompts.** `/land` no longer runs `git push`, `gh pr merge` or `git add -A` without asking. Claude Code asks for each, or you add your own allow rules with `/permissions`.
- **New look.** The design preview and the plan page follow your system light or dark setting and print cleanly. The plan page opens on a step table; the animated walkthrough is its Present mode (`P`).
- **The HUD is a separate plugin.** The experimental status band is no longer part of magician. Install [magician-hud](#optional-hud-plugin) if you used it; `MAGICIAN_MODS` is no longer read.
- **Optional Atlassian plugin.** [magician-atlassian](#optional-atlassian-plugin) serves Jira and Confluence through a local MCP server and keeps the token out of files. The `/jira` and `/confluence` skills and their commands stay, and on Atlassian Cloud they now call the current search and Confluence v2 endpoints.
- **Jira and Confluence tokens (core).** The token is read from a file only you can read, in the plugin data folder, and no longer from the session environment. Nothing to re-enter.
- **Claude Code 2.1.330 or later** is required. Older clients skip the update.
- **Claude plugin directory.** The directory lists a skills-only edition built by `bash scripts/build-directory.sh`. It has no hooks, guard or bundled commands. This repository's marketplace stays the full edition.

## Upgrading to 5.0

- **Fold-first.** Small work stays in the main loop: a review of 3 files or fewer and 300 changed lines or fewer runs its lenses inline. Larger diffs, High-risk changes and parallel plan waves still use agents.
- **Reviews and merges.** Every finding starts with its tag and cites `file:line`. `/land` merges only when the human approvals that the risk tier needs are on the latest commit; an agent's approval never counts.
- **STE-lite** is a separate switch, off by default (`magician-ui ste on`). The voice setting still sets length.
- **Hooks added in 5.0:** PreCompact, SubagentStop, PostModelSwitch and Setup (the PreModelSwitch hook that 5.0 added was removed, and 6.0 removed the StopFailure hook: Claude Code ignores what a hook prints on that event, so its one line was never shown). Start a new session after the update so they load.
- **Security ledger.** `/security-scan` keeps its findings ledger in `.workspace/local/security/`, which is never committed.
- **Codex package.** It is rebuilt from this tree for each release and published to the codex-plugin branch. Run `codex plugin marketplace upgrade magician`, then `codex plugin add magician@magician`.

## Upgrading from 4.14

- magician no longer adds permission rules or sets auto mode. Ask Claude to run `magician-ui cleanup` once to remove what earlier versions added.
- Jira and Confluence settings moved into the plugin options, and the shell environment variables 4.14 read are ignored (the Codex package still reads them). Set the values with `/plugin configure magician`, then delete the old entries from your settings file yourself, because they hold the token in plain text.
- Auto-format and desktop notifications are plugin options, both off by default.
- If you use the status line, ask Claude to run `magician-ui enable` once to refresh it.

## Turn it off

To pause magician, disable it. Its hooks, skills and commands stop until you enable it again.

```text
/plugin disable magician@magician
```

To remove it, first ask Claude to run these, in this order, while the plugin is still enabled:

- `magician-ui cleanup` removes permission rules and auto mode left by 4.14 and earlier.
- `magician-ui disable --purge` removes the status line entry, the renderer copy, the status markers and your saved preferences. It refuses while cleanup still has recorded entries to remove; add `--force` to purge anyway and keep those entries.

Then uninstall:

```text
/plugin uninstall magician@magician
```

Claude Code deletes the plugin data folder on uninstall. Delete `~/.claude/magician/` to remove the code index, `~/.local/share/magician/` if it exists, and `.workspace/` or `.magician/` in a project if you no longer want them.

## Testing

`bash scripts/gate.sh` runs the offline checks: the self-tests in `tests/claude/`, the official plugin validator for the core and both optional plugins when the `claude` command is installed, the file limits, the directory edition (it builds the skills-only package and checks every known directory rule), the token budget and STE-lite. They need no network and spend nothing, and CI runs them on every change. The decision-loop tests need Node.js: a local run fails without it, and CI without it skips them and prints a warning in capitals. `tests/e2e/` holds a local-only Playwright script for the plan page.

The behavioral evals in `evals/` run a real model with the plugin and again without it, three times per case, and grade what happened: skill routing and its negative controls, TDD order, plan rendering and requirement coverage, review findings, fold-first routing, the gate budget, memory recall, the learning line, resume, and the guard hook. They spend API credit, so they run only on request:

```bash
bash scripts/gate.sh --evals                    # the whole suite; MAGICIAN_EVAL_MAX_COST caps the cost (default 20 USD)
bash scripts/gate.sh --evals --tag v6           # only the cases that are new or changed in 6.0
MAGICIAN_EVAL_ABLATION=with bash scripts/gate.sh --evals --tag v6   # with-plugin arm only: about half the cost, no delta
bash scripts/gate.sh --evals --update-baseline  # also record the run in evals/results/last.json
```

The evaluated model is `MAGICIAN_EVAL_MODEL` (default `claude-sonnet-5-5`) and the judge is `MAGICIAN_JUDGE_MODEL` (default `claude-opus-5-5`); use full model ids, and never the same model for both. On `claude-opus-5-5` six cases cost about 20 USD with both arms. The eval tier fails when a case falls under the 0.8 threshold or flips: it passed every run in the recorded baseline and fails a run now. [evals/README.md](evals/README.md) lists the cases and explains how they are sourced and how to inspect a flip. [tests/claude/README.md](tests/claude/README.md) lists what each self-test proves.

The `simplifier` and `verifier` lenses run on Haiku. To confirm on your account that Haiku finds as much as Sonnet (about 30 to 60 minutes and 5 USD): `bash evals/lens-ab/run.sh --runs 2 --max-cost 10`. If Haiku is more than 15 points lower on a lens, open an issue with the last lines of the output.

## Privacy and security

magician has no servers and collects no telemetry. [The privacy policy](https://github.com/Alexander-Tyagunov/magician/blob/main/PRIVACY.md) explains what it stores and sends, and [the security policy](https://github.com/Alexander-Tyagunov/magician/blob/main/SECURITY.md) explains how to report a vulnerability.

## Support

For questions and bug reports, [open an issue on GitHub](https://github.com/Alexander-Tyagunov/magician/issues). Report security problems privately as described in [the security policy](https://github.com/Alexander-Tyagunov/magician/blob/main/SECURITY.md), not in a public issue. For anything else, email tyagunov.alex@gmail.com.

## License

MIT, see [LICENSE](LICENSE). If magician saves you time, you can [sponsor its development on GitHub](https://github.com/sponsors/Alexander-Tyagunov).
