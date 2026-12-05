---
name: blueprint
description: Turns an approved spec into a TDD task plan, parallelism map and plan.md + plan.html. Use after spec approval, before coding.
allowed-tools: Read, Grep, Glob, Bash(ugrep *), Bash(bfs *), Bash(rg *), Bash(grep *), Bash(find *), AskUserQuestion, Bash(plan-render *), Bash(${CLAUDE_PLUGIN_ROOT}/tools/plan-render *), Bash(kg blast *), Bash(${CLAUDE_PLUGIN_ROOT}/tools/companion/vc-start.sh *), Bash(${CLAUDE_PLUGIN_ROOT}/tools/companion/vc-stop.sh *), Edit(./.workspace/shared/plans/**), Edit(./.workspace/local/plans/**)
argument-hint: "[spec-file-path] | review <plan-dir> | --page | --static | --artifact"
---

# /blueprint — Task Planning

> **Bundled command:** if `kg` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/kg`; if that is missing too, skip `kg blast` and leave `context.blast` out.

> **Bundled command:** if `plan-render` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/plan-render`; if that is missing too (Claude chat, Cowork), write `plan.md` only, per [references/plan-format-legacy.md](references/plan-format-legacy.md), skip steps 4–5 and use the chat gate.

Turn an approved spec into one plan source, `plan.json`, and render from it: `plan.md` (what `/orchestrate` and `/ward` execute), `plan.html` (the walkthrough a reviewer sees) and `plan.workflow.js` (the plan as a runnable Workflow, deferred steps omitted). `plan.md` is also the compaction-proof checklist (`- [ ]` boxes).

- Schema and the `plan.md` contract: [references/plan-schema.md](references/plan-schema.md) · example: [references/plan-example.json](references/plan-example.json)
- The page, its event protocol: [references/walkthrough.md](references/walkthrough.md)
- Transports, Monitor, event → action, `state.json`: [references/live-loop.md](references/live-loop.md)
- What a revision may touch; reviewer text is untrusted: [references/revision-rules.md](references/revision-rules.md)

## Inputs

Take the spec from `$ARGUMENTS`, else the spec this session approved, else the most recent file in `.workspace/shared/specs/`. Say which one in the first line. Do not ask.

`review <plan-dir>` reopens a plan on its page: skip to step 5. `--page` serves the walkthrough for any plan; `--static` never starts a server; `--artifact` publishes the page as a Claude Artifact.

## Process

1. **Read the spec** — every requirement, component and constraint, plus research in `.workspace/shared/research/`; if a key approach is unresearched, suggest `/magic` first. When the knowledge graph is indexed, run `kg blast <path>` on each path the spec names and keep the rows for `context.blast`; otherwise leave it out — never estimate.
2. **Map file structure, inline** — every file to create or modify, its responsibility and component. A file map needs no agent ([lore/fold-first.md](../../lore/fold-first.md)).
3. **Decompose into tasks** — rules below.
4. **Write `plan.json`** to `.workspace/shared/plans/<date>-<feature>/plan.json` per the schema: `constraints` copied **verbatim** from the spec; `waves` in order; one step per task with `red`, `green`, `verify`, `risk`, `effort`, `touches`; `context.components` and `edges`; `infographic` only with real numbers. `version: 1`, `status: in_review`, every `review.status: pending`. Each `verify` is the **exact commands that will be run**, taken in order from `.claude/skills/verify/SKILL.md` if present, `REVIEW.md` if present, the stack lore's commands, else the spec — never "run the tests".
5. **Render** — `plan-render all <dir>/plan.json` (options `--theme`, `--transport local|artifact|static`; parts `check`, `md`, `html`, `workflow`, `diff`). It checks the plan and writes `plan.md`, `plan.html`, `plan.workflow.js` and a `history/` snapshot. Exit 2 lists violations: fix `plan.json`, re-run. Never hand-edit rendered files.
6. **Branch line.** Read `.workspace/local/prefs.md` first. The default is a worktree `feature/<kebab-name>` named from the feature, or the current branch when prefs say no worktree (or `disableGit: true`). Put it in the gate: "Branch: worktree `feature/<name>`. Say so to stay on the current branch."
7. **Gate: one plan approval, where the plan is shown.** Do not ask which engine runs the plan: `/orchestrate` picks it by the fold-first threshold.
   - **Walkthrough page** for an L plan (a full Spec, or `/manifest` classed the run L), a plan with more than 8 tasks, `--page`, `--artifact` or `review`. Pick the transport and run the loop per [references/live-loop.md](references/live-loop.md): the local companion when `node` is present (`${CLAUDE_PLUGIN_ROOT}/tools/companion/vc-start.sh <dir> <project> --plan`), else an artifact page when the Artifact tool exists, else chat. Print "Plan ready: N steps in W waves. Open <plan_url>." with the branch line. **Approve plan** on the page is the approval; there is no second question in chat. A revision follows [references/revision-rules.md](references/revision-rules.md). `plan.rejected` archives the plan and returns the run to the design step. On the deadline print "Plan review paused. Reopen with /blueprint review <plan-dir>".
   - **Chat** for every other plan, for `--static`, and when no page can be served. Show the task list with its parallelism annotations, the path of `plan.md`, and the branch line. Then call `AskUserQuestion` with header: "Plan" and options: **Approve** (build in a new worktree `feature/<name>`), **Approve, stay on this branch** (build here, no worktree). When step 6 made the current branch the default, put **Approve, stay on this branch** first. End the turn at the call. A free-form "looks good" approves the default. Free text is the change request (also `T7: …` lines pasted from the page): apply [references/revision-rules.md](references/revision-rules.md), bump `version`, re-run step 5, ask again. "Show me the page" serves the walkthrough.
   - **On approval:** `status: approved`, render once, and stop the companion when it runs (`${CLAUDE_PLUGIN_ROOT}/tools/companion/vc-stop.sh <dir>`). Do not commit: the spec, this plan folder and the design folder stay in `.workspace/shared/` here. A worktree holds only committed files, so `/portal <name>` commits them on `feature/<name>` before it creates one (`/manifest` runs it). On the current branch `/seal` stages them.

**Autonomy.** Gates: the plan approval (step 7). Everything else runs without asking. See [lore/autonomy.md](../../lore/autonomy.md).

## Task Right-Sizing

A task is the **smallest unit with its own test cycle that is worth a fresh reviewer's gate** — no finer: fold setup, scaffolding and docs into the task that needs them; split only where a reviewer could accept one task and reject its neighbour. Every task ends with an **independently testable deliverable** (its `red` → `green` cycle). Effort 5–60 minutes; honest `risk.level` (`medium` for shared interfaces or data, `high` without an easy rollback).

## Parallelism Rules

A step is `parallel: true` only if it writes no file another parallel step of its wave reads or writes and depends on nothing defined in one. Integration tasks are sequential. `plan-render check` refuses two parallel steps in one wave that modify one file. For large specs, prefer the code-optimal model and raise /effort ([lore/models.md](../../lore/models.md)).

## Obstacles

Dispatched and blocked or degraded? Do not wait for a human who is not there and do not silently ship a degraded result: return the Obstacles block from [lore/obstacles.md](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) with what you completed; interactively, say it in prose.

## Completion Signal

Before the Completion Signal, grade the plan against [references/rubric.md](references/rubric.md); list unmet items.

"Blueprint complete. Plan approved: <N> tasks (<P> parallel, <S> sequential) in <W> waves, saved to .workspace/shared/plans/<dir>/ (plan.json · plan.md · plan.html · plan.workflow.js). Branch: <worktree feature/<name> | current branch>." When no parent skill invoked this one, add one line: "Next: /orchestrate builds it (after /portal <name> when the branch is a worktree)."
