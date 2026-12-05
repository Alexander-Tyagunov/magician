# Autonomy — gate at decisions, never at tool calls

The human approves decisions, not a thousand file reads. If a run asks "can I read this? and this? and git?",
the run is broken: fix the posture, do not push the cost onto the owner. How many gates a run may have, by size
of the work: [gates.md](gates.md). How to word a question: [questions.md](questions.md).

## The loop

1. **Gather.** Read the ask, the tickets, the target repos and the standards. Measure the size class
   ([gates.md](gates.md)). Research before you ask. What only the user knows goes into **one batched**
   AskUserQuestion call per gate, never drip-fed across turns.
2. **Decide once.** Show each object (scope, spec, plan, the outward push) for approval at most once. XS and S
   work has no plan gate: do the work and report.
3. **Memorize.** For M and L work, write the plan, the decisions, the **kg `file:line` pointers** and the
   discovered standards to `.workspace/shared/` and `.workspace/local/session-state.md`, so every stage and
   subagent reads them by path ([subagent-context.md](subagent-context.md), [code-standards.md](code-standards.md)).
4. **Execute autonomously.** Run without asking permission for a read, a grep or a git status. Stop again
   only for a gate in the budget or a side effect listed under "What still gates".

## The mechanism: Claude Code **auto mode** (the user's choice — a plugin can't switch modes)

The loop is a *posture*, not enforcement. What actually stops the prompts is Claude Code's
**auto mode**: a classifier reviews each action, auto-approves reads + request-aligned work, and **gates**
writes, deploys, force-push, mass-deletion, and other escalations — honoring boundaries you state in chat
("don't push until I review"). That is exactly "reads proceed, writes gate."

Since **2026-08-14** auto mode is the default permission mode for new Pro/Max/Team sessions, and from
v2.1.283 it is the built-in default in the terminal and VS Code on every plan and provider (`claude -p` and
SDK sessions default to manual since v2.1.302). A plugin **cannot** change the permission mode, and magician
writes no permission settings (no allow rules, no `defaultMode`). The user picks the mode:

- **Shift+Tab** cycles the mode of the running session; `claude --permission-mode auto` starts a session in it.
- **`/config`** sets the default mode for new sessions. Claude Code honors a default of `auto` only from the
  user's own settings, never from a repository's `.claude/settings.json` or `.claude/settings.local.json`, so
  a repository can't grant itself auto mode.
- When auto mode isn't offered, the model in use doesn't support it or it is turned off in settings
  (`permissions.disableAutoMode`); the Claude Code permissions docs list supported models.
- The classifier also reviews every message Claude sends another session with `SendMessage` before it is
  delivered — see [cross-session.md](cross-session.md).
- `acceptEdits` mode only auto-approves file edits + `mkdir/mv/cp/sed`; **every other Bash, MCP, and skill
  call still prompts.** A run stuck in acceptEdits *feels* un-autonomous because it is not auto mode.

### Which grants matter in which mode

- **Auto mode — the classifier decides.** Rules resolve first (deny rules always win; explicit `ask` rules,
  critical-path removals and flagged `rm` never auto-approve); read-only calls and working-directory edits are
  auto-approved; everything else goes to the classifier. A skill's `allowed-tools` adds little here, and
  entering auto mode **drops broad allow rules** (`Bash(*)`, `Bash(python*)`, package-manager run commands,
  `Agent`, `Monitor`). Subagents are checked at spawn, per action and on completion. Three consecutive or
  twenty total blocks pause auto mode.
- **Manual / acceptEdits — the allow rules decide.** Only a skill's `allowed-tools` for its turn and the
  user's own `/permissions` rules pre-approve anything; everything else prompts.
- **Hook allow decisions are not answers for MCP calls in Cowork cloud auto mode** (2.1.314): a PreToolUse
  hook that returns `allow` does not pre-approve an `mcp__…` call there — the classifier still rules. Don't
  design a skill around a hook "auto-allowing" MCP tools.

### Subagent defaults are suggestions, never settings

`CLAUDE_CODE_SUBAGENT_MODEL` and `CLAUDE_CODE_SUBAGENT_EFFORT` (2.1.316) set the default model and effort
for every subagent whose frontmatter names none (frontmatter wins; `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`
makes the env win). magician's own agents pin `model:`/`effort:` in frontmatter and **never write these
variables**; `/setup` lists them next to the permission suggestions for the user to adopt — see
[models.md](models.md) for which tier fits which subtask.

## Reads outside auto mode (the user's own allow rules)

A skill's `allowed-tools` pre-approves only the narrow commands it lists, for that skill's turn; every other
action goes through the normal permission prompt unless the session runs in auto mode. In acceptEdits or
default mode, each read-only command that no allow rule covers prompts. Answering a prompt
with **"Yes, and don't ask again"**, or adding rules with **`/permissions`**, records an allow rule the user
owns and controls. Magician versions up to 4.14 added a read-only allow list (and possibly
`defaultMode: "auto"`) to the user settings; `magician-ui cleanup` removes those entries only where magician's
`cli-ui.json` records adding them, and keeps matching rules it has no record of.

**`Glob` and `Grep` are not default tools on macOS, Linux and WSL.** Claude searches with the embedded
`bfs`/`ugrep` binaries **through Bash**; the `Glob`/`Grep` tools come back only via `--tools`/`--allowedTools`,
when Bash is denied, or in a subagent's `tools:` list. Consequence: a skill whose `allowed-tools` says
`Read, Grep, Glob` pre-approves nothing Claude actually runs for a search, so in manual mode every `ugrep`/
`rg`/`grep` call prompts (auto mode is unaffected — reads are auto-approved). Skills therefore
carry read-only `Bash(ugrep *)`, `Bash(rg *)`, `Bash(grep *)` grants next to
`Grep, Glob` (kept for sessions that restore the tools). No skill pre-approves `find` or `bfs`: both can
run a command (`-exec`) and delete files (`-delete`), so a pre-approved `find` is a pre-approved shell.
List files with `Glob`, or with `rg --files -g '<glob>'` when `Glob` is absent; a `find` or `bfs` call goes
through the normal permission prompt. The destructive guard still screens `rg --pre`, `-exec`, `-delete`
and redirect shapes. Agents are unaffected: a subagent `tools:` list that names `Grep`/`Glob` restores them.

**Retrieve, don't grind.** When a repository has a **knowledge-graph** index, `kg query`/`blast`/`neighbors`
return targeted `file:line` results — far fewer tokens than broad searches and whole-file reads, and shared
across agents. For work spanning **multiple repos**, each repo has its own index (`cd <repo> && kg init`) and
is queried from its own root, because kg is keyed on the cwd repo root. See
[knowledge-graph/references/retrieval.md](../skills/knowledge-graph/references/retrieval.md).

## What still gates (never auto-approve)

`git push`, PR create and merge, ticket create and comment, `rm` and other destructive operations, credential
entry, anything outward-facing. These keep their gate at every size class. An edit or a commit inside an
approved plan, or inside XS or S work the user asked for, needs no extra question from the skill; Claude Code's
own permission prompt still applies outside auto mode. Dial autonomy **up** where verification is cheap and
rollback is real, **down** where it is not, but never down to "approve every file read".
