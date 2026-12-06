# tests/e2e — local-only browser checks

These Playwright scripts drive the real `plan.html` and the real design page of `/spec` in headless Chromium. They are **local only**:
`scripts/gate.sh` never runs them and CI has no browser. Run them before a release that touches
`tools/plan-render` or `tools/companion`.

```
node tests/e2e/plan_walkthrough.spec.js
# playwright installed globally: NODE_PATH="$(npm root -g)" node tests/e2e/plan_walkthrough.spec.js
# last full run (6.0.0 final round): 117 passed, 0 failed
node tests/e2e/design_page.spec.js
# last full run (6.0.0 final round): 58 passed, 0 failed
```

Needs Node ≥ 18 and `playwright` resolvable from `require('playwright')` with a Chromium build
(`npx playwright install chromium`). Exit code is the number of failed checks capped at 1; each
check prints `ok` or `FAIL — <detail>`.

## `plan_walkthrough.spec.js`

| Part | What it covers | Skips when |
|---|---|---|
| 1 Static (`file://`) | the step table (one row per step, the selected row, J / K, Up, a click on a row, the review mark in the row), keyboard map (← → Space A C E D H ? Esc), skip link first in the tab order, review tally, the change sheet composing a `T1: …` chat line, plan document dialog, Present mode (Space opens it and plays under reduced motion, Esc and the Present button close it, `#play` is clicked only inside it) | never |
| 3 Artifact (mock) | `--transport artifact` with an in-page stand-in for `claude.use("db")`: one `events` document per toolbar action, `state/current` and `plan/current` snapshots driving the revising ring, the v2 hot-swap and the "what changed" block, `invalid_argument` ⇒ read-only controls, `null` capability ⇒ static with the "Artifact without a database — reply in chat" notice; a `/1` plan has no coverage panel | never (the real capability exists only inside the Artifact host; this part proves the page-side contract) |
| 2 Live (companion) | starts `tools/companion/vc-start.sh <dir> e2e --plan`, opens the served page, posts a change request from the toolbar, writes a `plan.json` v2 + `state.json` revision into the plan dir as `/breakdown` would, asserts the v2 badge and the diff block, approves the plan, asserts `plan.approved` in `events.jsonl`, the status line "Sent to Claude. If the session stays idle, reply in the terminal.", the disabled step buttons and that the nonce is sent but not stored, stops the server | `tools/companion/vc-start.sh` missing or `node` absent |
| 2b Live, answered in the terminal, then a click | a second companion; the page's stream and state poll are cut so that it has not heard of the answer; `wait-event resolve <state> --gate plan --choice approve`, then Approve plan on the page: `409`, "Already answered in the terminal", every review control disabled, no `plan.approved` from the page | the companion, `wait-event` or `node` missing |
| 2c Live, answered in the terminal, no click | `wait-event resolve … --choice approve-stay` while the page is open: the page says "Answered in the terminal" by itself and turns read-only; a reload says the same; the page posted nothing | as 2b |
| 2d Approve choices and a re-plan | the default buttons (Approve plan, Approve, stay on this branch) and the `approve-stay` choice in the event and the marker; stop, plan v2 in the same folder, start with `--options approve-build,approve,approve-stay`: the v1 answer is history, a reader times out instead of reading the old approval, three approve buttons with Approve and build primary, the layout at 390 px, the v2 approval is accepted with `approve-build`; then plan v3 while the page stays open: its buttons come back and Approve plan sends `approve` for v3 | as 2b |

Everything runs in a temp dir that is deleted afterwards; the companion listens on 127.0.0.1 only.

## `design_page.spec.js`

The companion's page around a `/spec` screen: the gate controls, then the screen in a sandboxed frame. One companion (`tools/companion/vc-start.sh <dir> e2e`), gates opened and answered with `tools/companion/wait-event` as the skill does. Skipped when the companion or `node` is missing.

| Part | What it covers |
|---|---|
| 1 Decision screen | the screen renders in the frame, the frame has no `allow-same-origin`, Send choice is disabled until an option is picked in the screen, a second pick replaces the first, the frame fills the window at 1280, the screen has an opaque origin and can neither read the page, answer the gate nor read the nonce, no event before the button, "Sent to Claude. If the session stays idle, reply in the terminal.", every control disabled, `wait-event` returns the choice with `source: page` |
| 2 Mockup | the next screen and the next gate load by themselves; at 1440, 700 and 390 wide the frame is as wide as the window, takes all the height under the gate bar, scrolls inside while the page does not, and every gate control is inside the window (a frame 150 px high was the 6.0 defect this spec exists for); feedback is sent, the field clears and the gate stays open; Approve |
| 3 Answered in the terminal | `wait-event resolve` while the page is open: "Answered in the terminal" with no click, every control disabled, the same after a reload, nothing posted by the page; `--then plan` shows "Approve and plan the tasks" |
| 4 409 | the page has not heard of the terminal answer and the user clicks Approve: HTTP 409, "Already answered in the terminal", controls disabled, no event written, the terminal answer stands |
| 5 The end | `wait-event done`: "Done here. You can close this tab." and no answer control |
