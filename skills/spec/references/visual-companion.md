# Visual companion: setup, screen templates and the look they share

Read this when `/spec` shows screens ([design-mode.md](design-mode.md) picks the surface). It covers the local companion server, the interaction loop and the screen templates. The templates are also what text mode and the artifact surface write to disk, so read "Screen types" on every surface. Capture of approved designs is in [capture.md](capture.md). The placeholders `<design-dir>`, `<state-dir>` and `<url-base>` are defined in design-mode.md.

## The companion

The companion is a local Node.js server that serves the screen files Claude writes and reloads the browser when a new file appears. It listens on 127.0.0.1 only, on a random port between 49152 and 65535, and exits after 90 minutes with no activity and no open tab. The pages load nothing from the network.

**URL:** `http://127.0.0.1:{PORT}/magician/{project}/{token}/v{n}/`. The token is new at every start; an address without it is not found. `v{n}` is the screen set, starting at 1. Each set has its own folder, `<design-dir>/screens/v{n}/`.

**The page and the screen.** That URL is the page: a header, the gate controls (**Send choice** or **Approve**, and a field with **Send feedback**) and the newest screen of the set inside a sandboxed frame. `?screen=<file>` shows another screen of the set. A screen file has its own address, `<url-base>/v{n}/<file>`; that is what the frame loads and what a capture opens. A screen runs without the page's origin: its script cannot read the page, the gate's nonce or its own stored data (`localStorage` and cookies are not available), and it cannot post an event.

### Start

Run the start command from design-mode.md with the literal design folder. `vc-start.sh` creates the folders and prints one JSON object; read `url_base` (`<url-base>`) and `state_dir` (`<state-dir>`) from it. Open the browser with `open <url-base>/v1/` on macOS or `xdg-open <url-base>/v1/` on Linux. Tell the user in one line: "The screens are at `<url-base>/v1/`."

### The interaction loop

The page is the gate. The user answers with a click and types nothing; the full loop (how the session waits, a typed answer, the deadline) is in design-mode.md, "The gate on the page".

After you write a screen file:

1. Open the gate for it with `${CLAUDE_PLUGIN_ROOT}/tools/companion/wait-event open` and give the URL with one or two sentences on what the screen shows.
2. Wait as design-mode.md says and end the turn. The user selects an option in the screen and presses **Send choice**, presses **Approve**, or types a change and presses **Send feedback**.
3. The reader prints the event. `decision` carries the `choice` key; `feedback` carries the text. Go on in the same turn.
4. To revise a screen, write a new file (`approaches-v2.html`). Never overwrite: the server reloads the page on a new file, and the old file is the record.
5. For a different design, not a revision, write into `<design-dir>/screens/v2/` and give the new URL.

The events file is append-only and is never cleared.

### How a choice is recorded

Put `data-choice="<key>"` on the `<label>` of a real radio or checkbox (or on a `<button>`). When the user selects it with the mouse or the keyboard, the screen tells the page, the header shows "Selected: …", and the log gets `{type:"click", choice, text}`. That click is a selection. The answer is the `decision` event the page sends when the user presses **Send choice**; it carries the same `choice` and `text`. A radio that is `checked` when the screen loads is offered as the selection, so the user can send the recommended option with one click. `data-text` sets the text that is sent; without it the label text is used. Never put `data-choice` on a `<div>`: a `<div>` cannot be reached by keyboard. Do not write an Approve or Send button into a screen: the page has them, and a button inside the sandboxed screen cannot answer the gate.

### Stop

Run `${CLAUDE_SKILL_DIR}/scripts/vc-stop.sh <design-dir>` at the end of `/spec`, or when the user switches to text.

## The look: a review tool

These screens exist so a person can read, compare, decide and leave. Structure carries the information. Anything that does not state a fact is removed.

Fragment screens are wrapped in the frame, `tools/companion/frame-template.html`. The frame supplies the tokens and the components below, in light and dark, with print and reduced-motion handling. Write fragments with these elements and classes only. Do not add a `<style>` block or inline colours.

| Need | Use |
|---|---|
| Page heading | `<h1>`, written as the question being asked, in sentence case |
| Section | `<h2>`, then one `<p>` |
| Options that share three or more criteria | `<table class="compare">`: criteria in rows, options in columns, a radio in each column head |
| The recommended column | `<col class="pick">` plus the word "Recommended" in `<span class="note">` |
| A list of like things with attributes | a plain `<table>` |
| State | `<span class="state ok">`, `state warn` or `state stop` around a word. The word carries the meaning |
| Something that changed since the last version | `<div class="changed">` with the text "changed in version N" |
| Secondary text | `<span class="note">` |
| Code, paths, commands, ids | `<code>` or `<span class="path">`. Never for labels |
| Diagram | `<div class="diagram">` around an inline `<svg>` (rules below) |
| Options that are visual (rendered previews) | `<div class="options">` of `<label class="option">`, each around a radio |
| Closing line | `<div class="actions">` |

Copy rules for every screen:

- Sentence case everywhere. No exclamation marks, no emoji, no decorative glyphs or arrows.
- A decision heading is the question ("Which approach should the export use?").
- Quantities are numbers with units: "about 2 days", "4 files", "12 MB". No dots, stars, bars or meters.
- Say "Recommended" and give the reason in one sentence above the table. First person is for that sentence only.
- Write metadata as a sentence, not as fragments joined by dots or dashes.
- An empty state says what happens next.

On the artifact surface there is no server to add the frame. Copy `${CLAUDE_PLUGIN_ROOT}/tools/companion/frame-template.html`, replace `<!-- CONTENT -->` with the fragment and the two `{{…}}` placeholders with the project name and the version, and publish that file.

## Screen types

Each example below is complete and renders as shown. Keep the structure. Replace every word and number with the real ones.

### 1. Decision: approaches and the recommended architecture

This is the primary screen. Write it as a fragment (no `<!DOCTYPE>`) to `<design-dir>/screens/v1/approaches.html`. It holds the comparison table, then the architecture sketch of the recommended approach only, then the requirements the approval covers.

- Two or three approaches. Three to seven criteria that separate them: the rows of the spec's Approaches table, and on the screen up to seven. Drop a row where every column says the same.
- The Requirements table repeats every requirement id of the spec file with its priority and its criteria, word for word. The user approves these ids, and the plan cites them, so none is left out and none is reworded. It is a plain table, with no radio.
- Preselect the recommended column (`checked`, `<col class="pick">`).
- `data-option` on each cell repeats the option name; the frame shows it on narrow screens, where the table stacks.
- The diagram follows the rules in [architecture.md](architecture.md): inline SVG, one `<rect class="box">` and one `<text>` per component, lanes as hairlines with a text label, `class="box new"` and a "+" in the label for a new component, `class="box active"` for the one the decision is about.

```html
<h1>Which approach should the export use?</h1>
<p>Pick one column. I recommend streaming: it is the only option that keeps memory flat at 50,000 rows.</p>

<form data-group="approach">
<table class="compare" aria-label="Approaches compared">
  <colgroup><col><col><col class="pick"><col></colgroup>
  <thead><tr>
    <th scope="col"><span class="note">Compare</span></th>
    <th scope="col"><label data-choice="a" data-text="Buffer, then send"><input type="radio" name="approach" value="a">Buffer, then send</label></th>
    <th scope="col"><label data-choice="b" data-text="Stream page by page"><input type="radio" name="approach" value="b" checked>Stream page by page<span class="note">Recommended</span></label></th>
    <th scope="col"><label data-choice="c" data-text="Background job and email"><input type="radio" name="approach" value="c">Background job and email</label></th>
  </tr></thead>
  <tbody>
    <tr><th scope="row">How it works</th>
      <td data-option="Buffer">Load every row, join, respond once.</td>
      <td data-option="Stream">A generator reads one page and writes one line per row.</td>
      <td data-option="Job">Queue a job, write to storage, email a link.</td></tr>
    <tr><th scope="row">Peak memory</th>
      <td data-option="Buffer">410 MB</td><td data-option="Stream">12 MB</td><td data-option="Job">12 MB</td></tr>
    <tr><th scope="row">Files touched</th>
      <td data-option="Buffer">2</td><td data-option="Stream">4</td><td data-option="Job">9, plus a queue and a mailer</td></tr>
    <tr><th scope="row">Effort</th>
      <td data-option="Buffer">About 1 hour</td><td data-option="Stream">About 2.3 hours</td><td data-option="Job">About 2 days</td></tr>
    <tr><th scope="row">Main risk</th>
      <td data-option="Buffer"><span class="state stop">Fails</span> above about 20,000 rows</td>
      <td data-option="Stream">Backpressure must be honoured</td>
      <td data-option="Job">New infrastructure to operate</td></tr>
    <tr><th scope="row">Gives up</th>
      <td data-option="Buffer">Large exports</td><td data-option="Stream">A progress indicator</td><td data-option="Job">Instant download</td></tr>
  </tbody>
</table>
</form>

<h2 id="arch">How the recommended approach fits the code</h2>
<p>One new component, the CSV streamer. Everything else exists and changes in place.</p>
<div class="diagram">
<svg viewBox="0 0 760 224" width="760" height="224" role="img" aria-labelledby="arch-t arch-d">
  <title id="arch-t">Components of the streaming export</title>
  <desc id="arch-d">The Reports page calls the Reports API. The API hands the request to the new CSV streamer, which reads the Report query one page at a time. The query reads the reports table.</desc>
  <defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto"><path class="arrowhead" d="M0,0 L8,4 L0,8 z"/></marker></defs>
  <line class="lane" x1="0" y1="56" x2="760" y2="56"/><line class="lane" x1="0" y1="112" x2="760" y2="112"/><line class="lane" x1="0" y1="168" x2="760" y2="168"/>
  <text class="lane-label" x="0" y="32">Interface</text><text class="lane-label" x="0" y="88">API</text>
  <text class="lane-label" x="0" y="144">Logic</text><text class="lane-label" x="0" y="200">Data</text>
  <rect class="box" x="120" y="12" width="168" height="32" rx="4"/><text x="132" y="33">Reports page</text>
  <rect class="box" x="120" y="68" width="168" height="32" rx="4"/><text x="132" y="89">Reports API</text>
  <rect class="box new active" x="120" y="124" width="168" height="32" rx="4"/><text x="132" y="145">+ CSV streamer (new)</text>
  <rect class="box" x="440" y="124" width="168" height="32" rx="4"/><text x="452" y="145">Report query</text>
  <rect class="box" x="440" y="180" width="168" height="32" rx="4"/><text x="452" y="201">reports table</text>
  <path class="edge" d="M204,44 V67" marker-end="url(#arrow)"/><text class="edge-label" x="300" y="89">GET /reports/export</text>
  <path class="edge new" d="M204,100 V123" marker-end="url(#arrow)"/>
  <path class="edge new" d="M288,140 H439" marker-end="url(#arrow)"/><text class="edge-label" x="300" y="133">one page at a time</text>
  <path class="edge" d="M524,156 V179" marker-end="url(#arrow)"/>
</svg>
</div>
<table aria-label="Components">
  <thead><tr><th scope="col">Component</th><th scope="col">What it does here</th><th scope="col">Change</th></tr></thead>
  <tbody>
    <tr><td>Reports page</td><td>Adds an export button that opens the download.</td><td>Modified, 1 file</td></tr>
    <tr><td>Reports API</td><td>New route <code>GET /reports/export</code>; sets the CSV headers.</td><td>Modified, 1 file</td></tr>
    <tr><td>CSV streamer</td><td>Turns pages of rows into CSV lines and honours backpressure.</td><td><span class="state ok">New</span>, 1 file</td></tr>
    <tr><td>Report query</td><td>Gains a paged iterator; the existing callers do not change.</td><td>Modified, 1 file</td></tr>
  </tbody>
</table>

<h2 id="req">What this approval covers</h2>
<p>Three requirements. Each criterion is a check the build must pass.</p>
<table aria-label="Requirements">
  <thead><tr><th scope="col">Id</th><th scope="col">Requirement</th><th scope="col">Acceptance criteria</th></tr></thead>
  <tbody>
    <tr><td><code>R1</code> must</td><td>The export holds every row of the current filter.</td>
      <td><code>R1.1</code> WHEN the user requests an export THE SYSTEM SHALL respond with a <code>text/csv</code> attachment whose first line is the column header.<br>
          <code>R1.2</code> WHERE a field holds a comma, a quote or a line break THE SYSTEM SHALL quote the field as RFC 4180 defines.<br>
          <code>R1.3</code> IF the filter query is invalid THEN THE SYSTEM SHALL respond with status 400 and send no file.</td></tr>
    <tr><td><code>R2</code> must</td><td>Export memory does not grow with the row count.</td>
      <td><code>R2.1</code> THE SYSTEM SHALL hold at most 1,000 rows in memory during an export.</td></tr>
    <tr><td><code>R3</code> should</td><td>The page offers the export only when there are rows to export.</td>
      <td><code>R3.1</code> WHILE the table is empty THE SYSTEM SHALL show the Export button disabled.</td></tr>
  </tbody>
</table>

<div class="actions">
  <span class="note">Sources: spec section 3, the streaming benchmark, <span class="path">kg blast src/reports/</span>.</span>
  <span>Select a column, then press Send choice. Claude continues from there.</span>
</div>
```

### 2. Approaches only

When there is no architecture to show (a choice between libraries, a naming scheme), write the same file with the heading, the reason sentence, the `<form>` with the table, the Requirements table and the closing `<div class="actions">`. Leave out the architecture section.

### 3. Architecture only

For a second flow, a revision of the architecture, or `/research` and `/migrate` output, write `<design-dir>/screens/v1/architecture.html`. Write `architecture.mmd` first ([architecture.md](architecture.md)); the page shows the SVG, the `.mmd` file is the source that diffs.

```html
<h1>How does an export request flow?</h1>
<p>The API streams the file. Nothing is buffered between the query and the response.</p>

<div class="diagram">
<svg viewBox="0 0 600 112" width="600" height="112" role="img" aria-labelledby="flow-t flow-d">
  <title id="flow-t">Export request flow</title>
  <desc id="flow-d">The browser calls the Reports API, which starts the CSV streamer, which reads the Report query page by page.</desc>
  <defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto"><path class="arrowhead" d="M0,0 L8,4 L0,8 z"/></marker></defs>
  <line class="lane" x1="0" y1="56" x2="600" y2="56"/>
  <text class="lane-label" x="0" y="32">API</text><text class="lane-label" x="0" y="88">Logic</text>
  <rect class="box" x="96" y="12" width="168" height="32" rx="4"/><text x="108" y="33">Reports API</text>
  <rect class="box new" x="96" y="68" width="168" height="32" rx="4"/><text x="108" y="89">+ CSV streamer (new)</text>
  <rect class="box" x="400" y="68" width="168" height="32" rx="4"/><text x="412" y="89">Report query</text>
  <path class="edge new" d="M180,44 V67" marker-end="url(#arrow)"/>
  <path class="edge new" d="M264,84 H399" marker-end="url(#arrow)"/><text class="edge-label" x="276" y="78">one page at a time</text>
</svg>
</div>

<table aria-label="Components">
  <thead><tr><th scope="col">Component</th><th scope="col">What it does here</th><th scope="col">Change</th></tr></thead>
  <tbody>
    <tr><td>Reports API</td><td>New route <code>GET /reports/export</code>; sets the CSV headers.</td><td>Modified, 1 file</td></tr>
    <tr><td>CSV streamer</td><td>Turns pages of rows into CSV lines and honours backpressure.</td><td><span class="state ok">New</span>, 1 file</td></tr>
    <tr><td>Report query</td><td>Gains a paged iterator; the existing callers do not change.</td><td>Modified, 1 file</td></tr>
  </tbody>
</table>

<div class="actions">
  <span class="note">Source: <span class="path">architecture.mmd</span> in this folder.</span>
  <span>Press Approve, or type what to change and press Send feedback. Claude continues from there.</span>
</div>
```

### 4. Directions or versions side by side

Use this when the options are visual: a second mockup next to the first, or two versions of one screen. Each option is a `<label>` around a radio and a preview. The preview is an `<iframe>` of the sibling mockup file, so the user sees the real page, not a description. Under it, state what differs as facts.

```html
<h1>Which layout should the reports page use?</h1>
<p>Both use the app's existing tokens and components. They differ in where the filters sit.</p>

<form class="options" data-group="layout">
  <label class="option" data-choice="v1" data-text="Filters in a left column">
    <span class="pick"><input type="radio" name="layout" value="v1" checked>Filters in a left column</span>
    <span class="preview"><iframe src="mockup.html" title="Preview of the left column layout" loading="lazy"></iframe></span>
    <dl><dt>Rows visible at 900 px</dt><dd>18</dd><dt>Filter changes</dt><dd>Apply at once</dd><dt>Phone</dt><dd>Filters move into a sheet</dd></dl>
  </label>
  <label class="option" data-choice="v2" data-text="Filters in a top bar">
    <span class="pick"><input type="radio" name="layout" value="v2">Filters in a top bar</span>
    <span class="preview"><iframe src="mockup-v2.html" title="Preview of the top bar layout" loading="lazy"></iframe></span>
    <dl><dt>Rows visible at 900 px</dt><dd>15</dd><dt>Filter changes</dt><dd>Apply at once</dd><dt>Phone</dt><dd>Filters wrap to two lines</dd></dl>
  </label>
</form>

<div class="actions">
  <span class="note">Open a preview full size: <a href="mockup.html">left column</a>, <a href="mockup-v2.html">top bar</a>.</span>
  <span>Select an option, then press Send choice. Claude continues from there.</span>
</div>
```

For a revised fragment screen, start it with what changed, as text:

```html
<p class="changed">Revision 2. Changed since revision 1: the effort row uses measured numbers, and the background job option is removed.</p>
```

### 5. UI mockup: a full document

A mockup is the user's product, not this tool. It does not use the frame or its look. Write two files: `mockup.css` first, then `mockup.html` (a full document with no `<style>` block that links the CSS). The server serves a full document as it is, inside the page's sandboxed frame; the header and the gate controls are in the page around it.

Work in this order.

1. **Ground.** Read the existing app: its tokens, stylesheets, component library, screenshots, `brand.md`. An existing design is the constraint. With no app yet, the ground is the brief: who uses the screen, how often, on what device, to do what.
2. **Write the direction before any CSS.** Three lines, in the chat. They also go into `brand.md` when ui-design.md writes one, which is only for an app with no tokens of its own:
   - purpose and audience ("support agents scan 200 tickets a day on a desktop");
   - one typographic decision and its reason ("14 px system sans, tabular numbers, because the content is ids and times");
   - one colour decision and its reason ("the app's blue for the one primary action; status as text, because agents scan for words").
   Each line names a fact about this product. A line that fits any brief ("clean and modern") is not a direction; rewrite it.
3. **Build** from the tokens in [design-tokens.md](design-tokens.md): semantic tokens only in component rules, one design in light and dark (two value maps, no theme switch unless the product has one), the viewports stated in the direction. One file pair holds every screen the spec names, each as a section. Use the feature's real labels and realistic data, and include its empty, loading and error states. Stamp `data-mid="…"` on key elements so a click can be traced.
4. **Review** against the [review checklist](../../../lore/deep/design-principles.md#review-checklist) and fix what fails before the user sees it.

**Fonts.** System font stacks are the default and are a good choice. Name a specific typeface only when the app already ships it or the user supplies it. Do not link a hosted font: the browser would fetch it from that host each time the page opens. Never record a typeface in `brand.md` that the mockup did not render.

**Defaults to avoid, unless the brief or the existing app asks for them.** Each one is a habit, not a decision. If you use one, the direction must say why.

- Gradients as decoration: gradient backgrounds, gradient buttons, a radial wash behind the content.
- Gradient-filled text.
- Coloured or glowing shadows, and more than one level of shadow.
- Blurred glass panels and noise textures.
- Small uppercase labels with wide letter-spacing above headings.
- Pill shapes and very round corners on everything.
- Decorative glyphs: sparkles, stars, arrows on buttons and links, emoji as icons.
- Violet or purple as the accent on a near-black background.
- Motion on load and hover lift on cards: fade-up entrances, floating elements, looping animation. Motion answers an action and stays under about 200 ms.
- Title Case headlines and stock phrases ("Get started", "Powered by", "Choose your plan") where a specific sentence would say more.
- A marketing page layout (large headline, three feature cards, floating stat cards) for a screen that is a tool. A settings screen is a form. A report is a table.

Skeleton. It fixes the file pair and the stamps and nothing about the look:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Reports: export, mockup 1</title>
  <link rel="stylesheet" href="mockup.css">
</head>
<body>
  <header data-mid="app-header"></header>
  <main data-mid="reports"></main>
</body>
</html>
```

### 6. More than one screen

One rule, the same as in ui-design.md: a mockup is one file pair, and each screen the spec names is a section of `mockup.html`, in the order the user meets them. The user approves one file at one gate.

Write a second pair (`settings.css` + `settings.html` next to the first) only when the user asks to click through separate pages. Then the pages link to each other with relative links, so they work through the server and from the file system; keep the token blocks identical in every CSS file and write all pages in one pass.

### 7. Revising

Never overwrite. A mockup revision is a new pair, `mockup-v2.css` + `mockup-v2.html`, and the HTML links its own CSS. A fragment revision is `approaches-v2.html`. A fundamentally different design goes into `<design-dir>/screens/v2/`; tell the user: "Screen set 2 is at `<url-base>/v2/`."

## Capturing approved designs

When the user approves a screen, capture it per theme and per viewport into `.workspace/local/screens/<feature>/v<n>/<theme>-<viewport>.png`, list the paths in the closing message, and diff against the previous version with `scripts/screen-diff.cjs`. The procedure is in [capture.md](capture.md). The approved HTML in `<design-dir>/screens/v{n}/` is the durable design artifact; the spec names it.
