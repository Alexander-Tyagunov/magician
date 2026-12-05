# Engine: waves of agents

For a plan above the inline size with 8 tasks or fewer. You dispatch each wave yourself from the plan's parallelism map. The shared rules (plan reading, session state, the per-task quality loop, worker questions, check, the signal) are in [`../SKILL.md`](../SKILL.md); this file adds only what the wave engine does.

## Process

1. **Build the execution graph** — from `plan.json`, the `waves` are explicit: each wave's `parallel: true` steps run together, its `parallel: false` steps one at a time after them. From a legacy `plan.md`, group PARALLEL-annotated tasks into waves; SEQUENTIAL tasks are singletons that run in order. Deferred steps (`review.status` of `deferred`, listed under `## Deferred — not executed this run` in `plan.md`) are not in the graph.
2. **Execute wave by wave.** Before the first wave, write `.workspace/local/session-state.md` (goal · plan path · wave graph · decisions · blockers): with Task tools (TaskCreate/TodoWrite) absent on current models unless `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`, the plan file's `- [ ]` boxes plus that file are the compaction-proof checklist; tick a box only after its quality loop passes. When a parallel wave's prompts share a prefix (conventions, plan, return contract first; per-task text last), dispatch the **first task alone**, then the rest in ONE message (multiple `Agent` calls) so siblings reuse the first agent's cached prefix; with no shared prefix, send the whole wave in one message. Wait for the whole wave before the next. Run sequential tasks one at a time. As each task's implementer returns, run the per-task quality loop before you mark that task done — completion is confirmed from the VCS diff, not the agent's report.
3. **After each wave** — sanity check: `git status`, `git log --oneline -3`. Rewrite `.workspace/local/session-state.md` (goal · completed/remaining tasks · decisions · blockers · artifact paths) so the next wave's agents start current and a mid-run compaction loses nothing (the spawn template tells every agent to read it first).
4. **After all waves** — run the check of rule 4 in `SKILL.md`, once, on the merged tree.
5. **Report** — completed tasks and any blockers.

**Independent sessions aren't in the graph.** When a wave lands something that invalidates what a sibling Claude Code session is building on, and cross-session messaging is available, send that session one self-contained sentence. Feature-detect and skip silently; a wave never waits on a peer. See [lore/cross-session.md](../../../lore/cross-session.md).

## Agent prompt — context contract (no context loss)

Spawned agents see NONE of this conversation. Every `Agent` prompt — and every `agent()` prompt in `plan.workflow.js` — MUST be self-contained (see [lore/subagent-context.md](../../../lore/subagent-context.md)):

```
Goal: implement task <N> — <one-line deliverable>.
Scope: files/paths in play: <exact list>. Out of scope: <...>.
Inputs: full task text from the plan (paste it — the `### Task N` block from plan.md, which carries the step's red/green/verify from plan.json), the Global Constraints, and the spec at .workspace/shared/specs/<feature>.md. Covers: <the requirement ids on the task's Covers line>; prove each one with a test and cite the ids in the summary. FIRST read .workspace/local/session-state.md if it exists (current goal, decisions, blockers, artifact paths). Locate code with `kg query`/`kg blast`, not broad greps.
Constraints: follow TDD via /tdd; conventions/lore: <...>; do not touch <deny paths>; definition of done: <...>.
Available magician skills: /spec /breakdown /tdd /diagnose /check /build /critique /worktree /land /deliver /setup /remember /research /security-scan /perf /ci-pipeline /make-skill /postmortem
Return (bounded — distilled, never raw logs): STATUS: DONE | BLOCKED | NEEDS_CONTEXT; summary ≤ 1200 chars of what was implemented and committed; files_changed: <list>; commit: <sha or none>; obstacles: none, or one block per obstacle (lore/obstacles.md fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT). A question for the human goes in NEXT.
```

In a `Workflow`, encode the same return as the `agent()` `schema` (`maxLength` strings, `files_changed[]`, `obstacles[]`) — see [the Workflow template](template.md).

## Conflict detection

After each wave: `git status | grep -i conflict`. If conflicts are found, pause and resolve before continuing. (For parallel tasks that edit overlapping files, prefer worktree isolation per task.)
