# Architecture as code — the `.mmd` + HTML convention

Read this when `/spec` sketches the architecture of the recommended approach ([gates.md](gates.md)). Write the architecture as text first and draw it second. Text diagrams diff, review on GitHub and in Confluence, and pass through `tools/ste-lint`. The same convention serves `/research` research artifacts and `/migrate` comprehension dossiers (last section).

## Files, in order

All files go under `<design-dir>/screens/v<n>/` (defined in [design-mode.md](design-mode.md)).

1. **`architecture.mmd`** — the source of truth, written to disk every time. Put two diagrams in one file, each in its own fenced block with a one-line heading comment.
   - A **C4-style component diagram** (`graph TD` or `flowchart LR`). Show the containers and components of the chosen approach, with their responsibilities as node labels. Draw data stores as cylinders and external systems as rounded nodes. Label the edges for the main dependencies. Keep it to the components the feature touches. This is not a map of the whole system.
   - A **sequence diagram** (`sequenceDiagram`) of the main flow. Show the user action, each component in call order, the data store, and the response. Use one diagram per primary flow. A second flow goes in `architecture-flow-2.mmd`.
   Write plain Mermaid. Do not add `style` lines with hardcoded colours.
2. **`architecture.svg`** — optional. The screen needs no render: it draws its box diagram by hand (item 3). Skip the check unless the user asks for a rendered `.svg` file of the `.mmd` source. Only then look for `mmdc` (the Mermaid CLI) with `command -v mmdc`; that check goes through Claude Code's normal permission prompt, once. When `mmdc` is found, run `mmdc -q -i architecture.mmd -o architecture.svg` in the screens folder. **Never install `mmdc`** or any package to get it. A missing renderer is the normal case, not an error. `mmdc` renders one diagram per file. When the sequence diagram is in the same `.mmd`, split a copy into `architecture-components.mmd` and `architecture-sequence.mmd` for rendering, and keep the combined file as the source. Add a `.png` only when the user asks for an image to paste elsewhere.
3. **The screen** — the decision screen `approaches.html`, or a standalone `architecture.html` (templates in [visual-companion.md](visual-companion.md), screen types 1 and 3). The page shows the diagram as **inline SVG** inside `<div class="diagram">`. It loads no script and no file from the network: the companion frame no longer fetches Mermaid from a CDN, so the page renders offline and from `file://`.
   - When `architecture.svg` exists, paste its `<svg>…</svg>` inline. Use no `<img>` and no external file.
   - Otherwise write the inline SVG by hand as a box diagram, following the styling rules below. This is the usual path, and it runs no command.
   The page does not carry the Mermaid source. Link the `.mmd` file by name in the closing line of the screen.

## Styling rules for a hand-written diagram

The frame styles these classes; the SVG itself carries no colours.

- `<svg viewBox="0 0 W H" width="W" height="H" role="img">` with a `<title>` and a `<desc>` that states the flow in a sentence. Give `width` and `height` so the text is never scaled below its size.
- **Component:** one `<rect class="box" rx="4">` (a 1 px outline) and one `<text>` at 13 px. Boxes are 168 by 32 on a 4 px grid.
- **Layers:** one row per layer (client, API, logic, data), 56 px high, separated by `<line class="lane">` hairlines, each with a `<text class="lane-label">`. No filled bands.
- **New component:** `class="box new"` (dashed outline) and a "+" before its name. The word "new" may follow in brackets.
- **The component the decision is about:** `class="box active"` (a 2 px accent outline). Use it on one box at most.
- **Edges:** `<path class="edge">` with straight, right-angled segments and one arrowhead style (`marker-end` on a `<marker>` whose path has `class="arrowhead"`). A new dependency is `class="edge new"` (dashed). Label an edge with `<text class="edge-label">` only when the label adds a fact, and keep labels off the lane lines.
- No gradients, shadows, icons or colour fills. State is said in words in the table under the diagram.

The `.mmd` file is what the spec links (Design Artifacts section, [spec-format.md](spec-format.md)). It is also what `/breakdown` reads for the dependency map, and what a reviewer diffs between v<n> and v<n+1>.

## The same convention elsewhere

`/research` research artifacts and `/migrate` comprehension dossiers follow the same rule when they describe a system or a flow. A Mermaid block in the Markdown document is the source: a component diagram for structure, a sequence diagram for a flow. An SVG next to it is rendered only when `mmdc` is already on PATH, and `mmdc` is never installed. The Markdown stays complete without the SVG. For `/research`, put the block in the research file under `.workspace/shared/research/`. For `/migrate`, put it in the dossier's structure section and in the parity contract's flow section. Diagrams are text first so they diff, lint and render on GitHub.
