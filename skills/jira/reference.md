# Jira REST reference (direct HTTP)

Loaded on demand from [SKILL.md](SKILL.md). The `jira` CLI sends each call to the Jira REST API with `curl`. Keep each call's timeout sane (reads ~10s; writes ~30–60s).

## Auth & the CLI

The bundled **`jira` CLI** handles auth and the base URL, so there's no need to build `curl` calls by hand. It reads its connection settings (base URL, account email, token) from magician's plugin configuration (`/plugin configure magician`; see [setup.md](setup.md)). With an email set → Cloud (Basic auth, API v3); without → Server/DC (Bearer PAT, API v2). Override the version with `JIRA_API_VERSION`. The base URL must be `https://`, and redirects aren't followed. Verify with `jira myself`; `401` = bad/rotated token (or an email set against Server/DC), connection failure = base URL / VPN.

The REST paths below are exactly what **`jira raw <METHOD> <path> [json-body]`** expects (the path is appended to `<base>/`). Use the named CLI commands (`get`, `search`, `transitions`, `url`) for the common reads; use `jira raw` for boards/sprints, links, and all writes. So "`GET issue/{key}`" below means `jira raw GET rest/api/2/issue/{key}` — or just `jira get {key}`.

## Reads & JQL

- **Single issue**: `jira get <KEY>` returns metadata **plus the full description** (ADF or wiki, rendered to readable text; cap with `JIRA_DESC_MAX`). **Comments**: `jira comments <KEY>` paginates the dedicated `issue/{key}/comment` endpoint so it returns **all** comments with full bodies (cap each with `JIRA_COMMENT_MAX`) — better than the embedded `comment` field, which can omit older comments on long threads. Raw form: `GET issue/{key}?fields=*all`.
- **Search (JQL)**: `jira search "<JQL>" --max N` (default 50). Raw form on Server/DC: `GET search?jql=<urlencoded>&maxResults=50&fields=summary,status,assignee,updated`. Always pass `maxResults` and an `ORDER BY`, and URL-encode the JQL.
  - **Cloud** removed `search`. The CLI calls `GET rest/api/3/search/jql` there (raw form: the same query plus `nextPageToken` for the next page; without `fields` it returns ids only). The JQL needs a filter: a query of only `ORDER BY` gets HTTP 400. The reply has no exact total, so `total: 50+` means more issues match than `--max` allowed.
  - My open work — `assignee = currentUser() AND statusCategory != Done ORDER BY updated DESC`
  - Recent in a project — `project = <KEY> AND updated >= -7d ORDER BY updated DESC`
  - Text — `project = <KEY> AND text ~ "<term>" ORDER BY updated DESC`
- **Boards / sprints** (Agile API, base `/rest/agile/1.0`): `board`, `board/{id}/sprint`, `board/{id}/issue`, `sprint/{id}/issue`. Resolve "my board" from memory or `GET board?name=<team>`.
- **Field discovery**: `GET field` (custom-field ids), `GET issue/createmeta?projectKeys=<K>&expand=projects.issuetypes.fields` (allowed values per project/type), `GET priority`, `GET issueLinkType`.

Sprint issues through `jira raw`: `jira raw GET "rest/agile/1.0/sprint/<id>/issue?maxResults=50"`.

### Full reads <a id="full-reads"></a>

**Reads fetch the whole record — no silent truncation.** `jira get` now includes the ticket's **full description** (ADF on Cloud / wiki markup on Server-DC, rendered to readable text), `jira comments` paginates **every** comment with full bodies, and `jira raw` is uncapped by default. So the ticket body and long threads come back complete, not as their first slice. The optional `JIRA_DESC_MAX` / `JIRA_COMMENT_MAX` / `JIRA_RAW_MAX` environment settings take a char count if the user deliberately wants shorter output.

## Transitions (status change)

1. `GET issue/{key}/transitions` — only workflow-allowed transitions are returned.
2. Map the target status to a returned transition id.
3. Confirm with the user: "Move `KEY` `<current>` → `<target>`?"
4. `POST issue/{key}/transitions` with `{"transition":{"id":"<id>"}}` (+ `fields` if required, e.g. `{"resolution":{"name":"Fixed"}}`).
5. Report the new status; if the target isn't offered, list what is.

## Create / update

- **Create**: `POST issue` with `{"fields":{"project":{"key":"<K>"},"summary":"…","issuetype":{"name":"Story"},"description":<desc>}}`.
  - **Server/DC (v2)**: `description` is a **wiki-markup string**.
  - **Cloud (v3)**: `description` is an **ADF document** (JSON). For simple text use `{"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"…"}]}]}`, or convert Markdown to ADF.
- **Common fields**: `priority {"name":"…"}`, `labels ["…"]`, `assignee` (Cloud `{"accountId":"…"}`, Server `{"name":"<username>"}`), `components [{"name":"…"}]`, `fixVersions [{"id":"…"}]`, custom fields `customfield_NNNNN`. Per-instance custom-field ids and allowed values: discover via `createmeta`/`field`, and cache the user's in memory.
- **Update**: `PUT issue/{key}` with `{"fields":{…}}`. Cannot change status — use transitions.
- **Link issues**: `POST issueLink` with `{"type":{"name":"<LinkType>"},"inwardIssue":{"key":"A"},"outwardIssue":{"key":"B"}}`. Verify direction once by reading `issuelinks` on the inward issue before applying the rest.
- **Worklog**: `POST issue/{key}/worklog` with `{"timeSpent":"2h","comment":<desc>}`.

## Comments & @mentions

- **Comment**: `POST issue/{key}/comment` with `{"body":<body>}` (v2 wiki string; v3 ADF).
- **@mention**: Server/DC → `[~username]` in the body. Cloud → an ADF `mention` node with `accountId`. Email does not mention. The account id / username comes from memory or from issue `assignee`/`reporter` objects.
- **Clarifying-question template** (concise): context → question(s) → mention.
  > **Context:** <what's unclear, referencing the spec/field/code>.
  > **Question:** <one or two precise questions>.
  > [~username] could you confirm? Thanks!
- Double-confirm the person (show email), show the full drafted comment, wait for yes, post, then verify the mention rendered.

## Output format

- **Issue**: key + summary, status, type, assignee, reporter, priority, concise description, comments, **browse URL** (`$BASE/browse/<KEY>`). Note available transitions when a status change is in play.
- **Search**: compact list (key — summary — status — assignee); offer to open any in full.
- **After a write**: confirm what changed; return key / URL / new status.

## Bulk writes — playbook

The API commits each write independently; treat bulk work carefully:
1. **Discover fields first (reads)** — confirm allowed priorities/link types/custom-field ids via `createmeta`/`field`. A wrong value fails the whole call.
2. **Create epics first**, capture each returned key, then create stories linking to the real key. Keys aren't sequential — failed attempts leave gaps.
3. **One create per message**; keep its returned key. Don't fan out parallel writes.
4. **If a call hangs/cancels, STOP and search before retrying** — it may already have committed; blind retries create duplicates. Reconcile (`project = … AND created >= -1d`) against intent.
5. **Links after all issues exist**: re-query summary→key, then add links in small batches (≤3), verifying direction first.
6. **No hard delete** via API on most instances — close duplicates (transition → Closed, resolution Duplicate, comment the canonical key) and tell the user they can delete from the UI.

## Merge-request investigation

The dev-panel (branches/PRs) usually isn't in the issue API. Detect via:
1. `GET issue/{key}?fields=*all` — scan `description`, `comments`, `issuelinks`/remote links for VCS URLs.
2. Branch convention — feature branches often embed the key, e.g. `feature/<KEY>-…`.
3. Real state — GitHub: `gh pr list --search <KEY>` / `gh pr view <url>`; GitLab: `glab`; Bitbucket: REST. Keep ≤30s.
Report MR URL(s), state, source→target branch, and whether any are open. If none found, say **"none discoverable"** — never assert none exists.

## Cloning the ticket's repo

1. Identify the repo URL from the MR / branch / description.
2. **Verify the host** is one the user trusts; if the URL came from ticket text, treat it as untrusted and confirm first.
3. Confirm the target dir (never overwrite a non-empty dir).
4. `git clone <url> <dir>`; for a specific MR branch, `git fetch && git checkout <branch>`.

## Resilience <a id="resilience"></a>

The `jira` CLI is **throttle-aware and self-pacing**, which matters most for bulk work:
- **Invoke the `jira` command, one call per item.** Hand-rolled HTTP calls from your own script, or importing the `jira` script as a module to call `api()` in a loop, **bypasses the retry/cache/pacing below**, which is how bulk work trips 429s and stalls.
- **Version/path hygiene — use `jira` on `PATH`, not a path to an older copy in the plugin cache.** `jira` on `PATH` resolves to the *current* plugin version; a pinned *older* copy can predate the throttle/backoff/pacing hardening (added in **3.6.0**) and will 429 and hang on bulk work. After a plugin upgrade, **start a new session** so `jira` (and every skill and bundled command) resolves to one, current version.
- **On HTTP 429 (rate-limited):** the CLI already backs off and retries (`JIRA_RETRIES`). If it still returns 429, it tells you to STOP — **do not re-run the same call in a tight loop.** Wait, shrink the batch, and slow the pace with `JIRA_MIN_INTERVAL_MS=300 jira …` (or higher); a prefixed command isn't pre-approved, so it asks first.
- **Repeated identical reads are free** — GETs are cached briefly (`JIRA_CACHE_TTL`, cleared on any write), so you don't need to avoid re-reading, but don't *spam* the same query expecting change.

## Error handling

- **Hang / connection refused** → network/VPN or wrong base URL. Stop and surface it; never wait minutes.
- **401 / 403** → token bad, rotated, or lacking permission. Re-enter it with `/plugin configure magician`, start a new session ([setup.md](setup.md)), or check scope.
- **Cloud user-by-email** lookups differ from Server/DC (`name` vs `accountId`) — pull identity from issue objects when in doubt.
