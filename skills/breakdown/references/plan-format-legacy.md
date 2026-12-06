# Legacy plan format — single-file `plan.md`

Use this format only when `plan-render` is not available (Claude chat and Cowork ship no plugin
tools). Write one file, `.workspace/shared/plans/YYYY-MM-DD-<feature>.md`, by hand. `/build`
and `/tdd task <N>` parse it exactly as they always have: `### Task N`, the `Parallel:` line, the
Files list and the five TDD checklist lines.

When `plan-render` is available, never write this file by hand: write `plan.json` instead (see
[plan-schema.md](plan-schema.md)) and let `plan-render md` produce a `plan.md` whose Task blocks
have exactly this shape.

## Global Constraints — inherited by every task

Open the plan with a **Global Constraints** section in the header, before Task 1. Copy each project-wide requirement from the spec **verbatim — one line each**: version floors, dependency limits, naming/copy rules, platform requirements — anything that binds the whole feature rather than a single task. Lift the spec's words; don't paraphrase or re-derive.

Every task **implicitly inherits** this section — say so in the plan, so each dispatched subagent carries the constraints without re-deriving them from the spec:

```
## Global Constraints
_Every task inherits these — do not restate per task._
- <requirement copied verbatim from the spec>
- <requirement copied verbatim from the spec>
```

## Task Format

Each task in the plan:
```
### Task N: <Component Name>
Parallel: YES | NO (depends on Task M)
Covers: R1, R2.1

**Files:**
- Create: `exact/path/file.ts`
- Modify: `exact/path/existing.ts`
- Test: `tests/exact/path/test.ts`

- [ ] Write failing test: <actual test code>
- [ ] Run test: verify FAIL
- [ ] Implement: <actual implementation code>
- [ ] Run test: verify PASS
- [ ] Commit: `git commit -m "feat: <description>"`
```

`Covers:` names the requirement ids (`R1`) or criterion ids (`R2.1`) of the spec that the task delivers. Cite the criterion when the task proves one criterion, and the requirement when it delivers all of it. A task that changes code covers at least one id. A task that only runs checks writes `Covers: —`.

## Requirement coverage

End the plan with the coverage table, so a reviewer sees each requirement and the tasks that deliver it:

```
## Requirement coverage
| Requirement | Tasks |
|---|---|
| R1 | Task 1, Task 3 |
| R2 | Task 2 |
| R4 | not planned: <reason> |
```

## Coverage self-check

No tool checks this file, so check it yourself before the gate. Fix the plan until all three hold.

1. List the ids in the spec's Requirements section with their priority. Every `must` id has a row that names at least one task.
2. Every id on a `Covers:` line is in the spec and is not struck through there. Every task that changes code has at least one id.
3. Every `should` id without a task has a row `not planned: <reason>`. Read the Requirements section once more: if a line changed after you wrote the tasks, change the tasks that cover it first.

## Header

Before Global Constraints, open with the title, the spec path and a one-line summary:

```
# Plan: <feature title>
Spec: .workspace/shared/specs/YYYY-MM-DD-<feature>.md
<one sentence: what the feature delivers>
```

Then the Global Constraints block, then the tasks in execution order, then the Requirement coverage table. Number tasks from 1 without
gaps; a task's `Parallel: NO (depends on Task M)` must name a lower-numbered task.
