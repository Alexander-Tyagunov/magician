"""View style lint: everything the plugin shows in a browser reads as a review tool, not a landing page.

The pages are the `/spec` companion frame (`tools/companion/frame-template.html`, plus what
`helper.js` and `server.cjs` add to a page) and the `/breakdown` plan page (the TEMPLATE string in
`tools/plan-render`). The fragment templates Claude copies live in
`skills/spec/references/visual-companion.md`; every fenced html/css block there is linted too,
because a model copies an example before it follows prose.

The rules are the anti-slop checklist of the 5.1 visual critique (numbers in the test names):
1 no gradients, 2 no gradient text, 3 shadows only on dialogs and only neutral, 4 no blur or noise,
5 no uppercase labels, 6 no positive letter-spacing, 7 radii of 6 px or less, 8 no decorative
glyphs, 9 no colour outside the token block and no violet anywhere, 10 at most six text sizes and
none under 12 px, 11 weights 400 and 600 only, 12 dark, reduced-motion, print and focus styles
present, 13 no motion except the revising spinner, 14 nothing loaded from the network, 15 a choice
is a real control, 16 sentence case, 17 no stock phrases or dot-joined metadata, 19 token contrast,
21 nothing floats, 22 no badge/pill/glow/hero/eyebrow/float classes. Rules 18 (accent budget) and
20 (first viewport) need a browser and run only when Playwright and Chrome are present.

One token block is shared by the frame and the plan page; a test keeps the two copies identical.
"""
from __future__ import annotations

import colorsys
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
FRAME_PATH = ROOT / "tools" / "companion" / "frame-template.html"
HELPER_PATH = ROOT / "tools" / "companion" / "helper.js"
SERVER_PATH = ROOT / "tools" / "companion" / "server.cjs"
PLAN_TOOL = ROOT / "tools" / "plan-render"
VC_PATH = ROOT / "skills" / "spec" / "references" / "visual-companion.md"
FIXTURE = ROOT / "tests" / "claude" / "fixtures" / "plans" / "valid.json"
EXAMPLE = ROOT / "skills" / "breakdown" / "references" / "plan-example.json"
CHROME = "/usr/bin/google-chrome"

FRAME = FRAME_PATH.read_text(encoding="utf-8")
HELPER = HELPER_PATH.read_text(encoding="utf-8")
SERVER = SERVER_PATH.read_text(encoding="utf-8")
PLAN_SRC = PLAN_TOOL.read_text(encoding="utf-8")
VC = VC_PATH.read_text(encoding="utf-8")

TOKENS_RE = re.compile(r"/\* view-tokens:start.*?/\* view-tokens:end \*/", re.S)


def plan_template() -> str:
    start = PLAN_SRC.index("TEMPLATE = r'''") + len("TEMPLATE = r'''")
    return PLAN_SRC[start:PLAN_SRC.index("\n'''\n", start)]


def server_page_strings() -> str:
    """Every string and template literal in server.cjs outside comments: the markup it serves and
    the lines it prints."""
    code = re.sub(r"^\s*//.*$", "", SERVER, flags=re.M)
    code = re.sub(r"\s//\s.*$", "", code, flags=re.M)
    lits = re.findall(r"`(?:\\.|[^`\\])*`|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", code)
    return "\n".join(lits)


def vc_blocks() -> str:
    blocks = re.findall(r"```(?:html|css)\n(.*?)```", VC, re.S)
    assert len(blocks) >= 5, "visual-companion.md lost its fenced templates"
    return "\n".join(blocks)


PLAN = plan_template()
SERVER_STRINGS = server_page_strings()
VC_BLOCKS = vc_blocks()

# name -> text. PAGES are full page templates; the others are added to a page or copied into one.
SOURCES = {
    "frame-template.html": FRAME,
    "helper.js": HELPER,
    "server.cjs strings": SERVER_STRINGS,
    "plan-render TEMPLATE": PLAN,
    "visual-companion.md blocks": VC_BLOCKS,
}
PAGES = ("frame-template.html", "plan-render TEMPLATE")
STYLED = ("frame-template.html", "helper.js", "plan-render TEMPLATE")  # sources that carry CSS


def token_block(text: str) -> str:
    m = TOKENS_RE.search(text)
    assert m, "no view-tokens block"
    return m.group(0)


def without_tokens(text: str) -> str:
    return TOKENS_RE.sub("", text)


def css_rules(text: str) -> list[tuple[str, str]]:
    """(selector, declarations) for every innermost `{…}` block. Crude, and enough for a lint."""
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)]


def token_map(theme: str) -> dict[str, str]:
    block = token_block(FRAME)
    head = r":root\{" if theme == "light" else r':root\[data-theme="dark"\]\{'
    m = re.search(head + r"(.*?)\}", block, re.S)
    assert m, theme
    return dict(re.findall(r"--([\w-]+):(#[0-9A-Fa-f]{6})", m.group(1)))


def luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")


def font_sizes(text: str) -> list[str]:
    """Every stated text size: `font-size:` declarations, the size in a `font:` shorthand, and SVG
    `font-size` attributes."""
    out = [v.strip() for v in re.findall(r"font-size\s*:\s*([^;}\"'!]+)", text)]
    out += [m for m in re.findall(r"(?<![\w-])font\s*:\s*(?:[a-z0-9]+\s+)*?(\d+(?:\.\d+)?(?:px|rem|em|pt|%))", text)]
    out += [v + ("px" if v.replace(".", "").isdigit() else "") for v in re.findall(r"font-size=\\?[\"'](\d[\w.%]*)", text)]
    return out


class SharedTokenTests(unittest.TestCase):
    def test_frame_and_plan_page_carry_the_same_token_block_byte_for_byte(self) -> None:
        self.assertEqual(token_block(FRAME), token_block(PLAN))
        self.assertEqual(len(TOKENS_RE.findall(FRAME)), 1)
        self.assertEqual(len(TOKENS_RE.findall(PLAN_SRC)), 1)

    def test_theme_follows_the_system_with_a_data_theme_override(self) -> None:
        block = token_block(FRAME)
        auto = re.search(r'@media \(prefers-color-scheme:dark\)\{:root:not\(\[data-theme="light"\]\)\{(.*?)\}\}', block, re.S)
        forced = re.search(r':root\[data-theme="dark"\]\{(.*?)\}', block, re.S)
        self.assertIsNotNone(auto)
        self.assertIsNotNone(forced)
        self.assertEqual(auto.group(1), forced.group(1), "system dark and forced dark are one map")
        self.assertEqual(sorted(token_map("light")), sorted(token_map("dark")), "dark is the same design with a second value map")

    def test_token_values(self) -> None:
        block = token_block(FRAME)
        self.assertIn('--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;', block)
        self.assertIn('--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;', block)
        radii = [int(v) for v in re.findall(r"--r-[\w-]+:(\d+)px", block)]
        self.assertEqual(radii, [2, 4, 6])
        self.assertEqual(re.findall(r"--s\d:(\d+)px", block), ["4", "8", "12", "16", "24", "32"])
        dur = re.search(r"--dur:(\d+)ms", block)
        self.assertLessEqual(int(dur.group(1)), 150, "motion answers an action in 150 ms or less")

    def test_19_every_token_pair_meets_wcag_contrast(self) -> None:
        self.assertAlmostEqual(contrast("#000000", "#FFFFFF"), 21.0, places=1)
        self.assertAlmostEqual(contrast("#777777", "#FFFFFF"), 4.48, places=2)
        for theme in ("light", "dark"):
            t = token_map(theme)
            for bg in ("bg", "surface", "sunk"):
                for fg in ("ink", "ink-2", "ink-3", "accent", "ok", "warn", "stop"):
                    with self.subTest(theme=theme, fg=fg, bg=bg):
                        self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5, f"--{fg} {t[fg]} on --{bg} {t[bg]}")
                with self.subTest(theme=theme, edge="line-strong", bg=bg):
                    self.assertGreaterEqual(contrast(t["line-strong"], t[bg]), 3.0)
            with self.subTest(theme=theme, pair="on-accent on accent"):
                self.assertGreaterEqual(contrast(t["on-accent"], t["accent"]), 4.5)

    def test_helper_colours_are_the_shared_token_values(self) -> None:
        """helper.js also styles full-document mockups, which bring their own custom properties, so
        it keeps a namespaced copy of the values. Every colour in it must be a shared token value,
        and its dark copy must pair with the same roles."""
        allowed = {v.upper() for theme in ("light", "dark") for v in token_map(theme).values()}
        used = {h.upper() for h in HEX.findall(HELPER)}
        self.assertTrue(used, "helper.js defines its --vc-* colours")
        self.assertEqual(used - allowed, set())
        light, dark = token_map("light"), token_map("dark")
        maps = re.findall(r"\{(--vc-surface:[^}]*)\}", HELPER)
        self.assertEqual(len(maps), 3, "light, system dark, forced dark")
        for i, body in enumerate(maps):
            want = light if i == 0 else dark
            for name, value in re.findall(r"--vc-([\w-]+):(#[0-9A-Fa-f]{6})", body):
                self.assertEqual(value, want[name], f"--vc-{name} in map {i}")
        self.assertEqual(maps[1].split("--vc-sans")[0], maps[2].split("--vc-sans")[0])


class GrepRuleTests(unittest.TestCase):
    def each(self):
        for name, text in SOURCES.items():
            yield name, text

    def test_01_no_gradients(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                self.assertNotRegex(text, r"(linear|radial|conic)-gradient")

    def test_02_no_gradient_clipped_text(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                self.assertNotRegex(text, r"background-clip\s*:\s*text|-webkit-text-fill-color")

    def test_03_shadows_only_on_dialogs_and_only_neutral(self) -> None:
        neutral = re.compile(r"^(none|var\(--shadow-dialog\)|(\s*-?[\d.]+(px)?){2,4}\s+rgba?\(\s*0[ ,]+0[ ,]+0\s*[,/]\s*[\d.]+\s*\))$")
        for name, text in self.each():
            with self.subTest(source=name):
                hits = [(sel, v.strip()) for sel, body in css_rules(text) for v in re.findall(r"box-shadow\s*:\s*([^;}]+)", body)]
                self.assertEqual(len(hits), len(re.findall(r"box-shadow\s*:", text)), "a box-shadow outside a plain rule")
                self.assertLessEqual(len(hits), 2)
                for sel, value in hits:
                    self.assertRegex(value, neutral, f"{sel}: {value}")
                    self.assertRegex(sel, r"sheet|dialog|popover", f"shadow on a non-dialog selector: {sel}")
        shadow = re.search(r"--shadow-dialog:([^;]+);", token_block(FRAME)).group(1)
        self.assertRegex(shadow, r"^0 8px 24px rgb\(0 0 0 / \.\d+\)$")

    def test_04_no_blur_no_noise(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                self.assertNotRegex(text, r"backdrop-filter|feTurbulence|filter\s*:\s*blur")

    def test_05_no_uppercase_labels(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                rules = [(sel, body) for sel, body in css_rules(text) if re.search(r"text-transform\s*:\s*uppercase", body)]
                self.assertEqual(len(rules), len(re.findall(r"text-transform\s*:\s*uppercase", text)))
                self.assertLessEqual(len(rules), 1)
                for sel, body in rules:
                    self.assertRegex(sel, r"kbd", "uppercase is reserved for key caps")
                    self.assertNotIn("letter-spacing", body)

    def test_06_no_positive_letter_spacing(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                for value in re.findall(r"letter-spacing\s*:\s*([^;}\"']+)", text):
                    self.assertRegex(value.strip(), r"^(0|normal|-[\d.]+(px|em|rem))$", value)

    def test_07_radii_are_6px_or_less(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                for sel, body in css_rules(text):
                    for value in re.findall(r"border(?:-[a-z]+)*-radius\s*:\s*([^;}]+)", body):
                        if re.search(r"input\[type=radio\]", sel):
                            continue
                        self.assertNotIn("%", value, f"{sel}: {value}")
                        for part in value.split():
                            if part.startswith("var("):
                                self.assertRegex(part, r"^var\(--r-(mark|ctl|panel)\)$", f"{sel}: {value}")
                            else:
                                m = re.fullmatch(r"(\d+(?:\.\d+)?)px|0", part)
                                self.assertIsNotNone(m, f"{sel}: {value}")
                                self.assertLessEqual(float(m.group(1) or 0), 6, f"{sel}: {value}")
                # inline style strings and SVG corner radii
                for value in re.findall(r"border-radius\s*:\s*(\d+)", text):
                    self.assertLessEqual(int(value), 6)
                for value in re.findall(r"\brx=\\?[\"'](\d+)", text):
                    self.assertLessEqual(int(value), 6, "SVG corner radius")
        for value in re.findall(r'\brx="(\d+)"', rendered_fixture()):
            self.assertLessEqual(int(value), 6, "SVG corner radius in a rendered chart")

    def test_08_no_decorative_glyphs_or_emoji(self) -> None:
        banned = "✦★☆✨⚡🪄→▶◀↺✓✎✏⏸"
        for name, text in self.each():
            with self.subTest(source=name):
                found = sorted({ch for ch in text if ch in banned or 0x1F300 <= ord(ch) <= 0x1FAFF})
                self.assertEqual(found, [])

    def test_09_no_colour_outside_the_token_block_and_no_violet(self) -> None:
        for name in PAGES:
            with self.subTest(source=name):
                self.assertEqual(HEX.findall(without_tokens(SOURCES[name])), [])
        for name in ("server.cjs strings", "visual-companion.md blocks"):
            with self.subTest(source=name):
                self.assertEqual(HEX.findall(SOURCES[name]), [])
        for name, text in self.each():
            with self.subTest(source=name, check="functional colours"):
                for fn in re.findall(r"\b(?:rgba?|hsla?|oklch|color-mix)\([^)]*\)", text):
                    self.assertRegex(fn, r"^rgba?\(\s*0[ ,]+0[ ,]+0\s*[,/]\s*[\d.]+\s*\)$", "only neutral black with alpha")
            with self.subTest(source=name, check="violet"):
                for h in HEX.findall(text):
                    if len(h) not in (7, 9):
                        continue
                    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
                    hue, _light, sat = colorsys.rgb_to_hls(r, g, b)
                    self.assertFalse(250 <= hue * 360 <= 300 and sat > 0.4, f"{h} is violet")

    def test_10_at_most_six_text_sizes_and_none_under_12px(self) -> None:
        allowed = {"12px", "13px", "14px", "16px", "20px", "24px"}
        for name, text in self.each():
            with self.subTest(source=name):
                sizes = [s for s in font_sizes(text) if s != "inherit"]
                self.assertLessEqual(set(sizes), allowed, name)
                self.assertLessEqual(len(set(sizes)), 6)
        self.assertTrue(font_sizes(FRAME) and font_sizes(PLAN) and font_sizes(HELPER))
        # the rendered plan page: charts and the wave graph are drawn by Python, outside the template
        html = rendered_fixture()
        page = html.split('<script type="application/json" id="plan-md-raw">')[0]
        self.assertLessEqual({s for s in font_sizes(page) if s != "inherit"}, allowed)
        self.assertNotRegex(html, r'font-size="\d')

    def test_11_weights_are_400_and_600_only(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                weights = re.findall(r"font-weight\s*[:=]\s*\\?[\"']?([\w]+)", text)
                weights += re.findall(r"(?<![\w-])font\s*:\s*(\d{3}|bold|bolder|lighter)\b", text)
                self.assertLessEqual(set(weights), {"400", "600"})
        for name in PAGES:
            with self.subTest(source=name, check="bold elements are set to 600"):
                self.assertRegex(SOURCES[name], r"\n(?:h1,h2,h3,b,strong,th|b,strong,th,h1,h2,h3)\{font-weight:600\}")

    def test_12_dark_reduced_motion_print_and_focus_are_present(self) -> None:
        for name in STYLED:
            with self.subTest(source=name):
                text = SOURCES[name]
                self.assertRegex(text, r"@media \(prefers-color-scheme:\s*dark\)")
                self.assertRegex(text, r"@media \(prefers-reduced-motion:\s*reduce\)")
                self.assertRegex(text, r"@media print\s*\{")
                self.assertIn(":focus-visible", text)
        for name in PAGES:
            with self.subTest(source=name, check="color-scheme meta"):
                self.assertIn('<meta name="color-scheme" content="light dark">', SOURCES[name])

    def test_13_nothing_moves_except_the_revising_spinner(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                self.assertLessEqual(len(re.findall(r"@keyframes", text)), 1)
                for sel, body in css_rules(text):
                    if re.search(r"animation\s*:[^;}]*infinite", body):
                        self.assertRegex(sel, r"\.ring\b", f"infinite animation on {sel}")
                    if ":hover" in sel:
                        self.assertNotIn("transform", body, f"{sel} lifts on hover")
                for value in re.findall(r"transition\s*:\s*([^;}]+)", text):
                    for ms in re.findall(r"(\d+)ms", value):
                        self.assertLessEqual(int(ms), 150)
                    self.assertNotRegex(value, r"\d(\.\d+)?s\b", "durations come from --dur")
        self.assertEqual(re.findall(r"@keyframes (\w+)", PLAN), ["spin"])
        self.assertNotIn("@keyframes", FRAME)

    def test_14_nothing_is_loaded_from_the_network(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                self.assertNotRegex(text, r"(?:src|href)\s*=\s*\\?[\"']?\s*(?:https?:)?//")
                self.assertNotRegex(text, r"url\(\s*[\"']?\s*(?:https?:)?//")
                self.assertNotIn("@import", text)
                self.assertNotRegex(text, r"fonts\.googleapis|fonts\.gstatic|jsdelivr|unpkg|cdnjs")
                self.assertNotIn("@font-face", text)
        for name in PAGES:
            with self.subTest(source=name, check="no external script or stylesheet"):
                self.assertNotRegex(SOURCES[name], r"<script[^>]*\bsrc=")
                self.assertNotRegex(SOURCES[name], r"<link[^>]*rel=\"stylesheet\"")
        self.assertNotIn("mermaid", FRAME.lower(), "architecture is inline SVG; the frame fetches no diagram library")

    def test_15_a_choice_is_a_real_control(self) -> None:
        seen = 0
        for name, text in self.each():
            with self.subTest(source=name):
                for tag in re.findall(r"<(\w+)\b[^<>]*\bdata-choice=", text):
                    seen += 1
                    self.assertIn(tag.lower(), ("input", "button", "label"), f"data-choice on <{tag}>")
        self.assertGreaterEqual(seen, 5, "the templates show how a choice is marked up")
        # each choice label in the templates wraps a real radio or checkbox
        for label in re.findall(r"<label\b[^>]*\bdata-choice=[^>]*>.*?</label>", VC_BLOCKS, re.S):
            self.assertRegex(label, r'<input type="(radio|checkbox)"')

    PROPER = {"Claude", "Magician", "I", "API", "CSV", "RED", "GREEN", "Markdown", "Redis", "Reports", "Esc"}

    def headings_and_controls(self, text: str) -> list[str]:
        out = []
        for inner in re.findall(r"<(?:h[1-3]|button|th)\b[^>]*>(.*?)</(?:h[1-3]|button|th)>", text, re.S):
            if "'+" in inner or "+'" in inner or "${" in inner:
                continue  # built from data at run time
            plain = re.sub(r"<[^>]+>", " ", inner)
            plain = re.sub(r"\s+", " ", plain).strip()
            if plain:
                out.append(plain)
        return out

    def test_16_sentence_case_and_no_exclamation(self) -> None:
        checked = 0
        for name, text in self.each():
            with self.subTest(source=name):
                for plain in self.headings_and_controls(text):
                    checked += 1
                    words = plain.split()
                    caps = [w for w in words[1:] if re.match(r"[A-Z][a-z]", w) and w.strip(".,:;?()") not in self.PROPER]
                    self.assertLessEqual(len(caps), 1, f"Title Case: {plain!r}")
                    self.assertNotIn("!", plain)
                    self.assertTrue(plain[0].isupper() or not plain[0].isalpha(), f"starts lower-case: {plain!r}")
        self.assertGreaterEqual(checked, 40)

    def test_17_no_stock_phrases_dot_joined_metadata_or_dash_headings(self) -> None:
        for name, text in self.each():
            with self.subTest(source=name):
                for phrase in ("Choose Your", "Recommended ★", "Advanced", "Get Started", "Powered by"):
                    self.assertNotIn(phrase, text)
                self.assertNotIn(" · ", text, "write a sentence instead of joining facts with dots")
                self.assertNotRegex(text, r"<h[1-3]\b[^>]*>[^<]*\s—\s", "a heading is not 'Word — fragment'")
                self.assertNotRegex(text, r"<title>[^<]*[·—✦]")
        self.assertNotRegex(PLAN, r"sheet\(\{title:'[^']*—")
        self.assertNotRegex(FRAME + PLAN, r'class="[^"]*\b(?:kicker|overline|section-label)\b', "no label above a title")

    def test_21_nothing_floats(self) -> None:
        allowed = {
            "plan-render TEMPLATE": (r"^\.sheet-bg$", r"^\.toast$"),          # dialog scrim, toast
            "frame-template.html": (),
            # A full-document mockup has no frame to dock into: its status strip and the Ask Claude
            # column are pinned to the window edge. Neither is a floating button.
            "helper.js": (r"^#__vc_bar$", r"^#__vc_chat_panel\.__vc_over_page$"),
        }
        for name in STYLED:
            with self.subTest(source=name):
                text = SOURCES[name]
                fixed = [sel for sel, body in css_rules(text) if re.search(r"position\s*:\s*fixed", body)]
                self.assertEqual(len(fixed), len(re.findall(r"position\s*:\s*fixed", text)), "position:fixed outside a plain rule")
                for sel in fixed:
                    self.assertTrue(any(re.search(p, sel) for p in allowed[name]), f"position:fixed on {sel}")
        for name in ("server.cjs strings", "visual-companion.md blocks"):
            self.assertNotRegex(SOURCES[name], r"position\s*:\s*fixed")
        for sel, body in css_rules(HELPER):
            if "position:fixed" in body:
                self.assertNotIn("border-radius", body, "no fixed round button")
        self.assertNotRegex(PLAN + HELPER + FRAME, r"\bfab\b|helper-fab")

    def test_22_no_slop_class_names(self) -> None:
        bad = re.compile(r"badge|pill|glow|hero|eyebrow|float", re.I)
        for name, text in self.each():
            with self.subTest(source=name):
                names = set()
                for attr in re.findall(r"class(?:Name)?\s*=\s*\\?[\"']([^\"'<>]*)", text):
                    names.update(re.findall(r"[A-Za-z_][\w-]*", attr))
                for css in re.findall(r"<style>(.*?)</style>", text, re.S) + ([text] if name == "helper.js" else []):
                    for sel, _body in css_rules(css):
                        names.update(re.findall(r"\.([A-Za-z_][\w-]*)", sel))
                self.assertEqual(sorted(n for n in names if bad.search(n)), [])


class FrameContractTests(unittest.TestCase):
    """What server.cjs and helper.js rely on in the frame, and what the frame must not bring back."""

    def test_frame_keeps_the_injection_points(self) -> None:
        self.assertEqual(FRAME.count("<!-- CONTENT -->"), 1)
        self.assertIn("{{PROJECT}}", FRAME)
        self.assertIn("{{VERSION}}", FRAME)
        self.assertTrue(FRAME.startswith("<!DOCTYPE html>"))
        self.assertIn('id="__vc_selection"', FRAME)
        self.assertIn("</body>", FRAME, "the server injects helper.js before </body>")
        self.assertIn('.replace("<!-- CONTENT -->", () => content)', SERVER, "a function replacer: '$&' in a screen stays literal")
        self.assertRegex(SERVER, r"const isFullDoc = /\^<!DOCTYPE/i\.test\(html\.trim\(\)\) \|\| /\^<html/i\.test\(html\.trim\(\)\);")

    def test_header_is_plain_text_and_the_chat_is_a_header_button(self) -> None:
        header = FRAME.split('<header class="vc-head">')[1].split("</header>")[0]
        self.assertIn('<span class="vc-word">Magician</span>', header)
        self.assertRegex(header, r'<button type="button" id="__vc_chat_btn"[^>]*hidden>Ask Claude</button>')
        self.assertNotRegex(header, r"<svg|<img")
        self.assertIn('id="__vc_shell"', FRAME, "the Ask Claude panel docks into the shell as a column")
        self.assertIn('panel.className = shell ? "__vc_in_frame" : "__vc_over_page";', HELPER)
        self.assertNotIn("border-radius:50%", HELPER)

    def test_helper_keeps_the_click_contract_and_dedupes_the_label_click(self) -> None:
        self.assertIn('document.addEventListener("click"', HELPER)
        self.assertIn('e.target.closest("[data-choice]")', HELPER)
        self.assertIn('send({ type: "click", choice: choiceKey, text: choiceText,', HELPER)
        self.assertIn("if (control && !control.disabled && e.target !== control", HELPER,
                      "a click on a label is followed by a synthetic click on its input; only that one counts")
        self.assertIn("fetch(`${BASE}/chat`", HELPER, "the chat protocol is unchanged")
        for msg in ('"reload"', '"new_version"', '"chat_ack"', '"chat_reply"', '"toast"'):
            self.assertIn(f"msg.type === {msg}", HELPER)

    def test_server_pages_are_framed_and_escaped(self) -> None:
        self.assertIn("<h1>No screen yet</h1>", SERVER)
        self.assertIn("<h1>Page not found</h1>", SERVER)
        self.assertIn("${escapeHtml(msg)}", SERVER, "the requested path is never echoed as markup")
        self.assertNotRegex(SERVER_STRINGS, r"style=\\?[\"']", "no inline styles in served markup")

    def test_templates_use_only_classes_the_frame_defines(self) -> None:
        defined = set()
        for css in re.findall(r"<style>(.*?)</style>", FRAME, re.S):
            for sel, _body in css_rules(css):
                defined.update(re.findall(r"\.([A-Za-z_][\w-]*)", sel))
        fragments = [b for b in re.findall(r"```html\n(.*?)```", VC, re.S) if not b.lstrip().startswith("<!DOCTYPE")]
        self.assertGreaterEqual(len(fragments), 4)
        used = set()
        for block in fragments:
            self.assertNotIn("<style", block)
            self.assertNotRegex(block, r"\bstyle=", "fragments carry no inline styles")
            for attr in re.findall(r'class="([^"]*)"', block):
                used.update(attr.split())
        self.assertEqual(sorted(used - defined), [], "a template uses a class the frame does not style")

    def test_decision_template_is_a_comparison_table_with_radios(self) -> None:
        block = next(b for b in re.findall(r"```html\n(.*?)```", VC, re.S) if 'class="compare"' in b)
        self.assertRegex(block, r"^<h1>[^<]+\?</h1>\n<p>[^<]*I recommend [^<]+</p>", "the heading is the question; the reason is one sentence above the table")
        head = block.split("<thead>")[1].split("</thead>")[0]
        radios = re.findall(r'<th scope="col"><label data-choice="\w+" data-text="[^"]+"><input type="radio" name="approach" value="\w+"( checked)?>', head)
        self.assertGreaterEqual(len(radios), 2)
        self.assertEqual(radios.count(" checked"), 1, "the recommended column is preselected")
        self.assertEqual(head.count('<span class="note">Recommended</span>'), 1)
        self.assertEqual(block.count('<col class="pick">'), 1)
        self.assertGreaterEqual(block.split("<tbody>")[1].split("</tbody>")[0].count('<th scope="row">'), 5)
        self.assertRegex(block, r'<div class="diagram">\s*<svg viewBox="0 0 \d+ \d+" width="\d+" height="\d+" role="img"')
        self.assertIn('class="box new active"', block)
        self.assertNotIn("mermaid", block)


def rendered_fixture() -> str:
    if not hasattr(rendered_fixture, "html"):
        rendered_fixture.html = subprocess.run([sys.executable, str(PLAN_TOOL), "html", str(FIXTURE)],
                                               capture_output=True, text=True, timeout=120, check=True).stdout
    return rendered_fixture.html


try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001 - any import failure means "no browser tests here"
    sync_playwright = None

WS_STUB = """
window.__sent = [];
window.WebSocket = function(){ const ws = this; ws.readyState = 1; ws.send = d => window.__sent.push(JSON.parse(d));
  ws.close = () => {}; setTimeout(() => { if (ws.onopen) ws.onopen(); }, 0); };
window.WebSocket.OPEN = 1;
"""

ACCENT_JS = """() => {
  const probe = document.createElement('span'); probe.style.color = 'var(--accent)'; document.body.appendChild(probe);
  const accent = getComputedStyle(probe).color; probe.remove();
  let visible = 0, tinted = 0, filled = 0, smallest = 99;
  for (const el of document.body.querySelectorAll('*')) {
    if (!el.getClientRects().length) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    visible++;
    const own = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    if (own) smallest = Math.min(smallest, parseFloat(cs.fontSize));
    const border = ['Top', 'Right', 'Bottom', 'Left'].some(s => parseFloat(cs['border' + s + 'Width']) > 0 && cs['border' + s + 'Color'] === accent);
    const fill = cs.backgroundColor === accent;
    const stroke = cs.stroke === accent || cs.fill === accent;
    if ((own && cs.color === accent) || border || fill || stroke) tinted++;
    if (fill && el.tagName === 'BUTTON') filled++;
  }
  return {visible, tinted, filled, smallest,
          overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth};
}"""


@unittest.skipIf(sync_playwright is None, "playwright is not importable")
@unittest.skipUnless(os.path.exists(CHROME), "no Chrome at " + CHROME)
class BrowserRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.plan_html = tmp / "plan.html"
        subprocess.run([sys.executable, "-I", str(PLAN_TOOL), "html", str(EXAMPLE), "--transport", "static",
                        "-o", str(cls.plan_html)], check=True, capture_output=True, timeout=120)
        fragment = next(b for b in re.findall(r"```html\n(.*?)```", VC, re.S) if 'class="compare"' in b)
        page = FRAME.replace("{{PROJECT}}", "demo").replace("{{VERSION}}", "v1").replace("<!-- CONTENT -->", fragment)
        page = page.replace("</body>", "<script>window.__VC_PORT=1;window.__VC_VERSION='1';window.__VC_CHAT=true;\n"
                            + HELPER + "\n</script>\n</body>")
        cls.decision_html = tmp / "decision.html"
        cls.decision_html.write_text(page, encoding="utf-8")
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def open(self, path: Path, width: int = 1440, height: int = 900, scheme: str = "light"):
        page = self.browser.new_page(viewport={"width": width, "height": height}, color_scheme=scheme)
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.add_init_script(WS_STUB)
        page.goto(path.as_uri())
        page.wait_for_timeout(150)
        return page

    def test_18_accent_budget(self) -> None:
        for path in (self.plan_html, self.decision_html):
            for scheme in ("light", "dark"):
                with self.subTest(page=path.name, scheme=scheme):
                    page = self.open(path, scheme=scheme)
                    if path is self.plan_html:
                        page.keyboard.press("ArrowRight")
                    got = page.evaluate(ACCENT_JS)
                    page.close()
                    self.assertGreater(got["visible"], 40)
                    self.assertLessEqual(got["tinted"] / got["visible"], 0.05, got)
                    self.assertLessEqual(got["filled"], 1, "one filled primary button per view")
                    self.assertEqual(self.errors, [])

    def test_20_first_viewport_shows_the_step(self) -> None:
        """At 1440x900 the first viewport holds the title, the review state, the step table from its
        first row, and the start of the selected step's intent and files. 5.1 asked only for the intent;
        6.0 made the table the default view, so the first row is required too."""
        box = "(s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect(); return [r.top, r.bottom, r.height]; })"
        page = self.open(self.plan_html)
        for sel in ("#title", "#planstatus", "#steptable thead", "#steprows tr", "#detailbody h2 + p"):
            got = page.evaluate(f"{box}({sel!r})")
            self.assertIsNotNone(got, f"{sel} is not rendered in the default view")
            self.assertGreater(got[2], 0, sel)
            self.assertLess(got[1], 900, f"{sel} ends below the first viewport")
        self.assertLess(page.evaluate(f"{box}('#steprows tr')")[0], 300, "title, state and controls take under a third of the viewport")
        self.assertIsNone(page.evaluate(f"{box}('#timeline')"), "the wave timeline belongs to Present mode")
        self.assertIsNone(page.evaluate(f"{box}('#play')"), "so does the transport")
        rows = page.evaluate("Array.from(document.querySelectorAll('#steprows tr')).map(r => r.getBoundingClientRect().bottom)")
        self.assertEqual(len(rows), 7)
        self.assertLess(max(rows), 900, "every row of the seven-step example is in the first viewport")
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.get_attribute("#steprows tr", "aria-selected"), "true", "the first step is the selected row")
        intent = page.evaluate(f"{box}('#detailbody h2 + p')")
        self.assertLess(intent[1], 900, "the first step's intent is in the first viewport at 1440x900")
        self.assertGreater(intent[2], 0)
        files = page.evaluate(f"{box}('#detailbody .kv')")
        self.assertLess(files[0], 860, "the files list starts in the first viewport")
        self.assertIn("Create", page.text_content("#detailbody .kv dt:nth-of-type(2)"))
        approve = page.evaluate(f"{box}('#detailbody [data-act=\"approve\"]')")
        self.assertLess(approve[1], 900, "the review buttons are in the first viewport")
        page.close()
        self.assertEqual(self.errors, [])

    def test_no_horizontal_overflow_and_no_text_under_12px(self) -> None:
        for path in (self.plan_html, self.decision_html):
            for width, height in ((1440, 900), (390, 844)):
                with self.subTest(page=path.name, width=width):
                    page = self.open(path, width, height)
                    got = page.evaluate(ACCENT_JS)
                    page.close()
                    self.assertLessEqual(got["overflow"], 0, "the page scrolls sideways")
                    self.assertGreaterEqual(got["smallest"], 12)
                    if path is self.plan_html:
                        page = self.open(path, width, height)
                        page.click("#present")
                        got = page.evaluate(ACCENT_JS)
                        page.close()
                        self.assertLessEqual(got["overflow"], 0, "Present mode scrolls sideways")
                        self.assertGreaterEqual(got["smallest"], 12)

    def test_dark_follows_the_system_and_data_theme_overrides_it(self) -> None:
        bg = "getComputedStyle(document.body).backgroundColor"
        page = self.open(self.plan_html, scheme="dark")
        self.assertEqual(page.evaluate(bg), "rgb(22, 24, 27)")
        page.evaluate("document.documentElement.dataset.theme = 'light'")
        self.assertEqual(page.evaluate(bg), "rgb(251, 251, 250)")
        page.close()
        page = self.open(self.decision_html, scheme="light")
        self.assertEqual(page.evaluate(bg), "rgb(251, 251, 250)")
        page.evaluate("document.documentElement.dataset.theme = 'dark'")
        self.assertEqual(page.evaluate(bg), "rgb(22, 24, 27)")
        page.close()

    def test_a_choice_is_reachable_by_keyboard_and_sent_once(self) -> None:
        page = self.open(self.decision_html)
        clicks = "window.__sent.filter(m => m.type === 'click')"
        page.click("label[data-choice='a']")
        got = page.evaluate(clicks)
        self.assertEqual([(m["choice"], m["text"]) for m in got], [("a", "Buffer, then send")],
                         "one click event for one mouse click on the label")
        page.evaluate("window.__sent.length = 0")
        page.focus("input[name='approach'][value='a']")
        page.keyboard.press("ArrowRight")
        got = page.evaluate(clicks)
        self.assertEqual([m["choice"] for m in got], ["b"], "arrow keys move the radio and send the choice once")
        self.assertTrue(page.evaluate("document.querySelector(\"input[value='b']\").checked"))
        self.assertIn("Selected: Stream page by page", page.text_content("#__vc_selection"))
        self.assertEqual(page.evaluate("window.__sent.filter(m => m.type === 'selection').length"), 0,
                         "a choice is not also reported as a generic selection")
        page.close()

    def test_ask_claude_opens_a_docked_panel_from_the_header_button(self) -> None:
        page = self.open(self.decision_html)
        self.assertTrue(page.is_visible("#__vc_chat_btn"))
        self.assertFalse(page.is_visible("#__vc_chat_panel"))
        main_before = page.evaluate("document.querySelector('main').getBoundingClientRect().right")
        page.click("#__vc_chat_btn")
        self.assertTrue(page.is_visible("#__vc_chat_panel"))
        self.assertEqual(page.get_attribute("#__vc_chat_btn", "aria-expanded"), "true")
        box = page.evaluate("(() => { const p = document.querySelector('#__vc_chat_panel'); const r = p.getBoundingClientRect(); return [r.left, r.right, getComputedStyle(p).position]; })()")
        self.assertEqual(box[1], 1440, "the panel is a column at the right edge")
        self.assertEqual(box[2], "sticky")
        self.assertLessEqual(page.evaluate("document.querySelector('main').getBoundingClientRect().right"), box[0] + 0.5,
                             "the content moves over; the panel covers nothing")
        self.assertLessEqual(page.evaluate("document.querySelector('main').getBoundingClientRect().right"), main_before)
        page.keyboard.press("Escape")
        self.assertFalse(page.is_visible("#__vc_chat_panel"))
        self.assertEqual(page.evaluate("document.activeElement.id"), "__vc_chat_btn")
        page.close()

    def test_print_lists_every_step_without_controls(self) -> None:
        page = self.open(self.plan_html)
        page.emulate_media(media="print")
        self.assertFalse(page.is_visible("#approveplan"))
        self.assertFalse(page.is_visible("#play"))
        self.assertFalse(page.is_visible("#detail"))
        steps = page.evaluate("Array.from(document.querySelectorAll('#allsteps article[data-step]')).filter(a => a.getClientRects().length).length")
        self.assertEqual(steps, 7, "every step of the example plan is printed")
        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(255, 255, 255)")
        page.emulate_media(media="screen")
        self.assertFalse(page.is_visible("#allsteps"))
        page.click("#expandall")
        self.assertTrue(page.is_visible("#allsteps"))
        self.assertEqual(page.text_content("#expandall"), "Collapse all steps")
        page.close()

    def test_new_component_keeps_its_mark_when_its_step_is_active(self) -> None:
        page = self.open(self.plan_html)
        for _ in range(3):
            page.keyboard.press("ArrowRight")
        got = page.evaluate("""(() => { const n = document.querySelector('#map .node.new.active'); if (!n) return null;
          const r = n.querySelector('rect'); const cs = getComputedStyle(r);
          return {rects: n.querySelectorAll('rect').length, text: n.querySelector('text').textContent, dash: cs.strokeDasharray, width: cs.strokeWidth}; })()""")
        page.close()
        self.assertIsNotNone(got, "step 3 of the example touches the new CSV streamer")
        self.assertEqual(got["rects"], 1)
        self.assertTrue(got["text"].startswith("+ "))
        self.assertNotEqual(got["dash"], "none")
        self.assertEqual(got["width"], "2px")


DECISION_SCREEN = """<h1>Export: pick an approach</h1>
<form><table class="compare"><colgroup><col><col class="pick"><col></colgroup>
<thead><tr><th scope="col">Criterion</th>
<th scope="col"><label data-choice="a" data-text="Buffer, then send"><input type="radio" name="approach" value="a" checked> Buffer, then send <span class="note">Recommended</span></label></th>
<th scope="col"><label data-choice="b" data-text="Stream page by page"><input type="radio" name="approach" value="b"> Stream page by page</label></th></tr></thead>
<tbody><tr><th scope="row">Memory</th><td data-option="Buffer">180 MB</td><td data-option="Stream">12 MB</td></tr></tbody></table></form>
<h2>Requirements</h2>
<table><thead><tr><th scope="col">Id</th><th scope="col">Requirement and acceptance criteria</th></tr></thead><tbody>
""" + "".join(f'<tr><th scope="row">R{i}</th><td>(must) The export keeps column {i}.<br>R{i}.1 WHEN a row has column {i} THE SYSTEM SHALL write it.</td></tr>\n' for i in range(1, 41)) + "</tbody></table>\n"

MOCKUP_SCREEN = "<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Mockup</title></head><body style='margin:0;font:16px system-ui'>" \
    + "".join(f"<section style='height:400px;border-bottom:1px solid #999;padding:16px'>Section {i}</section>" for i in range(1, 13)) + "</body></html>"

NODE_BIN = shutil.which("node")
VC_START = ROOT / "tools" / "companion" / "vc-start.sh"
VC_STOP = ROOT / "tools" / "companion" / "vc-stop.sh"
WAIT_EVENT = ROOT / "tools" / "companion" / "wait-event"
BASH_BIN = "/bin/bash" if os.path.exists("/bin/bash") else (shutil.which("bash") or "bash")


@unittest.skipIf(sync_playwright is None, "playwright is not importable")
@unittest.skipUnless(os.path.exists(CHROME), "no Chrome at " + CHROME)
@unittest.skipIf(NODE_BIN is None, "node is not installed; the companion needs Node >= 18")
class CompanionBrowserTests(unittest.TestCase):
    """The real companion (vc-start.sh, wait-event) in a real browser: the layout defects of the
    final visual review (V1, V4, V5, V6), the long decision screen (W4), the second button (A11)
    and an answer typed in the terminal (A14)."""

    REL = ".workspace/shared/designs/2026-12-05-export"

    @classmethod
    def setUpClass(cls) -> None:
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.pw.stop()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-vc-browser-"))
        p = subprocess.run([BASH_BIN, str(VC_START), self.REL, "demo"], cwd=self.tmp, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.info = json.loads(p.stdout)
        self.state = self.tmp / self.info["state_dir"]
        self.screens = self.tmp / self.REL / "screens" / "v1"
        self.url = self.info["url_base"] + "/v1/"
        self.pages = []

    def tearDown(self) -> None:
        for page in self.pages:
            page.close()
        subprocess.run([BASH_BIN, str(VC_STOP), self.REL], cwd=self.tmp, capture_output=True, timeout=30)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def screen(self, name: str, text: str) -> None:
        self.screens.mkdir(parents=True, exist_ok=True)
        (self.screens / name).write_text(text, encoding="utf-8")

    def gate(self, *args: str) -> subprocess.CompletedProcess:
        p = subprocess.run([NODE_BIN, str(WAIT_EVENT), *args], capture_output=True, text=True, timeout=30)
        return p

    def open(self, width: int, height: int, url: str | None = None, touch: bool = False, scheme: str = "light"):
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, has_touch=touch, color_scheme=scheme)
        page = ctx.new_page()
        self.pages.append(ctx)
        page.goto(url or self.url)
        page.wait_for_timeout(500)
        return page

    BOX = "(s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height}; })"

    def test_the_screen_frame_fills_the_page_at_every_width(self) -> None:
        """V1: at 720 px and narrower the frame was 150 px high (the flex chain was broken)."""
        self.screen("mockup.html", MOCKUP_SCREEN)
        self.assertEqual(self.gate("open", str(self.state), "--gate", "mockup", "--kind", "approve").returncode, 0)
        for width, height in ((390, 844), (700, 900), (720, 900), (721, 900), (1440, 900)):
            with self.subTest(width=width):
                page = self.open(width, height, touch=width == 390)
                frame = page.evaluate(f"{self.BOX}('#__vc_screen')")
                gate = page.evaluate(f"{self.BOX}('#__vc_gate')")
                self.assertGreater(frame["height"], height * 0.55, "the screen frame is collapsed")
                self.assertAlmostEqual(frame["bottom"], height, delta=1, msg="the frame ends at the bottom of the window")
                self.assertAlmostEqual(frame["top"], gate["bottom"], delta=1)
                self.assertEqual(page.evaluate("document.documentElement.scrollHeight - window.innerHeight"), 0, "the page itself does not scroll")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 0)
                inner = next(f for f in page.frames if f != page.main_frame)
                self.assertGreater(inner.evaluate("document.documentElement.scrollHeight"), 4000, "the tall mockup scrolls inside the frame")

    def test_feedback_field_has_its_own_row_on_a_narrow_window(self) -> None:
        """V6: at 390 the field was 125 px wide and its placeholder was cut."""
        self.screen("mockup.html", MOCKUP_SCREEN)
        self.gate("open", str(self.state), "--gate", "mockup", "--kind", "approve", "--then", "plan")
        page = self.open(390, 844, touch=True)
        field = page.evaluate(f"{self.BOX}('#__vc_gate_text')")
        send = page.evaluate(f"{self.BOX}('#__vc_gate_send')")
        ok = page.evaluate(f"{self.BOX}('#__vc_gate_ok')")
        then = page.evaluate(f"{self.BOX}('#__vc_gate_then')")
        self.assertGreater(field["width"], 200)
        self.assertGreaterEqual(ok["top"], field["bottom"], "the answer buttons sit under the field")
        self.assertGreaterEqual(min(ok["height"], then["height"], send["height"], field["height"]), 44, "touch targets")
        self.assertLessEqual(max(ok["right"], then["right"], send["right"]), 390)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 0)
        wide = self.open(1440, 900)
        self.assertAlmostEqual(wide.evaluate(f"{self.BOX}('#__vc_gate_ok')")["top"], wide.evaluate(f"{self.BOX}('#__vc_gate_send')")["top"], delta=1,
                               msg="one row on a wide window")

    def test_selection_wins_over_the_connection_message_and_empty_pages_say_nothing_false(self) -> None:
        """V5: with a preselected option the header said "Connected…" or "Selected: …" depending on
        which arrived last; the 404 and the empty page said "Nothing selected yet"."""
        empty = self.open(1440, 900)
        self.assertIn("No screen yet", empty.text_content("main"))
        self.assertNotIn("Nothing selected", empty.text_content(".vc-head"))
        missing = self.open(1440, 900, url=self.info["url_base"] + "/v1/none.html")
        self.assertIn("Page not found", missing.text_content("main"))
        self.assertFalse(missing.is_visible("#__vc_selection"), "a page with no session behind it shows no status")
        self.screen("decision.html", DECISION_SCREEN)
        self.gate("open", str(self.state), "--gate", "brief", "--kind", "decision")
        for width in (1440, 390, 1440, 390):
            with self.subTest(width=width):
                page = self.open(width, 844)
                page.wait_for_timeout(700)
                self.assertEqual(page.text_content("#__vc_selection"), "Selected: Buffer, then send")
                self.assertFalse(page.is_disabled("#__vc_gate_ok"), "the recommended option can be sent as it is")

    def test_a_long_requirements_list_scrolls_in_the_frame_and_the_gate_bar_stays(self) -> None:
        """W4: the decision screen lists the requirements with their criteria (40 here). The frame
        scrolls; the gate bar with Send choice never leaves the window."""
        self.screen("decision.html", DECISION_SCREEN)
        self.gate("open", str(self.state), "--gate", "brief", "--kind", "decision", "--then", "plan")
        for width, height in ((1440, 900), (390, 844)):
            with self.subTest(width=width):
                page = self.open(width, height, touch=width == 390)
                inner = next(f for f in page.frames if f != page.main_frame)
                self.assertIn("R40.1", inner.text_content("body"))
                self.assertGreater(inner.evaluate("document.documentElement.scrollHeight - window.innerHeight"), 500, "the list is longer than the frame")
                inner.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                page.wait_for_timeout(100)
                self.assertGreater(inner.evaluate("window.scrollY"), 500, "the frame scrolls")
                gate = page.evaluate(f"{self.BOX}('#__vc_gate')")
                self.assertGreaterEqual(gate["top"], 0)
                self.assertLess(gate["bottom"], height * 0.5, "the gate bar leaves at least half of the window to the screen")
                for sel in ("#__vc_gate_ok", "#__vc_gate_then"):
                    box = page.evaluate(f"{self.BOX}({sel!r})")
                    self.assertTrue(page.is_visible(sel))
                    self.assertTrue(0 <= box["top"] and box["bottom"] <= height and box["right"] <= width, f"{sel} is outside the window")
                self.assertEqual(page.evaluate("window.scrollY"), 0)

    def test_the_second_button_sends_then_plan_and_a_disabled_primary_is_readable(self) -> None:
        """A11: a gate opened with --then plan shows "Send choice and plan the tasks"; its click
        carries "then":"plan". V4: after the answer the disabled primary button is no longer an
        accent block with a faint label."""
        self.screen("decision.html", DECISION_SCREEN)
        self.gate("open", str(self.state), "--gate", "brief", "--kind", "decision", "--then", "plan")
        page = self.open(1440, 900)
        self.assertEqual(page.text_content("#__vc_gate_ok"), "Send choice")
        self.assertEqual(page.text_content("#__vc_gate_then"), "Send choice and plan the tasks")
        self.assertEqual(page.evaluate("document.querySelectorAll('#__vc_gate button.primary').length"), 1, "one primary button")
        page.click("#__vc_gate_then")
        page.wait_for_function("document.querySelector('#__vc_gate_note').textContent.startsWith('Sent to Claude')", timeout=5000)
        rd = self.gate(str(self.state), "--gate", "brief", "--timeout", "3")
        event = json.loads(rd.stdout.splitlines()[0])
        self.assertEqual((event["type"], event["choice"], event["then"]), ("decision", "a", "plan"))
        self.assertTrue(page.is_disabled("#__vc_gate_ok") and page.is_disabled("#__vc_gate_then"))
        for scheme in ("light", "dark"):
            with self.subTest(scheme=scheme):
                page.emulate_media(color_scheme=scheme)
                got = page.evaluate("""(() => { const lum = c => { const v = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
                  const cs = getComputedStyle(document.querySelector('#__vc_gate_ok')); const a = lum(cs.color), b = lum(cs.backgroundColor);
                  const probe = document.createElement('i'); probe.style.color = 'var(--accent)'; document.body.appendChild(probe); const accent = getComputedStyle(probe).color; probe.remove();
                  return {ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05), accentFill: cs.backgroundColor === accent}; })()""")
                self.assertFalse(got["accentFill"], "a disabled button does not keep the accent fill")
                self.assertGreaterEqual(got["ratio"], 4.5, "disabled label contrast")
        # an approve gate words the pair as Approve / Approve and plan the tasks; without --then there is one button
        self.screen("mockup.html", MOCKUP_SCREEN)
        self.gate("open", str(self.state), "--gate", "mockup", "--kind", "approve", "--then", "plan")
        page = self.open(1440, 900)
        self.assertEqual((page.text_content("#__vc_gate_ok"), page.text_content("#__vc_gate_then")), ("Approve", "Approve and plan the tasks"))
        page.click("#__vc_gate_ok")
        page.wait_for_function("document.querySelector('#__vc_gate_note').textContent.startsWith('Sent to Claude')", timeout=5000)
        self.assertNotIn("then", json.loads(self.gate(str(self.state), "--gate", "mockup", "--timeout", "3").stdout.splitlines()[0]))
        self.gate("open", str(self.state), "--gate", "mockup-2", "--kind", "approve")
        page = self.open(1440, 900)
        self.assertFalse(page.is_visible("#__vc_gate_then"))

    def test_an_answer_in_the_terminal_shows_on_the_open_page_without_a_click(self) -> None:
        """A14: `wait-event resolve` → the open page says "Answered in the terminal" within 3 s
        and its controls are disabled; a reload says the same."""
        self.screen("mockup.html", MOCKUP_SCREEN)
        self.gate("open", str(self.state), "--gate", "mockup", "--kind", "approve")
        page = self.open(1440, 900)
        self.assertFalse(page.is_disabled("#__vc_gate_ok"))
        r = self.gate("resolve", str(self.state), "--gate", "mockup", "--choice", "approve")
        self.assertEqual(r.returncode, 0, r.stderr)
        page.wait_for_function("document.querySelector('#__vc_gate_note').textContent === 'Answered in the terminal'", timeout=3000)
        self.assertTrue(page.is_disabled("#__vc_gate_ok") and page.is_disabled("#__vc_gate_send") and page.is_disabled("#__vc_gate_text"))
        page.reload()
        page.wait_for_timeout(400)
        self.assertEqual(page.text_content("#__vc_gate_note"), "Answered in the terminal")
        self.assertTrue(page.is_disabled("#__vc_gate_ok"))
        self.assertEqual([l for l in (self.state / "events.jsonl").read_text().splitlines() if l.strip()] if (self.state / "events.jsonl").exists() else [], [],
                         "nothing was posted by the page")


if __name__ == "__main__":
    unittest.main()
