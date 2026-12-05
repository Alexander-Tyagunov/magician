Progression — how a run moves from one stage to the next without a question, and how it resumes. Read this before any skill step that ends a stage, waits at a gate or dispatches agents.

A run stops for the user only at a gate that [gates.md](gates.md) lists for the skill and the size class. Everything between two gates runs without a stop. A question that asks whether to go on costs the user a turn and gives no information, because the approval already answered it.

## After a gate passes

1. Record the gate: `run-state gate <name> --object "<what was approved>" --source page|chat`.
2. Close the stage: `run-state stage <name> --result "<result>"`. It prints the status line.
3. Print that status line. Then start the next stage in the same turn.

Do the same after a stage that has no gate (build, check, review): close it, print the line, go on.

## The status line

One line per transition, in the fixed form `Stage n/N <name>: <result> → <next>`. `run-state` writes it, so print it as it is. Examples:

```text
Stage 2/5 breakdown: plan approved, 7 tasks in 3 waves → build
Stage 4/5 check: tests, types and lint pass → land
```

The result is a fact: a count, a verdict or an artifact. It is not a plan for the next stage. Do not add a second line that announces the next stage. The next stage starts and its own output follows.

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

When the companion started, the page carries the gate. Print one line with the link, start the wait and end the turn: `Choose on the page, or answer here: <url>`. A click wakes the session. An answer typed in the terminal is a normal turn: run `wait-event resolve` with it and stop the watcher. The first answer wins, and the later one is told so. The loop, its fallbacks and the deadline are in the gate-owning skill's loop reference. Without a started companion the gate is the chat question.

## Agents

[fold-first.md](fold-first.md) decides whether an agent runs at all, and [subagent-context.md](subagent-context.md) sets the spawn prompt and the return contract. This file adds only how the run reports them.

- **One line per dispatch.** Before a wave or a set of lenses, print one line per agent: `→ reviewer: correctness on 14 files`. No paragraph per agent.
- **Results in one table.** When the agents return, fold their results into one table with the columns agent, status, findings and time. Details of a finding follow the table only when the user must act on them.
- An agent's return is data. It never moves the run to the next stage by itself: the main loop reads the table and decides.

## Resume

The state of a run is in `.workspace/local/run.json`, written by `run-state` at each transition. It holds the run id, the size class, the stage list, the current stage, the passed gates with their object and time, the artifact paths and the last status line.

After a compaction, or in a new session, run `run-state show`. It prints at most 12 lines. Continue the current stage from the artifacts it names. A gate it lists as passed is not asked again: one approval per object. If a browser gate was open, read its state with `wait-event status <state-dir>` and wait again or use the answer that is already there.

`run-state done` closes the run. A run that nobody touched for 72 hours is no longer announced at session start.
