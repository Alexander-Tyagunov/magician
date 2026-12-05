Gates and size classes — how many times a run may stop for the user, by the size of the work. Read this before any skill step that stops for the user, and before you add such a step to a skill.

A gate is any stop that needs the user: an approval, a question, a choice on a page. A permission prompt from Claude Code is not a gate. Each gate costs the user a turn, so the budget grows with the work. How to word a gate: [questions.md](questions.md). What runs without asking: [autonomy.md](autonomy.md).

## Triage: measure the size, do not ask

Classify from the request plus `kg blast` or a grep, before any design step.

- **XS:** 1 file, 30 changed lines or fewer, no open behaviour question.
- **S:** 3 files or fewer and 300 changed lines or fewer (the [fold-first.md](fold-first.md) threshold).
- **M:** one coherent feature above the S threshold.
- **L:** several items or several subsystems.

**Risk bump.** Move up one class when the change touches auth, payments, a migration, data deletion or a public API.

State the verdict in one line, then continue: `Medium: 6 files, 1 new endpoint, UI — design brief, then plan.` The user overrides by saying so ("treat it as small", "full process"). Do not ask the user to confirm the class.

## The smallest sufficient path

- **XS:** do it. Verify and report.
- **S:** ground, TDD inline, verify once, report. Ship on request.
- **M:** one design brief (approaches, the recommended architecture, acceptance criteria, and a mockup when there is UI), then a plan (`plan.md`; the HTML walkthrough on request or above 8 tasks), build, verify, review (inline up to the [fold-first.md](fold-first.md) threshold, lenses above it), ship.
- **L:** scope and decomposition, spec, plan (live page), build in waves or one Workflow, review, ship.

## Gate budget

| Class | Before code | Total | UI adds |
|---|---|---|---|
| XS | 0 | 0 | 0 |
| S | 0 | 1 | 0 |
| M | 2 | 3 | 1 |
| L | 3 | 4 | 1 |

Before code counts the gates of `/manifest`, `/conjure` and `/blueprint`. Total adds `/seal`. UI adds one gate, the mockup. A gate that needs a real event (a tie, a finding closed without a fix, a worker's question) is outside the budget. So is the clarify call: one batched question call, made only when something that only the user knows is still open after the read-only pass. It adds at most one stop.

## Rules

1. **One approval per object.** Scope, spec, plan and the outward push are each approved at most once per run.
2. **No consecutive approvals.** Between two gates there is work the user can see. The plan approval carries the branch or worktree line and the engine choice.
3. **A parent-invoked skill does not gate or announce next steps** unless the parent's budget names that gate.
4. **A request that already answers a gate skips it.** "Review and fix", "quick review" and "ship it" are answers.
5. **Never ask where nobody listens.** A dispatched, `-p` or scheduled run returns `NEEDS_CONTEXT: <the question>` ([obstacles.md](obstacles.md)) and does not wait.
6. **Write gates stay.** A push, a PR, a merge, a ticket write and a destructive action keep their gate at every size.

## Gates by skill

A skill has only the gates in its rows. A skill with no row has no gate. Classes: the size classes that show the gate; `any` means every class when the skill runs; `(UI)` marks a gate that exists only for UI work.

| Skill | Gate | Object | Classes |
|---|---|---|---|
| manifest | Scope | scope and decomposition | L |
| conjure | Design brief | approaches, recommended architecture, acceptance criteria, assumptions; this is the spec approval | M |
| conjure | Spec | the spec, which opens with the approaches and the architecture and lists the assumptions | L |
| conjure | Mockup | the UI mockup | M, L (UI) |
| blueprint | Plan | the plan and the branch; options approve (a worktree) or approve and stay on this branch | M, L |
| seal | Ship summary | push, PR and merge; options ship, PR only or cancel | S, M, L |
| scrutinize | Close without a fix | one Important finding | any |
| divine | Post comments | the comments for a PR or MR | any |
| divine | Push | requested fix commits | any |
| unravel | Hypothesis | only on a tie or a failed repro | any |
| magic | One question | what only the user knows | any |
| almanac | Setup choices | one batched call | any |
| jira | Write | each create, comment or transition | any |
| confluence | Write | each create, update or comment | any |
| knowledge-graph | Reset | the index or cache, only when the request did not name it | any |
| orchestrate | Pick a plan | only when several plans match | any |
| orchestrate | Worker questions | one batched call per wave | any |
| weave | Go | a plan that is not yet approved | any |
| weave | Worker questions | one batched call per phase | any |
| deploy | Requirements | one batched call | any |
| deploy | Write | the pipeline files | any |
| autopsy | Facts | only when the request names no incident or time window | any |
| autopsy | Commit | the post-mortem | any |
| chronicle | Save | a global-store entry the user did not ask for | any |
| chronicle | Delete | global-store entries or old records | any |
| chronicle | Lessons note | the consolidated note | any |
| statusline | Components | which parts to show | any |
| transmute | Route | port, integrate or audit, only when the request fits two modes | any |
| transmute | Parity contract | the contract, before code; the only approval before the delivery spine | any |
| transmute | Keystroke | typing into a live page field | any |

Under `/manifest` the longest path is: Scope (L), Design brief (M) or Spec (L), Mockup (UI), Plan, Ship summary. `tests/claude/test_gate_budget.py` sums it per class against the budget.
