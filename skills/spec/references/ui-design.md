# The mockup gate (UI work only)

Read this for step 5 of `/spec`. One gate: the user approves one mockup. Everything before the gate is your work, not a question. Placeholders: `<design-dir>` is `.workspace/shared/designs/YYYY-MM-DD-<feature>` (`.workspace/shared/mockups/…` with `--design-only`).

## 1. Ground in the current design

- Inventory what the app already looks like: `.workspace/shared/brand.md`, `.workspace/shared/design-tokens.css`, the app's stylesheets and theme files, its component library, any screenshots.
- The current design is the constraint. Use its fonts, palette, spacing and components. Depart from it only when the user asked for a rework or the app has no design yet.
- Pick the guideline set by target platform: Android, Material web and Flutter use Material 3; Apple platforms use the Apple HIG; Windows and Microsoft 365 use Fluent 2; a neutral web app uses its own system, or with none, the direction you write from the brief. Read the matching section of the deep lore ([Material 3](../../../lore/deep/design-principles.md#material-3), [Apple HIG](../../../lore/deep/design-principles.md#apple-hig), [Fluent 2](../../../lore/deep/design-principles.md#fluent-2), [design systems](../../../lore/deep/design-principles.md#design-systems)).
- A live guideline page (WebFetch) helps for a specific component. It is not pre-approved, so it prompts. Paraphrase; never paste guideline text into a mockup.

## 2. State the direction and the viewports

Write the direction in the chat, three lines, then go on without waiting:

1. **Purpose and audience:** "support agents scan 200 tickets a day on a desktop".
2. **One typographic decision and its reason.** Use system font stacks by default; name a typeface only when the app already ships it or the user supplies it.
3. **One colour decision and its reason.** In an existing app this is the app's own palette.

Each line names a fact about this product. A line that fits any brief ("clean and modern") decides nothing: rewrite it.

Then one line for the viewports. Read the app's breakpoints from its styles or config and use them. With none found, use phone and desktop. Say which: "Viewports: phone and desktop, from `tailwind.config.js`. Say so for tablet or wide."

Do not ask which direction or which viewports. The user corrects either by saying so, and the mockup gate is where they see the result.

## 3. Build one mockup

- **Tokens and `brand.md`, one rule.** When the app has tokens, import them and write neither file: the direction stays in the chat and in the spec. When it has none (a greenfield app or a requested rework), write `.workspace/shared/design-tokens.css` (primitives plus semantic tokens, with light and dark maps; rules in design-tokens.md) and `.workspace/shared/brand.md` (template in brand-book.md: the three-line direction, the viewports, and a **Guidelines applied** section). `/worktree` and `/land` carry both files with the spec.
- **One file, every screen.** The mockup is one HTML file. Each screen the spec names is a section in it, in the order the user meets them, with a heading that names the screen. Build the screens the spec names and no others; a state of a screen (empty, loading, error) is part of that screen's section, not a new screen. Write a second file pair only when the user asks to click through separate pages.
- **Files.** Write `<design-dir>/screens/v1/mockup.css`, then `<design-dir>/screens/v1/mockup.html` with no `<style>` block. Components use only semantic tokens (`var(--…)`), never a primitive or a raw hex value.
- **One design, two themes.** Light and dark are two value maps of the same tokens, chosen by `prefers-color-scheme`. Put no theme switch into the mockup unless the product has one: the capture step renders both themes.
- **Responsive.** Mobile-first, with `@media (min-width: …)` for each stated viewport.
- **Real content.** Use the feature's real labels, realistic data and its empty, loading and error states. No placeholder text.
- **Self-check.** Search the mockup for a raw `#hex` or `rgb(` outside the token blocks and fix each hit. Run the [review checklist](../../../lore/deep/design-principles.md#review-checklist), fix every failing item, and list the items you could not satisfy in the message that presents the mockup.

## 4. Show it and ask once

- **Artifact:** when the session offers Design artboards, show one artboard per viewport with light and dark side by side; otherwise publish `mockup.html` as a plain artifact page. Give the link. Iterate on disk first, then update the page. The gate is the chat question below.
- **Text:** describe the layout, the token direction, how it adapts across the viewports, and that light and dark share one design. The gate is the chat question below.

Then call `AskUserQuestion` with header: "Mockup" and options: **Approve (Recommended)** (the review checklist passed; this mockup becomes the implementation target), **Show another** (build a second mockup that differs in layout or density for a reason from the brief; this one is kept).

End the turn at the call. A free-form "looks good" is approval. Free text is a change request: write `mockup-v2.css` and `mockup-v2.html` (never overwrite), show them, ask again. A request for another direction is the same event: build the second mockup from the brief and keep the first.

## 5. After approval

- Capture the approved mockup per theme and per viewport (capture.md), so the page is never the only copy.
- The approved mockup is the implementation target. The spec's Design Artifacts section names the file. When the implementation must deviate, the deviation is reported in one line of the spec (`**Deviations:**`) and in the build report. There is no strict or reference mode to choose.
- **`/design-sync`, one line, not a question.** When the repository has its own component library, add one sentence to the closing message: "`/design-sync` publishes this repository's design system to claude.ai as a Design System artifact, so later designs use your components." Do not run it, and do not ask whether to run it.

## Fonts and defaults to avoid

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
