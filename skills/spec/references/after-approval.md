# The close — spec write-up, design-only close, when the spec is committed, sharing

Read this for step 6 of `/spec`. The approvals are done; nothing here asks the user anything. Placeholder: `<design-dir>` is `.workspace/shared/designs/YYYY-MM-DD-<feature>` (`.workspace/shared/mockups/…` with `--design-only`).

## Finish the spec

The spec file was approved at the decision gate. Do not ask about it again.

- Set the spec's `**Status:**` line to `approved`. A plan depends only on the requirement lines, so this edit leaves a plan valid.
- When a mockup was approved, fill the spec's **Design Artifacts** section: the approved HTML and CSS pair in `<design-dir>/screens/v<n>/`, the architecture file when one exists, and the screenshot paths. The approved mockup is the implementation target. During the build, UI tasks read the approved HTML for layout, typography and components, and report any deviation in the spec's `**Deviations:**` line.
- Grade the spec against the rubric once more and fix what the mockup step changed.
- Stop the companion when it runs: `${CLAUDE_SKILL_DIR}/scripts/vc-stop.sh <design-dir>`.

## When the spec is committed

One rule for M and L: `/spec` does not commit. The branch is chosen at the plan approval, which comes later, and a spec committed now would sit on the wrong branch when the build goes to a worktree.

- **The build runs in a worktree:** `/worktree` commits the feature's documents on the feature branch after the plan approval, because a new worktree holds only committed files: the spec, the plan folder, the design folder, and for L the decision records under `.workspace/shared/decisions/` and the intent file under `.workspace/shared/intents/`.
- **The build stays on the current branch:** `/land` stages the same paths with the code.
- **`.workspace/` is git-ignored (the Private workspace mode of `/setup`):** nothing is committed and nothing can be. The documents stay in the working folder, and the build stays on the current branch, where it can read them.
- **A standalone `/spec` whose user wants the spec committed now:** say the two commands (`git add <spec path>`, then `git commit`); run them only when asked.

## Design-only close (`--design-only`)

There is no spec and no plan. After the mockup is approved:

1. Write `<design-dir>/design-notes.md`:

```markdown
# <Feature> Design Notes

**Date:** YYYY-MM-DD
**Direction:** <the three lines stated before the mockup>
**Screens:** screens/v<n>/
**Approved mockup:** screens/v<n>/mockup[-v<m>].html + .css
**Screenshots:** .workspace/local/screens/<feature>/v<n>/ (light and dark, per viewport)

To reuse this design, name this folder when you start the design of the feature.
```

2. Stop the companion: `${CLAUDE_SKILL_DIR}/scripts/vc-stop.sh <design-dir>`.
3. Say where the mockup is: "Mockup saved to `<design-dir>`. Open `screens/v<n>/mockup.html` in a browser to review it."

## Closing message

State the result (the Completion Signal in SKILL.md). Add at most these one-line offers, as statements, never as questions:

- When the repository has its own component library: "`/design-sync` publishes this repository's design system to claude.ai as a Design System artifact, so later designs use your components."
- When the design was shown only locally and the session has the Artifact tool: "I can publish the mockup as a private artifact page to share with your team."

Publishing is the user's call. An artifact starts private to the account. A public link is an outward action: confirm it explicitly, and never publish secrets, credentials or internal code or data.
