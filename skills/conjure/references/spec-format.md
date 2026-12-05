# Spec file format

Read this for step 4 of `/conjure`. One file, `.workspace/shared/specs/YYYY-MM-DD-<feature>.md`, in one of two sizes. The user approves it once, at the decision gate.

## M: the Design brief

Short enough to read on one screen.

```markdown
# <Feature> — Design brief

**Goal:** <one sentence>
**Stack:** <from the session context>
**North star:** <fits | conflicts because …; omit when .workspace/shared/north-star.md does not exist>

## Approaches
Recommended: <approach A>, because <one sentence>.

| | <Approach A> (recommended) | <Approach B> |
|---|---|---|
| <criterion> | … | … |

## Architecture
<the recommended approach in 3–6 lines: components added or changed, and the main flow>

## Components
- `path/to/file.ts` (new | changed): <one responsibility>

## Acceptance criteria
- <a bullet a test or a manual check can prove>

## Assumptions
- <a default you chose instead of asking, or "none">
```

## L: the Spec

The same opening, then the detail a multi-session build needs.

```markdown
# <Feature> Spec

**Goal:** <one sentence>
**Archetype:** <from the session context>
**Stack:** <from the session context>
**North star:** <fits | conflicts because …; omit when .workspace/shared/north-star.md does not exist>

## Approaches
<the table, recommended first, with the one-sentence reason>

## Architecture
<2–3 paragraphs; link `architecture.mmd` when it exists>

## Requirements
- <requirement a test or a manual check can prove>

## Components
- `path/to/file.ts` (new | changed): <one responsibility>

## Error Handling
<one failure case per external call or user input>

## Testing Strategy
<the test command or framework the project already uses, and what is covered>

## Assumptions
- <a default you chose instead of asking, or "none">
```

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
