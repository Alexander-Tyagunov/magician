# `plan.html` — the walkthrough

`plan-render html` turns `plan.json` into one self-contained page: inline CSS and JS, the plan
inlined as JSON, a Content-Security-Policy that forbids every remote load, no fonts or libraries
fetched. It opens from `file://`, from a GitHub or Confluence attachment, or from any static host,
and sends nothing anywhere. The theme follows the system (`prefers-color-scheme`); `--theme light`
or `--theme dark` fixes it, and the **Keys and theme** panel has an override. Light and dark are one
design: the same tokens with two value maps, shared with the `/spec` companion frame
(`tools/companion/frame-template.html`; `tests/claude/test_view_style.py` keeps the two copies
identical and lints both pages).

## Layout

```
Header    title; one sentence: "Plan version 1, 7 steps in 3 waves, 3 can run in parallel, about
          2.3 hours. Review state: in review; 7 pending."; one status line after a click that the
          session acts on ("Sent to Claude. If the session stays idle, reply in the terminal.")
          [Ask Claude] [Show plan document] [Reject plan] [Approve plan]
Controls  [Previous] [Next]  Step i / n, T<id> <layer>      [Present] [Expand all steps] [Keys and theme]
Steps     left column: a table with one row per step (id, title, wave, kind, risk, review state, and
          for a `magician.plan/2` plan the requirement ids it covers) under an Overview row (Step 0).
          The selected row has `aria-selected="true"` and an accent rule on its left edge
Detail    right column, for the selected row: one line of plain text (id, kind, layer, wave, parallel
          or sequential), title, intent, review buttons, then covers (`/2`), files (create / modify /
          test), Red test and its run command, Green sketch (monospace), verify commands, risk and
          rollback, effort, depends on, touches, and "What changed from v1 to v2" after a revision
Coverage  `/2` plans only, under the step table: "Requirement coverage", one row per requirement with
          the steps that cover it and the criteria they cite. A requirement without an active step
          starts with the word "Warning:" (no step, not planned with its reason, or only deferred steps)
Figures   under the step table: the figures for the selected step (below)
Map       full width under both columns: one row per layer, separated by a hairline, with the layer
          name as a text label; components as outlined boxes, edges as arrows; the selected step's
          `touches` boxes get a 2 px accent outline; a component with exists: false has a dashed
          outline and "+" before its name; legend
All steps every step in order, read-only; hidden until "Expand all steps", always shown in print
Footer    sources S1…Sn; transport note; version history (v1, v2, …)
```

The step table is the way to read and review a plan: at 1440×900 the first viewport holds the title,
the review state, the table and the start of the selected step's intent and files. Select a row with
a click, with `J` / `K` or Left / Right from anywhere, or with Up / Down while the table has focus;
Enter moves focus to the detail. The table scrolls inside its card when a plan has more rows than
fit, with the column heads kept in view.

The two columns stack to one below 1008 px, in the order table, detail, coverage, figures, map; below
720 px the table keeps the id, title, risk and review columns only. Every control is reachable by
keyboard and has a visible focus ring. Buttons are 32 px high with 8 px gaps, and 44 px under a
coarse pointer; the wave tabs are 44 px. The step title and the progress text are live regions; the
map has a text description for screen readers. Nothing moves on load.

Only two things are drawn as marks (a word in the state colour inside a thin outline): the review
state (`pending`, `approved`, `changed, review again`, `deferred`, `edited by you`, `revising`) and
the risk level, both in the detail. In the table the same two are a coloured word (`changed`,
`edited`), and ids, kinds, layers and waves are plain text. No text is smaller than 12 px.

## Print

Printing (or "Save as PDF") needs no preparation: the controls, the Ask Claude panel and the
single-step card are hidden, and every step is printed in order with its review state, on a white
background, with no step split across pages where it fits.

## Present mode

**Present** (or `P`) switches the page to a stepped walkthrough for showing the plan to other
people: the step table and the coverage panel give way to the wave timeline, the map moves to the
top, and **Play**, **Restart** and **Speed** appear next to Previous and Next. **Close
presentation**, `P` or Esc returns to the review view; the selected step stays selected.

**Step 0, the overview,** shows `context.summary`, the stack, the Global Constraints, the
architecture map with every existing component in neutral, and the blast radius from `kg blast`.
**Play** walks the steps in `plan.md` order: the touched boxes take the accent outline, the timeline
cursor moves across waves, the detail shows the step. Space starts Play from either view (it opens
Present mode first) and pauses it. Dwell is adaptive: 4 s plus 0.5 s per 40 words of the detail,
clamped to 4–10 s at 1×, halved at 2×, doubled at 0.5×; a thin progress line on the current wave tab
shows the remaining dwell. Deferred steps carry the "deferred" mark and are skipped by Play (Next and
Previous still reach them). With `prefers-reduced-motion` the dwell progress line and the revising
spinner are off; Play still waits the dwell before advancing.

## Figures panel

| Step | Figures panel shows |
|---|---|
| Context (Step 0) | Blast radius by directory, then the plan-level figures below |
| any step with `diff_sketch` | The sketch, with `-`/`+` lines coloured |
| `verify` kind, or `tests` layer | One sentence on the test cycle (failing test, pass, simplify) |
| any step with `infographic` | The step's own figures (a table under four values, else bar / line / pie) |
| every step | The critical-path Gantt with the current step highlighted |

Empty state: "This step has no figures to show."

### Plan-level charts (Step 0)

Rendered only when the data exists; an absent chart is correct, not a bug. A series of fewer than
four values is never drawn: it is a short table with a caption (two numbers do not need a chart).

| Chart | Source | Shown when |
|---|---|---|
| Tasks per wave (bar) | `waves` | at least 2 waves |
| Effort by layer (donut) | `steps[].layer` × `effort.minutes` | at least 2 layers carry effort |
| Parallel vs sequential (bar) | `steps[].parallel` | always |
| Blast radius (horizontal bars) | `context.blast` | `kg blast` ran |
| Critical path (Gantt) | `waves`, `depends_on`, `effort` | at least 3 steps |
| Risk matrix (3×3 grid of dots) | `risk.level` × `effort` | at least one medium or high risk |
| Per-step custom (bar / line / pie) | `step.infographic` | declared by the planner |

A drawn chart is inline SVG at its natural size (text stays 12 px or larger) with a title, a
description and a hidden data table for screen readers; series are told apart by pattern as well as
colour, at most 6 per chart.

## Transports — how the toolbar reaches the session

`plan-render html --transport auto|local|artifact|static` (default `auto`; `--static` is
`--transport static`) sets `data-review` on the page. The page picks the transport once, at load:

| Transport | When | Events go | State comes from |
|---|---|---|---|
| **local** | the companion served the page and injected `window.__MAGICIAN_LIVE = {v, token, base, gate, nonce}` | `POST <base>/events` (JSON ≤ 8 KB) | `GET <base>/state` polled (ETag / 304) every 2 s while a step is revising, 10 s otherwise; `EventSource(<base>/events-stream)` when available; `GET <base>/plan.json` on a new version |
| **artifact** | no `__MAGICIAN_LIVE`, and `window.claude.use` exists (the page runs as a Claude Artifact) | `db.collection("events").add({…event, ts})` — one document per event | `db.doc("state/current").onSnapshot` (same shape as `state.json`) and `db.doc("plan/current").onSnapshot` (the plan JSON) |
| **static** | neither, or `--static` | nowhere — every send composes a chat line (`T7: …`, `plan: …`) and copies it | nothing; marks stay in the tab |

`auto` tries local, then artifact, then static. `--transport artifact` on a page that is not inside an
Artifact host (no `claude.use`), or whose `claude.use("db")` resolves `null`, falls back to static
and says so in the helper: "Artifact without a database — reply in chat". The page never declares
capabilities itself — the skill declares `db` through the Artifact tool, writes `plan/current` and
`state/current` with `db_write`, and reads the `events` collection with `db_list`/`db_query`; the
owner deletes the artifact after the review (nothing is pruned page-side). The artifact page loads
nothing from the network either (same CSP; the capability runtime is same-origin), so the plan
document dialog keeps the pre-rendered Markdown.

## Review toolbar

Each step card has **Approve**, **Request change**, **Edit** and **Defer**, and the header has
**Approve plan** and **Reject plan**. Every action is an event of the §6.2 schema (below). The Ask
Claude transcript records every event the page sent, in order, and every reply from the session.

### Static mode

In a static page the actions keep local marks, summed in the header sentence
("3 approved, 1 deferred, 8 pending", updated on every mark) so a reviewer can work through the plan, and every "send" action explains that the
page is static and copies a chat line to the clipboard instead: `T7: use a managed Redis instead of
self-hosted`, `T7: defer (with T9)`, `T7: edit intent — …`, or for the header actions `plan:
approved v1 — defer T4` and `plan: rejected — <reason>`. Nothing leaves the page; the chat gate
(`AskUserQuestion` in `/breakdown`) is where the decision is made. The reviewer pastes those lines
into chat and `/breakdown` revises `plan.json`, bumps `version` and re-renders. **Edit** changes the
step's `intent` only (the text goes verbatim into `plan.md` under **Reviewer edit:**). The footer
reads "Static page: review marks stay in this tab. Reply in chat to change the plan"; the Ask Claude
panel's status line reads "Static: this page cannot reach the session. Reply in chat, for example
“T7: use managed Redis”".

### Live modes (local and artifact)

- **Approve** (`A`) toggles `step.review {step, status: approved|pending}`; **Defer** (`D`) opens the
  confirm sheet (dependents listed) and sends `step.review {status: deferred}` for the step and each
  dependent; un-defer sends `pending`.
- **Request change** (`C`) sends `step.change_request {step, text, v}` and the card switches to the
  **revising** state: a small ring, "Claude is revising T7", the elapsed time "00:42" (counted from the request, or from
  `state.revising.started_at` once the session confirms), `role="status"`, the whole card
  `aria-busy="true"`, the four review buttons disabled, Play paused. The page polls every 2 s. Other steps stay
  reviewable. After **10 minutes** without a revision the ring becomes a static notice "Waiting for
  Claude — check the session" (no spinner forever).
- **Edit** (`E`) sends `step.edit {step, fields: {intent}, v}` and shows the same revising state until
  the session integrates the edit.
- **Hot-swap.** When `state.version` is greater than the page's version the page fetches `plan.json`
  (local) or takes the `plan/current` document (artifact), diffs every step against the version it
  holds — one level of nesting, sorted field names, exactly the order `plan-render diff` prints, minus
  `review.*` — and replaces the step objects in place: a changed step gets a **v<n>** badge
  (`data-badge="version"`), `review.status = changed` (the "changed, review again" mark and a note with a left rule) and a
  **What changed from v1 to v2** block at the end of the step detail: a field / before / after table plus the
  `history[].summary` and `diff` the skill wrote. Steps the state lists in `changed` are marked the same
  way. The page jumps to the step it was waiting on. Local marks on unchanged steps survive. The page
  never reloads; the plan document dialog notes that it still shows the originally rendered version.
- **Stale events.** Every event carries `v`. If the state announces a newer version while a step is
  being marked, the event is not sent and the transcript says so; stream lines with an older `v`
  are ignored with a notice. A `step.review` for a step the session revised afterwards is answered
  by the session through `state.notice` ("T7 changed since your approval — review v2").
- **Approve plan** (header): always enabled while `status` is `draft`/`in_review` and no revision is
  in flight (a confirm sheet lists unreviewed steps); sends `plan.approved {v, steps: {T1: approved, …,
  T4: deferred}}` with every step's final status. **Reject plan** sends `plan.rejected {v, reason}`.
- **After a click.** The local transport sends `nonce: LIVE.nonce` with every event. When the companion
  accepts an approval, a rejection, a change request or an edit, the header status line reads "Sent to
  Claude, continuing"; after an approval or a rejection the step buttons are disabled, because the gate
  is answered. `409` means the plan was answered first somewhere else: the line reads "Already answered
  in the terminal" (`source: chat`) or "Already answered", and every review control is disabled. `403`
  reads "This page is out of date. Reload it." When the event stream closes after an approval the line
  reads "Done here. You can close this tab."
- **Ask Claude panel** (`H`): the status line starts with "Live:" or "Artifact:"; scope **This step** sends `step.change_request`, **Whole plan** sends
  `plan.change_request {text, v}`. `state.hint` (Claude's suggestion, shown once per distinct text),
  `state.notice` (system line) and every `state.messages[]` entry (Claude's replies, shown once per
  `ts+text`) land in the transcript; `#livenote`, a visually-hidden `role="status"` region, announces
  them even while the panel is closed.
- **Read-only.** In artifact mode a write rejected with `invalid_argument` (or a revoked/absent
  capability) turns every control read-only with a notice — the viewer can still read and comment on
  the artifact. Writes are serialised (one at a time); each event document is ≤ 8 KB.

### Events the page sends (`events.jsonl` lines / `events` documents)

| `type` | fields |
|---|---|
| `step.review` | `step`, `status` ∈ approved \| deferred \| pending, `note?` |
| `step.change_request` | `step`, `text` (≤ 2,000 chars) |
| `step.edit` | `step`, `fields` ⊆ {intent, files, verify, red.code} |
| `plan.change_request` | `text` |
| `plan.approved` | `steps` map `{id: approved \| deferred \| edited}` |
| `plan.rejected` | `reason` |

Every event also carries `id` (page sequence), `v` (the plan version the page holds) and `ts`
(ISO 8601). The companion re-validates and stores its own `id`; the artifact document is the event
as sent. All of it is untrusted text for the session (design §6.2).

## state.json

The session writes `<state_dir>/state.json` (local) or the `state/current` document (artifact)
after every event it handles; the page reads it and nothing else. Write exactly this shape:

```json
{
  "version": 2,
  "status": "in_review",
  "revising": {"step": "T7", "started_at": "2026-11-01T22:02:48Z"},
  "changed": ["T7", "T9"],
  "hint": "Every step is reviewed — approve the plan from the header",
  "notice": "T4 changed since your approval — review v2",
  "messages": [{"ts": "2026-11-01T22:03:10Z", "text": "Revising T7: switching to managed Redis; T9 follows."}],
  "steps": {"T1": {"review": "approved"}, "T7": {"review": "changed"}, "T4": {"review": "deferred"}}
}
```

| field | type | meaning |
|---|---|---|
| `version` | int | the `plan.version` currently on disk / in `plan/current`; when it exceeds the page's version the page loads the new plan and hot-swaps |
| `status` | `draft` \| `in_review` \| `approved` \| `rejected` | the plan status; `approved`/`rejected` ends the review |
| `revising` | `{step, started_at}` or `null` | the step being rewritten (ring + 2 s polling) and when it started (ISO 8601); `null` when idle; `{"step": "plan", …}` for a whole-plan request |
| `changed` | `[id, …]` | steps the last revision touched; the page marks them `changed` (re-review) — normally the same ids whose `review.status` is `changed` in `plan.json` |
| `hint` | string | Claude's suggestion to the reviewer (shown as a Claude line once per distinct text; `""` for none) |
| `notice` | string | a system notice (dropped stale event, ignored review, error; shown once per distinct text; `""` for none) |
| `messages` | `[{ts, text}, …]` | Claude's replies, append-only, in order; the page shows each entry once (keyed by `ts` + `text`); keep the list bounded (last 50) |
| `steps` | `{id: {review: status}}` | the review status per step as the session knows it: `pending` \| `approved` \| `deferred` \| `edited` \| `changed` \| `revising` (`{id: "<status>"}` and `{id: {status}}` are read too) |

Rules the page relies on: write the whole document each time (atomic replace); bump `version`
only after `plan.json`, `plan.md` and `plan.html` are rendered for that version (the page fetches
`plan.json` as soon as it sees the new number); set `revising` before starting a rewrite and clear
it in the same write that bumps `version`; never put page-sent text into `hint`/`notice` unescaped
from a shell — they are plain strings the page HTML-escapes.

**Show plan document** opens a dialog with `plan.md` rendered as HTML (headings, tables, task
lists, code, the wave and dependency graph as pre-rendered SVG), with **Copy plan** (raw Markdown)
and **Close**. It is the same text `/build` executes.

## Ask Claude panel

The **Ask Claude** button in the header opens a column docked on the right (above the page on a
narrow screen). It is not a floating button and it covers nothing. The panel shows the connection
line (it starts with "Static:", "Live:" or "Artifact:") and the transcript: every event the page
sent, every Claude reply (`state.messages`, `state.hint`), every system notice. The message box has
a scope switch (**This step** / **Whole plan**); in static mode it composes a line in the `T7: …` or
`plan: …` shape and copies it for pasting into chat. Keyboard: `H` toggles; Enter sends, Shift+Enter
starts a new line, Esc closes and returns focus to the button.

## Keyboard map

| Key | Action |
|---|---|
| J / K | Next / Previous step |
| Left / Right | Previous / Next step |
| Up / Down, Home / End | Move the selection while the step table has focus |
| Enter (on a table row) | Move focus to the step detail |
| P | Present mode on / off |
| Space | Present and Play / Pause |
| R | Restart from Step 0 |
| S | Cycle speed: 1x, 2x, 0.5x |
| A | Approve the current step |
| C | Request a change (opens the sheet) |
| E | Edit the current step's intent (opens the sheet) |
| D | Defer / un-defer the current step |
| H | Toggle the Ask Claude panel |
| ? | Keys and theme panel |
| Esc | Close the open sheet, dialog or panel, or Present mode |
| Enter / Shift+Enter | Send / newline inside a sheet |

Shortcuts are ignored while a text field, button or link has focus (so Space and Enter act on the
control), and while a step is revising or the view is read-only.

Tab order: header actions → controls → (Present mode: timeline) → step table (one stop: the selected
row) → detail → map (nodes are buttons; Enter opens the first step that touches the node) → footer. A
"Skip to step detail" link is first in the tab order. Live regions: the step title, the progress
text, the status line after a click, the revising ring, the toast and `#livenote` (session notices).

## plan.workflow.js

`plan-render workflow` (and `plan-render all`) also emits a Claude Code Workflow script from the
same plan: `meta` first (name `<feature>-plan`, one phase per wave), then per wave `phase()`,
`parallel([…])` of `agent()` calls for the parallel steps, sequential `agent()` calls in dependency
order, `log()` lines between phases; each prompt is the Task block from `plan.md` plus the Global
Constraints and the bounded return schema from `skills/build/references/template.md` (summary ≤
1200, `files_changed[]`, `commit`, `obstacles[]` with the 8 fields). Deferred steps are omitted.
The generator never emits `Date.now()`, `Math.random()`, `new Date()` or `import()`, checks the
file (balanced brackets, closed strings, forbidden tokens outside strings) and runs `node --check`
when Node is present. Byte-identical for the same `plan.json`.
