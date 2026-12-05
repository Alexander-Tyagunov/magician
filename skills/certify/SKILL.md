---
name: certify
description: Verification loop; tests, types, lint, build, Playwright for UI; evidence before success claims. Use to verify a change is green.
effort: high
allowed-tools: Read, Grep, Glob, Bash(ugrep *), Bash(bfs *), Bash(rg *), Bash(grep *), Bash(find *), Bash(npm test *), Bash(npm run lint), Bash(npm run build), Bash(pytest *), Bash(mypy *), Bash(ruff check .), Bash(go test ./...), Bash(go vet ./...), Bash(golangci-lint run), Bash(cargo test *), Bash(cargo check), Bash(cargo clippy), Bash(mvn test), Bash(gradle test)
---

# /certify — Verification Loop

Run the full verification suite and collect evidence of passing state.

**This is tool evidence, not self-review.** Every check below is a command whose exit code and output are the proof; nothing here asks the model to re-read its own work and reassure itself. Keep it that way — current models already self-correct, so layering "double-check", "re-verify", or a dedicated verify-my-own-output subagent on top of these commands burns tokens without changing the result. The gate is the clean pass, and it does not move. See [lore/model-behavior.md](../../lore/model-behavior.md).

## Autonomy

Gates: none. Everything else runs without asking.

The check commands below are pre-approved as written; `npm test`, `pytest`, `mypy` and `cargo test` also accept arguments. A fix mode such as `--fix`, the dev server and the browser opener go through Claude Code's normal permission prompt outside auto mode ([lore/autonomy.md](../../lore/autonomy.md)).

## Required Checks (all must pass)

Run these in order. This is a **loop, not a checklist**: when a check fails because of the change under verification, fix it and re-run from the top. /certify completes only when one clean pass runs end to end with no fix in between. A failure that predates the change, or a fix that needs a decision, is reported, not fixed: say which check fails and why, and end with that state.

### 1. Tests
Run the test command for the detected stack:
- JavaScript/TypeScript: `npm test`
- Python: `pytest`
- Go: `go test ./...`
- Rust: `cargo test`
- Java: `mvn test` or `gradle test`

Required: all tests pass, no skipped tests without documented reason.

### 2. Type Check
- TypeScript: the project's own script (`npm run typecheck`, if `package.json` defines one), else the locally installed compiler `./node_modules/.bin/tsc --noEmit`
- Python: `mypy .` (if configured)
- Go: `go vet ./...`
- Rust: `cargo check`

Required: zero type errors.

### 3. Lint
- JavaScript/TypeScript: `npm run lint`
- Python: `ruff check .`
- Go: `golangci-lint run`
- Rust: `cargo clippy`

Required: zero lint errors (warnings acceptable if pre-existing). Also hold the code to the project's **documented conventions** ([lore/code-standards.md](../../lore/code-standards.md)) — a style rule the reviewer or a `code-review.md` would flag (e.g. async/await vs `.then`, import order) is a fail even when the linter is silent about it.

### 4. Build
Verify the build succeeds (if applicable), e.g. `npm run build`.

### 5. Evidence Collection
After all checks pass, write a brief evidence summary:
```
Tests: N passing, 0 failing
Types: clean
Lint: clean
Build: success
UI: golden path ok; screenshots: .workspace/local/screens/<feature>/v<n>/light-desktop.png, … (or "no UI")
```

## For UI Projects
If the project has a UI:
1. Start the dev server (e.g. `npm run dev`, `yarn dev`) with the Bash tool's background option, and read its output to find the local port (the `dev` script in `package.json` or the server's startup line; default to 3000 if neither says).
2. Open the browser to that URL: `open http://localhost:<port>` on macOS, `xdg-open http://localhost:<port>` on Linux.
3. Manually verify (or use Playwright if available):
   - [ ] Golden path works end-to-end
   - [ ] Edge cases handled gracefully
   - [ ] No console errors
   - [ ] If a `/transmute` parity contract exists (`.workspace/shared/research/<feature>-parity.md`), the **behavioral golden fixtures pass** (behavioral parity — the G1 gateway), not just the generic golden path
4. **Evidence screenshots.** With Playwright available, capture the golden path per theme and per viewport into `.workspace/local/screens/<feature>/v<n>/<theme>-<viewport>.png` as [conjure's capture.md](../conjure/references/capture.md) describes, and list the paths in the evidence summary. When an approved `/conjure` mockup exists (`.workspace/shared/designs/<date>-<feature>/screens/v<n>/`), diff the new capture against the design's screenshots with `node ${CLAUDE_PLUGIN_ROOT}/skills/conjure/scripts/screen-diff.cjs <design-screens> <build-screens>` (prompts; nothing is installed). The approved mockup is the implementation target: an unexplained change is a failing check, and a deviation listed in the spec's `**Deviations:**` line is a note. Without Playwright, write "no screenshot (Playwright unavailable)" in the summary rather than skipping the line.

While you check, re-read the background dev server's output (and the browser console, via Playwright if available) so a runtime error that appears mid-check is not missed on a one-shot glance.

## Obstacles

If this skill runs as a dispatched unit and hits something that blocks or degrades the work, do not wait for a human who is not there and do not silently ship a degraded result — return the Obstacles block from [lore/obstacles.md](../../lore/obstacles.md) (fields: STATUS, OBSTACLE, BLOCKER, SEVERITY, WORKAROUND, RECURRENCE, SCOPE, NEXT) to the caller alongside whatever you completed; interactively, say the same in prose.

## Completion Signal

Before emitting this signal, apply the verification gate ([lore/verification.md](../../lore/verification.md)): no "passing / clean / done" claim without the actual command output read **this run** — a remembered result or "should pass" doesn't count. /certify **is** the runnable suite; that discipline is the reason it exists. The evidence summary must reflect output you read from this pass, not extrapolation.

"Certify complete. Evidence: <the summary above>." Or, when a check still fails: "Certify failed: <check>: <reason>."

The signal is the evidence and nothing else. Under a parent skill (`/manifest`, `/orchestrate`, `/seal`) the parent continues from it. Standalone, the run ends here.
