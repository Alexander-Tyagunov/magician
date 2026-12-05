# The close — spec write-up, design-only close, the L commit, sharing

Read this for step 6 of `/spec`. The approvals are done; nothing here asks the user anything. Placeholder: `<design-dir>` is `.workspace/shared/designs/YYYY-MM-DD-<feature>` (`.workspace/shared/mockups/…` with `--design-only`).

## Finish the spec

The spec file was approved at the decision gate. Do not ask about it again.

- Set the spec's `**Status:**` line to `approved`. A plan depends only on the requirement lines, so this edit leaves a plan valid.
- When a mockup was approved, fill the spec's **Design Artifacts** section: the approved HTML and CSS pair in `<design-dir>/screens/v<n>/`, the architecture file when one exists, and the screenshot paths. The approved mockup is the implementation target. During the build, UI tasks read the approved HTML for layout, typography and components, and report any deviation in the spec's `**Deviations:**` line.
- Grade the spec against the rubric once more and fix what the mockup step changed.
- Stop the companion when it runs: `${CLAUDE_SKILL_DIR}/scripts/vc-stop.sh <design-dir>`.

## When the spec is committed

- **M:** do not commit. The spec ships with the feature. When the build runs in a worktree, `/worktree` commits the spec, the plan folder and the design folder on the feature branch after the plan approval, because a new worktree holds only committed files. When the build stays on the current branch, `/land` stages them with the code.
- **L:** commit now, because the plan and several build sessions read the spec from the branch.

```bash
git add .workspace/shared/specs/YYYY-MM-DD-<feature>.md
git add .workspace/shared/decisions/YYYY-MM-DD-<feature>-<decision>.md
git add .workspace/shared/intents/YYYY-MM-DD-<feature>.md
git commit -m "docs: add spec for <feature>"
```

Run one `git add` per file, and only for a file that exists: `git add` of a missing path fails and stages nothing. Repeat the decisions line once per decision record. Run the intents line only when `/deliver` wrote an intent file. Stage nothing else. Claude Code asks before each `git add` (only the commit is pre-approved). If the user declines, stop without committing and say the spec is uncommitted.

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
