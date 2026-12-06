# Brand book template

Used at the mockup step ([ui-design.md](ui-design.md)) when the app has no design tokens of its own (a greenfield app or a requested rework) and `.workspace/shared/brand.md` does not exist yet. An app with tokens gets no brand book: its own files are the record. Write it after the direction is decided and the mockup renders. It records decisions and their reasons, so the next session does not have to guess them.

```markdown
# Brand book

## Direction
- Purpose and audience: <who uses this, how often, on what device, to do what>
- Type: <the one typographic decision> — because <a fact about this product>
- Colour: <the one colour decision> — because <a fact about this product>

## Colours (light / dark)
- Background: #<hex> / #<hex>
- Surface: #<hex> / #<hex>
- Text: #<hex> / #<hex>
- Muted text: #<hex> / #<hex>
- Border: #<hex> / #<hex>
- Accent: #<hex> / #<hex>
- Error: #<hex> / #<hex>

## Typography
- Family: <the font stack as written in the CSS>
- Rendered as: <the face the mockup actually showed, for example "system-ui (San Francisco on this Mac)">
- Scale: <sizes>
- Body: <size / line-height>

## Spacing
Base: 4px. Scale: 4 / 8 / 12 / 16 / 24 / 32

## Shape and depth
- Radius: <control> / <container>
- Shadow: <none | one level, on overlays only>
- Motion: <none | on action only, duration>

## Components
- Button: <shape, weight, states>
- Input: <border, focus treatment>
- Table or list: <density, dividers>

## Viewports
<phone, desktop, …> — breakpoints: <values and where they came from>

## Guidelines applied
- Set: <Material 3 | Apple HIG | Fluent 2 | app's own system (<name>) | none: direction from the brief> — chosen because <target platform / existing system>
- Sections consulted: <deep-lore anchors and live page URLs, one per component>
- Current design: <followed | rework requested on YYYY-MM-DD | greenfield>
- Deviations: <component or rule> — <what differs> — <why> (one line each; "none" if none)
- Checklist: <passed | items not satisfied: ...> (from the deep-lore review checklist)
```

Rules:

- **Derive from the app when it has a design.** Copy its tokens; do not restate them from memory.
- **Record only what rendered.** The "Rendered as" line names the face the user saw. Never write a typeface that the mockup did not load. System stacks are a normal answer here.
- **Every decision has a reason that names a fact about this product.** "Looks modern" is not a reason.
- **Both themes.** Each colour has a light and a dark value, and both pass the contrast items of the checklist.
- Also write `.workspace/shared/design-tokens.css` (the tier 1 and tier 2 blocks from [design-tokens.md](design-tokens.md)), so `/breakdown` and `/tdd` build against the exact tokens. `/worktree` carries both files to the feature branch and `/land` stages them.
- The **Guidelines applied** section follows [design-principles.md](design-principles.md): the guideline set, what was consulted, whether the current design was followed, and each deliberate deviation with its reason.

Tell the user in one line: "The brand book is at `.workspace/shared/brand.md`; later mockups for this project follow it."
