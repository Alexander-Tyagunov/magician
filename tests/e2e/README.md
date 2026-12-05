# tests/e2e — local-only browser checks

These Playwright scripts drive the real `plan.html` in headless Chromium. They are **local only**:
`scripts/gate.sh` never runs them and CI has no browser. Run them before a release that touches
`tools/plan-render` or `tools/companion`.

```
node tests/e2e/plan_walkthrough.spec.js
# playwright installed globally: NODE_PATH="$(npm root -g)" node tests/e2e/plan_walkthrough.spec.js
```

Needs Node ≥ 18 and `playwright` resolvable from `require('playwright')` with a Chromium build
(`npx playwright install chromium`). Exit code is the number of failed checks capped at 1; each
check prints `ok` or `FAIL — <detail>`.

## `plan_walkthrough.spec.js`

| Part | What it covers | Skips when |
|---|---|---|
| 1 Static (`file://`) | the step table (one row per step, the selected row, J / K, Up, a click on a row, the review mark in the row), keyboard map (← → Space A C E D H ? Esc), skip link first in the tab order, review tally, the change sheet composing a `T1: …` chat line, plan document dialog, Present mode (Space opens it and plays under reduced motion, Esc and the Present button close it, `#play` is clicked only inside it) | never |
| 3 Artifact (mock) | `--transport artifact` with an in-page stand-in for `claude.use("db")`: one `events` document per toolbar action, `state/current` and `plan/current` snapshots driving the revising ring, the v2 hot-swap and the "what changed" block, `invalid_argument` ⇒ read-only controls, `null` capability ⇒ static with the "Artifact without a database — reply in chat" notice; a `/1` plan has no coverage panel | never (the real capability exists only inside the Artifact host; this part proves the page-side contract) |
| 2 Live (companion) | starts `tools/companion/vc-start.sh <dir> e2e --plan`, opens the served page, posts a change request from the toolbar, writes a `plan.json` v2 + `state.json` revision into the plan dir as `/breakdown` would, asserts the v2 badge and the diff block, approves the plan, asserts `plan.approved` in `events.jsonl`, the status line "Sent to Claude, continuing", the disabled step buttons and that the nonce is sent but not stored, stops the server | `tools/companion/vc-start.sh` missing or `node` absent |
| 2b Live, answered in the terminal | a second companion; `wait-event resolve <state> --gate plan --choice approve`, then Approve plan on the page: `409`, "Already answered in the terminal", every review control disabled, no `plan.approved` from the page | the companion, `wait-event` or `node` missing |

Everything runs in a temp dir that is deleted afterwards; the companion listens on 127.0.0.1 only.
