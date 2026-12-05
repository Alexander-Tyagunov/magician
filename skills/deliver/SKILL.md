---
name: deliver
description: Full SDLC run; design, plan, build, review and ship, with approval gates sized to the work
disable-model-invocation: true
allowed-tools: Bash(evidence check *), Bash(run-state *), Bash(${CLAUDE_PLUGIN_ROOT}/tools/run-state *), Bash(ctx learn line)
argument-hint: "[one-sentence feature description] | resume"
---

# /deliver — size the work, then deliver it

> **Bundled command:** if `ctx` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/ctx`; if that is missing too, skip the `ctx` step.

> **Bundled command:** if `evidence` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/evidence`; if that is missing too, run `/check`.

> **Bundled command:** if `run-state` is not found, run it as `${CLAUDE_PLUGIN_ROOT}/tools/run-state`; if that is missing too, skip the run record and print the status lines yourself.

The entry for new work. Measure the size of the request, take the smallest path that fits, and stop only at the gates that size allows. Size classes, paths and the gate budget: [lore/gates.md](../../lore/gates.md).

For work on an **existing** feature (port it, swap its vendor, redesign it), use `/migrate`: it reads the feature first, then drives the same spine behind a parity contract.

**Autonomy.** Gates: scope (L); design brief or spec, mockup (UI) and plan (M, L); ship summary (S, M, L). Everything else runs without asking. See [lore/autonomy.md](../../lore/autonomy.md).

**No plan mode.** The spec and plan phases write files, and plan mode blocks writes. The workspace documents are the plan. Do not enter plan mode for this run ([references/phase-notes.md](references/phase-notes.md#plan-mode)).

Model and effort: the latest model; `medium` for implementation turns, `high` for verify and review turns ([lore/models.md](../../lore/models.md)).

## Process

### Phase 0: Triage

1. **Take the request from `$ARGUMENTS`.** Only when it is empty, ask "What do you want to build?" in plain text and end the turn.
2. **Measure, do not ask.** Read the request, then run `kg blast` or a grep on what it names: how many files, roughly how many lines, is there UI, is there an open behaviour question. Apply the risk bump (auth, payments, a migration, data deletion, a public API move the work up one class). When `.workspace/shared/north-star.md` exists, read it and say so when the request does not serve it.
3. **State the verdict in one line and continue in the same turn.** Example: `Medium: 6 files, 1 new endpoint, UI. Design brief, then plan.` The user overrides by saying so ("treat it as small", "full process"). Do not ask the user to confirm the class. For S, M and L, record the run: `run-state start --request "<request>" --size <class> --stages "<the stages of the class, comma-separated>"` (M and L: `spec,breakdown,build,check,review,land`; S: `tdd,check`).
4. **Take the path for the class:**

| Class | Path | Stops |
|---|---|---|
| XS | A fix or behaviour change is test-first: the regression test is seen red before the fix. A change with no behaviour (typo, copy, comment, config value) skips the test. Run the check that covers it, report in two lines. No skill, no workspace file. | none |
| S | Ground with `kg` or a grep, `/tdd` inline, `/check` once, report. Stay on the current branch. Run `/land` only when the user asks to ship. | ship summary, on request |
| M | Phases 1 to 5. | design brief, mockup (UI), plan, ship summary |
| L | Scope gate below, then phases 1 to 5. | scope, spec, mockup (UI), plan, ship summary |

5. **Scope gate, L only.** Show the scope and the decomposition into sub-features. Then call **AskUserQuestion** with header: "Scope" and options: **Approve** (one spec and one plan cover every sub-feature), **First part only** (deliver the first sub-feature now and list the rest as out of scope). End the turn at the call. A free-form "yes" is Approve. A change request arrives as free text: apply it and show the scope again.
   - On approval, write the intent file `.workspace/shared/intents/<date>-<feature>.md` (format: [references/phase-notes.md](references/phase-notes.md#intent-file-l-only)). It is committed with the spec (step 9, or `/land`), and `/land` quotes it in the PR body. M work has no intent file.

### Phase 1: Design (M, L)

6. Run `/research` first only for a library or vendor choice the repository has not made, or an API limit you do not know. A choice you can compare from the code at hand is an Approaches row in `/spec`.
7. Run `/spec`. Its approval is the spec approval: **Design brief** for M, **Spec** for L, plus the mockup gate when there is UI. Do not ask about the spec again here.

### Phase 2: Plan (M, L)

8. Run `/breakdown`. Its plan approval is the only plan gate, on the page or in chat, and it carries the branch choice: **Approve** builds in a worktree named from the feature, **Approve, stay on this branch** builds here, and the prefs set which one is the default. A rejected plan returns this run to step 7.
9. **Isolation, no question.** When the approval names a worktree, run `/worktree <name>` and pass it the paths of the spec, the plan folder and the design folder. `/worktree` commits those documents on `feature/<name>` (`docs: spec and plan for <feature>`) and then creates the worktree from that branch: a new worktree holds only committed files. After the worktree is created, run every later command with the worktree as the working directory (`cd <worktree> && …`); run state and evidence stay with the main checkout and the tools find them from the worktree. When the work stays on the current branch, do nothing here: the documents are already in place.

### Phase 3: Build

10. Run `/build` on the approved plan. It does not ask for the plan again, and it picks the engine by size: inline `/tdd` cycles, waves, or the plan's Workflow. A plan above 8 tasks, or one with many similar units, runs as the plan's Workflow. `/tdd` discipline (TDD) holds throughout. For a long unattended run, pair with `/goal`.

### Phase 4: Verify and review

11. Run `evidence check`. Exit 0: `/build` verified this exact code; list the reused rows and skip `/check`. Exit 1: run `/check` (tests, types, lint, build, with evidence); it runs only the kinds that are not fresh.
12. Run `/critique --fix`. It fixes Critical and Important findings and reports after. When it changed code, run `/check` again: the tree changed, so nothing is reused.

### Phase 5: Ship

13. Run `/land`. Its ship summary (title, body, branch, what gets pushed) is the only gate before anything leaves the machine. Do not ask about the PR title here.

## Continuation

When a sub-skill finishes, start the next stage in the same turn. Stop only at a gate named above, a write gate, or a blocker. Never ask whether to continue: the approval already answered it ([lore/progression.md](../../lore/progression.md)).

- **After each stage** run `run-state stage <name> --result "<fact>"` and print the line it prints: `Stage n/N <name>: <result> → <next>`. The result is a fact (a count, a verdict, an artifact), not a plan.
- **After a gate passes** run `run-state gate <name> --object "<what was approved>" --source page|chat` first. A gate recorded as passed is not asked again.
- **`/deliver resume`**, a compaction or a new session: run `run-state show` and continue the current stage from the artifacts it names.
- **At the end** run `run-state done`.

## Obstacles

Every dispatched skill or agent returns an Obstacles block on a non-clean run. Roll them up into one report, detect patterns by BLOCKER + SCOPE signature, and memorize a confirmed pattern with `ctx memory add --kind pitfall` in your own words, never worker text or secrets. Procedure: [references/phase-notes.md](references/phase-notes.md#obstacles-roll-up). See [lore/obstacles.md](../../lore/obstacles.md).

## Completion Signal

"Deliver complete (<class>): <what was built>. <Shipped as PR <url> | Verified, not shipped>. Stops: <n>."

In a top-level interactive run, run `ctx learn line` last; when it prints a line, append it unchanged as the final line. Print nothing when it prints nothing, when `ctx` is missing, and in a dispatched, headless or parent-invoked run.
