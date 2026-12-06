# Design tokens, direction, theming and responsive rules

How `/spec` builds a mockup's styles. Read it at the mockup step ([ui-design.md](ui-design.md)). One architecture serves three needs: the look fits this product, light and dark are one design, and one layout serves every stated viewport.

## 1. Two-tier tokens (CSS custom properties)

When the app already has tokens, import them and skip to section 2. Write new tokens only for a greenfield app or a requested rework.

**Tier 1, primitives.** Raw scales named by value. Components never use them directly.

```css
:root{
  /* one neutral ramp and one accent ramp; add a hue only when the direction needs it */
  --c-neutral-0:#fff; --c-neutral-50:#f7f7f6; /* … */ --c-neutral-900:#17181a;
  --c-accent-400: …; --c-accent-600: …;
  --font-sans: …; --font-mono: …;            /* a system stack, or the faces the app already ships */
  --step--1: …; --step-0: …; --step-1: …;   /* a type scale sized for this content: dense data and long reading differ */
  --space-1:.25rem; --space-2:.5rem; --space-3:.75rem; --space-4:1rem; --space-6:1.5rem; --space-8:2rem;
  --radius-control: …; --radius-container: …; /* from the direction; square is a valid answer */
  --ease: …; --dur: …;                       /* motion answers an action; "none" is a valid answer */
}
```

**Tier 2, semantics.** Named by role. This is the only tier component CSS may reference.

```css
:root{ /* light map */
  --bg:var(--c-neutral-50); --surface:var(--c-neutral-0); --surface-2:var(--c-neutral-100);
  --text:var(--c-neutral-900); --text-muted:var(--c-neutral-600); --border:var(--c-neutral-200);
  --accent:var(--c-accent-600); --accent-text:var(--c-neutral-0); --focus:var(--c-accent-600);
}
[data-theme="dark"]{ /* the same names, re-pointed; see section 3 */
  --bg:var(--c-neutral-900); --surface:var(--c-neutral-800); --surface-2:var(--c-neutral-700);
  --text:var(--c-neutral-50); --text-muted:var(--c-neutral-300); --border:var(--c-neutral-700);
  --accent:var(--c-accent-400); --accent-text:var(--c-neutral-900); --focus:var(--c-accent-400);
}
```

The block shows the shape: the names and the two tiers. Every elided value (colours, fonts, type scale, radii, motion) is a decision about this product, taken from the direction in section 2. Do not copy values from this plugin's own review pages; they are a tool's look, not the product's. A font other than a system stack goes into `--font-sans` only under the font rule in [ui-design.md](ui-design.md#fonts-and-defaults-to-avoid): the app already ships it, or the user supplied it.

**Self-check before the mockup is shown.** Component CSS references only `var(--<semantic>)`. Search the mockup for `#[0-9a-fA-F]{3,6}` and `rgb(` outside the token blocks. A hit is a defect: it breaks theming.

## 2. Direction before CSS

A look is a decision about this product, not a draw from a list of styles. There is no seed and no archetype pool.

1. **Ground.** In an existing app, the ground is the app: its tokens, components, screenshots and `brand.md`. In a greenfield app or a rework, the ground is the brief: who uses the screen, how often, on which device, to do what.
2. **Write the direction, three lines, before any CSS:** purpose and audience; one typographic decision with its reason; one colour decision with its reason. Put the same three lines in `brand.md` when one is written (only for an app with no tokens of its own; ui-design.md, section 3).
3. **Test each line.** Ask: would I write this line for any brief? "Clean, modern and friendly" fits everything, so it decides nothing. "Dense rows and tabular numbers, because agents compare 200 tickets a day" fits one product.
4. **Build**, then **review** against the [review checklist](../../../lore/deep/design-principles.md#review-checklist).

When the user asks to see another option, the second mockup differs in a way that follows from the brief (layout, density, which component carries the task), and its direction says which fact led to the difference. In an existing app the two share the app's fonts, palette and components. A platform system font the guideline set prescribes (Roboto, SF Pro, Segoe UI) is always allowed.

The list of defaults to avoid is in [ui-design.md](ui-design.md#fonts-and-defaults-to-avoid).

## 3. Light and dark are one design

The layout, spacing, type, radii and motion are the same in both. Only the colour tokens are re-pointed.

- **Structure is theme-agnostic.** Layout, spacing, type and component-shape rules live outside the token blocks.
- **Dark is a second value map, not an inversion.** Do not use pure `#000`. A surface that sits higher is lighter, because a shadow does not read on a dark background. The accent goes one step lighter and less saturated. Borders stay visible: check them against the surface.
- **Contrast.** Text on its background is at least 4.5:1 in both maps (3:1 for large text). A control's edge is at least 3:1.
- **Initial theme.** Follow `prefers-color-scheme`; a `[data-theme]` attribute overrides it, which the capture step uses to render both themes. Put a theme switch into a mockup only when the product has one: a switch in every mockup is the tool's widget, not the product's.

## 4. Responsive

1. **Viewports.** Read the app's breakpoints from its styles or config and use them. With none found, use phone and desktop. State the choice in the direction; do not ask. Record it in `brand.md`.
2. **Breakpoints** (mobile-first, `min-width`): tablet 640px, desktop 1024px, wide 1440px. Preview widths: phone 390, tablet 834, desktop 1440, wide 1920 (the capture sizes in [capture.md](capture.md)).
3. **One design across breakpoints.** One token-driven layout that reflows (grid `auto-fit` and `minmax`, a table that becomes a list). Not a separate design per size.
4. **Check** each stated viewport for horizontal overflow before the mockup is shown.

## 5. What lands in `.workspace/shared/`

Both files are written only for an app with no tokens of its own. An app with tokens keeps its own files, and the spec names them.

- `brand.md`: the three-line direction, the token values for both themes, the viewports and breakpoints, the guidelines applied.
- `design-tokens.css`: the tier 1 and tier 2 blocks, importable by real code.
- `/worktree` carries both to the feature branch with the spec, and `/land` stages them.
- The spec references both, so `/breakdown`, `/build` and `/tdd` build against the exact tokens.
