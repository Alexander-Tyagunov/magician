# Spec file format

Read this for step 4 of `/spec`. One file, `.workspace/shared/specs/YYYY-MM-DD-<feature>.md`. It is the product requirements document (PRD) of the feature: there is no second document. The user approves it once, at the decision gate.

Contents: Size decides the content · Requirements and acceptance criteria · M: the Design brief, with an example · L: the Spec · Assumptions · Design Artifacts · Principles for the content.

## Size decides the content

| Section | XS, S | M: Design brief | L: Spec |
|---|---|---|---|
| Goal, Size, Status lines | no file | required | required |
| Problem and evidence | | 2–3 lines with one cited fact | required |
| Goals and non-goals, with a "Do not change" list | | at least one non-goal | required |
| Users and stories | | only when the feature is user-facing | required |
| Approaches, Architecture, Components | | required | required, plus the decision record |
| Requirements with acceptance criteria | | required | required |
| Assumptions | | required | required |
| Risks and open questions | | required | required |
| Success metric | | one line, optional | required |
| Error Handling, Testing Strategy, Rollout | | only after a risk bump | required |

- **XS and S** write no spec. The request is the requirement.
- **M** is the Design brief: at most 60 lines, so it reads on one screen. Count the lines of the file (`wc -l`); do not estimate. Keep one fact per line: one criterion per table row, one path per Components line. A brief that passes 60 lines that way has too many requirements for one brief: say so and write the L spec. It is the same single approval as before. The extra sections add no gate and no question.
- **L** is the Spec: every row, at the length the risk needs.

## Requirements and acceptance criteria

A requirement says what must be true. Its criteria say how a test or a manual check proves it.

```markdown
## Requirements
- R1 (must) <what must be true, one line>
  - R1.1 WHEN <event> THE SYSTEM SHALL <observable result>
  - R1.2 IF <unwanted condition> THEN THE SYSTEM SHALL <observable result>
- R2 (should) <one line>
  - R2.1 WHILE <state> THE SYSTEM SHALL <observable result>
```

- **Ids.** Requirements are `R1`, `R2`, …; the criteria of `R2` are `R2.1`, `R2.2`, …. Each line starts with its id, after the list dash. The plan cites these ids, so the format is exact.
- **Priority.** `(must)` or `(should)` follows the id. A `must` blocks the release. A `should` may be left out of the plan with a stated reason.
- **Criteria use EARS**, one line each, in one of five patterns. The keywords are upper case so a lint can read them.

| Pattern | Form | Use it for |
|---|---|---|
| Ubiquitous | `THE SYSTEM SHALL <result>` | what always holds |
| Event | `WHEN <event> THE SYSTEM SHALL <result>` | a response to a trigger |
| State | `WHILE <state> THE SYSTEM SHALL <result>` | behaviour during a state |
| Unwanted | `IF <condition> THEN THE SYSTEM SHALL <result>` | errors and bad input |
| Optional | `WHERE <feature or case applies> THE SYSTEM SHALL <result>` | behaviour that depends on an option |

- **Observable results only.** Give a number with a unit, a status code, a visible state or a named file. A UI criterion may cite the mockup instead of describing layout: `(mockup: <screen id>)` at the end of the line.
- **Every `must` has at least one criterion.**
- **Ids are stable once the spec is approved.** A new requirement takes the next free id. A removed requirement stays, struck through, with the date and the reason: `- ~~R3 (should) <text>~~ removed YYYY-MM-DD: <reason>`. Never renumber: the plan and the commits cite the ids.
- **A change to a requirement line after approval reopens this approval.** The plan cites the ids and is checked against the requirement lines as they were when it was written, so the plan is re-made for the changed ids. A change to any other line, such as Status, does not affect the plan.

## M: the Design brief

```markdown
# <Feature> — Design brief

**Goal:** <one sentence>
**Size:** M · **Status:** draft | approved · **Stack:** <from the session context>
**North star:** <fits | conflicts because …; omit when .workspace/shared/north-star.md does not exist>
**Problem:** <who has the problem and what it costs them, in 2–3 lines with one cited fact: a ticket, a repository fact or the user's words>
**Success metric:** <metric; baseline; target; how it is measured. Optional for M>

## Goals and non-goals
- Goal: <an outcome the Goal line does not state; omit the bullet otherwise>
- Non-goal: <what this work does not do>
- Do not change: <a file, an interface or a behaviour that must stay as it is>

## Approaches
Recommended: <approach A>, because <one sentence>.

| | <Approach A> (recommended) | <Approach B> |
|---|---|---|
| <criterion 1> | … | … |
| <criterion 2> | … | … |
| <criterion 3> | … | … |

## Architecture
<the recommended approach in 3–6 lines: components added or changed, and the main flow>

## Requirements
- R1 (must) <what must be true>
  - R1.1 WHEN <event> THE SYSTEM SHALL <observable result>

## Components
- `path/to/file.ts` (new | changed): <one responsibility>

## Assumptions
- <a product default you chose instead of asking>: <the fact it rests on>

## Risks and open questions
- Risk: <what could go wrong>. <what limits it>
- Open questions: none
```

The table has three to seven rows, one criterion each: the rows that separate the approaches. The decision screen shows the same rows. In a brief, Problem and Success metric are one field each in the header. Add `## Users and stories` after the goals when the feature is user-facing: one line per story, "As <who> I want <what> so that <why>". Add Error Handling, Testing Strategy and Rollout from the L format only when triage applied a risk bump. Open questions must read `none` at the gate: resolve each one in the Clarify step or turn it into an assumption.

### Example

A complete brief of 43 lines. It has all five criterion patterns and one criterion that cites the mockup. `tests/claude/test_prd_coverage.py` lints it, and a second, longer brief, against the rules above.

```markdown
# CSV export — Design brief

**Goal:** A user downloads the rows of the current report filter as one CSV file.
**Size:** M · **Status:** approved · **Stack:** Next.js, Postgres
**Problem:** Analysts copy the reports table by hand into a spreadsheet. Ticket OPS-412 counts 14 export requests in one quarter.
**Success metric:** export requests in the ops queue; baseline 14 a quarter; target 0; counted by ticket label.

## Goals and non-goals
- Non-goal: Excel or PDF output, and scheduled exports.
- Do not change: the row order of `src/reports/query.ts`; the `/api/reports` response.

## Approaches
Recommended: a streaming endpoint, because memory stays flat at any row count.

| | Streaming endpoint (recommended) | Build the file in the browser |
|---|---|---|
| Rows supported | any | about 10,000 |
| Peak memory | 12 MB at any row count | grows with the row count |
| Effort | about 1 day, 3 files | about 0.5 day, 2 files |

## Architecture
`ExportButton` opens `GET /api/reports/export`. The route pipes a CSV stream that reads the report query in pages of 1,000 rows.

## Requirements
- R1 (must) The export holds every row of the current filter.
  - R1.1 WHEN the user requests an export THE SYSTEM SHALL respond with a `text/csv` attachment whose first line is the column header.
  - R1.2 WHERE a field holds a comma, a quote or a line break THE SYSTEM SHALL quote the field as RFC 4180 defines.
  - R1.3 IF the filter query is invalid THEN THE SYSTEM SHALL respond with status 400 and send no file.
- R2 (must) Export memory does not grow with the row count.
  - R2.1 THE SYSTEM SHALL hold at most 1,000 rows in memory during an export.
- R3 (should) The page offers the export only when there are rows to export.
  - R3.1 WHILE the table is empty THE SYSTEM SHALL show the Export button disabled (mockup: reports-toolbar).

## Components
- `src/reports/csv/stream.ts` (new): report rows to CSV lines
- `src/app/api/reports/export/route.ts` (new): the export endpoint

## Assumptions
- The columns are the table's visible columns: `ReportsTable.tsx` defines no others.

## Risks and open questions
- Risk: a slow client holds a database cursor open. The stream honours backpressure.
- Open questions: none
```


## L: the Spec

The same sections as the brief, each in full, then the detail a multi-session build needs.

```markdown
# <Feature> Spec

**Goal:** <one sentence>
**Size:** L · **Status:** draft | approved
**Archetype:** <from the session context>
**Stack:** <from the session context>
**North star:** <fits | conflicts because …; omit when .workspace/shared/north-star.md does not exist>

## Problem and evidence
<who has the problem, what it costs them, and the facts that show it, each with its source>

## Goals and non-goals
- Goal: <an outcome>
- Non-goal: <what this work does not do>
- Do not change: <a file, an interface or a behaviour that must stay as it is>

## Users and stories
- As <who> I want <what> so that <why>

## Approaches
<the table, recommended first, with the one-sentence reason>

## Architecture
<2–3 paragraphs; link `architecture.mmd` when it exists>

## Requirements
- R1 (must) <what must be true>
  - R1.1 WHEN <event> THE SYSTEM SHALL <observable result>

## Components
- `path/to/file.ts` (new | changed): <one responsibility>

## Error Handling
<one failure case per external call or user input>

## Testing Strategy
<the test command or framework the project already uses, and what is covered>

## Rollout
<the order of release steps, the flag or migration, and how to roll back>

## Assumptions
- <a product default you chose instead of asking>: <the fact it rests on>

## Risks and open questions
- Risk: <what could go wrong>. <what limits it>
- Open questions: none

## Success metric
<metric; baseline; target; how and when it is measured>
```

## Assumptions (both sizes)

The list holds every product decision this session made without asking: a default from the Clarify step, and any behaviour the request left open that you settled yourself (which columns an export has, when a shared link expires, how often a schedule runs).

- One line per decision, with the fact it rests on: "Shared links expire after 7 days: `auth/session.ts` uses the same lifetime."
- Leave out what the request or the repository already settles. That is a fact, not an assumption.
- Write the one line `none` when you chose nothing.
- The decision gate shows the list with the brief or the spec, so the user can overturn any line there. An overturned line is a change request: update the spec and ask the gate again.

## Design Artifacts (added after the mockup gate, both sizes)

```markdown
## Design Artifacts

**Screens:** `.workspace/shared/designs/YYYY-MM-DD-<feature>/screens/`
**Approved mockup:** `v<n>/mockup[-v<m>].html` (the implementation target)
**Screenshots:** <paths, or "none">
**Deviations:** none
```

The approved mockup is the implementation target. During the build, UI tasks read the approved HTML for layout, typography and components. When the build must deviate, replace `none` in **Deviations** with one line per deviation and its reason. Text-only designs omit the section.

## Principles for the content

- Each unit has one responsibility and one interface.
- Prefer small focused files.
- YAGNI: no feature the user did not request.
- Every component can be verified on its own.
