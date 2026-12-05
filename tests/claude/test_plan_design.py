"""plan.html design self-test — the acquired design principles checked by code, not by eye.

The walkthrough page `tools/plan-render` emits is held to lore/deep/design-principles.md: WCAG AA
contrast for every text token on the page, surface and sunk backgrounds in both themes (and 3:1 for
the control edge), 32 px buttons with 44 px under a coarse pointer, a prefers-reduced-motion block, a visible
`:focus-visible` style, and a `<title>`, `<desc>` and a screen-reader data table for every chart.
Tokens are parsed out of the template in the tool source, so a palette change that breaks contrast
fails here before it ships. The live-loop additions are held to the same contract: the revising ring
is a `role="status"` live region inside an `aria-busy` card, notices from the session land in a
visually-hidden live region that is announced even while the helper panel is closed, and every
control that must not fire during a revision (or in a read-only artifact view) is `disabled`, not
merely greyed.
"""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "plan-render"
SRC = TOOL.read_text(encoding="utf-8")
FIXTURE = ROOT / "tests" / "claude" / "fixtures" / "plans" / "valid.json"

TEXT_TOKENS = ("ink", "ink-2", "ink-3", "accent", "ok", "warn", "stop")
BACKGROUNDS = ("bg", "surface", "sunk")
COLOUR_TOKENS = ("bg", "surface", "sunk", "ink", "ink-2", "ink-3", "line", "line-strong", "accent",
                 "on-accent", "ok", "warn", "stop")


def tokens(theme: str) -> dict[str, str]:
    """The colour map of one theme from the shared token block: `:root{…}` is light, and
    `:root[data-theme="dark"]{…}` is dark (the prefers-color-scheme copy must equal it)."""
    block = re.search(r"/\* view-tokens:start.*?/\* view-tokens:end \*/", SRC, re.S)
    assert block, "no shared token block in tools/plan-render"
    head = r":root\{" if theme == "light" else r':root\[data-theme="dark"\]\{'
    m = re.search(head + r"(.*?)\}", block.group(0), re.S)
    assert m, f"no token map for theme {theme}"
    return {k: v for k, v in re.findall(r"--([\w-]+):(#[0-9A-Fa-f]{6})", m.group(1))}


def luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def rendered() -> str:
    return subprocess.run([sys.executable, str(TOOL), "html", str(FIXTURE)], capture_output=True,
                          text=True, timeout=120, check=True).stdout


class ContrastTests(unittest.TestCase):
    def test_text_tokens_reach_aa_on_canvas_and_surface_in_both_themes(self) -> None:
        for theme in ("light", "dark"):
            t = tokens(theme)
            for fg in TEXT_TOKENS:
                for bg in BACKGROUNDS:
                    with self.subTest(theme=theme, fg=fg, bg=bg):
                        self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5,
                                                f"--{fg} {t[fg]} on --{bg} {t[bg]} ({theme})")

    def test_on_accent_reaches_aa_on_accent(self) -> None:
        for theme in ("light", "dark"):
            t = tokens(theme)
            with self.subTest(theme=theme):
                self.assertGreaterEqual(contrast(t["on-accent"], t["accent"]), 4.5)

    def test_control_boundary_line_reaches_3_to_1_on_surface(self) -> None:
        for theme in ("light", "dark"):
            t = tokens(theme)
            with self.subTest(theme=theme):
                for bg in BACKGROUNDS:
                    self.assertGreaterEqual(contrast(t["line-strong"], t[bg]), 3.0,
                                            f"--line-strong {t['line-strong']} on --{bg} ({theme})")
        # every control takes its edge from --line-strong; --line is for dividers only
        for rule in (r"\n\.btn\{([^}]*)\}", r"\n\.sheet textarea,\.helper-form textarea\{([^}]*)\}",
                     r"\n\.themepick select\{([^}]*)\}"):
            self.assertIn("border:1px solid var(--line-strong)", re.search(rule, SRC).group(1))

    def test_both_themes_define_the_same_tokens(self) -> None:
        light, dark = tokens("light"), tokens("dark")
        self.assertEqual(sorted(light), sorted(dark), "dark is the same design with a second value map")
        self.assertEqual(sorted(light), sorted(COLOUR_TOKENS))
        block = re.search(r"/\* view-tokens:start.*?/\* view-tokens:end \*/", SRC, re.S).group(0)
        auto = re.search(r'@media \(prefers-color-scheme:dark\)\{:root:not\(\[data-theme="light"\]\)\{(.*?)\}\}', block, re.S)
        self.assertIsNotNone(auto, "dark follows the system unless data-theme says light")
        forced = re.search(r':root\[data-theme="dark"\]\{(.*?)\}', block, re.S)
        self.assertEqual(auto.group(1), forced.group(1), "the system-dark and forced-dark maps are one map")
        # no per-layer lane tints, no tinted status backgrounds, no cream canvas
        self.assertNotRegex(SRC, r"--l-\d|--(ok|warn|stop|accent)-bg|--canvas")

    def test_contrast_formula_self_check(self) -> None:
        self.assertAlmostEqual(contrast("#000000", "#FFFFFF"), 21.0, places=1)
        self.assertAlmostEqual(contrast("#777777", "#FFFFFF"), 4.48, places=2)


class TargetsAndMotionTests(unittest.TestCase):
    def test_buttons_are_32px_and_44px_under_a_coarse_pointer(self) -> None:
        """WCAG 2.2 SC 2.5.8 asks for 24 px; the page uses 32 px buttons with 8 px gaps on a pointer
        device and 44 px on touch. The wave tabs stay 44 px everywhere."""
        m = re.search(r"\n\.btn\{([^}]*)\}", SRC)
        self.assertIsNotNone(m)
        rule = m.group(1)
        for prop in ("min-height", "min-width"):
            v = re.search(prop + r":(\d+)px", rule)
            self.assertIsNotNone(v, f".btn lacks {prop}")
            self.assertGreaterEqual(int(v.group(1)), 32)
        coarse = re.search(r"@media \(pointer:coarse\)\{\.btn[^{]*\{([^}]*)\}", SRC)
        self.assertIsNotNone(coarse, "touch devices get the larger target")
        self.assertRegex(coarse.group(1), r"min-height:44px;min-width:44px")
        self.assertRegex(re.search(r"\n\.controls\{([^}]*)\}", SRC).group(1), r"gap:var\(--s2\)", "8 px between targets")
        tl = re.search(r"\n\.tl\{([^}]*)\}", SRC).group(1)
        self.assertRegex(tl, r"min-height:(4[4-9]|[5-9]\d)px")

    def test_the_helper_opens_from_a_header_button_not_a_floating_one(self) -> None:
        self.assertNotIn("helper-fab", SRC)
        header = SRC.split('<header class="top">')[1].split("</header>")[0]
        self.assertIn('<button class="btn" id="helperbtn" aria-expanded="false" aria-controls="helper">Ask Claude</button>', header)
        helper = re.search(r"\n\.helper\{([^}]*)\}", SRC).group(1)
        self.assertIn("position:sticky", helper, "the panel is a docked column")
        self.assertNotIn("position:fixed", helper)
        self.assertNotIn("box-shadow", helper)
        self.assertLess(SRC.index('<div class="shell">'), SRC.index('<aside class="helper" id="helper"'))

    def test_reduced_motion_block_and_duration_tokens(self) -> None:
        self.assertRegex(SRC, r"@media \(prefers-reduced-motion:\s*reduce\)\{\*\{transition:none!important;animation:none!important\}")
        for tok in ("--dur:120ms", "--ease:cubic-bezier(.2,0,0,1)"):
            self.assertIn(tok, SRC)
        # one duration, at most 150 ms, and nothing moves on load: the only keyframes are the revising spinner
        self.assertEqual(re.findall(r"@keyframes (\w+)", SRC), ["spin"])
        self.assertNotRegex(SRC, r"transition:[^;}]*\d{3,}ms")
        self.assertIn("matchMedia('(prefers-reduced-motion: reduce)')", SRC, "the player honours reduced motion too")

    def test_focus_visible_style_exists(self) -> None:
        self.assertRegex(SRC, r"\n:focus-visible\{outline:2px solid var\(--accent\);outline-offset:2px\}")

    def test_disabled_and_hover_states_exist(self) -> None:
        self.assertIn(".btn:disabled{opacity:.38", SRC)
        self.assertIn(".btn:hover{background:var(--sunk)}", SRC)
        self.assertNotRegex(SRC, r":hover\{[^}]*transform", "hover changes the background, nothing lifts")


class ChartAccessibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = rendered()

    def test_every_chart_svg_has_a_title_and_a_sr_table_sibling(self) -> None:
        charts = re.findall(r'<div class="chart" data-chart="([^"]+)">(.*?</table>)</div>', self.html, re.S)
        self.assertGreaterEqual(len(charts), 6)
        for key, body in charts:
            with self.subTest(chart=key):
                if body.startswith('<table class="facts">'):
                    # fewer than four values: the visible table is the content, there is no image to describe
                    self.assertNotIn("<svg", body)
                    self.assertRegex(body, r'<caption class="label">[^<]+</caption>')
                    self.assertIn('<th scope="row">', body)
                    continue
                svgs = re.findall(r"<svg\b.*?</svg>", body, re.S)
                self.assertEqual(len(svgs), 1)
                svg = svgs[0]
                self.assertRegex(svg, r'<svg[^>]*role="img"[^>]*aria-labelledby="([\w-]+)-t \1-d"')
                self.assertRegex(svg, r"<title id=\"[\w-]+-t\">[^<]+</title>")
                self.assertRegex(svg, r"<desc id=\"[\w-]+-d\">[^<]+</desc>")
                after = body.split("</svg>", 1)[1]
                self.assertTrue(after.startswith('<table class="sr"><caption>'), "data table must follow the svg")
                self.assertIn("<th>", after)
                self.assertIn("<td>", after)

    def test_map_and_wave_graph_are_labelled_images(self) -> None:
        self.assertIn('role="img" aria-labelledby="maptitle mapdesc"', self.html)
        self.assertIn('<svg class="wavegraph" viewBox="0 0 ', self.html)
        self.assertIn('aria-labelledby="wg-title wg-desc"', self.html)

    def test_series_are_distinguished_by_pattern_not_colour_alone(self) -> None:
        self.assertIn('<pattern id="hatch"', self.html)
        self.assertIn('class="bar hatch"', self.html)
        self.assertIn(".chart .task.seq{fill:url(#hatch-warn)}", self.html)
        self.assertIn("stroke-dasharray", self.html)

    def test_keyboard_contract_in_the_page(self) -> None:
        self.assertIn('<a class="skip" href="#detail">Skip to step detail</a>', self.html)
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn('role="dialog" aria-modal="true"', self.html)
        self.assertIn('role="group" aria-label="Components"', self.html)
        for key in ("'ArrowRight'", "'ArrowLeft'", "k==='r'", "k==='s'", "k==='a'", "k==='c'", "k==='e'",
                    "k==='d'", "k==='h'", "k==='?'"):
            self.assertIn(key, self.html)


class LiveLoopA11yTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = rendered()

    def test_revising_ring_is_a_live_region_inside_an_aria_busy_card(self) -> None:
        self.assertIn("card.setAttribute('aria-busy',busy?'true':'false')", SRC)
        self.assertIn('<div class="revising" role="status" aria-live="polite">', SRC)
        self.assertIn('<svg class="ring" viewBox="0 0 40 40" aria-hidden="true">', SRC, "the ring is decorative; the text carries the meaning")
        self.assertIn("<b>Claude is revising '+esc(s.id)+'</b>", SRC)
        self.assertIn('<span class="mono" id="elapsed">', SRC)
        self.assertRegex(SRC, r"\.ring circle\.arc\{[^}]*animation:spin 1\.2s linear infinite")
        self.assertIn(".ring circle.arc{stroke-dasharray:160 0}", SRC, "reduced motion: a static full ring, no spinner")
        self.assertIn('<div class="banner" role="status" aria-live="polite">Waiting for Claude — check the session', SRC)
        self.assertEqual(SRC.count("const WAIT_MS=600000"), 1)

    def test_notices_have_a_live_region_outside_the_helper_panel(self) -> None:
        self.assertIn('<div class="sr" id="livenote" role="status" aria-live="polite"></div>', self.html)
        self.assertIn('<div class="helper-log" id="helperlog" aria-live="polite">', self.html)
        self.assertIn("const ln=$('#livenote'); if(ln) ln.textContent=", SRC, "helperSay mirrors Claude/system lines into the hidden live region")
        self.assertIn('<div class="toast" id="toast" role="status" aria-live="polite"></div>', self.html)

    def test_controls_are_disabled_while_revising_or_read_only(self) -> None:
        self.assertIn("const off=busy||link.readOnly;", SRC)
        for act in ("approve", "change", "edit", "defer"):
            self.assertRegex(SRC, r'data-act="%s"[^>]*\'\+\(off\?\' disabled\':\'\'\)' % act, f"{act} button is disabled, not just styled")
        self.assertIn("$('#approveplan').disabled=!(PLAN.status==='in_review'||PLAN.status==='draft')||link.readOnly;", SRC)
        self.assertIn("$('#reject').disabled=link.readOnly||PLAN.status==='approved'||PLAN.status==='rejected';", SRC)
        self.assertIn("$('#helpersend').disabled=link.readOnly;", SRC)
        self.assertIn("if(s.review.status==='revising'||link.readOnly) return;", SRC, "keyboard shortcuts respect the same gate")
        self.assertIn(".btn:disabled{opacity:.38;cursor:default;pointer-events:none}", SRC)

    def test_what_changed_table_is_a_real_table_with_headers(self) -> None:
        self.assertIn('<table class="changes"><thead><tr><th>Field</th><th>v', SRC)
        self.assertIn('<th scope="row" class="mono">', SRC)
        self.assertIn('<span class="state accent" data-badge="version">v', SRC)

    def test_new_component_mark_cannot_be_hit_by_the_active_selector(self) -> None:
        """5.0 drew a second <rect> (the NEW mark) inside the node group, and `.node.active rect`
        restyled it into an empty dashed box. A new component is now a dashed outline plus a "+" in
        its label, and the state selectors take only the node's own rect."""
        self.assertIn(".node.active>rect{stroke:var(--accent);stroke-width:2}", SRC)
        self.assertNotRegex(SRC, r"\.node(\.\w+)? rect\{")
        node = SRC.split("svg+='<g id=\"nodes\"")[1].split("host.innerHTML=svg")[0]
        self.assertEqual(node.count("<rect "), 1)
        self.assertIn("(isNew?'+ ':'')", node)
        self.assertNotIn("badgebg", SRC)

    def test_print_shows_every_step_and_hides_the_controls(self) -> None:
        m = re.search(r"@media print\{\n(.*?)\n\}\n</style>", SRC, re.S)
        self.assertIsNotNone(m)
        rules = m.group(1)
        hidden = rules.split("{display:none!important}")[0]
        for sel in (".actions", ".player .controls", "#detail", ".helper", ".toast", ".sheet-bg"):
            self.assertIn(sel, hidden)
        self.assertIn("#allsteps,#allsteps[hidden]{display:block!important}", rules)
        self.assertIn("#allsteps article{break-inside:avoid", rules)
        self.assertIn('<button class="btn" id="expandall" aria-pressed="false" aria-controls="allsteps">Expand all steps</button>', SRC)
        self.assertIn('<section id="allsteps" aria-label="All steps" hidden></section>', SRC)
        self.assertIn("renderSide(); renderAll();", SRC, "the read-only copy is kept current, so print needs no click")


if __name__ == "__main__":
    unittest.main()
