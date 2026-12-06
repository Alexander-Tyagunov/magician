# Screenshots as evidence — capture and diff

Shared by `/spec` (approved designs) and `/check` (the UI check). A screenshot here is evidence that a person or a later skill can open, not decoration. It has a fixed name, a fixed place, and a diff against the previous version.

## Where

`.workspace/local/screens/<feature>/v<n>/<theme>-<viewport>.png`

- `<feature>` — the design or change name. For `/spec` it is the `<feature>` of `<design-dir>`. For `/check` it is the branch or task name.
- `v<n>` — the design or build version being captured. A new round of changes gets `v<n+1>`, never an overwrite.
- `<theme>` — `light` or `dark`. Capture both whenever the page has a theme toggle or a `[data-theme]` attribute, else `light` only.
- `<viewport>` — one of `phone` (390×844), `tablet` (834×1194), `desktop` (1440×900), `wide` (1920×1080). Capture every viewport stated in the direction at the mockup step (default `phone` + `desktop`). When none was stated, capture `desktop` only.

`.workspace/local/` is gitignored, so the PNGs stay on this machine. The approved HTML stays in `<design-dir>/screens/v<n>/` as the durable, committed design artifact. A screenshot that must travel with the spec is copied next to it as `<design-dir>/screens/v<n>/<theme>-<viewport>.png` and linked from the spec.

## How (Playwright MCP)

With the Playwright MCP server available (`mcp__playwright__*` tools), do this per viewport and per theme:

1. `mcp__playwright__browser_resize({ width, height })` for the viewport.
2. `mcp__playwright__browser_navigate({ url })`. The URL is the dev server page for `/check`, or a `file://` path to the HTML pair.
3. Switch the theme: `mcp__playwright__browser_evaluate({ function: "() => document.documentElement.setAttribute('data-theme', 'dark')" })`, or click the page's toggle. Skip this for `light` when it is the default.
4. `mcp__playwright__browser_wait_for({ time: 800 })` so fonts and layout settle.
5. `mcp__playwright__browser_take_screenshot({ filename: ".workspace/local/screens/<feature>/v<n>/<theme>-<viewport>.png", fullPage: true })`.

This edition pre-approves no Playwright call: each goes through Claude Code's normal permission prompt. Without a Playwright MCP server, say so. Then ask the user to screenshot the page into the same path, or skip the capture and write "no screenshot (Playwright unavailable)" where the paths would go. Never install Playwright for this.

## Attach the paths

Every Completion Signal that reports a captured screen lists the PNG paths on one line, comma-separated, so the next skill can open them. This applies to the `/spec` signal after an approved mockup and the `/check` evidence summary after the UI check. A path is evidence only when the file exists at the moment of the claim. Check with Glob before you list it.

## Compare v<n> with v<n+1>

When a later version of the same screen exists, Read the two PNGs of each theme and viewport and compare them before the user reviews the new version. Name every difference you did not intend (a shifted margin, a lost dark-theme token) and fix it or list it. The pixel diff script ships in the full edition.
