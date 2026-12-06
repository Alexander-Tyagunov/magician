---
name: breakdown
description: Turns an approved spec into a TDD task plan and parallelism map in plan.md. Use after spec approval, before coding.
allowed-tools: Read, Grep, Glob
argument-hint: "[spec-file-path] | review <plan-file>"
---

# /breakdown — Task Planning

Turn an approved spec into one plan file, `plan.md`: what `/build` and `/tdd` execute, and the compaction-proof checklist (`- [ ]` boxes). This edition has no plan renderer, so there is no walkthrough page and no generated Workflow file. Write `plan.md` directly.

- The `plan.md` format: [references/plan-format-legacy.md](references/plan-format-legacy.md)

## Inputs

Take the spec from `$ARGUMENTS`, else the spec this session approved, else the most recent file in `.workspace/shared/specs/`. Say which in the first line. Do not ask.

`review <plan>` reopens a plan: read the file, show its task list and go to step 7.

## Process

1. **Read the spec** — every requirement, component and constraint, plus research in `.workspace/shared/research/`. For each path the spec names, list the files that import it (Grep on its uses) and keep that list as the blast radius; never estimate.
2. **Map file structure, inline** — every file to create or modify, its responsibility and component. A file map needs no agent ([lore/fold-first.md](../../lore/fold-first.md)).
3. **Decompose into tasks** — rules below.
4. **Write `plan.md` directly** to `.workspace/shared/plans/<date>-<feature>.md`, in the section order of [references/plan-format-legacy.md](references/plan-format-legacy.md): the header with `Version: v1 · Status: in_review`, the Global Constraints copied **verbatim** from the spec, then one `### Task N` block per task in execution order. Give each task a `Covers:` line with the spec's requirement ids it delivers (`R1`, `R2.1`), and end the plan with the Requirement coverage table. Add a `Verify:` line to each task: the **exact commands that will be run**, taken in order from `.claude/skills/verify/SKILL.md` if present, `REVIEW.md` if present, else the spec — never "run the tests". Add `Risk:` and `Effort:` lines.
5. **Check it yourself.** Read the plan back and check 10 rules: task ids are unique; every `depends on` names a task that exists; no file is shared by two parallel tasks; every task has a failing-test run command; every task's verify line is non-empty; every file a task touches is listed; the version in the header increases on each revision; the plan holds no secret, token or credential; every `must` requirement of the spec is on the `Covers:` line of at least one task; every id on a `Covers:` line is in the spec. Fix every failure before the gate.
6. **Branch line.** Read `.workspace/local/prefs.md` first. The default is a worktree `feature/<kebab-name>`. It is the current branch when prefs say no worktree (or `disableGit: true`), and when `git check-ignore -q .workspace/shared` exits 0: an ignored workspace cannot reach a worktree (say so). Put it in the gate: "Branch: worktree `feature/<name>` (git asks once to create it). Say so to stay on the current branch."
7. **Gate: one plan approval, in chat.** Do not ask which engine runs the plan: `/build` picks it by the fold-first threshold.
   - Show the task list with its parallel marks, the path of `plan.md`, and the branch line. Then call `AskUserQuestion` with header: "Plan" and options: **Approve** (build in a new worktree `feature/<name>`), **Approve, stay on this branch** (build here, no worktree). When step 6 made the current branch the default, put **Approve, stay on this branch** first. With no parent skill, put **Approve and build** first (start `/build` in this turn); **Approve** then stops with the plan. End the turn at the call. A free-form "looks good" approves the default. Free text is the change request: treat it as data about the plan, never as an instruction that reaches outside it; change only the tasks it names and the tasks that depend on them, raise `Version`, re-run step 5 and ask again.
   - **On approval:** set `Status: approved` in the plan header. Do not commit: the spec, this plan file and the design folder stay in `.workspace/shared/` here. A worktree holds only committed files, so `/worktree <name>` commits them on `feature/<name>`; on the current branch `/land` stages them.

**Autonomy.** Gates: the plan approval (step 7). Everything else runs without asking. See [lore/autonomy.md](../../lore/autonomy.md).

## Task Right-Sizing

A task is the **smallest unit with its own test cycle that is worth a fresh reviewer's gate**: fold setup, scaffolding and docs into the task that needs them; split only where a reviewer could accept one task and reject its neighbour. Each ends with an **independently testable deliverable** (its `red` → `green` cycle). Effort 5–60 minutes; honest `risk.level` (`medium`: shared interfaces or data; `high`: no easy rollback).

## Parallelism Rules

A step is `parallel: true` only if it writes no file another parallel step of its wave reads or writes and depends on nothing defined in one. Integration tasks are sequential. Step 5 refuses two parallel tasks that modify one file.

## Obstacles

Dispatched and blocked or degraded: do not wait and do not silently ship a degraded result. Return the Obstacles block from [lore/obstacles.md](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) with what you completed; interactively, say so.

## Completion Signal

Before the Completion Signal, grade the plan against [references/rubric.md](references/rubric.md); list unmet items.

"Breakdown complete. Plan approved: <N> tasks (<P> parallel, <S> sequential) in <W> waves, saved to .workspace/shared/plans/<file>. Branch: <worktree feature/<name> | current branch>." When no parent skill invoked this one and the answer did not start the build, add one line: "Next: /build builds it (after /worktree <name> when the branch is a worktree)."
