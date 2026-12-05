# Explore, clarify and the decision gate

Read this for steps 1, 2 and 4 of `/spec`. Placeholders: `<design-dir>` is `.workspace/shared/designs/YYYY-MM-DD-<feature>`, and screens live in `<design-dir>/screens/v<n>/`.

## Explore

Do this silently, before any question.

- Read the files the request names and what they touch (`kg query`), the recent git log, the specs in `.workspace/shared/specs/` and the research in `.workspace/shared/research/` (from `/research`, or a `/migrate` dossier when an existing feature is redesigned: design against its recorded UX contract).
- Take the stack and archetype from the session context. Read `.workspace/local/prefs.md` when it exists.
- When `.workspace/shared/north-star.md` exists, read it and check each approach against it. The spec carries one line, `**North star:** fits` or `**North star:** conflicts because <reason>`. Show a conflict to the user at the decision gate. Do not hide it.
- When the design depends on a library or vendor choice the repository has not made, or on an API's limits you do not know, say so and suggest `/research` first. Do not guess. A choice between options you can already compare from the code and the docs at hand is a row of the approaches table, not a research run.

Keep a note of the facts you found. The questions and the brief cite them.

## Clarify

One call, after Explore, and only for what is still open.

1. List what you must know to design this: purpose, constraints, success criteria, edge cases.
2. Strike every item the request, `$ARGUMENTS`, the repository, the preferences or the tool list answers. The stack, the test command, the display surface and the spec path are never questions.
3. For every item that is cheap to reverse, pick a default and write it under the spec's **Assumptions** with the fact it rests on ("Export is CSV only: `reports/` has no other writer"). Do not ask it.
4. Put what remains in ONE `AskUserQuestion` call: at most 4 questions, each with 2–4 options that exclude each other, a header of 12 characters or fewer, and the recommended option first with "(Recommended)" and a one-clause reason. Each question text cites one fact from Explore: "`api/limits.py` caps anonymous users at 60 requests a minute. Where does the export endpoint belong?"
5. When nothing remains, make no call and go on.

More than 4 open items means the request is not ready to design. Say which facts are missing and ask the 4 that change the design most; the rest become stated assumptions.

A dispatched run has no user. Return `NEEDS_CONTEXT: <the questions>` and stop.

## Decision gate

One approval covers the approach, the architecture, and the requirements with their acceptance criteria. It is the spec approval. The spec file is the PRD; its sections, ids and criterion patterns are in spec-format.md.

**1. Write the spec file** at `.workspace/shared/specs/YYYY-MM-DD-<feature>.md`.

- **M: the Design brief.** Goal, problem and non-goals; the approaches table; the recommended approach's architecture in a few lines and one sketch; requirements `R1…` with EARS acceptance criteria; the Assumptions list; risks. At most 60 lines, one screen of text.
- **L: the Spec.** It holds the same approaches table and architecture, with the problem, goals and non-goals, users and stories, requirements with criteria, components, error handling, testing strategy, rollout, the Assumptions list, risks and the success metric.
- **Assumptions, both sizes.** Every product default you chose without asking is one line, with the fact it rests on. This list replaces the questions you did not ask, so leave nothing out of it.

**2. Build the approaches table.** 2–3 approaches that differ in a real way. Criteria in rows, approaches in columns, the recommended approach in the first column. Above the table, one sentence: which one you recommend and why. Use numbers with units for effort and size ("about 2 days", "4 files").

**3. Sketch the architecture of the recommended approach only:** the components it adds or changes, and the main flow between them.

**4. Show it.**

- **Screens (companion or artifact page):** write `<design-dir>/screens/v1/approaches.html`. It is the decision screen: the comparison table with a radio in each column head, then the recommended approach's architecture sketch as inline SVG, then the Requirements table (every id with its criteria, copied from the spec file). No script from a CDN. The template is in visual-companion.md. Give the URL or the artifact link and a one-sentence summary per approach.
- **Text:** print the table and the sketch (a short component list and the main flow) in the chat.
- **Requirements, on every surface:** the approval covers the requirement ids, so the user must see them. Print the spec's `## Requirements` block (ids, priorities and criteria, as written in the file) in the chat message that carries the question, above the Assumptions. On the companion page the decision screen also holds them. For an L spec with more than 12 requirements, print the requirement lines with the count of criteria each has, and give the spec path for the criteria.
- **L, and any UI work:** write the screen file even in text mode, and the architecture as code (`architecture.mmd`, convention in architecture.md), so the record outlives the surface that showed it. M work without UI needs only the spec file.
- **Assumptions, on every surface:** print the Assumptions list in the chat message that carries the question, under the line "Assumed without asking; say so to change any of these:". The user overturns an assumption at this approval, not after the build.

**5. Ask once.** On the local companion the page asks instead: follow "The gate on the page" in design-mode.md and skip this call. The rest of this step is the chat gate, also when the screens are on an artifact page. Call `AskUserQuestion` with header: "Design" and one option per approach, the recommended one first:

```text
header: "Design"
question: "<the fact that decides it>. Build <feature> with <approach A>?"
options:
  "<Approach A> (Recommended)": approve the brief as shown; <one-clause reason>.
  "<Approach B>": <its main trade-off>.
  "<Approach C>": only when there is a third approach.
```

**With no parent skill, offer the hand-off in the same call.** `/spec` run by the user alone would end with a line that tells the user to type the next command. Offer the recommended approach twice instead, and keep at most 4 choices (drop a third approach before you drop these):

```text
  "<Approach A>, then plan the tasks (Recommended)": approve the brief and go on to the task plan in this turn.
  "<Approach A>, stop at the spec": approve the brief; the plan is a later step.
  "<Approach B>": <its main trade-off>.
```

Put "then plan the tasks" first when the request was to build something, and "stop at the spec" first when it asked only for a design. On the page the same choice is the second send button, **Send choice and plan the tasks** (`--then plan`, design-mode.md). Under `/deliver`, `/migrate` or another parent, show neither: the parent continues anyway.

End the turn at the call. On the next turn, read the answer. A `click` line in the events file is a selection, not an answer.

- **The recommended approach, or a free-form "yes":** approved. Go on. When the answer was "then plan the tasks" (or the second button on the page), finish steps 5 and 6 and then invoke `/breakdown` on this spec in the same turn, without the `Next:` line.
- **Another approach:** redraw the sketch for it, rewrite the affected sections of the spec file, show it and ask again with that approach first. Write a revision as `approaches-v2.html`. Never overwrite a screen.
- **Free text:** it is a change request, also when it overturns an assumption. Apply it, show the result, ask again.

After the approval, requirement ids do not move. A later change to a requirement line reopens this gate for the changed ids only: show the old and the new line, and ask once. It is the same approval of a changed object, not a new gate.

Do not ask about the spec again after this approval, here or in `/deliver`.

## Decision record (L only)

For L work, write `.workspace/shared/decisions/YYYY-MM-DD-<feature>-approach.md` after the approval. M work records the choice in the spec's Approaches section and writes no decision file.

```markdown
# Decision: <feature> approach

**Date:** YYYY-MM-DD · **Status:** accepted · **Source:** /spec decision gate
**Context:** <the problem and the constraints, 2–3 sentences>
**Options:** <each approach in one line, with its main trade-off>
**Chosen:** <the approach> because <the user's reason, or the deciding trade-off>
**Consequences:** <what this makes easier, and what it rules out>
```

One file per decision. A later reversal gets a new file with `Status: supersedes <old file>`, never an edit. The file is committed with the spec: by `/worktree` on the feature branch, or by `/land` on the current branch.
