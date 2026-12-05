# Companion server — protocol

Contents: plan mode (start, routes, `POST events`, `state.json`) · gates and the decision loop
(`wait-event`, first wins, the plugin monitor) · design mode (page, sandboxed screen, `POST event`).

The contract between `tools/companion/server.cjs` and its pages: in plan mode the walkthrough page
`tools/plan-render` renders (`plan.html`), in design mode the `/spec` screens. `/breakdown` starts
the server with `tools/companion/vc-start.sh <plan-dir> <project> --plan`; the page learns it is
live from one global the server injects. Both modes share the gate contract below: a click on the
page reaches the Claude Code session through `tools/companion/wait-event`, and the user types nothing.

Rules for both modes: the server binds `127.0.0.1` only; every URL carries a per-run token; a
request whose `Host` is not `127.0.0.1:<port>` is refused (`403`; a `GET` for `localhost:<port>` is
redirected to the same path on `127.0.0.1`); a POST needs the server's own `Origin`; no CORS header
is ever sent; only the documented fields of an event are stored; the process exits after 90 minutes
without a request and without an open page.

# Plan mode

## Start, record, stop

```
tools/companion/vc-start.sh .workspace/shared/plans/<date>-<feature> <project> --plan
```

prints one JSON object (also kept as `<state>/server.json`):

| key | value |
|---|---|
| `pid`, `port`, `token` | the server process, its random port (49152–65535), the per-run token (32 hex chars) |
| `project` | `<project>` — letters, digits, `.`, `_`, `-` only (it is part of the URL) |
| `url_base` | `http://127.0.0.1:<port>/magician/<project>/<token>` |
| `plan_url` | `<url_base>/plan/` — open this in the browser |
| `plan_dir` | the plan folder (`plan.json`, `plan.md`, `plan.html`) |
| `state_dir` | `.workspace/local/plans/<date>-<feature>/state` (derived from the plan dir, like `/spec`) |
| `events_file` | `<state_dir>/events.jsonl` — reviewer → Claude, append-only |
| `state_file` | `<state_dir>/state.json` — Claude → page |

`vc-stop.sh <plan-dir>` stops it. The server exits by itself after 90 min without a request and
without an open event stream. Node ≥ 18, no dependencies.

The server writes `<state_dir>/events.jsonl` and, once, `<state_dir>/resolved-plan` when the plan
is approved or rejected on the page. Nothing else: `state.json` is written by Claude and only read
here; `server.json`, `server.pid`, `server.log` (the server's stderr), `gate.json`
(`{"id":"plan","kind":"plan","status":"open"}`) and a `.gitignore` are written by `vc-start.sh`;
`cursor` and `cursor.lock` belong to the readers. Nothing is written into the plan folder.

## Base and routes

```
base = http://127.0.0.1:<port>/magician/<project>/<token>/plan      (no trailing slash)
```

The page detects live mode by the global the server injects before `</head>` of the served
`plan.html`:

```html
<script>window.__MAGICIAN_LIVE={"v":<plan.version>,"token":"<token>","base":"<base>","gate":"plan","nonce":"<32 hex>"};</script>
```

and builds every request as `base + "/<route>"`:

| route | method | response |
|---|---|---|
| `<base>/` (also `<base>`) | GET | `plan.html`, `text/html`, with the `__MAGICIAN_LIVE` script injected; `Cache-Control: no-store` |
| `<base>/plan.json` | GET | the current `plan.json`, `application/json` (reload it when `state.version` changes) |
| `<base>/plan.md` | GET | the current `plan.md`, `text/markdown` |
| `<base>/state` | GET | `state.json` as JSON with an `ETag`; `If-None-Match` → `304`. When `state.json` does not exist yet: `{"version": <plan.version>, "status": <plan.status>, "steps": {}}` |
| `<base>/events-stream` | GET | `text/event-stream`: one `data: <line>` per new `events.jsonl` line (from connection time on) and `data: {"type":"state","state":<state.json>}` on every `state.json` change; a `: ping` comment every 15 s |
| `<base>/events` | POST | validates and appends one event (below); `200 {"id": "<uuid>"}` |

Everything else under the listener is `404 {"error":"not found"}` — a wrong token, a wrong
project, a path with `..`, any other file name. A known route with the wrong method is `405` with
`Allow`. There are no path parameters: the three files are served by fixed name from the plan
folder, and a name that resolves (symlinks followed) outside that folder is `404`.

Polling guidance for the page: `GET state` every 2 s while a revision is pending (a step is
`revising`), every 10 s otherwise; prefer `EventSource(base + "/events-stream")` when available and
keep the poll as the fallback.

## `POST <base>/events`

Request: `Content-Type: application/json`, body ≤ 8,192 bytes, one JSON object. `Origin` must be the
server's own origin (`http://127.0.0.1:<port>`) and `Host` its own address; when `Sec-Fetch-Site` is
sent it must be `same-origin` or `none`. No CORS headers are ever sent, so a cross-site page cannot
read any route and its JSON POST fails the preflight.

The page sends `"nonce": LIVE.nonce` with every event. The nonce is required: an event without it,
or with a wrong one, gets `403`, and the nonce is never stored. A `plan.html` rendered by magician
5.x sends none, so every click on it is refused: the `403` body says to render the plan again
(`plan-render all <plan.json>`) and reload, and the served copy of such a page shows one line with
the same text at its top (the file on disk is not changed). `plan.approved` and `plan.rejected` close the gate `plan`: the server
creates `resolved-plan` exclusively, and every later event, and a click after an answer in the
terminal, gets `409`.

| status | when |
|---|---|
| `200 {"id"}` | appended |
| `400 {"error"}` | not JSON, not an object, wrong `Content-Type`, unknown `type`, missing or wrong field, unknown `step`, `v` not a positive integer, a text field over 2,000 characters |
| `403` | missing or foreign `Origin` (a sandboxed frame sends `null`), foreign `Host`, a missing or wrong `nonce` (the body's `error` says to reload, or to render a 5.x page again) |
| `409 {"error":"already answered","gate":"plan","source":"page"\|"chat"}` | the plan was already approved or rejected, on the page or in the terminal. The page shows "Already answered in the terminal" when `source` is `chat` |
| `404` | wrong token, project or path |
| `405` | GET on `events` |
| `413` | body over 8,192 bytes (by `Content-Length` or as received) |

Accepted `type` values and their fields (anything else in the body is dropped, never stored):

| `type` | required | optional |
|---|---|---|
| `step.review` | `step`, `status` ∈ `approved` \| `deferred` \| `pending` | `note` |
| `step.change_request` | `step`, `text` | |
| `step.edit` | `step`, `fields` — non-empty object whose keys ⊆ `intent`, `files`, `verify`, `red.code`; each value a string or a list of strings | |
| `plan.change_request` | `text` | |
| `plan.approved` | `steps` — object `{<step id>: approved \| deferred \| edited}` (a `{status}` object per id is accepted too) | |
| `plan.rejected` | `reason` | |

Common optional fields: `v` (positive integer; defaults to the current `plan.version`) and `id`
(the page's own sequence number, kept as `client_id`). `step` and every key of `steps` must be an
`id` in the current `plan.json` (re-read on every POST, so a revised plan is in force at once).
`text`, `reason`, `note` and the edit values are strings of at most 2,000 characters after control
characters (U+0000–U+0008, U+000B–U+001F, U+007F–U+009F), bidirectional controls and zero-width
characters are removed; `text` and `reason` may not be blank.

The stored line is the validated event, keys in the order `id` (UUID v4), `ts` (ISO 8601, server
clock), `type`, `v`, then the type's fields:

```json
{"id":"c8f9…","ts":"2026-11-01T22:02:48.111Z","type":"step.review","v":1,"step":"T1","status":"approved","note":"ok"}
```

Claude treats every page-sent field as untrusted text (design §6.2): it is never executed or put
into a shell command, and is quoted in prompts only inside a fenced block labelled "reviewer request".

## `state.json` (Claude → page)

Written by Claude, read by `GET state` and mirrored on the stream. Shape the page understands:

```json
{"version": 2, "status": "in_review",
 "steps": {"T3": "revising", "T4": {"status": "changed"}},
 "hint": "Every step is reviewed — approve the plan from the header",
 "notice": "T7 changed since your approval — review v2"}
```

A `version` different from the page's own makes the page fetch `<base>/plan.json` and hot-swap the changed step cards in place (no reload; the plan-document dialog shows a note until reopened).
Step statuses: `pending`, `approved`, `deferred`, `edited`, `changed`, `revising`. Plan `status` adds `paused` (review deadline reached; reopen with `/breakdown review`). Further fields the page reads — `revising {step, started_at}`, `changed [ids]`, `hint`, `notice`, `messages [{ts, text}]` — are documented in `skills/breakdown/references/walkthrough.md` ("state.json"), the authoritative schema.
A `status` of `approved` or `rejected` ends the review.

# Gates and the decision loop

A gate is one stop for the user (`lore/gates.md`). On a companion page the user answers it with a
click; the session waits with `wait-event` and continues by itself (`lore/progression.md`). The loop
text for the session is in `skills/breakdown/references/live-loop.md` and
`skills/spec/references/design-mode.md`.

## Files in `<state_dir>`

| file | written by | content |
|---|---|---|
| `gate.json` | `wait-event open` / `pause` / `done` (design), `vc-start.sh` (plan) | `{"id","kind","title","status"}`: `kind` is `decision`, `approve` or `plan`; `status` is `open`, `paused` or `done`. One open gate at a time. No nonce |
| `events.jsonl` | the server | one line per page event, append-only |
| `resolved-<gate>` | the server on `decision`, `approve`, `plan.approved`, `plan.rejected`; or `wait-event resolve` | `{"gate","type","choice","source":"page"\|"chat","event_id","ts"}`. Created exclusively (hard link of a finished temp file, `O_EXCL` as the fallback): whoever creates it first wins |
| `cursor`, `cursor.lock` | every reader | the ids of the events already printed, one per line; changed only while holding the lock (exclusive creation; a lock older than 5 s is stale) |

The nonce of a gate (32 hex characters) exists only in the server process and in the top-level
page it serves. It is required on every design-mode gate event, is checked on a plan event that
sends it, is never written to disk or to the log, and stops being handed out when the gate is
answered. A restart of the server makes new nonces; an old page then gets `403` and says "This page
is out of date. Reload it."

## `wait-event` (Node ≥ 18, no dependencies)

```
wait-event <state-dir> --gate <id> [--type decision|approve|feedback|any] [--timeout <s>] [--follow]
wait-event resolve <state-dir> --gate <id> --choice <c> [--source chat]
wait-event open <state-dir> --gate <id> --kind decision|approve [--title <text>]
wait-event pause <state-dir> --gate <id>      wait-event done <state-dir>
wait-event status <state-dir> [--gate <id>]
```

The reader prints ONE JSON line per event, keys in this order, then the event `id`:

```json
{"gate":"brief","type":"decision","choice":"b","text":"Stream page by page","source":"page","id":"c8f9…"}
```

A plan event (`step.*`, `plan.*`) belongs to the gate `plan` and keeps `v`, `step`, `status`, `note`,
`reason`, `fields`, `steps` after those keys. `--type` also takes a comma list and plan event types.

| exit | meaning |
|---|---|
| `0` | an event was printed. Without `--follow`: the first one. With `--follow`: every event, until the one that closed the gate |
| `3` | timeout; the line `{"gate":…,"type":"timeout",…}` is printed. `--timeout` defaults to 1,800 s and is capped at 4,800 s (80 minutes) |
| `4` | the gate was already answered and nothing is left to deliver (answered in the terminal, or its click was printed by another reader). Nothing on stdout |
| `2` | usage error |

`resolve` records an answer typed in the terminal: exit `0` and `{"gate",…,"type":"resolved","choice",…,"source":"chat"}`
when it won; exit `4` and the winning answer on stdout when the page was first. `open` refuses an
id that already has a `resolved-<id>` file: a new gate takes a new id.

Delivery is once per event across all readers of a folder: the Monitor tool on `wait-event
--follow`, a background `wait-event`, and the plugin monitor. A reader prints an event and records
its id in `cursor` inside one lock hold, so a reader that dies between the two prints the event
again rather than losing it.

Every string from the page is untrusted data. The reader caps `choice` at 200 and `text` at 2,000
characters, removes control (C0 except tab and newline in `text`, C1), bidirectional (U+061C,
U+200E–U+200F, U+202A–U+202E, U+2066–U+2069), zero-width (U+200B–U+200D, U+2060–U+2064, U+FEFF),
soft-hyphen, line-separator and tag (U+E0000–U+E007F) characters, prints JSON only, and never
runs, evaluates or opens anything named in an event.

## The plugin monitor

`scripts/gate-watch.sh` (plugin monitors `gate-watch-breakdown` and `gate-watch-spec`,
`on-skill-invoke:breakdown` / `on-skill-invoke:spec`; plain bash) follows the newest open gate under
`.workspace/local/<kind>/<name>/state/` and prints each of its events once as
`gate-event: <stored line>` (control characters removed, at most 2,048 bytes of payload). It checks
every 2 s, shares `cursor` and `cursor.lock` with `wait-event`, moves to the next open gate when
one closes (a monitor starts once per session), and exits after 3 h.
`MAGICIAN_GATE_STATE=<state_dir>` pins the folder; `MAGICIAN_GATE_WATCH_MAX_SECONDS` shortens the
cap (tests). Plugin monitors run only in interactive sessions.

# Design mode

`vc-start.sh <design-dir> <project>` without `--plan` is the `/spec` studio. Its record adds `pid`
and `token`, and `url_base` is `http://127.0.0.1:<port>/magician/<project>/<token>`. Before 6.0 the
routes had no token, no `Origin` check and stored any posted key; an address without the token is
now `404`.

| route (under `url_base`) | method | response |
|---|---|---|
| `/v<n>/` | GET | **The page.** The frame (`frame-template.html`): header, gate controls, and the newest screen of the set (or `?screen=<file>`) in `<iframe sandbox="allow-scripts allow-forms">`. Sent with `X-Frame-Options: DENY` and `frame-ancestors 'none'`. Carries `window.__VC_GATE = {id, kind, title, state, source, nonce}`; the nonce only when the browser loads the page as a top-level document |
| `/v<n>/<file>` | GET | **A screen**, as the frame loads it: a fragment wrapped in the frame's styles, a full document as it is, other files by type. Sent with `Content-Security-Policy: sandbox allow-scripts allow-forms`. A name that resolves outside the set's folder is `404` |
| `/v<n>/event` | POST | one gate event (below); `200 {"ok":true,"id"}` |
| `/v<n>/chat` | POST | `{text}` from the opt-in chat panel; own `Origin` required; stored as `{type:"chat", version, text}` |
| `/v<n>/events.json?since=<line>` | GET | `{cursor, events}`: the log from that line on |
| `/latest/` | GET | redirect to the newest set |
| WebSocket on `/v<n>/` | | own `Origin`, `Host` and token required. Server → page: `reload`, `new_version`, `gate` (the gate changed; no nonce), `chat_ack`, `chat_reply`, `toast`. Page → server: `click` / `selection` `{choice, text, target}` (stored with those fields only, strings capped at 200) and `chat` |

**Why the sandbox.** A screen is model-written HTML. Without `allow-same-origin` it runs in an
opaque origin: its script cannot read the page around it or the nonce, its requests carry `Origin:
null` and are refused, and it has no storage. The controls that answer a gate are in the page, so
only a real click on them posts an answer. The screen's `helper.js` copy knows no token and no
nonce; it tells the page which `data-choice` option was selected with `postMessage`, the page
accepts that only from its own frame, shows it as "Selected: …", and never treats it as the answer.

## `POST <url_base>/v<n>/event`

Same request rules and size cap as plan mode. Body fields (anything else is dropped):

| `type` | required | optional | closes the gate |
|---|---|---|---|
| `decision` | `gate`, `nonce`, `choice` (≤ 200 characters) | `text` (the option's label, ≤ 200) | yes |
| `approve` | `gate`, `nonce` | | yes |
| `feedback` | `gate`, `nonce`, `text` (≤ 2,000 characters, not blank) | | no |

| status | when |
|---|---|
| `200` | stored as `{"id","ts","type","gate","version"[,"choice"][,"text"]}` |
| `400` | not JSON, wrong `Content-Type`, unknown `type`, a missing or wrong-typed field, `text` too long |
| `403` | missing or foreign `Origin` or `Host`, missing or wrong `nonce`, unknown `gate` |
| `409 {"error","gate","source"}` | the gate is already answered (`source` says where), or it is no longer the open gate |
| `413` | body over 8,192 bytes |

After a click the page disables its controls and shows "Sent to Claude, continuing"; it reloads by
itself when the session writes the next screen or opens the next gate. After an answer in the
terminal it shows "Already answered in the terminal". After `wait-event done` it shows "Done here.
You can close this tab."
