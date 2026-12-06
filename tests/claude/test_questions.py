"""Question lint: every question a skill defines must pass the standard in lore/questions.md.

What counts as a question (the extraction; skills must write questions in one of these forms, or the
lint does not see them). All Markdown under skills/ is scanned; fenced code is skipped except form 1.

1. CONFIG   A fenced ```json block that holds a "questions" array. Each entry gives `header` and
            `options[].label`. A block that names "questions" but does not parse is itself a violation.
2. INLINE   The word "option(s)", then bold labels in the same paragraph or list item:
            `options: **Approve** (start the build), **Cancel** (stop here).`
            Between "options" and the first label only "in/are/is/from", a link and ":", "," or a
            dash may stand. Labels are joined by "," "/" "or" "and"; a description goes in parentheses (an italic
            `*(default)*` is also skipped). The run ends at the first other text, so a description
            written without parentheses ends it.
3. LIST     A run of bullet lines that each start with a bold label (`- **Approve**: ...`), introduced
            in one of two ways: (a) the sentence right above it ends with ":" and names
            AskUserQuestion or the word "options"; (b) it is the first list or table under a heading
            that names AskUserQuestion.
4. TABLE    A table whose body rows each start with a bold cell, introduced as in form 3. The bold
            first cells are the labels.
5. SLASH    `AskUserQuestion (Save / Cancel)` or `(AskUserQuestion: Save / Cancel)`.

A header outside a CONFIG block is declared as `header: "Text"` (any case; the text in double quotes).

Limits, known and accepted: form 3 reads any bold bullet list under such a sentence as options, also
when the bullets are really the questions of one batched call (write those as a numbered list); a
single bold label that packs several choices (`**Phone / Tablet**`) is one label; options given only as
plain text ("one option per approach") are not seen.

Rules (the first element of a `violations()` key):
  parse           a CONFIG block is not valid JSON
  deferral        an option label is a banned deferral label, or starts with one
                  that has three words or more                                      (rule 11)
  vocabulary      an option label holds internal vocabulary or a /skill name       (rule 13)
  option-count    a question has fewer than 2 or more than 4 options               (rule 10)
  header          a declared header is longer than 12 characters                   (rule 10)
  recommended     an option marked "(Recommended)" is not the first option         (rule 10)
  blanket         skill text holds a blanket ask-first rule                        (rules 3, 16)
  signal          a SKILL.md Completion Signal section says "Run /<skill>"
                  (any case, with or without a backtick)                            (rule 17)

There is no allow-list. The list of known violations that came with this lint reached empty in 5.1.0
and was removed with its mechanism: every check fails on any violation. Fix the skill text; do not add
an exemption here.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"

DEFERRAL_LABELS = ("Revise", "Request changes", "Change something", "Discuss first", "Different theory",
                   "I'll provide a custom message", "I'll type the paths", "Paths are already in my request")
INTERNAL_TERMS = ("VISUAL_STRICT", "VISUAL_REFERENCE", "TEXT_ONLY", "DESIGN_ONLY", "surface A", "surface B",
                  "Local companion", "Artboards", "/build", "/tdd")
# "every <decision|gate|question|...> ... AskUserQuestion"; an imperative "Always ask" at the start of a
# sentence, clause or bullet (a description such as "writes always ask" is not a rule for the model).
BLANKET = (re.compile(r"(?i)\bevery\s+(?:[\w-]+,?\s+){0,2}?(?:consultation|clarification|decision|gate|question|"
                      r"choice|approval|confirmation|prompt)s?\b[^.\n]{0,120}AskUserQuestion"),
           re.compile(r"(?i)(?:^|[.;:!?]\s+|[*(>-]\s*)always ask\b"),
           re.compile(r"(?i)never collapse two gates"),
           re.compile(r"(?i)\bone (?:clarifying )?question per turn\b"))
RUN_SKILL = re.compile(r"(?i)\brun\s+`?/[a-z]")
MAX_HEADER = 12

FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_-]*)")
BOLD = re.compile(r"\*\*(.+?)\*\*")
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
CODE = re.compile(r"`[^`]*`")
OPTION_WORD = re.compile(r"(?i)\boptions?\b")
LEAD_GAP = re.compile(r"(?i)^\s*(?:in|are|is|from)?\s*[:,\u2014\u2013-]?\s*$")
JOIN_GAP = re.compile(r"(?i)^\s*(?:,\s*(?:or|and)?|/|·|or|and)?\s*$")
ASKS = re.compile(r"(?i)AskUserQuestion|\boptions\b")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
BULLET = re.compile(r"^(\s*)[-*+]\s+\*\*(.+?)\*\*")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
ROW = re.compile(r"^\s*\|\s*\*\*(.+?)\*\*")
SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}")
SLASH = (re.compile(r"AskUserQuestion[*`]*\s*\(([^()\n]*\s/\s[^()\n]*)\)"),
         re.compile(r"\([*`]*AskUserQuestion[*`]*:\s*([^()\n]*\s/\s[^()\n]*)\)"))
HEADER = re.compile(r'''(?i)(?<![\w"])header:\*{0,2}\s*(?:"([^"\n]+)"|\u201c([^\u201d\n]+)\u201d)''')

RULES = ("parse", "deferral", "vocabulary", "option-count", "header", "recommended", "blanket", "signal")


def strip_parens(text: str) -> str:
    """text without its (parenthesised) parts, nesting included."""
    out, depth = [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
        elif not depth:
            out.append(ch)
    return "".join(out)


def clean_label(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.replace("`", "")).strip().rstrip(":").strip()


def gap_text(text: str) -> str:
    """The text between two labels, without links, code, parentheses and an italic *(default)*."""
    text = CODE.sub("", LINK.sub("", text))
    return strip_parens(text).replace("*", "").replace("_", " ")


def split_markdown(text: str):
    """(prose lines as (number, line), fenced blocks as (first line number, info, body))."""
    prose, blocks, fence, start, info, body = [], [], None, 0, "", []
    for n, line in enumerate(text.split("\n"), 1):
        m = FENCE.match(line)
        if fence is None and m:
            fence, start, info, body = m.group(1), n, m.group(2).lower(), []
        elif fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and line.strip() == m.group(1):
                blocks.append((start, info, "\n".join(body)))
                fence = None
            else:
                body.append(line)
        else:
            prose.append((n, line))
    return prose, blocks


def paragraphs(prose):
    """(first line number, text) per paragraph or list item; a blank line, a heading, a table row or a
    new list item starts the next one."""
    out, cur, first, last = [], [], 0, 0
    for n, line in prose:
        boundary = (not line.strip() or line.lstrip().startswith(("#", "|")) or ITEM.match(line)
                    or n != last + 1)
        if boundary and cur:
            out.append((first, " ".join(cur)))
            cur = []
        last = n
        if not line.strip() or line.lstrip().startswith(("#", "|")):
            continue
        if not cur:
            first = n
        cur.append(line.strip())
    if cur:
        out.append((first, " ".join(cur)))
    return out


def inline_questions(para: str) -> list[list[str]]:
    """Form 2: label runs that follow the word "options" in one paragraph."""
    text = LINK.sub(lambda m: "\x00" * len(m.group(0)), para)  # keep offsets, drop link text and target
    found, used = [], set()
    for word in OPTION_WORD.finditer(text):
        bolds = list(BOLD.finditer(text, word.end()))
        if not bolds or bolds[0].start() in used:
            continue
        if not LEAD_GAP.match(CODE.sub("", text[word.end():bolds[0].start()]).replace("\x00", "")):
            continue
        labels, prev = [bolds[0]], bolds[0]
        for b in bolds[1:]:
            if not JOIN_GAP.match(gap_text(text[prev.end():b.start()].replace("\x00", ""))):
                break
            labels.append(b)
            prev = b
        used.update(b.start() for b in labels)
        found.append([clean_label(b.group(1)) for b in labels])
    return found


def introduced(by_number: dict[int, str], n: int) -> bool:
    """True when the list or table that starts at line n is a question: the sentence right above it ends
    with ":" and names AskUserQuestion or "options", or it is the first list or table under a heading
    that names AskUserQuestion."""
    k = n - 1
    while k in by_number and not by_number[k].strip():
        k -= 1
    lines = []
    while k in by_number and by_number[k].strip() and not HEADING.match(by_number[k]):
        lines.append(by_number[k].strip())
        if ITEM.match(by_number[k]):
            break
        k -= 1
    intro = CODE.sub(lambda m: m.group(0).replace(".", " "), LINK.sub(r"\1", " ".join(reversed(lines))))
    last = re.split(r'''(?<=[.!?])[*"\u201d)]*\s+''', intro)[-1]
    if last.rstrip().endswith(":") and ASKS.search(last):
        return True
    k = n - 1
    while k >= 1 and not HEADING.match(by_number.get(k, "")):
        line = by_number.get(k, "")  # a fenced line is absent: treated as plain text
        if ITEM.match(line) or line.lstrip().startswith("|"):
            return False
        k -= 1
    return k >= 1 and "AskUserQuestion" in by_number[k]


def block_questions(prose) -> list[tuple[int, list[str]]]:
    """Forms 3 and 4: bold bullet runs and bold-first-cell tables under a sentence that asks."""
    by_number = dict(prose)
    out, i = [], 0
    while i < len(prose):
        n, line = prose[i]
        bullet, row = BULLET.match(line), ROW.match(line)
        if bullet:
            indent, labels, j = bullet.group(1), [], i
            deeper = re.compile(r"^" + re.escape(indent) + r"\s+\S")  # a wrapped line of the item above
            while j < len(prose) and prose[j][0] == n + (j - i):
                m = BULLET.match(prose[j][1])
                if m and m.group(1) == indent:
                    labels.append(clean_label(m.group(2)))
                elif not deeper.match(prose[j][1]):
                    break
                j += 1
            plain = re.compile(r"^" + re.escape(indent) + r"[-*+]\s")
            mixed = (plain.match(by_number.get(n - 1, "")) or
                     (j < len(prose) and prose[j][0] == n + (j - i) and plain.match(prose[j][1])))
            if not mixed and introduced(by_number, n):
                out.append((n, labels))
            i = j
        elif row:
            labels, j = [], i
            while j < len(prose) and prose[j][0] == n + (j - i) and (m := ROW.match(prose[j][1])):
                labels.append(clean_label(m.group(1)))
                j += 1
            top = n
            while top - 1 in by_number and by_number[top - 1].lstrip().startswith("|"):
                top -= 1
            if SEPARATOR.match(by_number.get(n - 1, "")) and introduced(by_number, top):
                out.append((n, labels))
            i = j
        else:
            i += 1
    return out


def extract(text: str):
    """(questions, headers, parse errors). questions: (line, form, [labels]); headers: (line, text);
    parse errors: line numbers of CONFIG blocks that are not valid JSON."""
    prose, blocks = split_markdown(text)
    questions, headers, errors = [], [], []
    for start, info, body in blocks:
        if info != "json" or '"questions"' not in body:
            continue
        try:
            entries = json.loads(body)["questions"]
        except (ValueError, KeyError, TypeError):
            errors.append(start)
            continue
        for q in entries:
            questions.append((start, "config", [clean_label(str(o.get("label", ""))) for o in q.get("options", [])]))
            if "header" in q:
                headers.append((start, str(q["header"])))
    for n, para in paragraphs(prose):
        for labels in inline_questions(para):
            questions.append((n, "inline", labels))
        for pattern in SLASH:
            for m in pattern.finditer(para):
                questions.append((n, "slash", [clean_label(p.replace("*", "")) for p in m.group(1).split(" / ")]))
    for n, labels in block_questions(prose):
        questions.append((n, "block", labels))
    for n, line in prose:
        for m in HEADER.finditer(line):
            headers.append((n, next(g for g in m.groups() if g).strip()))
    return questions, headers, errors


def skill_names() -> list[str]:
    return sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file())


def label_problems(labels: list[str], slash_names: tuple[str, ...]) -> dict[str, list[str]]:
    """rule -> offending labels, for one question."""
    out: dict[str, list[str]] = defaultdict(list)
    for label in labels:
        bare = re.sub(r"\s*\((?:recommended|default)\)\s*$", "", label, flags=re.I).strip().lower()
        if any(bare == d.lower() or (len(d.split()) >= 3 and bare.startswith(d.lower() + " "))
               for d in DEFERRAL_LABELS):
            out["deferral"].append(label)
        low = label.lower()
        words = [t.lower() for t in INTERNAL_TERMS if not t.startswith("/")]
        slashes = {s.lower() for s in (*slash_names, *INTERNAL_TERMS) if s.startswith("/")}
        if any(w in low for w in words) or \
                any(re.search(r"(?<![\w/])" + re.escape(s) + r"(?![\w-])", low) for s in slashes):
            out["vocabulary"].append(label)
    if not 2 <= len(labels) <= 4:
        out["option-count"].append(f"{len(labels)} options: {labels}")
    marked = [i for i, label in enumerate(labels) if "(recommended)" in label.lower()]
    if marked and marked != [0]:
        out["recommended"].append(f"{labels}")
    return out


def completion_signal(text: str) -> str:
    """The text of every `## Completion Signal` section (up to the next `## ` heading)."""
    return "\n".join(m.group(1) for m in re.finditer(r"(?ms)^## Completion Signal[^\n]*\n(.*?)(?=^## |\Z)", text))


@lru_cache(maxsize=1)
def violations() -> dict[tuple[str, str], list[str]]:
    """(rule, path) -> messages, over every Markdown file under skills/."""
    found: dict[tuple[str, str], list[str]] = defaultdict(list)
    slash_names = tuple("/" + n for n in skill_names())
    for path in sorted(SKILLS.rglob("*.md")):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        questions, headers, errors = extract(text)
        for line in errors:
            found[("parse", rel)].append(f"{rel}:{line}: questions block is not valid JSON")
        for line, form, labels in questions:
            for rule, items in label_problems(labels, slash_names).items():
                found[(rule, rel)] += [f"{rel}:{line} ({form}): {item}" for item in items]
        for line, header in headers:
            if len(header) > MAX_HEADER:
                found[("header", rel)].append(f"{rel}:{line}: header {header!r} is {len(header)} characters")
        for n, line in enumerate(text.split("\n"), 1):
            if any(p.search(line) for p in BLANKET):
                found[("blanket", rel)].append(f"{rel}:{n}: {line.strip()[:120]}")
        if path.name == "SKILL.md" and RUN_SKILL.search(completion_signal(text)):
            found[("signal", rel)].append(f"{rel}: Completion Signal contains 'Run /'")
    return dict(found)


class ExtractionTests(unittest.TestCase):
    """The extraction on fixtures, so a broken parser cannot make the lint pass by finding nothing."""

    def labels(self, text: str) -> list[list[str]]:
        return [q[2] for q in extract(text)[0]]

    def test_inline_form(self) -> None:
        text = ("4. Gate with **AskUserQuestion** — options: **Approve** (go on), **Revise scope** (adjust; "
                "see `a.b`), **Split** (too big). **End your turn at the call.**\n")
        self.assertEqual(self.labels(text), [["Approve", "Revise scope", "Split"]])
        self.assertEqual(self.labels("the four options in [x](a/b.md): **A**, **B** or **C**. Then **stop**.\n"),
                         [["A", "B", "C"]])
        self.assertEqual(self.labels("with options **Approve** / **Request changes**. End your turn.\n"),
                         [["Approve", "Request changes"]])
        self.assertEqual(self.labels("Visual options use one of two surfaces: **(A) artboards** and **(B) local**.\n"), [])
        self.assertEqual(self.labels("options: **Approve** — go on, **Cancel** — stop.\n"), [["Approve"]])
        self.assertEqual(self.labels("ask once, two options, **Artboards** / **Local companion**. End.\n"),
                         [["Artboards", "Local companion"]])

    def test_list_form(self) -> None:
        text = ("7. **Gate.** Show the report. Ask how to proceed through **AskUserQuestion** (never prose):\n"
                "   - **Fix now** *(default)*: go on,\n     in rounds.\n   - **Discuss first**: talk.\n\n   **End your turn.**\n")
        self.assertEqual(self.labels(text), [["Fix now", "Discuss first"]])
        self.assertEqual(self.labels("Offer one loop with `AskUserQuestion`:\n\n- **Watch CI:** run it.\n- **Skip:** stop.\n"),
                         [["Watch CI", "Skip"]])
        self.assertEqual(self.labels("The phases:\n\n- **Plan** — first.\n- **Build** — then.\n"), [])
        self.assertEqual(self.labels("Gate with AskUserQuestion. The summary covers:\n- **Files**: a.\n- **Title**: b.\n"), [])
        self.assertEqual(self.labels("1. Ask which plan via **AskUserQuestion**; then go on.\n   - **Folder**: a.\n   - **File**: b.\n"), [])
        under = ("## Route (AskUserQuestion)\n\nAsk which mode. Show the limits.\n\n- **Port**: a.\n- **Audit**: b.\n\n"
                 "Then:\n\n- **X**: c.\n- **Y**: d.\n")
        self.assertEqual(self.labels(under), [["Port", "Audit"]])
        self.assertEqual(self.labels("Use these options:\n- **A** one\n- plain item\n"), [])

    def test_table_slash_config_and_fences(self) -> None:
        table = "Present these options:\n\n| Depth | Use |\n|---|---|\n| **Quick** | x |\n| **Deep** *(default)* | y |\n"
        self.assertEqual(self.labels(table), [["Quick", "Deep"]])
        self.assertEqual(self.labels("gate with **AskUserQuestion** (Save / Cancel). And (**AskUserQuestion**: Delete / Cancel).\n"),
                         [["Save", "Cancel"], ["Delete", "Cancel"]])
        config = '```json\n{"questions": [{"header": "Ship", "options": [{"label": "A"}, {"label": "B"}]}]}\n```\n'
        self.assertEqual(extract(config), ([(1, "config", ["A", "B"])], [(1, "Ship")], []))
        self.assertEqual(extract('```json\n{"questions": [,]}\n```\n')[2], [1])
        self.assertEqual(self.labels("```text\noptions: **Revise**, **Cancel**\n```\n"), [])

    def test_headers(self) -> None:
        heads = [h for _, h in extract('Use header: "Rate limit" here.\n- **Header:** "Depth"\n1. Header: `# Plan`; plain words\n')[1]]
        self.assertEqual(heads, ["Rate limit", "Depth"])

    def test_label_rules(self) -> None:
        slash = ("/tdd", "/land")
        for label in DEFERRAL_LABELS:
            self.assertIn("deferral", label_problems([label, "Approve"], slash), label)
        self.assertIn("deferral", label_problems(["Approve", "revise (default)"], slash))
        self.assertIn("deferral", label_problems(["Approve", "I'll type the paths in the terminal"], slash))
        self.assertNotIn("deferral", label_problems(["Approve", "Revise scope"], slash))
        self.assertNotIn("deferral", label_problems(["Approve", "Revise the title to X"], slash))
        for label in (*INTERNAL_TERMS, "Ship with /land"):
            self.assertIn("vocabulary", label_problems([label, "Approve"], slash), label)
        self.assertNotIn("vocabulary", label_problems(["Move forward/wards", "Approve"], slash))
        for labels in (["A"], ["A", "B", "C", "D", "E"]):
            self.assertIn("option-count", label_problems(labels, slash))
        self.assertIn("recommended", label_problems(["A", "B (Recommended)"], slash))
        self.assertEqual(label_problems(["A (Recommended)", "B", "C", "D"], slash), {})

    def test_blanket_patterns_and_signal(self) -> None:
        for line in ("Put every decision to the user through AskUserQuestion.", "Always ask before you read.",
                     "Every decision point uses `AskUserQuestion`.", "- **Always ask** first.",
                     "Gate every consequential decision through **AskUserQuestion**,",
                     "Never collapse two gates into one message.", "Ask one clarifying question per turn.",
                     "one question per turn"):
            self.assertTrue(any(p.search(line) for p in BLANKET), line)
        for line in ("Batch the questions of one gate into one AskUserQuestion call.", "creates and other writes always ask.",
                     "write it in every mode, then ask with `AskUserQuestion`."):
            self.assertFalse(any(p.search(line) for p in BLANKET), line)
        text = "## Completion Signal\n\"Done. Run /check.\"\n\n## Next\nRun /land\n"
        self.assertEqual(completion_signal(text), '"Done. Run /check."\n\n')
        for line in ("Run /check.", "Start, or run /build.", "then run `/land`"):
            self.assertTrue(RUN_SKILL.search(line), line)
        for line in ("Next: /check", "Run the tests.", "Ready for /land."):
            self.assertFalse(RUN_SKILL.search(line), line)


class QuestionLintTests(unittest.TestCase):
    def test_the_lint_sees_questions(self) -> None:
        total = sum(len(extract(p.read_text(encoding="utf-8"))[0]) for p in SKILLS.rglob("*.md"))
        self.assertGreaterEqual(total, 10, "the extraction found almost no question under skills/")

    def check(self, rule: str) -> None:
        new = {key: msgs for key, msgs in violations().items() if key[0] == rule}
        self.assertFalse(new, "\n" + "\n".join(m for msgs in new.values() for m in msgs)
                         + "\nThe standard is lore/questions.md.")

    def test_config_blocks_parse(self) -> None:
        self.check("parse")

    def test_no_deferral_option_labels(self) -> None:
        self.check("deferral")

    def test_no_internal_vocabulary_in_option_labels(self) -> None:
        self.check("vocabulary")

    def test_every_question_has_two_to_four_options(self) -> None:
        self.check("option-count")

    def test_every_header_fits_twelve_characters(self) -> None:
        self.check("header")

    def test_recommended_option_is_first(self) -> None:
        self.check("recommended")

    def test_no_blanket_ask_first_rule(self) -> None:
        self.check("blanket")

    def test_completion_signals_do_not_tell_the_user_to_run_a_skill(self) -> None:
        self.check("signal")

    def test_the_tree_has_no_violation_and_no_allow_list(self) -> None:
        # 5.1.0: replaces test_known_violations_are_still_real. The allow-list is gone, so the whole
        # result must be empty, every rule the lint emits must have a check above, and nothing in
        # this module may bring an exemption back.
        current = violations()
        self.assertEqual({key[0] for key in current} - set(RULES), set(), "the lint emits a rule that no check covers")
        self.assertEqual(dict(current), {}, "\n" + "\n".join(m for msgs in current.values() for m in msgs))
        checked = set(re.findall(r'self\.check\("([a-z-]+)"\)', Path(__file__).read_text(encoding="utf-8")))
        self.assertEqual(checked, set(RULES), "every rule needs its own check")
        self.assertNotIn("KNOWN_" + "VIOLATIONS", globals(), "no allow-list: fix the skill text")



# ---- the "shall I continue" lint (lore/progression.md, plan amendment A12) --------------------------

PROGRESSION = ROOT / "lore" / "progression.md"
BANNED_START, BANNED_END = "<!-- banned-phrasings:start -->", "<!-- banned-phrasings:end -->"


def banned_continue_phrasings() -> list[str]:
    """The list lives in lore/progression.md, between two comment markers, one `- "phrase"` per line."""
    text = PROGRESSION.read_text(encoding="utf-8")
    block = text.split(BANNED_START, 1)[1].split(BANNED_END, 1)[0]
    return [m.group(1) for m in re.finditer(r'(?m)^- "([^"]+)"$', block)]


COUNTER_EXAMPLE = re.compile(r"(?ms)^Bad\b[^\n]*\n\n```[^\n]*\n.*?^```[ \t]*$")


def continue_phrasing_hits(text: str) -> list[str]:
    """Banned phrasings in `text`. A fenced block right under a paragraph that starts with "Bad" is a
    counter-example (lore/questions.md shows one) and is not read."""
    low = COUNTER_EXAMPLE.sub("", text).lower().replace("\u2019", "'")
    return [p for p in banned_continue_phrasings() if p.lower() in low]


def continue_lint_files() -> list[Path]:
    """Every text the model reads as instruction or prints as its own: skills, lore, agents, output
    styles, the hook scripts and the bundled tools."""
    files = []
    for top in ("skills", "lore", "agents", "output-styles"):
        files += sorted(p for p in (ROOT / top).rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".js", ".sh", ".html"))
    files += sorted((ROOT / "scripts").glob("*.sh"))
    files += sorted(p for p in (ROOT / "tools").rglob("*") if p.is_file() and p.suffix in ("", ".js", ".cjs", ".sh", ".md", ".html"))
    return files


class ContinuePhrasingLintTests(unittest.TestCase):
    """No skill, lore file, agent, hook or tool asks whether to go on. A run stops only at a gate that
    lore/gates.md lists; a "shall I continue?" costs the user a turn and gives no information. The
    banned list is the one in lore/progression.md (this test reads it; do not copy it here)."""

    def test_the_list_is_read_from_the_lore(self) -> None:
        phrases = banned_continue_phrasings()
        self.assertGreaterEqual(len(phrases), 10)
        for p in ("shall I continue", "should I proceed", "want me to continue", "ready when you are"):
            self.assertIn(p, phrases)

    def test_the_lint_catches_a_violation_and_passes_a_status_line(self) -> None:
        self.assertEqual(continue_phrasing_hits("Plan approved. Shall I continue with the build?"), ["shall I continue"])
        self.assertEqual(continue_phrasing_hits("Let me know if you\u2019d like me to start."), ["let me know if you'd like me to"])
        self.assertEqual(continue_phrasing_hits("Stage 2/5 breakdown: plan approved, 7 tasks \u2192 build"), [])
        bad = "Bad. One option only defers:\n\n```text\nquestion: \"How should I proceed?\"\n```\n"
        self.assertEqual(continue_phrasing_hits(bad), [], "a block marked Bad is a counter-example")
        self.assertEqual(continue_phrasing_hits(bad.replace("Bad.", "Good.")), ["should I proceed"])

    def test_no_shall_i_continue_phrasing_in_skills_lore_agents_hooks_or_tools(self) -> None:
        files = continue_lint_files()
        self.assertGreater(len(files), 150)
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if path == PROGRESSION:
                text = text.split(BANNED_START, 1)[0] + text.split(BANNED_END, 1)[1]
            with self.subTest(file=path.relative_to(ROOT).as_posix()):
                self.assertEqual(continue_phrasing_hits(text), [])


if __name__ == "__main__":
    unittest.main()
