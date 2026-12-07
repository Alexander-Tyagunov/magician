Gates and size classes — how many times a run may stop for the user, by the size of the work. Read this before any skill step that stops for the user, and before you add such a step to a skill.

A gate is any stop that needs the user: an approval, a question, a choice on a page. A permission prompt from Claude Code is not a gate. Each gate costs the user a turn, so the budget grows with the work. How to word a gate: [questions.md](questions.md). What runs without asking: [autonomy.md](autonomy.md).

## Triage: measure the size, do not ask

Classify from the request plus `kg blast` or a grep, before any design step.

- **XS:** one source file plus its test file, 30 changed lines or fewer in total, no open behaviour question.
- **S:** 3 files or fewer and 300 changed lines or fewer (the [fold-first.md](fold-first.md) threshold). Count source files; a test file beside one does not count.
- **M:** one coherent feature above the S threshold.
- **L:** several items or several subsystems.

**Risk bump.** Move up one class when the change touches auth, payments, a migration, data deletion or a public API.

State the verdict in one line, then continue: `Medium: 6 files, 1 new endpoint, UI — design brief, then plan.` The user overrides by saying so ("treat it as small", "full process"). Do not ask the user to confirm the class.

## The smallest sufficient path

- **XS:** do it, verify and report. No skill and no workspace file.
- **S:** ground, TDD inline, verify once, report. Ship on request.
- **XS and S are test-first when behaviour changes.** For a bug fix or a behaviour change, write the regression test and see it fail before the fix. Only a change with no behaviour (a typo, copy, a comment, a config value) skips the test.
- **M:** one design brief (approaches, the recommended architecture, acceptance criteria, and a mockup when there is UI), then a plan (`plan.md`; the HTML walkthrough on request, above 8 tasks, or when this feature's spec gates were answered on the companion page), build, verify, review (inline up to the [fold-first.md](fold-first.md) threshold, lenses above it), ship.
- **L:** scope and decomposition, spec, plan (live page), build in waves or one Workflow, review, ship.

## Gate budget

| Class | Before code | Total | UI adds |
|---|---|---|---|
| XS | 0 | 0 | 0 |
| S | 0 | 1 | 0 |
| M | 2 | 3 | 1 |
| L | 3 | 4 | 1 |

Before code counts the gates of `/deliver`, `/spec` and `/breakdown`. Total adds `/land`. UI adds one gate, the mockup. A gate that needs a real event (a tie, a finding closed without a fix, a worker's question) is outside the budget. So is the open question (the `any skill` row below): the one batched clarify call, made only when something that only the user knows is still open after the read-only pass, or one plain question for an empty request or a blocker. It adds at most one stop.

## Rules

1. **One approval per object.** Scope, spec, plan and the outward push are each approved at most once per run. A requirement line changed after approval is a changed object: the spec approval reopens for the changed ids only.
2. **No consecutive approvals.** Between two gates there is work the user can see. The plan approval carries the branch or worktree line and the engine choice. A skill that runs with no parent offers the next stage as an option of its own approval, never as a new gate: `/spec` has **Approve and plan the tasks**, `/breakdown` has **Approve and build**. That option continues into the next skill in the same turn. Under `/deliver` the run continues anyway, so the option is not shown.
3. **A parent-invoked skill does not gate or announce next steps** unless the parent's budget names that gate.
4. **A request that already answers a gate skips it.** "Review and fix", "quick review" and "ship it" are answers.
5. **Never ask where nobody listens.** A dispatched, `-p` or scheduled run returns `NEEDS_CONTEXT: <the question>` ([obstacles.md](obstacles.md)) and does not wait.
6. **Write gates stay.** A push, a PR, a merge, a ticket write and a destructive action keep their gate at every size. A request that already said "ship it" answers the ship gate (rule 4), but the ship summary is still printed before the first push, so the user sees what leaves the machine.
7. **A gate on a page is answered by a click or in chat; the first answer wins.** When the local companion started, the page carries the gate and the session waits for the click; no `AskUserQuestion` dialog is opened, because a click cannot dismiss it. A typed answer still counts. The later answer is told that the gate is already answered. On every other surface (an artifact page, text, no `node`, a `-p` or dispatched run) the gate is the chat question: an artifact page shows the object, and the question is asked in chat, in `/spec` and in `/breakdown` alike. Once a companion runs for a feature, its later gates stay on the page: `/breakdown` serves the plan page at any plan size when the spec gates of the same feature were answered there. After the answer the next stage starts in the same turn: [progression.md](progression.md).

## Gates by skill

A skill has only the gates in its rows and the `any skill` row. A skill with no row of its own says `Gates: none` and has only that one stop. Classes: the size classes that show the gate; `any` means every class when the skill runs; `(UI)` marks a gate that exists only for UI work.

| Skill | Gate | Object | Classes |
|---|---|---|---|
| deliver | Scope | scope and decomposition | L |
| spec | Design brief | approaches, recommended architecture, requirements with acceptance criteria, assumptions, all shown at the gate; this is the spec approval; with no parent skill also approve and plan the tasks | M |
| spec | Spec | the spec (the PRD): approaches, architecture, requirements with acceptance criteria, assumptions, all shown at the gate | L |
| spec | Mockup | the UI mockup | M, L (UI) |
| breakdown | Plan | the plan and the branch; options approve (a worktree) or approve and stay on this branch; with no parent skill also approve and build | M, L |
| land | Ship summary | push, PR and merge; options ship, PR only or cancel | S, M, L |
| critique | Post comments | the comments for a PR or MR | any |
| critique | Close without a fix | one Important finding, in the fix rounds | any |
| critique | Push | requested fix commits | any |
| diagnose | Hypothesis | only on a tie or a failed repro | any |
| research | One question | what only the user knows | any |
| setup | Setup choices | one batched call | any |
| jira | Write | each create, comment or transition | any |
| confluence | Write | each create, update or comment | any |
| knowledge-graph | Reset | the index or cache, only when the request did not name it | any |
| build | Pick a plan | only when several plans match | any |
| build | Go | a batch that no approved plan covers | any |
| build | Worker questions | one batched call per wave or phase | any |
| ci-pipeline | Requirements | one batched call | any |
| ci-pipeline | Write | the pipeline files | any |
| postmortem | Facts | only when the request names no incident or time window | any |
| postmortem | Commit | the post-mortem | any |
| remember | Save | a global-store entry the user did not ask for | any |
| remember | Delete | global-store entries or old records | any |
| remember | Lessons note | the one proposed rule, else the consolidated note; one question per run | any |
| status-bar | Components | which parts to show | any |
| migrate | Route | port, integrate or audit, only when the request fits two modes | any |
| migrate | Parity contract | the contract, before code; the only approval before the delivery spine | any |
| migrate | Keystroke | typing into a live page field | any |
| any skill | Open question | what only the user knows: what to work on when the request is empty, the one batched clarify call of `/spec` and `/migrate`, or a blocker (a behaviour the spec does not define, a merge conflict). One question, outside the budget | any |

Under `/deliver` the longest path is: Scope (L), Design brief (M) or Spec (L), Mockup (UI), Plan, Ship summary. `tests/claude/test_gate_budget.py` sums it per class against the budget.
