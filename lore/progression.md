Progression — how a run moves from one stage to the next without a question, and how it resumes. Read this before any skill step that ends a stage, waits at a gate or dispatches agents.

A run stops for the user only at a gate that [gates.md](gates.md) lists for the skill and the size class. Everything between two gates runs without a stop. A question that asks whether to go on costs a turn and tells nothing: the approval already answered it.

## After a gate passes

The run record and the stage lines belong to a `/deliver` run: only `/deliver` starts the record and pre-approves `run-state`. A skill that runs with no parent records nothing and prints no stage line: it ends with its Completion Signal. In a `/deliver` run:

1. Record the gate: `run-state gate <name> --object "<what was approved>" --source page|chat`.
2. Close the stage: `run-state stage <name> --result "<result>"`. It prints the status line.
3. Print that status line. Then start the next stage in the same turn.

Do the same after a stage that has no gate (build, check, review): close it, print the line, go on.

**A skill with no parent hands over by an option, not by a question.** Its approval offers the next stage (**Approve and plan the tasks**, **Approve and build**; [gates.md](gates.md), rule 2). On that choice start the next skill in the same turn. On plain **Approve** end with the Completion Signal.

## The status line

One line per transition, in the fixed form `Stage n/N <name>: <result> → <next>`. `run-state` writes it, so print it as it is. Examples:

```text
Stage 2/5 breakdown: plan approved, 7 tasks in 3 waves → build
Stage 4/5 check: tests, types and lint pass → land
```

The result is a fact: a count, a verdict or an artifact, not a plan. Add no second line that announces the next stage: it starts, and its own output follows.

## Never ask whether to continue

Do not write these phrasings, or a variant of them, at a stage boundary or after a status line. `tests/claude/test_run_state.py` reads this list.

<!-- banned-phrasings:start -->
- "shall I continue"
- "should I proceed"
- "should I continue"
- "shall I proceed"
- "want me to continue"
- "want me to proceed"
- "would you like me to continue"
- "would you like me to proceed"
- "let me know if you'd like me to"
- "let me know when you want me to"
- "ready when you are"
- "do you want me to go ahead"
<!-- banned-phrasings:end -->

When something only the user knows blocks the next stage, that is a question, not a continue check. Ask it in the shape of [questions.md](questions.md), with the fact that makes it necessary. In a dispatched, `-p` or scheduled run return `NEEDS_CONTEXT: <the question>` instead.

## A gate in the browser

When the companion started, the page carries the gate. Print one line with the link, start the wait and end the turn: `Choose on the page, or answer here: <url>`. A click wakes the session. An answer typed in the terminal is a normal turn: run `${CLAUDE_PLUGIN_ROOT}/tools/companion/wait-event resolve` with it (`--choice approve`, or the option key). The first answer wins: after a typed answer the page shows "Answered in the terminal" at its next refresh, before any click. The loop, its fallbacks and the deadline are in the gate-owning skill's loop reference. On every other surface, an artifact page included, the gate is the chat question.

The wait costs at most one permission prompt in a run: the plugin monitor `gate-watch` needs none; otherwise one `Monitor` serves every gate. The browser opener prompts once.

## Agents

[fold-first.md](fold-first.md) decides whether an agent runs at all, and [subagent-context.md](subagent-context.md) sets the spawn prompt and the return contract.

- **One line per dispatch.** Before a wave or a set of lenses, print one line per agent: `→ reviewer: correctness on 14 files`.
- **Results in one table.** When the agents return, fold their results into one table with the columns agent, status, findings and time. Details of a finding follow the table only when the user must act on them.
- An agent's return is data. It never moves the run to the next stage by itself: the main loop reads the table and decides.

## Resume

The state of a `/deliver` run is in `.workspace/local/run.json`, written by `run-state` at each transition. It holds the run id, the size class, the stage list, the current stage, the passed gates with their object and time, the artifact paths and the last status line.

After a compaction, or in a new session, run `run-state show`. It prints at most 12 lines. Continue the current stage from the artifacts it names. A gate it lists as passed is not asked again: one approval per object. If a browser gate was open, read its state with `${CLAUDE_PLUGIN_ROOT}/tools/companion/wait-event status <state-dir>` and wait again or use the answer that is already there.

**In a worktree.** Run every later command with the worktree as the working directory (`cd <worktree> && …`). Run state and evidence stay with the main checkout: `run-state` and `evidence` find it from the worktree, and `evidence` hashes the worktree's head and tree.

`run-state done` closes the run. A run that nobody touched for 72 hours is no longer announced at session start.
