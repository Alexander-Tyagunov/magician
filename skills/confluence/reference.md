# Confluence REST reference (direct HTTP)

Loaded on demand from [SKILL.md](SKILL.md). The `confluence` CLI sends each call to the Confluence REST API with `curl`.

## Auth & the CLI

The bundled **`confluence` CLI** handles auth and the base URL, so there's no need to build `curl` calls by hand. It reads its connection settings (base URL — Cloud includes `/wiki`; Server/DC may include a context path — account email, token) from magician's plugin configuration (`/plugin configure magician`; see [setup.md](setup.md)). Email set → Cloud Basic; else Server/DC Bearer. If the Confluence token is empty and Jira is configured for Cloud on the same scheme and host, it reuses the Jira email and token. The base URL must be `https://`, and redirects aren't followed. Verify with `confluence whoami`; `401` = bad/rotated token.

The REST paths below are what **`confluence raw <METHOD> <path> [json-body]`** expects — the path is appended to `<base>/rest/api/` (REST v1). On Cloud a path that starts with `api/v2/` goes to REST v2 (`<base>/api/v2/`). Use the named commands (`get`, `search`, `children`, `comments`, `whoami`) for common reads; use `confluence raw` for labels, other reads, and all writes.

## Page ids & URLs

- `page_id` is the reliable key — extract from the URL: `…/pages/<id>/…` or `…/viewpage.action?pageId=<id>`.
- Human URL to present: `$BASE/spaces/<SPACE>/pages/<id>` (or `…/viewpage.action?pageId=<id>` when the space key is unknown).

## Reads & CQL

- **Whole page**: `confluence get <id> body` returns the **entire** page as block-aware readable text (headings, list items, and table cells preserved; entities decoded) — no cap. `confluence get <id> storage` returns the exact `body.storage` XHTML for editing or macro inspection. Under the hood: Server/DC `GET content/{id}?expand=space,version,body.storage` (add `,body.view` for rendered HTML); Cloud `GET api/v2/pages/{id}?body-format=storage` (a blog post id is tried next).
- **Large page**: you no longer have to work around a size cap — `body` is complete. To trim output deliberately, set `CONFLUENCE_BODY_MAX=<chars>` (0/unset = full) or extract the heading you need from `storage`. (`CONFLUENCE_RAW_MAX` similarly caps `confluence raw`; default full.)
- **Children / tree**: `confluence children <id> --max N` (default 50). Raw form: Server/DC `GET content/{id}/child/page?limit=50`; Cloud `GET api/v2/pages/{id}/direct-children?limit=50` (the CLI lists the pages only).
- **Comments**: `confluence comments <id>` lists every comment with full block-aware bodies (paginated). Raw form: Server/DC `GET content/{id}/child/comment?expand=body.storage,version`; Cloud `GET api/v2/pages/{id}/footer-comments?body-format=storage` and `…/inline-comments`. **Labels**: Server/DC `GET content/{id}/label`; Cloud `GET api/v2/pages/{id}/labels`.
- **Search (CQL)**: `confluence search "<CQL>" --max N` (default 25). Raw form: `GET content/search?cql=<urlencoded>&limit=25&expand=space` (URL-encode the CQL). Always pass a `limit` (≤50). Examples:
  - In a space — `space = <KEY> AND text ~ "<term>" ORDER BY lastmodified DESC`
  - By title — `title ~ "<name>"`
  - Recent — `space = <KEY> AND lastmodified >= now("-30d")`
  - By label — `label = "<label>"`
- **Inspect macros**: read `body.storage` (XHTML) and look for `ac:structured-macro ac:name="…"` — the storage reveals macros the rendered/markdown view hides.

## Writes

Steps 3 to 5 show the Server/DC (v1) bodies. **Cloud deprecated those v1 calls; use the v2 forms in "Cloud writes" below.** Step 6 is the same on both.

1. Resolve the target `page_id` (updates) or `space` key (creates). **Search first** — titles are unique per space; update if found, else create.
2. Show the user the full proposed content (a diff for edits) and get a yes.
3. **Create**: `POST content`
   ```json
   {"type":"page","title":"…","space":{"key":"<KEY>"},
    "ancestors":[{"id":"<parentId>"}],
    "body":{"storage":{"value":"<p>…</p>","representation":"storage"}}}
   ```
4. **Update**: first `GET content/{id}?expand=version` to read the current version number, then `PUT content/{id}`
   ```json
   {"version":{"number":<current+1>,"message":"<edit summary>"},
    "type":"page","title":"…",
    "body":{"storage":{"value":"<full new XHTML>","representation":"storage"}}}
   ```
   `update` replaces the **entire** body — pass the full intended content. (Use `representation:"wiki"` to send wiki markup instead of XHTML — see [authoring.md](authoring.md).)
5. **Comment**: `POST content` with `{"type":"comment","container":{"id":"<pageId>","type":"page"},"body":{"storage":{"value":"<p>…</p>","representation":"storage"}}}`.
6. **Label**: `POST content/{id}/label` with `[{"prefix":"global","name":"<label>"}]`.
7. Report the page title + URL after.

### Cloud writes (REST v2)

- **Space id**: v2 takes a numeric `spaceId`, not a key. `confluence raw GET "api/v2/spaces?keys=<KEY>"` → `results[0].id`.
- **Create**: `confluence raw POST api/v2/pages '{"spaceId":"<id>","status":"current","title":"…","parentId":"<parentId>","body":{"representation":"storage","value":"<p>…</p>"}}'`
- **Update**: read the version with `confluence get <id>` (`v<N>`), then `confluence raw PUT api/v2/pages/<id> '{"id":"<id>","status":"current","title":"…","body":{"representation":"storage","value":"<full new XHTML>"},"version":{"number":<N+1>,"message":"<edit summary>"}}'`. It replaces the whole body.
- **Comment**: `confluence raw POST api/v2/footer-comments '{"pageId":"<id>","body":{"representation":"storage","value":"<p>…</p>"}}'`.
- If a v2 call answers 404 for an id that exists, the id may be a blog post (`api/v2/blogposts/…`).

## Output format

- **Page**: title, space, a concise summary (or the requested section), the **human URL**. Summaries must be substantially shorter than and different from the source.
- **Search**: compact list (title — space — snippet — URL); offer to open any in full.
- **After a write**: confirm what changed; return title + URL.

## Error handling

- **Hang / connection refused** → network/VPN or wrong base URL. Surface it; never wait minutes.
- **401 / 403** → token wrong/rotated or insufficient permission. Re-enter it with `/plugin configure magician`, start a new session ([setup.md](setup.md)), or check permissions.
- **409 on update** → stale version; re-`GET` the version number and retry once.
- **User-by-email** lookups differ Cloud (`accountId`) vs Server/DC — pull identity from page authors when unsure.
