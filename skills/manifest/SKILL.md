---
name: manifest
description: Full SDLC run; design, plan, build, review and ship, with approval gates sized to the work
disable-model-invocation: true
argument-hint: "[one-sentence feature description]"
---

# /manifest — size the work, then deliver it

The entry for new work. Measure the size of the request, take the smallest path that fits, and stop only at the gates that size allows. Size classes, paths and the gate budget: [lore/gates.md](../../lore/gates.md).

For work on an **existing** feature (recreate it in another app, swap the vendor behind it, redesign it), use `/transmute`. It reads the existing feature first and then drives the same spine behind a parity contract.

**Autonomy.** Gates: scope (L); design brief or spec, mockup (UI) and plan (M, L); ship summary (S, M, L). Everything else runs without asking. See [lore/autonomy.md](../../lore/autonomy.md).

**No plan mode.** The spec and plan phases write files, and plan mode blocks writes. The workspace documents are the plan. Do not enter plan mode for this run ([references/phase-notes.md](references/phase-notes.md#plan-mode)).

Model and effort: the latest model; `medium` for implementation turns, `high` for verify and review turns ([lore/models.md](../../lore/models.md)).

## Process

### Phase 0: Triage

1. **Take the request from `$ARGUMENTS`.** Only when it is empty, ask "What do you want to build?" in plain text and end the turn.
2. **Measure, do not ask.** Read the request, then run `kg blast` or a grep on what it names: how many files, roughly how many lines, is there UI, is there an open behaviour question. Apply the risk bump (auth, payments, a migration, data deletion, a public API move the work up one class). When `.workspace/shared/north-star.md` exists, read it and say so when the request does not serve it.
3. **State the verdict in one line and continue in the same turn.** Example: `Medium: 6 files, 1 new endpoint, UI. Design brief, then plan.` The user overrides by saying so ("treat it as small", "full process"). Do not ask the user to confirm the class.
4. **Take the path for the class:**

| Class | Path | Stops |
|---|---|---|
| XS | Make the change, run the check that covers it, report in two lines. No skill, no workspace file. | none |
| S | Ground with `kg` or a grep, `/ward` inline, `/certify` once, report. Stay on the current branch. Run `/seal` only when the user asks to ship. | ship summary, on request |
| M | Phases 1 to 5. | design brief, mockup (UI), plan, ship summary |
| L | Scope gate below, then phases 1 to 5. | scope, spec, mockup (UI), plan, ship summary |

5. **Scope gate, L only.** Show the scope and the decomposition into sub-features. Then call **AskUserQuestion** with header: "Scope" and options: **Approve** (one spec and one plan cover every sub-feature), **First part only** (deliver the first sub-feature now and list the rest as out of scope). End the turn at the call. A free-form "yes" is Approve. A change request arrives as free text: apply it and show the scope again.
   - On approval, write the intent file `.workspace/shared/intents/<date>-<feature>.md` (format: [references/phase-notes.md](references/phase-notes.md#intent-file-l-only)). `/conjure` commits it with the spec, and `/seal` quotes it in the PR body. M work has no intent file.

### Phase 1: Design (M, L)

6. When the design depends on outside facts you do not have (a library choice, an API's limits), run `/magic` first. Skip it otherwise.
7. Run `/conjure`. Its approval is the spec approval: **Design brief** for M, **Spec** for L, plus the mockup gate when there is UI. Do not ask about the spec again here.

### Phase 2: Plan (M, L)

8. Run `/blueprint`. Its plan approval is the only plan gate, on the page or in chat, and it carries the branch choice: **Approve** builds in a worktree named from the feature, **Approve, stay on this branch** builds here, and the prefs set which one is the default. A rejected plan returns this run to step 7.
9. **Isolation, no question.** When the approval names a worktree, run `/portal <name>` and pass it the paths of the spec, the plan folder and the design folder. `/portal` commits those documents on `feature/<name>` (`docs: spec and plan for <feature>`) and then creates the worktree from that branch, so the build, the workers and `/seal` find them there. A new worktree holds only committed files. When the work stays on the current branch, do nothing here: the documents are already in place.

### Phase 3: Build

10. Run `/orchestrate` on the approved plan. It does not ask for the plan again, and it picks the engine by size: inline `/ward` cycles, waves, or the plan's Workflow. For an L run with many similar units, use `/weave` on the plan folder. `/ward` discipline (TDD) holds throughout. For a long unattended run, pair with `/goal`.

### Phase 4: Verify and review

11. Run `/certify`: tests, types, lint, build, with evidence.
12. Run `/scrutinize`. It fixes Critical and Important findings and reports after. When it changed code, run `/certify` again.

### Phase 5: Ship

13. Run `/seal`. Its ship summary (title, body, branch, what gets pushed) is the only gate before anything leaves the machine. Do not ask about the PR title here. In a worktree the spec and plan documents are already committed (step 9); on the current branch `/seal` stages them with the feature.

## Continuation

When a sub-skill finishes, start the next phase in the same turn. Stop only at a gate named above, a write gate, or a blocker. After each phase print one line: `Phase N done: <what happened>.`

## Obstacles

Every dispatched skill or agent returns an Obstacles block on a non-clean run. Roll them up into one report for the human, detect patterns by BLOCKER + SCOPE signature, and memorize a confirmed pattern with `ctx learn --add` in your own words, never verbatim worker text and never secrets. Procedure: [references/phase-notes.md](references/phase-notes.md#obstacles-roll-up). See [lore/obstacles.md](../../lore/obstacles.md).

## Completion Signal

"Manifest complete (<class>): <what was built>. <Shipped as PR <url> | Verified, not shipped>. Stops: <n>."
