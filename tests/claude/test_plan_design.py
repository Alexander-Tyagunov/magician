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

The 6.0 layout is pinned here too: the default view is a step table (one row per step, the selected
row `aria-selected`) beside the selected step's detail; Play, Restart, Speed and the wave timeline
exist only in Present mode; the "Requirement coverage" panel exists only for a `magician.plan/2`
plan. The checks that need a rendered page run in headless Chrome and skip without Playwright.
"""
from __future__ import annotations

from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001 - any import failure means "no browser tests here"
    sync_playwright = None

CHROME = "/usr/bin/google-chrome"


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "plan-render"
SRC = TOOL.read_text(encoding="utf-8")
FIXTURE = ROOT / "tests" / "claude" / "fixtures" / "plans" / "valid.json"
V2 = ROOT / "tests" / "claude" / "fixtures" / "plans" / "v2.json"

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

    def test_the_helper_opens_from_a_toolbar_button_not_a_floating_one(self) -> None:
        """6.0.0 final: the header holds only the plan decision (Reject and the approve buttons), so
        it stays one row at 1440 with three approve actions; Ask Claude and Show plan document sit
        in the controls row under it. Still a labelled in-flow button, never a floating one."""
        self.assertNotIn("helper-fab", SRC)
        header = SRC.split('<header class="top">')[1].split("</header>")[0]
        self.assertEqual(re.findall(r'<button[^>]* id="(\w+)"', header), ["reject", "approvebuild", "approvestay", "approveplan"])
        controls = SRC.split('<div class="controls">')[1].split("</div>")[0]
        self.assertIn('<button class="btn" id="helperbtn" aria-expanded="false" aria-controls="helper">Ask Claude</button>', controls)
        self.assertIn('<button class="btn" id="showmd" aria-haspopup="dialog">Show plan document</button>', controls)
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
                    "k==='d'", "k==='h'", "k==='?'", "k===' '",
                    # 6.0: the step table adds keys; none of the 5.x keys above was removed
                    "k==='j'", "k==='k'", "k==='p'", "k==='Escape'", "k==='ArrowDown'", "k==='ArrowUp'", "k==='Enter'"):
            self.assertIn(key, self.html)
        help_panel = self.html.split('<div class="help" id="help">')[1].split("</dl>")[0]
        for key in ("J", "K", "Left", "Right", "Up", "Down", "Enter", "A", "C", "E", "D", "H", "P", "Space", "R", "S", "?", "Esc"):
            self.assertIn(f'<span class="kbd">{key}</span>', help_panel, f"the help panel lists {key}")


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
        # 6.0: an answered plan (approved or rejected on this page) disables the step buttons as well
        self.assertIn("const off=busy||link.readOnly||link.answered;", SRC)
        for act in ("approve", "change", "edit", "defer"):
            self.assertRegex(SRC, r'data-act="%s"[^>]*\'\+\(off\?\' disabled\':\'\'\)' % act, f"{act} button is disabled, not just styled")
        # every approve button the page shows follows the same rule (A15: there are up to three)
        self.assertIn("approveButtons().forEach(b=>{b.disabled=!(PLAN.status==='in_review'||PLAN.status==='draft')||link.readOnly;", SRC)
        self.assertIn("const approveButtons=()=>OPTIONS.map(o=>document.getElementById(APPROVE_IDS[o]));", SRC)
        self.assertIn("$('#reject').disabled=link.readOnly||PLAN.status==='approved'||PLAN.status==='rejected';", SRC)
        self.assertIn("$('#helpersend').disabled=link.readOnly;", SRC)
        self.assertIn("if(s.review.status==='revising'||link.readOnly||link.answered) return;", SRC, "keyboard shortcuts respect the same gate")
        self.assertIn(".btn:disabled{opacity:.38;cursor:default;pointer-events:none}", SRC)

    def test_approve_actions_and_their_event_choices(self) -> None:
        """A15/A11: Approve plan = approve (id #approveplan, unchanged), Approve, stay on this branch
        = approve-stay, Approve and build = approve-build (hidden unless the companion offers it).
        At most three approve buttons; the choice travels in the plan.approved event."""
        header = SRC.split('<header class="top">')[1].split("</header>")[0]
        self.assertEqual(re.findall(r'<button class="btn[^"]*" id="(\w+)" data-approve="([a-z-]+)"( hidden)?>([^<]+)</button>', header), [
            ("approvebuild", "approve-build", " hidden", "Approve and build"),
            ("approvestay", "approve-stay", "", "Approve, stay on this branch"),
            ("approveplan", "approve", "", "Approve plan"),
        ])
        self.assertIn("const APPROVE_IDS={'approve':'approveplan','approve-stay':'approvestay','approve-build':'approvebuild'};", SRC)
        self.assertIn("emit({type:'plan.approved',steps:map,choice:choice});", SRC)
        self.assertIn("return o.includes('approve')?o:['approve','approve-stay']", SRC, "without the companion's list: the two default buttons")
        self.assertIn(".btn[hidden]{display:none}", SRC, "a hidden button is not shown although .btn sets display")

    def test_an_answer_in_the_terminal_reaches_the_page_through_the_state(self) -> None:
        """A14: GET state and the stream carry the server's view of the gate; the page turns
        read-only and says so with no click, and comes alive again when the gate reopens (K1)."""
        self.assertIn("const m=g.source==='chat'?'Answered in the terminal':'Answered on another page'; sendNote(m);", SRC)
        self.assertIn("else if(g&&g.state==='open'&&link.gateClosed){link.gateClosed=false; link.answered=false; link.sentFinal=false; link.readOnly=false; sendNote('')}", SRC)

    def test_touch_rows_map_cue_node_focus_and_sticky_detail(self) -> None:
        """V7: a step row is a 44 px target on a touch screen. V8: a map wider than its box says so,
        and keyboard focus on a node has its own cue (an offset outline and an ink edge), not the
        accent edge of "touched by the selected step". V9: the detail card follows the scroll on
        a wide screen instead of leaving the right column empty."""
        self.assertIn(".steptable tbody tr{height:44px}", SRC.split("@media (pointer:coarse){")[1].split("\n")[0])
        self.assertIn('<p class="hint maphint" id="maphint" hidden>', SRC)
        self.assertIn("h.hidden=!(m.scrollWidth>m.clientWidth+1)", SRC)
        self.assertIn(".node:focus-visible{outline:2px solid var(--accent);outline-offset:3px}", SRC)
        self.assertIn(".node:focus-visible>rect{stroke:var(--ink);stroke-width:2}", SRC)
        self.assertNotIn(".node:focus>rect{stroke:var(--accent)", SRC)
        self.assertIn('@media (min-width:1008px){html:not([data-view="present"]) #detail{position:sticky;top:var(--s3);max-height:calc(100vh - 24px);overflow:auto}}', SRC)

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
        for sel in (".actions", ".player .controls", "#detail", ".helper", ".toast", ".sheet-bg", "#sendnote", ".timeline"):
            self.assertIn(sel, hidden)
        self.assertIn(".steps,.coverage{display:block!important}", rules, "the step table prints even from Present mode")
        self.assertIn(".stepscroll{max-height:none;overflow:visible}", rules, "the printed table is not cut at the scroll height")
        self.assertIn("#allsteps,#allsteps[hidden]{display:block!important}", rules)
        self.assertIn("#allsteps article{break-inside:avoid", rules)
        self.assertIn('<button class="btn" id="expandall" aria-pressed="false" aria-controls="allsteps">Expand all steps</button>', SRC)
        self.assertIn('<section id="allsteps" aria-label="All steps" hidden></section>', SRC)
        self.assertIn("renderSide(); renderAll();", SRC, "the read-only copy is kept current, so print needs no click")


class LayoutSourceTests(unittest.TestCase):
    """The 6.0 layout as it stands in the template: step table and detail by default, the transport in Present mode."""

    def test_default_view_is_a_step_table_beside_the_detail(self) -> None:
        main = SRC.split('<div class="main">')[1].split('<section id="allsteps"')[0]
        order = [main.index(x) for x in ('<section class="card steps"', '<section class="card side"',
                                         '<section class="card detail" id="detail"', '<section class="card map"')]
        self.assertEqual(order, sorted(order), "table and figures in the left column, then the detail, then the map")
        self.assertIn('<table class="steptable" id="steptable" role="grid" aria-labelledby="stepshead"></table>', main)
        self.assertRegex(SRC, r"\n\.main\{display:grid;grid-template-columns:minmax\(0,13fr\) minmax\(0,12fr\)")
        head = SRC.split("t.innerHTML='<thead><tr>")[1].split("</tr></thead>")[0]
        self.assertEqual(re.findall(r'<th scope="col"(?: class="(?:opt|rk)")?>(\w+)</th>', head),
                         ["Step", "Title", "Wave", "Kind", "Risk", "Review", "Covers"])
        # 6.0 final (L11): Wave, Kind and Covers go under 720 px, Risk under 480 px, where the title cell says it in words.
        self.assertEqual(re.findall(r'<th scope="col" class="(\w+)">(\w+)</th>', head),
                         [("opt", "Wave"), ("opt", "Kind"), ("rk", "Risk"), ("opt", "Covers")])
        self.assertIn("@media (max-width:479px){.steptable .rk{display:none}.steptable .narrow{display:inline-block;", SRC)
        self.assertIn("\n.steptable .narrow{display:none}\n", SRC)
        self.assertIn("""(V2?'<th scope="col" class="opt">Covers</th>':'')""", head, "the covers column is for /2 plans")
        self.assertIn("""aria-selected="'+on+'" tabindex="'+(on?0:-1)+'\"""", SRC, "one row is selected and is the one tab stop")
        self.assertIn('<tbody id="steprows">', SRC)

    def test_single_column_below_1008_and_fewer_columns_below_720(self) -> None:
        narrow = re.search(r"@media \(max-width:1007px\)\{(.*)\}\n", SRC).group(1)
        self.assertIn(".main{grid-template-columns:minmax(0,1fr)}", narrow)
        # .rcol wraps the detail card (it bounds the sticky card on a wide screen, V9); both columns dissolve here
        self.assertIn(".lcol,.rcol{display:contents}.steps{order:1}#detail{order:2}", narrow, "the table comes first, then the detail")
        self.assertIn('<div class="rcol">\n  <section class="card detail" id="detail"', SRC)
        self.assertIn("@media (max-width:719px){.steptable .opt{display:none}}", SRC)

    def test_the_transport_lives_in_present_mode(self) -> None:
        controls = SRC.split('<section class="player" aria-label="View controls">')[1].split('<div class="help"')[0]
        for ident in ("play", "restart", "speed"):
            self.assertRegex(controls, rf'<button class="btn ponly" id="{ident}"', f"#{ident} shows only in Present mode")
        for ident in ("prev", "next", "present", "expandall", "helpbtn"):
            self.assertRegex(controls, rf'<button class="btn" id="{ident}"', f"#{ident} is in the default view")
        self.assertIn('<button class="btn" id="present" aria-pressed="false" aria-controls="timeline">Present</button>', controls)
        self.assertIn('html:not([data-view="present"]) .ponly,html:not([data-view="present"]) .timeline{display:none}', SRC)
        self.assertIn('[data-view="present"] .steps,[data-view="present"] .coverage{display:none}', SRC)
        self.assertIn("function setPlaying(p){if(p&&!presenting) setPresent(true);", SRC, "Space still plays: it opens Present mode first")
        self.assertIn("else {delete root.dataset.view; if(playing) setPlaying(false)}", SRC, "leaving Present mode stops Play")

    def test_coverage_panel_is_built_only_from_the_v2_slot(self) -> None:
        self.assertEqual(SRC.count("@@COVERAGE_JS@@"), 1)
        fn = SRC.split("function renderCoverage(){")[1].split("\n}\n")[0]
        self.assertTrue(fn.lstrip().startswith("let h='';@@COVERAGE_JS@@"), "an empty slot leaves h empty")
        self.assertIn("if(!h){if(sec) sec.remove(); return}", fn, "no panel element at all for a /1 plan")
        self.assertIn("""'<span class="state warn">Warning:</span> '""", fn, "an uncovered requirement is marked with a word")
        self.assertNotIn('id="coverage"', SRC.split("<body>")[1].split("<script>")[0], "the panel is not in the static markup")
        v1, v2 = rendered(), subprocess.run([sys.executable, str(TOOL), "html", str(V2)], capture_output=True,
                                            text=True, timeout=120, check=True).stdout
        self.assertNotIn("requirement_coverage", v1)
        self.assertIn("let h='';\n    h+=block('',chart('requirement_coverage'));", v2)

    def test_post_click_status_text(self) -> None:
        self.assertIn('<p class="sendnote state" id="sendnote" role="status" aria-live="polite"></p>', SRC)
        self.assertIn("sendNote('Sent to Claude. If the session stays idle, reply in the terminal.','ok')", SRC)
        self.assertIn("src==='chat'?'Already answered in the terminal':'Already answered'", SRC)
        self.assertIn("if(r.status===409)", SRC)
        self.assertIn("'This page is out of date. Reload it.'", SRC)
        self.assertIn("if(LIVE&&typeof LIVE.nonce==='string') body=JSON.stringify(Object.assign({},ev,{nonce:LIVE.nonce}));", SRC,
                      "the local transport sends the plan gate's nonce; the stored event and the artifact document do not carry it")


@unittest.skipIf(sync_playwright is None, "playwright is not importable")
@unittest.skipUnless(os.path.exists(CHROME), "no Chrome at " + CHROME)
class LayoutBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pages = {}
        for name, src in (("v1", FIXTURE), ("v2", V2)):
            out = Path(cls.tmp.name) / f"{name}.html"
            subprocess.run([sys.executable, str(TOOL), "html", str(src), "--transport", "static", "-o", str(out)],
                           check=True, capture_output=True, timeout=120)
            cls.pages[name] = out
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def open(self, name: str, width: int = 1440, height: int = 900):
        page = self.browser.new_page(viewport={"width": width, "height": height})
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.pages[name].as_uri())
        page.wait_for_timeout(150)
        return page

    def selected(self, page) -> list:
        return page.evaluate("Array.from(document.querySelectorAll('#steptable tr[aria-selected=\"true\"]')).map(r => r.dataset.step || 'overview')")

    def test_table_has_one_row_per_step_and_one_selected_row(self) -> None:
        for name, src in (("v1", FIXTURE), ("v2", V2)):
            with self.subTest(plan=name):
                steps = [s["id"] for s in json.loads(src.read_text(encoding="utf-8"))["steps"]]
                page = self.open(name)
                self.assertEqual(page.evaluate("Array.from(document.querySelectorAll('#steprows tr')).map(r => r.dataset.step)"), steps)
                self.assertEqual(page.evaluate("document.querySelectorAll('#steptable tbody tr').length"), len(steps) + 1,
                                 "the step rows plus the overview row")
                self.assertEqual(self.selected(page), ["overview"])
                heads = page.evaluate("Array.from(document.querySelectorAll('#steptable thead th')).map(t => t.textContent)")
                self.assertEqual(heads, ["Step", "Title", "Wave", "Kind", "Risk", "Review"] + (["Covers"] if name == "v2" else []))
                page.close()
                self.assertEqual(self.errors, [])

    def test_click_and_keys_move_the_selection_the_detail_and_the_map(self) -> None:
        page = self.open("v1")
        page.click("#steprows tr[data-step='T3']")
        self.assertEqual(self.selected(page), ["T3"])
        self.assertEqual(page.evaluate("document.querySelectorAll('#steptable tr[aria-selected=\"false\"]').length"), 12)
        self.assertTrue(page.text_content("#detailbody .stepmeta").startswith("T3, "))
        self.assertIn("T3", page.text_content("#progress"))
        touched = page.evaluate("Array.from(document.querySelectorAll('#map .node.active')).map(n => n.dataset.id).sort()")
        plan = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(touched, sorted(next(s for s in plan["steps"] if s["id"] == "T3")["touches"]))
        self.assertEqual(page.evaluate("document.activeElement.dataset.step"), "T3", "the selected row keeps the focus")
        page.keyboard.press("ArrowDown")
        self.assertEqual(self.selected(page), ["T4"])
        self.assertEqual(page.evaluate("document.activeElement.dataset.step"), "T4", "the focus follows the selection")
        page.keyboard.press("ArrowUp")
        page.keyboard.press("k")
        self.assertEqual(self.selected(page), ["T2"])
        page.keyboard.press("j")
        page.keyboard.press("ArrowRight")
        self.assertEqual(self.selected(page), ["T4"])
        page.keyboard.press("ArrowLeft")
        self.assertEqual(self.selected(page), ["T3"])
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("document.activeElement.id"), "detail", "Enter on a row goes to the detail")
        page.keyboard.press("a")
        self.assertEqual(page.text_content("#steprows tr[data-step='T3'] td:nth-child(6)"), "approved",
                         "the review column follows the mark")
        page.close()
        self.assertEqual(self.errors, [])

    def test_present_mode_toggles_and_holds_the_transport(self) -> None:
        page = self.open("v1")
        for sel in ("#play", "#restart", "#speed", "#timeline"):
            self.assertFalse(page.is_visible(sel), f"{sel} is not in the default view")
        for sel in ("#prev", "#next", "#present", "#steptable", "#detail"):
            self.assertTrue(page.is_visible(sel), sel)
        page.click("#present")
        self.assertEqual(page.get_attribute("#present", "aria-pressed"), "true")
        self.assertEqual(page.text_content("#present"), "Close presentation")
        self.assertEqual(page.evaluate("document.documentElement.dataset.view"), "present")
        for sel in ("#play", "#restart", "#speed", "#timeline", "#prev", "#next", "#detail", "#map"):
            self.assertTrue(page.is_visible(sel), f"{sel} shows in Present mode")
        self.assertFalse(page.is_visible("#steptable"))
        self.assertLess(page.evaluate("document.querySelector('.map').getBoundingClientRect().top"),
                        page.evaluate("document.querySelector('#detail').getBoundingClientRect().top"), "the map leads in Present mode")
        page.click("#play")
        self.assertEqual(page.get_attribute("#play", "aria-pressed"), "true")
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("Escape")
        self.assertEqual(page.get_attribute("#present", "aria-pressed"), "false")
        self.assertEqual(page.get_attribute("#play", "aria-pressed"), "false", "leaving Present mode stops Play")
        self.assertTrue(page.is_visible("#steptable"))
        self.assertFalse(page.is_visible("#timeline"))
        page.keyboard.press(" ")
        self.assertEqual(page.evaluate("[document.documentElement.dataset.view, document.querySelector('#play').getAttribute('aria-pressed')]"),
                         ["present", "true"], "Space opens Present mode and plays")
        page.keyboard.press("p")
        self.assertEqual(page.evaluate("window.__magicianPage.view()"), "review")
        page.close()
        self.assertEqual(self.errors, [])

    def test_coverage_panel_only_for_a_v2_plan(self) -> None:
        page = self.open("v1")
        self.assertEqual(page.evaluate("document.querySelectorAll('#coverage, .coverage').length"), 0)
        self.assertNotIn("Requirement coverage", page.evaluate("document.querySelector('.main').textContent"))
        page.close()
        page = self.open("v2")
        self.assertTrue(page.is_visible("#coverage"))
        self.assertEqual(page.text_content("#coverage caption"), "Requirement coverage")
        rows = page.evaluate("Array.from(document.querySelectorAll('#coverage tbody tr')).map(r => [r.cells[0].textContent, r.dataset.cover, r.cells[1].textContent])")
        self.assertEqual([r[:2] for r in rows], [["R1", "yes"], ["R2", "yes"], ["R3", "yes"], ["R5", "none"]])
        self.assertEqual(rows[0][2], "T1, T3")
        self.assertTrue(rows[3][2].startswith("Warning: no step covers this requirement. Not planned: no user asked for Excel yet"),
                        "the uncovered should requirement says so in words")
        self.assertIn("1 of 4 requirements have no active step", page.text_content("#coveragenote"))
        self.assertEqual(page.text_content("#steprows tr[data-step='T3'] td:nth-child(7)"), "R1, R2.1, R3.1")
        page.keyboard.press("j")
        self.assertIn("R1.1, R1.2", page.text_content("#detailbody .kv dd"))
        box = page.evaluate("(() => { const c = document.querySelector('#coverage').getBoundingClientRect(), s = document.querySelector('.steps').getBoundingClientRect(); return [c.top >= s.bottom, Math.round(c.left) === Math.round(s.left)]; })()")
        self.assertEqual(box, [True, True], "the panel sits under the step table in the same column")
        page.close()
        self.assertEqual(self.errors, [])

    def test_an_undeclared_uncovered_should_requirement_is_a_warning_row(self) -> None:
        """v2-spec.md has R5 (should); the fixture lists it in deferred_requirements. Without that entry
        plan-render warns on stderr and the page must say the same in the panel."""
        with tempfile.TemporaryDirectory() as tmp:
            plan = json.loads(V2.read_text(encoding="utf-8"))
            plan["deferred_requirements"] = []
            (Path(tmp) / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            (Path(tmp) / "v2-spec.md").write_bytes((V2.parent / "v2-spec.md").read_bytes())
            p = subprocess.run([sys.executable, str(TOOL), "html", "plan.json", "--transport", "static", "-o", "plan.html"],
                               cwd=tmp, capture_output=True, text=True, timeout=120)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("coverage: should requirement R5 is covered by no step", p.stderr)
            html = (Path(tmp) / "plan.html").read_text(encoding="utf-8")
            self.assertIn('<tr><th scope="row">R5</th><td>no step</td><td></td></tr>', html)
            self.assertNotIn("Excel", html, "nothing but the id comes from the spec")
            page = self.browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto((Path(tmp) / "plan.html").as_uri())
            page.wait_for_timeout(150)
            cell = page.text_content("#coverage tbody tr[data-cover='none'] td")
            page.close()
        self.assertTrue(cell.startswith("Warning: no step covers this requirement."), cell)

    def test_one_column_with_the_table_first_below_720(self) -> None:
        page = self.open("v2", 390, 844)
        tops = page.evaluate("['.steps', '#detail', '#coverage', '.side', '.map'].map(s => Math.round(document.querySelector(s).getBoundingClientRect().top))")
        self.assertEqual(tops, sorted(tops), "table, detail, coverage, figures, map")
        lefts = page.evaluate("['.steps', '#detail', '.map'].map(s => Math.round(document.querySelector(s).getBoundingClientRect().left))")
        self.assertEqual(len(set(lefts)), 1, "one column")
        heads = page.evaluate("Array.from(document.querySelectorAll('#steptable thead th')).filter(t => t.getClientRects().length).map(t => t.textContent)")
        self.assertEqual(heads, ["Step", "Title", "Review"], "under 480 px the Risk column folds into the title")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
        page.close()
        page = self.open("v2", 600, 844)
        heads = page.evaluate("Array.from(document.querySelectorAll('#steptable thead th')).filter(t => t.getClientRects().length).map(t => t.textContent)")
        self.assertEqual(heads, ["Step", "Title", "Risk", "Review"])
        page.close()

    HEADS = "Array.from(document.querySelectorAll('#steptable thead th')).filter(t => t.getClientRects().length).map(t => t.textContent)"

    def until(self, page, expr: str, want, ms: int = 8000):
        """Poll `expr` until it equals `want` (the page's CSP forbids the eval that wait_for_function needs)."""
        got = None
        for _ in range(ms // 50):
            got = page.evaluate(expr)
            if got == want:
                return got
            page.wait_for_timeout(50)
        self.fail(f"{expr} stayed {got!r}, wanted {want!r}")

    # A stand-in for the artifact host's database: documents, snapshot listeners and an events list.
    MOCK_DB = """
      window.__mock = { docs: {}, subs: {}, events: [] };
      function snap(path) { const d = window.__mock.docs[path]; return { id: path.split('/').pop(), exists: !!d, data: () => d, metadata: { fromCache: false, hasPendingWrites: false } }; }
      window.__mock.write = (path, body) => { window.__mock.docs[path] = body; (window.__mock.subs[path] || []).forEach(fn => fn(snap(path))); };
      const db = {
        doc: (path) => ({ path, get: async () => snap(path), onSnapshot: (next) => { (window.__mock.subs[path] = window.__mock.subs[path] || []).push(next); setTimeout(() => next(snap(path)), 0); return () => {}; } }),
        collection: (path) => ({ path, add: async (body) => { window.__mock.events.push(body); return { id: 'e' + window.__mock.events.length }; } }),
      };
      window.claude = { use: (name) => new Promise((resolve) => setTimeout(() => resolve(name === 'db' ? db : null), 20)) };
    """

    def test_under_480_the_step_table_is_three_columns_and_short(self) -> None:
        """Final ledger L11 (H-V3): at 390 px a 12-step table was 992 px high (1,174 px on a touch
        screen) before the detail. Under 480 px the Risk column folds into the title cell, which says
        the risk in words when it is not low, and the rows are tighter."""
        steps = json.loads(FIXTURE.read_text(encoding="utf-8"))["steps"]
        for touch, limit in ((False, 13 * 58), (True, 13 * 66)):
            with self.subTest(touch=touch):
                ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, has_touch=touch, is_mobile=touch)
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(self.pages["v1"].as_uri())
                page.wait_for_timeout(200)
                self.assertEqual(page.evaluate(self.HEADS), ["Step", "Title", "Review"])
                box = page.evaluate("(() => { const t = document.querySelector('#steptable').getBoundingClientRect(); "
                                    "return [Math.round(t.height), document.documentElement.scrollWidth, Math.round(t.right)]; })()")
                self.assertLessEqual(box[0], limit, f"the 12-step table is {box[0]} px high")
                self.assertLessEqual(box[1], 390, "no sideways scroll")
                self.assertLessEqual(box[2], 390)
                shown = page.evaluate("Array.from(document.querySelectorAll('#steprows tr')).map(r => { const n = r.querySelector('td.t .narrow'); "
                                      "return [r.dataset.step, n && n.getClientRects().length ? n.textContent.trim() : '']; })")
                want = [[s["id"], "" if s["risk"]["level"] == "low" else s["risk"]["level"] + " risk"] for s in steps]
                self.assertEqual(shown, want, "a risk that is not low is said in words in the title cell")
                if touch:
                    heights = page.evaluate("Array.from(document.querySelectorAll('#steptable tbody tr')).map(r => r.getBoundingClientRect().height)")
                    self.assertGreaterEqual(min(heights), 44, "a row is still a 44 px touch target")
                page.tap("#steprows tr[data-step='T3']") if touch else page.click("#steprows tr[data-step='T3']")
                self.assertEqual(self.selected(page), ["T3"])
                self.assertEqual(errors, [])
                ctx.close()
        page = self.open("v1", 1440, 900)
        self.assertEqual(page.evaluate(self.HEADS), ["Step", "Title", "Wave", "Kind", "Risk", "Review"])
        self.assertEqual(page.evaluate("Array.from(document.querySelectorAll('#steprows td.t .narrow')).filter(n => n.getClientRects().length).length"), 0,
                         "the words in the title cell are for the narrow table only")
        self.assertEqual(page.evaluate("document.querySelector(\"#steprows tr[data-step='T3'] td.t .ttl\").textContent"),
                         next(s["title"] for s in steps if s["id"] == "T3"))
        page.close()

    def test_the_coverage_table_follows_a_hot_swap(self) -> None:
        """Final ledger L11 (H-V3): after a new plan version lands in the open page, the Requirement
        coverage panel is rebuilt from that plan. A requirement the page knew that no step covers
        any more gets the warning row."""
        out = Path(self.tmp.name) / "v2-artifact.html"
        subprocess.run([sys.executable, str(TOOL), "html", str(V2), "--transport", "artifact", "-o", str(out)],
                       check=True, capture_output=True, timeout=120)
        page = self.browser.new_page(viewport={"width": 1440, "height": 900})
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.add_init_script(self.MOCK_DB)
        page.goto(out.as_uri())
        self.until(page, "window.__magicianPage.link()", "artifact")
        self.assertEqual(page.evaluate("Array.from(document.querySelectorAll('#coverage tbody tr')).map(r => r.cells[0].textContent)"),
                         ["R1", "R2", "R3", "R5"])
        plan = json.loads(V2.read_text(encoding="utf-8"))
        plan["version"] = int(plan["version"]) + 1
        by = {s["id"]: s for s in plan["steps"]}
        by["T2"]["covers"] = []                       # R2 keeps T3 through R2.1
        by["T3"]["covers"] = ["R1", "R2.1"]           # R3 loses its only step
        by["T4"]["covers"] = ["R5.1"]                 # the deferred requirement gets a step
        plan["deferred_requirements"] = []
        page.evaluate("p => window.__mock.write('plan/current', p)", plan)
        page.evaluate("v => window.__mock.write('state/current', { version: v, status: 'in_review', revising: null, changed: [], hint: '', notice: '', messages: [], steps: {} })", plan["version"])
        self.until(page, "window.__magicianPage.version()", plan["version"])
        rows = page.evaluate("Array.from(document.querySelectorAll('#coverage tbody tr')).map(r => [r.cells[0].textContent, r.dataset.cover, r.cells[1].textContent, r.cells[2].textContent])")
        self.assertEqual([r[:2] for r in rows], [["R1", "yes"], ["R2", "yes"], ["R3", "none"], ["R5", "yes"]])
        self.assertEqual(rows[0][2:], ["T1, T3", "R1.1: T1; R1.2: T1"])
        self.assertEqual(rows[1][2:], ["T3", "R2.1: T3"])
        self.assertTrue(rows[2][2].startswith("Warning: no step covers this requirement."), rows[2][2])
        self.assertEqual(rows[3][2:], ["T4", "R5.1: T4"])
        self.assertIn("1 of 4 requirements have no active step", page.text_content("#coveragenote"))
        self.assertEqual(page.evaluate("document.querySelectorAll('#coverage thead tr').length"), 1)
        self.assertEqual(page.text_content("#steprows tr[data-step='T4'] td:nth-child(7)"), "R5.1")
        # a deferred step is named as such, as in the rendered table
        page.click("#steprows tr[data-step='T4']")
        self.assertEqual(self.selected(page), ["T4"])
        page.click("#detailbody [data-act='defer']")
        page.click("#sheet-ok")
        page.wait_for_timeout(100)
        r5 = page.evaluate("(() => { const r = Array.from(document.querySelectorAll('#coverage tbody tr')).find(x => x.cells[0].textContent === 'R5'); return [r.dataset.cover, r.cells[1].textContent]; })()")
        self.assertEqual(r5[0], "deferred", r5)
        self.assertIn("T4 (deferred)", r5[1])
        self.assertIn("2 of 4 requirements have no active step", page.text_content("#coveragenote"))
        page.click("#detailbody [data-act='defer']")           # take the deferral back
        page.wait_for_timeout(100)
        self.assertEqual(page.evaluate("Array.from(document.querySelectorAll('#coverage tbody tr')).map(r => r.dataset.cover)"),
                         ["yes", "yes", "none", "yes"])
        page.close()
        self.assertEqual(self.errors, [])

    def test_done_here_when_the_session_ends_after_the_approval(self) -> None:
        """Final ledger L11 (H-V2): "Done here. You can close this tab." is shown when the page's
        approval was accepted, the plan is approved and the session's stream ends; a stream that
        drops before the approval says nothing."""
        import http.server
        import threading
        html = subprocess.run([sys.executable, str(TOOL), "html", str(FIXTURE), "--transport", "local"],
                              check=True, capture_output=True, text=True, timeout=120).stdout
        if "<!DOCTYPE" not in html[:200].upper():
            out = Path(self.tmp.name) / "local.html"
            subprocess.run([sys.executable, str(TOOL), "html", str(FIXTURE), "--transport", "local", "-o", str(out)],
                           check=True, capture_output=True, timeout=120)
            html = out.read_text(encoding="utf-8")
        live = '<script>window.__MAGICIAN_LIVE={"v":1,"base":"/p","gate":"plan","options":["approve","approve-stay"],"nonce":"n-1"};</script>\n'
        page_html = html.replace("<script>", live + "<script>", 1)
        box = {"posted": [], "outbox": [], "drop": 0, "streams": 0}

        class Stub(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a) -> None:
                pass

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?")[0]
                if path == "/p/":
                    self._send(200, page_html.encode("utf-8"), "text/html; charset=utf-8")
                elif path == "/p/state":
                    self._send(200, json.dumps(box.get("state") or {"version": 1, "status": "in_review", "gate": {"id": "plan", "state": "open"}}).encode(), "application/json")
                elif path == "/p/events-stream":
                    if box.get("gone"):
                        self._send(404, b"{}", "application/json")
                        return
                    box["streams"] += 1
                    gen, sent = box["drop"], len(box["outbox"])
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(b"retry: 100\n\n")
                    self.wfile.flush()
                    while box["drop"] == gen and not box.get("stop"):
                        while sent < len(box["outbox"]):
                            self.wfile.write(("data: " + json.dumps(box["outbox"][sent]) + "\n\n").encode())
                            self.wfile.flush()
                            sent += 1
                        threading.Event().wait(0.05)
                    self.close_connection = True
                else:
                    self._send(404, b"{}", "application/json")

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                box["posted"].append(body)
                self._send(200, json.dumps({"id": len(box["posted"])}).encode(), "application/json")

        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            page = self.browser.new_page(viewport={"width": 1280, "height": 800})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/p/")
            self.until(page, "window.__magicianPage.link()", "local")
            page.wait_for_timeout(300)
            self.assertEqual(box["streams"], 1)
            box["drop"] += 1                                    # the stream drops before any answer
            page.wait_for_timeout(700)
            self.assertGreaterEqual(box["streams"], 2, "the page connects again")
            self.assertEqual(page.text_content("#sendnote"), "", "a dropped stream before the approval says nothing")
            self.assertFalse(page.is_disabled("#approveplan"))
            page.click("#approveplan")
            if page.is_visible("#sheet"):
                page.click("#sheet-ok")
            self.until(page, "document.querySelector('#sendnote').textContent", "Sent to Claude. If the session stays idle, reply in the terminal.")
            sent = [b for b in box["posted"] if b.get("type") == "plan.approved"]
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0].get("nonce"), "n-1")
            page.wait_for_timeout(300)
            self.assertEqual(page.text_content("#sendnote"), "Sent to Claude. If the session stays idle, reply in the terminal.", "the stream is still open: not done yet")
            box["state"] = {"version": 1, "status": "approved", "gate": {"id": "plan", "state": "resolved", "source": "page"}}
            box["outbox"].append({"state": box["state"]})
            self.until(page, "document.querySelector('#planstatus').textContent", "approved")
            self.assertEqual(page.text_content("#sendnote"), "Sent to Claude. If the session stays idle, reply in the terminal.")
            streams = box["streams"]
            box["gone"] = True                                  # the session ends: the companion stops
            box["drop"] += 1
            self.until(page, "document.querySelector('#sendnote').textContent", "Done here. You can close this tab.")
            self.assertTrue(page.is_disabled("#approveplan"))
            page.wait_for_timeout(600)
            self.assertLessEqual(box["streams"], streams, "the page stops reconnecting after it said so")
            self.assertEqual(page.text_content("#sendnote"), "Done here. You can close this tab.")
            page.close()
            self.assertEqual(errors, [])
        finally:
            box["stop"] = True
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
