"""Gate budget: lore/gates.md is the single source for how often a run may stop for the user.

The test parses two Markdown tables in lore/gates.md.

"Gate budget" (`Class | Before code | Total | UI adds`) must hold XS 0/0/0, S 0/1/0, M 2/3/1, L 3/4/1.

"Gates by skill" (`Skill | Gate | Object | Classes`) lists every gate a skill may have. Classes is a
comma list of XS, S, M, L, or `any` (every class); a trailing `(UI)` marks a gate that exists only for
UI work. For each size class the longest /deliver path is the sum of the rows of deliver, spec,
breakdown and land whose Classes hold that class. Rows of deliver, spec and breakdown are "before
code"; land comes after. `(UI)` rows are counted apart, against "UI adds". Each sum must fit the budget.

Gate sites in a SKILL.md, the counting heuristic: a gate site is a line of the body (frontmatter and
fenced code skipped) that names AskUserQuestion. Two kinds of line are not sites:
  - a back-reference: "the/that/this AskUserQuestion call" ("End your turn at the AskUserQuestion call");
  - a negation: no/not/never/without/instead of, up to 40 characters before the name in the same
    clause ("Do not call AskUserQuestion in a dispatched run"), or "AskUserQuestion is unavailable".
So a skill names AskUserQuestion once per gate, on the line that asks. A skill may have at most as many
sites as it has rows; a skill with no row may have none. Files under references/ are not counted.

There is no allow-list. The list of skills that were over their rows reached empty in 5.1.0 and was
removed with its mechanism: the check fails for any skill with more sites than rows.

One row is generic (final fix W8): `any skill | Open question`. It names the stop every skill may
have outside the budget (an empty request, the batched clarify call, a blocker). It is not on any
/deliver path sum and gives no skill an extra gate site.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
GATES = ROOT / "lore" / "gates.md"
SKILLS = ROOT / "skills"

CLASSES = ("XS", "S", "M", "L")
BUDGET = {"XS": (0, 0, 0), "S": (0, 1, 0), "M": (2, 3, 1), "L": (3, 4, 1)}  # before code, total, UI adds
BEFORE_CODE = ("deliver", "spec", "breakdown")
AFTER_CODE = ("land",)
GENERIC = "any skill"          # the one row that belongs to no single skill

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
BACK_REFERENCE = re.compile(r"(?i)\b(?:the|that|this)\s+[*`]*AskUserQuestion[*`]*\s+call\b")
NEGATED = re.compile(r"(?i)\b(?:no|not|never|without|instead of)\b[^.;:\n]{0,40}AskUserQuestion"
                     r"|AskUserQuestion[*`]*\s+(?:is|are)\s+(?:unavailable|not available)")

# ("gate-sites", path) -> why the skill is still over its rows. Delete an entry when you fix the skill.
def table(text: str, heading: str) -> tuple[list[str], list[list[str]]]:
    """(header cells, body rows) of the first table under `## <heading>`."""
    m = re.search(r"(?ms)^## " + re.escape(heading) + r"[ \t]*\n(.*?)(?=^## |\Z)", text)
    if not m:
        raise AssertionError(f"lore/gates.md has no '## {heading}' section")
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in m.group(1).split("\n") if line.lstrip().startswith("|")]
    if len(rows) < 3 or not all(re.fullmatch(r":?-{3,}:?", c) for c in rows[1]):
        raise AssertionError(f"'## {heading}' holds no Markdown table")
    return rows[0], rows[2:]


def parse_classes(cell: str) -> tuple[frozenset[str], bool]:
    """('M, L (UI)') -> ({'M', 'L'}, True). `any` is every class. Raises ValueError on anything else."""
    ui = bool(re.search(r"\(UI\)\s*$", cell))
    names = [c.strip() for c in re.sub(r"\(UI\)\s*$", "", cell).split(",")]
    if names == ["any"]:
        return frozenset(CLASSES), ui
    if not names or any(n not in CLASSES for n in names) or len(set(names)) != len(names):
        raise ValueError(f"bad Classes cell {cell!r}")
    return frozenset(names), ui


def budget_rows() -> dict[str, tuple[int, int, int]]:
    header, rows = table(GATES.read_text(encoding="utf-8"), "Gate budget")
    if header != ["Class", "Before code", "Total", "UI adds"]:
        raise AssertionError(f"Gate budget columns are {header}")
    return {r[0]: (int(r[1]), int(r[2]), int(r[3])) for r in rows}


def gate_rows() -> list[tuple[str, str, str, frozenset[str], bool]]:
    """(skill, gate, object, classes, ui only) per row of "Gates by skill"."""
    header, rows = table(GATES.read_text(encoding="utf-8"), "Gates by skill")
    if header != ["Skill", "Gate", "Object", "Classes"]:
        raise AssertionError(f"Gates by skill columns are {header}")
    out = []
    for r in rows:
        if len(r) != 4:
            raise AssertionError(f"row with {len(r)} cells: {r}")
        classes, ui = parse_classes(r[3])
        out.append((r[0].strip("`/"), r[1], r[2], classes, ui))
    return out


def path_gates(rows, size: str) -> tuple[int, int, int]:
    """(before code, total, UI) gates on the longest /deliver path for one size class."""
    on_path = [r for r in rows if r[0] in BEFORE_CODE + AFTER_CODE and size in r[3]]
    before = sum(1 for r in on_path if r[0] in BEFORE_CODE and not r[4])
    total = sum(1 for r in on_path if not r[4])
    return before, total, sum(1 for r in on_path if r[4])


def gate_sites(text: str) -> list[int]:
    """Line numbers of the gate sites in a SKILL.md (see the module docstring)."""
    lines = text.split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)
    sites, fence = [], None
    for n, line in enumerate(lines[start:], start + 1):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and line.strip() == m.group(1):
                fence = None
            continue
        rest = NEGATED.sub("", BACK_REFERENCE.sub("", line))
        if "AskUserQuestion" in rest:
            sites.append(n)
    return sites


def over_budget() -> dict[tuple[str, str], str]:
    """("gate-sites", path) -> message, for every skill with more gate sites than rows."""
    allowed = Counter(r[0] for r in gate_rows())
    out = {}
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        sites = gate_sites(path.read_text(encoding="utf-8"))
        rel = path.relative_to(ROOT).as_posix()
        if len(sites) > allowed[path.parent.name]:
            out[("gate-sites", rel)] = (f"{rel}: {len(sites)} gate sites (lines {', '.join(map(str, sites))}), "
                                        f"lore/gates.md allows {allowed[path.parent.name]}")
    return out


class ParserTests(unittest.TestCase):
    def test_classes_cell(self) -> None:
        self.assertEqual(parse_classes("M, L (UI)"), (frozenset({"M", "L"}), True))
        self.assertEqual(parse_classes("any"), (frozenset(CLASSES), False))
        self.assertEqual(parse_classes("S, M, L"), (frozenset({"S", "M", "L"}), False))
        for bad in ("", "XL", "M, M", "any, L", "M L"):
            with self.assertRaises(ValueError, msg=bad):
                parse_classes(bad)

    def test_table(self) -> None:
        text = "## A\n\nx\n\n| P | Q |\n|---|---|\n| 1 | 2 |\n\n## B\n| R |\n|---|\n| 3 |\n"
        self.assertEqual(table(text, "A"), (["P", "Q"], [["1", "2"]]))
        self.assertEqual(table(text, "B"), (["R"], [["3"]]))
        with self.assertRaises(AssertionError):
            table(text, "C")

    def test_gate_sites(self) -> None:
        text = ("---\nallowed-tools: AskUserQuestion\n---\n"
                "1. Gate with **AskUserQuestion**: options ...\n"
                "**End your turn at the AskUserQuestion call.**\n"
                "Do **not** call AskUserQuestion in a dispatched run.\n"
                "```text\nAskUserQuestion\n```\n"
                "AskUserQuestion is unavailable in a subagent.\n"
                "Ask the wave's questions in one `AskUserQuestion`, never one per worker.\n")
        self.assertEqual(gate_sites(text), [4, 11])

    def test_path_sum(self) -> None:
        rows = [("deliver", "Scope", "s", frozenset({"L"}), False),
                ("spec", "Mockup", "m", frozenset({"M", "L"}), True),
                ("breakdown", "Plan", "p", frozenset({"M", "L"}), False),
                ("land", "Ship", "x", frozenset({"S", "M", "L"}), False),
                ("critique", "Post", "c", frozenset(CLASSES), False)]
        self.assertEqual([path_gates(rows, c) for c in CLASSES], [(0, 0, 0), (0, 1, 0), (1, 2, 1), (2, 3, 1)])


class GateBudgetTests(unittest.TestCase):
    def test_budget_table(self) -> None:
        self.assertEqual(budget_rows(), BUDGET)

    def test_every_row_names_a_skill_and_a_distinct_gate(self) -> None:
        rows = gate_rows()
        names = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
        for skill, gate, obj, _, _ in rows:
            with self.subTest(skill=skill, gate=gate):
                if skill != GENERIC:
                    self.assertIn(skill, names, f"lore/gates.md lists a skill that does not exist: {skill}")
                self.assertTrue(gate and obj, "a row needs a gate and an object")
        repeated = [k for k, n in Counter((r[0], r[1]) for r in rows).items() if n > 1]
        self.assertFalse(repeated, f"repeated rows: {repeated}")
        for skill in BEFORE_CODE + AFTER_CODE:
            self.assertIn(skill, {r[0] for r in rows}, f"/{skill} lost its row")

    def test_one_generic_row_names_the_stop_outside_the_budget(self) -> None:
        # W8: /perf, /make-skill and /tdd stop with a plain question, /build stops on a merge conflict,
        # /deliver asks for an empty request, /spec and /migrate have a clarify call; none had a row.
        rows = gate_rows()
        generic = [r for r in rows if r[0] == GENERIC]
        self.assertEqual(len(generic), 1, "exactly one generic row")
        _, gate, obj, classes, ui = generic[0]
        self.assertEqual((gate, classes, ui), ("Open question", frozenset(CLASSES), False))
        for needle in ("empty", "clarify", "blocker", "merge conflict", "outside the budget"):
            with self.subTest(needle=needle):
                self.assertIn(needle, obj)
        # it changes no path sum and no skill's site allowance
        self.assertEqual([path_gates(rows, c) for c in CLASSES],
                         [path_gates([r for r in rows if r[0] != GENERIC], c) for c in CLASSES])
        self.assertNotIn(GENERIC, {p.parent.name for p in SKILLS.glob("*/SKILL.md")})
        text = GATES.read_text(encoding="utf-8")
        self.assertIn("the open question (the `any skill` row below)", text.split("## Gate budget", 1)[1].split("\n## ", 1)[0])
        # every skill that says "Gates: none" and still stops says so in the same sentence
        for name, clause in (("perf", "what is slow"), ("make-skill", "describes the skill"), ("tdd", "does not define the behavior")):
            body = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            with self.subTest(skill=name):
                self.assertRegex(body, rf"(?m)^Gates: none\. Everything else runs without asking, except one plain question[^\n]*{clause}")

    def test_xs_is_one_source_file_plus_its_test_and_small_fixes_are_test_first(self) -> None:
        # A3: "1 file" classed a one-line fix plus its test as S. A4: XS said "do it" with no test.
        text = GATES.read_text(encoding="utf-8")
        triage = text.split("## Triage", 1)[1].split("\n## ", 1)[0]
        self.assertIn("- **XS:** one source file plus its test file, 30 changed lines or fewer in total", triage)
        self.assertNotIn("**XS:** 1 file", text)
        path = text.split("## The smallest sufficient path", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(path, r"XS and S are test-first when behaviour changes")
        self.assertRegex(path, r"write the regression test and see it fail before the fix")
        self.assertRegex(path, r"Only a change with no behaviour \(a typo, copy, a comment, a config value\) skips the test")
        deliver = (SKILLS / "deliver" / "SKILL.md").read_text(encoding="utf-8")
        xs = next(l for l in deliver.splitlines() if l.startswith("| XS |"))
        self.assertRegex(xs, r"test-first: the regression test is seen red before the fix")
        self.assertRegex(xs, r"no behaviour \(typo, copy, comment, config value\) skips the test")
        self.assertTrue(xs.rstrip().endswith("| none |"), "XS still has no stop")

    def test_a_skill_with_no_parent_hands_over_by_an_option_of_its_own_gate(self) -> None:
        # A11: a standalone /spec ended with "Next: /breakdown" and the user had to type it. The
        # hand-off is an option at an existing gate, so the budget does not move.
        text = GATES.read_text(encoding="utf-8")
        rule2 = next(l for l in text.splitlines() if l.startswith("2. **No consecutive approvals.**"))
        for needle in ("**Approve and plan the tasks**", "**Approve and build**", "never as a new gate",
                       "Under `/deliver` the run continues anyway"):
            with self.subTest(needle=needle):
                self.assertIn(needle, rule2)
        rows = {(r[0], r[1]): r[2] for r in gate_rows()}
        self.assertIn("approve and plan the tasks", rows[("spec", "Design brief")])
        self.assertIn("approve and build", rows[("breakdown", "Plan")])
        self.assertEqual(budget_rows(), BUDGET, "an option at an existing gate adds no gate")
        prog = (ROOT / "lore" / "progression.md").read_text(encoding="utf-8")
        self.assertIn("hands over by an option, not by a question", prog)
        questions = (ROOT / "lore" / "questions.md").read_text(encoding="utf-8")
        self.assertIn("**Approve and plan the tasks**, **Approve and build**", questions)
        self.assertIn("2 to 4 choices in all", questions)
        breakdown = (SKILLS / "breakdown" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(breakdown, r"With no parent skill, put \*\*Approve and build\*\* first")
        spec = (SKILLS / "spec" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(spec, r"With no parent skill the gate also offers to approve and plan the tasks[^\n]*`/breakdown` in the same turn")
        gates_ref = (SKILLS / "spec" / "references" / "gates.md").read_text(encoding="utf-8")
        self.assertIn("then plan the tasks (Recommended)", gates_ref)
        self.assertIn("keep at most 4 choices", gates_ref)

    def test_page_and_chat_gates_follow_one_rule(self) -> None:
        # W9: an artifact page was a chat gate in /spec and a page gate in /breakdown. A10: an M plan
        # after spec gates answered on the page sent the user back to the terminal. W13: rule 4 against rule 6.
        text = GATES.read_text(encoding="utf-8")
        rule7 = next(l for l in text.splitlines() if l.startswith("7. "))
        self.assertIn("an artifact page shows the object, and the question is asked in chat, in `/spec` and in `/breakdown` alike", rule7)
        self.assertIn("`/breakdown` serves the plan page at any plan size when the spec gates of the same feature were answered there", rule7)
        rule6 = next(l for l in text.splitlines() if l.startswith("6. "))
        self.assertIn("the ship summary is still printed before the first push", rule6)
        loop = (SKILLS / "breakdown" / "references" / "live-loop.md").read_text(encoding="utf-8")
        self.assertIn("at any plan size, when a companion session already ran for this feature", loop)
        self.assertIn("It does not carry the\ngate", loop)
        self.assertNotRegex(loop, r"(?m)^5\. Print `Plan ready[^\n]*and end the turn\.$", "artifact mode asks the chat question")
        breakdown = (SKILLS / "breakdown" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(breakdown, r"whenever this feature's spec gates were answered on its page")
        self.assertRegex(breakdown, r"\*\*Chat\*\* for every other plan, for `--static` and `--artifact`")
        land = (SKILLS / "land" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("**Ship it** (push the commit and open the PR;", land)
        self.assertIn("**Cancel** (push nothing; the commit from step 4 stays local)", land)
        self.assertNotIn("(commit, push and PR;", land)

    def test_stage_lines_and_the_run_record_belong_to_deliver(self) -> None:
        # A13: progression.md asked every skill for run-state calls that only /deliver pre-approves.
        prog = (ROOT / "lore" / "progression.md").read_text(encoding="utf-8")
        after = prog.split("## After a gate passes", 1)[1].split("\n## ", 1)[0]
        self.assertIn("The run record and the stage lines belong to a `/deliver` run", after)
        self.assertIn("A skill that runs with no parent records nothing and prints no stage line", after)
        for name in ("spec", "breakdown", "build", "check", "tdd", "critique", "land"):
            front = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
            with self.subTest(skill=name):
                self.assertNotIn("run-state", front, "only /deliver pre-approves run-state")
        self.assertIn("Bash(run-state *)", (SKILLS / "deliver" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1])
        loop = (SKILLS / "breakdown" / "references" / "live-loop.md").read_text(encoding="utf-8")
        self.assertIn("With no parent skill there is no run\nrecord and no status line", loop)

    def test_longest_manifest_path_fits_the_budget(self) -> None:
        rows, budget = gate_rows(), budget_rows()
        for size in CLASSES:
            before, total, ui = path_gates(rows, size)
            with self.subTest(size=size):
                self.assertLessEqual(before, budget[size][0], "too many gates before code")
                self.assertLessEqual(total, budget[size][1], "too many gates in total")
                self.assertLessEqual(ui, budget[size][2], "too many UI gates")

    def test_one_approval_per_object_on_the_manifest_path(self) -> None:
        rows = gate_rows()
        for size in CLASSES:
            objects = Counter(r[2].lower() for r in rows if r[0] in BEFORE_CODE + AFTER_CODE and size in r[3])
            with self.subTest(size=size):
                self.assertFalse([o for o, n in objects.items() if n > 1], "an object is approved twice")

    def test_no_skill_declares_more_gate_sites_than_its_rows(self) -> None:
        over = over_budget()
        self.assertFalse(over, "\n" + "\n".join(over.values())
                         + "\nName AskUserQuestion once per gate, or add the gate to lore/gates.md within the budget.")

    def test_the_site_count_is_not_vacuous_and_has_no_allow_list(self) -> None:
        # 5.1.0: replaces test_known_violations_are_still_real. With the allow-list gone, prove the
        # counter still sees the gates: the skills that must gate have a site, and a skill without a
        # row has none.
        allowed = Counter(r[0] for r in gate_rows())
        sites = {p.parent.name: len(gate_sites(p.read_text(encoding="utf-8"))) for p in sorted(SKILLS.glob("*/SKILL.md"))}
        self.assertEqual(sites["land"], 1, "the ship summary is the only gate site of /land")
        for name in ("breakdown", "jira", "confluence", "ci-pipeline"):
            with self.subTest(skill=name):
                self.assertGreaterEqual(sites[name], 1, "a skill with a write or approval gate names it")
        for name, n in sites.items():
            if not allowed[name]:
                with self.subTest(skill=name):
                    self.assertEqual(n, 0, "a skill with no row in lore/gates.md has no gate")
        self.assertGreaterEqual(sum(sites.values()), 15, "the counter found almost no gate site")
        self.assertNotIn("KNOWN_" + "VIOLATIONS", globals(), "no allow-list: fix the skill or the table")


if __name__ == "__main__":
    unittest.main()
