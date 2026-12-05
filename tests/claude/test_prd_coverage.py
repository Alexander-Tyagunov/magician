"""PRD → plan trace (magician 6.0.0, goal G3): the spec's requirement ids reach every task.

The spec file is the PRD (skills/spec/references/spec-format.md): requirements `R1…`, each `must` or
`should`, with EARS acceptance criteria `R1.1…`. A `magician.plan/2` plan cites them in
`steps[].covers` and records `spec_sha256`, a hash of the requirement lines only. These tests pin:
  * every rule of `plan-render check` for /2, one case per rule in fixtures/plans/v2-cases.json
    (exit 2 and the line that names the rule; a warning where the rule is advisory);
  * the normalisation of the hash, recomputed here from its written definition: a Status edit, an
    edit outside the Requirements section and a whitespace change keep it, a changed criterion
    does not, and the message names the ids that differ;
  * `plan-render all` writes `spec_sha256` when it is absent and `stamp` rewrites it;
  * a `/1` plan is untouched by all of it;
  * the worked M example of the spec format: at most 60 lines (45 for the example), criteria in an
    EARS pattern, and it is the spec the skill's plan example was hashed from;
  * the M-brief lint (`brief_problems`): the 60-line cap counted on a whole brief, one criterion per
    row of the approaches table, one path per Components line. It runs on the worked example and on
    a second, longer brief (fixtures/specs/m-brief-settings.md), so the cap is proven on a real
    brief and not only on a compressed example.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "plan-render"
FIX = ROOT / "tests" / "claude" / "fixtures" / "plans"
PLAN = FIX / "v2.json"
SPEC = FIX / "v2-spec.md"
GOLDEN_MD = FIX / "v2.md"
CASES = json.loads((FIX / "v2-cases.json").read_text(encoding="utf-8"))
V1 = FIX / "one-wave.json"
SPEC_FORMAT = ROOT / "skills" / "spec" / "references" / "spec-format.md"
SPEC_RUBRIC = ROOT / "skills" / "spec" / "references" / "rubric.md"
PLAN_SCHEMA = ROOT / "skills" / "breakdown" / "references" / "plan-schema.md"
PLAN_LEGACY = ROOT / "skills" / "breakdown" / "references" / "plan-format-legacy.md"
EXAMPLE_PLAN = ROOT / "skills" / "breakdown" / "references" / "plan-example.json"

# The five EARS patterns the spec format allows, as the format states them.
EARS = re.compile(r"^(?:(?:WHEN|WHILE|WHERE) \S.*? |IF \S.*? THEN )?THE SYSTEM SHALL \S")
ID_LINE = re.compile(r"^[ \t]*(?:[-*+][ \t]+)?((?:~~)?[ \t]*(R[1-9]\d*(?:\.[1-9]\d*)?)(?=[\s:(~]|$).*)$")


def run(*args: str, cwd: Path | str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                          cwd=str(cwd or ROOT), timeout=120)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def patched(case: dict) -> tuple[dict, str | None]:
    """The fixture plan and spec with one case's edits applied."""
    plan = load(PLAN)
    for op in case.get("patch", ()):
        *head, last = op["path"]
        node = plan
        for key in head:
            node = node[key]
        if op.get("delete"):
            del node[last]
        else:
            node[last] = op["set"]
    spec = SPEC.read_text(encoding="utf-8")
    for old, new in case.get("spec", ()):
        assert old in spec, f"the fixture spec lost {old!r}"
        spec = spec.replace(old, new)
    return plan, (None if case.get("spec_missing") else spec)


def write_case(tmp: str, plan: dict, spec: str | None) -> Path:
    path = Path(tmp) / "plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if spec is not None:
        (Path(tmp) / "v2-spec.md").write_text(spec, encoding="utf-8")
    return path


def check_case(name: str) -> subprocess.CompletedProcess:
    plan, spec = patched(CASES[name])
    with tempfile.TemporaryDirectory() as tmp:
        return run("check", str(write_case(tmp, plan, spec)), cwd=tmp)


def documented_hash(spec_text: str) -> str:
    """spec_sha256 as plan-schema.md defines it, written again here so the definition is pinned:
    the lines of the first `## Requirements` section that start with an id (after indentation and a
    list marker), each with the continuation lines right under it (no blank line between) joined on
    with one space, runs of whitespace collapsed to one space, sorted by id, joined with a newline."""
    lines, inside, open_item = [], False, False
    for raw in spec_text.split("\n"):
        if re.match(r"^##[ \t]+Requirements[ \t]*$", raw, re.I):
            inside = True
            continue
        if inside and re.match(r"^#{1,2}[ \t]", raw):
            break
        m = ID_LINE.match(raw) if inside else None
        if m:
            a, _, b = m.group(2)[1:].partition(".")
            lines.append([(int(a), int(b or 0)), " ".join(m.group(1).split())])
            open_item = True
        elif inside and open_item and raw.strip() and not raw.lstrip().startswith("#"):
            # a continuation line: text right under a requirement, with no blank line between
            lines[-1][1] += " " + " ".join(raw.split())
        else:
            open_item = False
    lines.sort(key=lambda p: p[0])
    return hashlib.sha256("\n".join(n for _, n in lines).encode("utf-8")).hexdigest()


def fenced(text: str, after: str) -> str:
    """The body of the first ```markdown fence after the heading `after`."""
    return text.split(after, 1)[1].split("```markdown\n", 1)[1].split("\n```", 1)[0]


BRIEF_MAX_LINES = 60
BRIEF_SECTIONS = ("## Goals and non-goals", "## Approaches", "## Architecture", "## Requirements", "## Components",
                  "## Assumptions", "## Risks and open questions")
REAL_BRIEF = ROOT / "tests" / "claude" / "fixtures" / "specs" / "m-brief-settings.md"


def brief_section(text: str, heading: str) -> list[str]:
    """The non-blank lines under `heading`, up to the next `## ` heading."""
    if heading + "\n" not in text:
        return []
    body = text.split(heading + "\n", 1)[1]
    return [line for line in re.split(r"(?m)^## ", body, maxsplit=1)[0].split("\n") if line.strip()]


def brief_problems(text: str) -> list[str]:
    """What is wrong with an M Design brief, by the rules of spec-format.md. An empty list is a pass.

    The line count is honest only when a line holds one fact, so the lint also refuses the two ways
    to hide lines: two criteria in one row of the approaches table, and two paths on one Components line."""
    out = []
    lines = text.rstrip("\n").split("\n")
    if len(lines) > BRIEF_MAX_LINES:
        out.append(f"lines: {len(lines)} > {BRIEF_MAX_LINES}")
    for heading in BRIEF_SECTIONS:
        if not brief_section(text, heading):
            out.append(f"section: {heading} is missing or empty")
    rows = [l for l in brief_section(text, "## Approaches") if l.startswith("|")]
    body = [r for r in rows[2:]]
    if not 3 <= len(body) <= 7:
        out.append(f"approaches: {len(body)} criterion rows, need 3 to 7")
    for row in body:
        label = row.strip().strip("|").split("|")[0].strip()
        if "," in label or " and " in label or "/" in label:
            out.append(f"approaches: the row {label!r} joins two criteria")
    header = rows[0].strip().strip("|").split("|") if rows else []
    if not 3 <= len(header) <= 4:
        out.append(f"approaches: {max(len(header) - 1, 0)} approaches, need 2 or 3")
    if rows and "(recommended)" not in header[1].lower():
        out.append("approaches: the recommended approach is not the first column")
    for line in brief_section(text, "## Components"):
        if len(re.findall(r"`[^`]+`\s*\((?:new|changed)\)", line)) > 1 or ";" in line:
            out.append(f"components: more than one path on a line: {line.strip()[:60]}")
    reqs = re.findall(r"(?m)^- (R\d+) \((must|should)\)", text)
    if not reqs:
        out.append("requirements: no `- R1 (must) …` line")
    for rid, prio in reqs:
        if prio == "must" and not re.search(rf"(?m)^\s+- {rid}\.\d+ ", text):
            out.append(f"requirements: {rid} is a must with no criterion")
    if "- Open questions: none" not in text:
        out.append("risks: `- Open questions: none` is missing")
    return out


class CheckRules(unittest.TestCase):
    """One test per rule the task names, then every case of the fixture file."""

    def assert_case(self, name: str) -> None:
        case = CASES[name]
        p = check_case(name)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, case["exit"], out)
        for needle in case["expect"]:
            self.assertIn(needle, out)
        if case["exit"] == 2:
            self.assertIn(case["expect"][0], p.stdout, "a violation is one stdout line")
            self.assertRegex(p.stderr, r"plan-render: \d+ violation\(s\)")
        elif case["expect"]:
            self.assertIn(case["expect"][0], p.stderr, "a warning goes to stderr")
            self.assertTrue(p.stdout.startswith("ok: "), p.stdout)
        else:
            self.assertEqual(p.stderr, "", "a consistent plan must not warn")

    def test_the_fixture_plan_is_valid_and_quiet(self) -> None:
        p = run("check", str(PLAN))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        self.assertIn("is a valid magician.plan/2 plan (v1, 4 steps, 2 waves)", p.stdout)

    def test_a_must_requirement_no_step_covers_fails(self) -> None:
        self.assert_case("must_requirement_uncovered")

    def test_a_change_step_that_covers_nothing_fails(self) -> None:
        self.assert_case("change_step_covers_nothing")
        self.assert_case("change_step_without_covers_field")

    def test_a_covers_id_the_spec_does_not_have_fails(self) -> None:
        self.assert_case("covers_unknown_id")
        self.assert_case("covers_unknown_criterion")
        self.assert_case("covers_removed_requirement")

    def test_a_changed_requirement_fails_and_names_the_ids(self) -> None:
        self.assert_case("spec_requirement_changed")
        p = check_case("spec_requirement_changed")
        line = next(l for l in p.stdout.splitlines() if l.startswith("spec: "))
        self.assertRegex(line, r"changed R2\.1 — ")
        self.assertNotIn("R1", line, "only the ids that differ are named")
        self.assertNotIn("500 rows", p.stdout + p.stderr, "spec text never reaches a message")
        self.assert_case("spec_requirement_added_and_removed")
        self.assert_case("spec_hash_without_line_digests")

    def test_an_uncovered_should_requirement_is_a_warning(self) -> None:
        self.assert_case("should_requirement_uncovered_warns")

    def test_a_missing_spec_file_skips_the_hash_with_a_warning(self) -> None:
        self.assert_case("spec_file_missing_warns")
        # the rules that need no spec still hold when the plan travels without it
        plan, _ = patched(CASES["change_step_covers_nothing"])
        with tempfile.TemporaryDirectory() as tmp:
            p = run("check", str(write_case(tmp, plan, None)), cwd=tmp)
        self.assertEqual(p.returncode, 2)
        self.assertIn("step T2: a change step must cover at least one requirement", p.stdout)

    def test_every_case_in_the_fixture_file(self) -> None:
        self.assertGreaterEqual(len(CASES), 20)
        for name in CASES:
            with self.subTest(case=name):
                self.assert_case(name)

    def test_md_html_and_workflow_refuse_a_plan_the_trace_refuses(self) -> None:
        plan, spec = patched(CASES["must_requirement_uncovered"])
        for sub in ("md", "html", "workflow", "all"):
            with self.subTest(sub=sub), tempfile.TemporaryDirectory() as tmp:
                path = write_case(tmp, plan, spec)
                p = run(sub, str(path), cwd=tmp)
                self.assertEqual(p.returncode, 2, p.stdout[:300] + p.stderr)
                self.assertIn("coverage: must requirement R2", p.stdout)
                self.assertEqual(sorted(x.name for x in Path(tmp).iterdir()), ["plan.json", "v2-spec.md"])


class HashNormalisation(unittest.TestCase):
    def test_the_stored_hash_is_the_documented_one(self) -> None:
        self.assertEqual(load(PLAN)["spec_sha256"], documented_hash(SPEC.read_text(encoding="utf-8")))

    def test_a_status_edit_does_not_change_the_hash(self) -> None:
        _, spec = patched(CASES["status_edit_keeps_the_hash"])
        self.assertNotEqual(spec, SPEC.read_text(encoding="utf-8"))
        self.assertEqual(documented_hash(spec), load(PLAN)["spec_sha256"])
        p = check_case("status_edit_keeps_the_hash")
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)

    def test_whitespace_and_the_list_marker_do_not_change_the_hash(self) -> None:
        p = check_case("whitespace_and_list_marker_keep_the_hash")
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)

    def test_a_changed_criterion_changes_the_hash(self) -> None:
        _, spec = patched(CASES["spec_requirement_changed"])
        self.assertNotEqual(documented_hash(spec), load(PLAN)["spec_sha256"])
        self.assertEqual(check_case("spec_requirement_changed").returncode, 2)

    def test_a_continuation_line_under_a_requirement_changes_the_hash(self) -> None:
        """K7: a requirement wrapped onto a second line is hashed with that line, so adding, changing
        or removing the continuation makes `check` report the spec as changed, and names the id."""
        spec = SPEC.read_text(encoding="utf-8")
        first = next(l for l in spec.split("## Requirements\n", 1)[1].splitlines() if l.startswith("- R1 (must)"))
        for extra in ("  and the export also holds every customer's home address",
                      "and the export also holds every customer's home address"):       # indented or lazy
            with self.subTest(extra=extra):
                wrapped = spec.replace(first + "\n", first + "\n" + extra + "\n", 1)
                self.assertNotEqual(wrapped, spec)
                self.assertNotEqual(documented_hash(wrapped), load(PLAN)["spec_sha256"])
                with tempfile.TemporaryDirectory() as tmp:
                    path = write_case(tmp, load(PLAN), wrapped)
                    p = run("check", str(path), cwd=tmp)
                    self.assertEqual(p.returncode, 2, p.stdout)
                    self.assertIn("R1", p.stdout)
                    self.assertEqual(run("stamp", str(path), cwd=tmp).returncode, 0)
                    self.assertEqual(load(path)["spec_sha256"], documented_hash(wrapped))
                    self.assertEqual(run("check", str(path), cwd=tmp).returncode, 0, "stamped with the wrapped line")
                    changed = wrapped.replace("home address", "work address")
                    (Path(tmp) / "v2-spec.md").write_text(changed, encoding="utf-8")
                    self.assertEqual(run("check", str(path), cwd=tmp).returncode, 2, "an edit to the continuation counts")
        # a line after a blank line is not part of the requirement, and neither is a heading
        apart = spec.replace(first + "\n", first + "\n\nA note for readers, not a requirement.\n", 1)
        self.assertEqual(documented_hash(apart), documented_hash(spec))

    def test_the_v1_goldens_are_byte_identical(self) -> None:
        """K7 changes the /2 spec hash only: every magician.plan/1 fixture still renders to its golden bytes."""
        seen = 0
        for src in sorted(FIX.glob("*.json")):
            plan = load(src)
            golden = src.with_suffix(".md")
            if not isinstance(plan, dict) or plan.get("schema") != "magician.plan/1" or not golden.is_file():
                continue
            p = run("md", str(src))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout.encode("utf-8"), golden.read_bytes(), src.name)
            flow = src.with_suffix(".workflow.js")
            if flow.is_file():
                w = run("workflow", str(src))
                self.assertEqual(w.stdout.encode("utf-8"), flow.read_bytes(), flow.name)
            seen += 1
        self.assertGreaterEqual(seen, 1)
        self.assertEqual(load(PLAN)["spec_sha256"], documented_hash(SPEC.read_text(encoding="utf-8")),
                         "the /2 fixture has no wrapped requirement, so its stored hash is unchanged")

    def test_ids_sort_by_number_so_line_order_does_not_matter(self) -> None:
        spec = SPEC.read_text(encoding="utf-8")
        block = spec.split("## Requirements\n", 1)[1].split("\n\n", 1)[0]
        r1 = block[:block.index("- R2 (must)")]
        moved = spec.replace(block, block[len(r1):] + "\n" + r1.rstrip("\n"))
        self.assertNotEqual(moved, spec)
        self.assertEqual(documented_hash(moved), load(PLAN)["spec_sha256"])
        with tempfile.TemporaryDirectory() as tmp:
            p = run("check", str(write_case(tmp, load(PLAN), moved)), cwd=tmp)
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)

    def test_the_schema_reference_states_the_normalisation(self) -> None:
        text = PLAN_SCHEMA.read_text(encoding="utf-8")
        section = text.split("## Requirement trace", 1)[1].split("\n## ", 1)[0]
        for needle in ("`## Requirements`", "start with an id", "one space", "sorted by id", "joined with one newline",
                       "Status", "spec_lines"):
            with self.subTest(needle=needle):
                self.assertIn(needle, section)


class Stamping(unittest.TestCase):
    def unstamped(self, tmp: str) -> Path:
        plan = load(PLAN)
        del plan["spec_sha256"], plan["spec_lines"]
        return write_case(tmp, plan, SPEC.read_text(encoding="utf-8"))

    def test_all_writes_the_hash_when_it_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.unstamped(tmp)
            p = run("all", str(path), cwd=tmp)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("wrote spec_sha256", p.stderr)
            after = load(path)
            self.assertEqual(after["spec_sha256"], load(PLAN)["spec_sha256"])
            self.assertEqual(after["spec_lines"], load(PLAN)["spec_lines"])
            self.assertEqual(list(after)[list(after).index("spec") + 1], "spec_sha256", "the hash sits next to spec")
            without = {k: v for k, v in after.items() if k not in ("spec_sha256", "spec_lines")}
            before = load(PLAN)
            del before["spec_sha256"], before["spec_lines"]
            self.assertEqual(without, before, "nothing else in plan.json moved")
            self.assertEqual((Path(tmp) / "history" / "plan.v1.json").read_bytes(), path.read_bytes())
            self.assertIn(f"sha256:{hashlib.sha256(json.dumps(after, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()}",
                          (Path(tmp) / "plan.md").read_text(encoding="utf-8"))
            again = run("all", str(path), cwd=tmp)
            self.assertEqual((again.returncode, again.stderr), (0, ""), again.stdout)

    def test_all_never_replaces_a_hash_that_is_there(self) -> None:
        plan, spec = patched(CASES["spec_requirement_changed"])
        with tempfile.TemporaryDirectory() as tmp:
            path = write_case(tmp, plan, spec)
            before = path.read_bytes()
            self.assertEqual(run("all", str(path), cwd=tmp).returncode, 2)
            self.assertEqual(path.read_bytes(), before)

    def test_all_writes_nothing_when_another_rule_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.unstamped(tmp)
            plan = load(path)
            plan["steps"][0]["covers"] = ["R9"]
            path.write_text(json.dumps(plan), encoding="utf-8")
            before = path.read_bytes()
            self.assertEqual(run("all", str(path), cwd=tmp).returncode, 2)
            self.assertEqual(path.read_bytes(), before)

    def test_stamp_rewrites_the_hash_after_the_spec_changed(self) -> None:
        plan, spec = patched(CASES["spec_requirement_changed"])
        with tempfile.TemporaryDirectory() as tmp:
            path = write_case(tmp, plan, spec)
            p = run("stamp", str(path), cwd=tmp)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(load(path)["spec_sha256"], documented_hash(spec))
            self.assertNotEqual(load(path)["spec_lines"]["R2.1"], plan["spec_lines"]["R2.1"])
            self.assertEqual(load(path)["spec_lines"]["R1"], plan["spec_lines"]["R1"])
            q = run("check", str(path), cwd=tmp)
            self.assertEqual((q.returncode, q.stderr), (0, ""), q.stdout)

    def test_stamp_keeps_the_files_own_formatting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self.unstamped(tmp)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(run("stamp", str(path), cwd=tmp).returncode, 0)
            new = path.read_text(encoding="utf-8")
            added = [l for l in new.splitlines() if l not in text.splitlines()]
            self.assertEqual(len(added), 2, added)
            self.assertTrue(added[0].startswith(' "spec_sha256": "') and added[1].startswith(' "spec_lines": {'), added)

    def test_stamp_refuses_a_v1_plan_and_a_missing_spec(self) -> None:
        p = run("stamp", str(V1))
        self.assertEqual(p.returncode, 2)
        self.assertIn("stamp needs a magician.plan/2 plan", p.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_case(tmp, load(PLAN), None)
            before = path.read_bytes()
            p = run("stamp", str(path), cwd=tmp)
            self.assertEqual(p.returncode, 2)
            self.assertIn("nothing written", p.stderr)
            self.assertEqual(path.read_bytes(), before)

    def test_the_spec_is_found_from_the_project_root_above_the_plan_folder(self) -> None:
        plan = load(PLAN)
        plan["spec"] = ".workspace/shared/specs/2026-12-01-csv-stream.md"
        with tempfile.TemporaryDirectory() as tmp:
            specs = Path(tmp) / ".workspace" / "shared" / "specs"
            folder = Path(tmp) / ".workspace" / "shared" / "plans" / "2026-12-01-csv-stream"
            specs.mkdir(parents=True)
            folder.mkdir(parents=True)
            (specs / "2026-12-01-csv-stream.md").write_text(SPEC.read_text(encoding="utf-8"), encoding="utf-8")
            (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            for cwd in (tmp, str(folder), str(ROOT)):
                with self.subTest(cwd=cwd):
                    p = run("check", str(folder / "plan.json"), cwd=cwd)
                    self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)


class Rendering(unittest.TestCase):
    def test_plan_md_matches_the_golden_file(self) -> None:
        p = run("md", str(PLAN))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, GOLDEN_MD.read_text(encoding="utf-8"))

    def test_each_task_shows_its_covers_line_after_the_parallel_line(self) -> None:
        md = GOLDEN_MD.read_text(encoding="utf-8")
        self.assertIn("### Task 1: CSV row formatter (T1)\nParallel: YES\nCovers: R1.1, R1.2\n", md)
        self.assertIn("\nParallel: NO (depends on Task 1, Task 2)\nCovers: R1, R2.1, R3.1\n", md)
        self.assertIn("\nCovers: —\n", md, "a verify step that covers nothing says so")
        self.assertEqual(md.count("\nCovers: "), 4)

    def test_plan_md_ends_with_the_coverage_table_and_the_v2_trailer(self) -> None:
        md = GOLDEN_MD.read_text(encoding="utf-8")
        table = md.split("## Requirement coverage\n", 1)[1]
        for row in ("| Requirement | Tasks | Criteria cited |", "| R1 | T1, T3 | R1.1: T1; R1.2: T1 |",
                    "| R2 | T2, T3 | R2.1: T3 |", "| R3 | T3 | R3.1: T3 |",
                    "| R5 | not planned: no user asked for Excel yet; revisit after the export ships | — |"):
            with self.subTest(row=row):
                self.assertIn(row + "\n", table)
        self.assertRegex(md, r"\n<!-- magician\.plan/2 v1 sha256:[0-9a-f]{64} -->\n\Z")
        self.assertNotIn("R4", table, "a removed requirement has no row")

    def test_a_deferred_step_is_marked_in_the_table(self) -> None:
        plan, spec = patched(CASES["must_covered_only_by_a_deferred_step_warns"])
        with tempfile.TemporaryDirectory() as tmp:
            p = run("md", str(write_case(tmp, plan, spec)), cwd=tmp)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("| R2 | T2 (deferred) | — |", p.stdout)

    def test_the_page_carries_the_coverage_table_and_shows_it_at_step_0(self) -> None:
        p = run("html", str(PLAN), "--transport", "static")
        self.assertEqual(p.returncode, 0, p.stderr)
        html = p.stdout
        self.assertEqual(html.count('data-chart="requirement_coverage"'), 1)
        self.assertIn('<caption class="label">Requirement coverage</caption>', html)
        self.assertIn('<tr><th scope="row">R1</th><td>T1, T3</td><td>R1.1: T1; R1.2: T1</td></tr>', html)
        self.assertIn("h+=block('',chart('requirement_coverage'));", html)
        self.assertNotIn("@@COVERAGE_JS@@", html)
        self.assertIn("<h2>Requirement coverage</h2>", html, "the plan document dialog has the table too")

    def test_the_workflow_prompt_names_the_ids_and_the_spec(self) -> None:
        p = run("workflow", str(PLAN))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("This task covers R1.1, R1.2 of the spec v2-spec.md.", p.stdout)
        self.assertIn("Covers: R1, R2.1, R3.1", p.stdout)
        self.assertIn("(magician.plan/2 v1, sha256:", p.stdout)
        self.assertEqual(p.stdout.count("This task covers "), 3, "the verify step covers nothing and gets no line")


class SchemaOneIsUntouched(unittest.TestCase):
    def test_a_v1_plan_with_covers_and_a_hash_is_not_trace_checked(self) -> None:
        plan = load(V1)
        plan["steps"][0]["covers"] = ["R99"]
        plan["spec_sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            p = run("check", str(path), cwd=tmp)
            self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
            self.assertIn("is a valid magician.plan/1 plan", p.stdout)
            md = run("md", str(path), cwd=tmp).stdout
        self.assertNotIn("Covers:", md)
        self.assertNotIn("Requirement coverage", md)
        self.assertRegex(md, r"\n<!-- magician\.plan/1 v1 sha256:[0-9a-f]{64} -->\n\Z")

    def test_a_v1_page_has_no_coverage_hook(self) -> None:
        html = run("html", str(V1), "--transport", "static").stdout
        self.assertNotIn("requirement_coverage", html)
        self.assertNotIn("COVERAGE_JS", html)

    def test_all_leaves_a_v1_plan_file_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_bytes(V1.read_bytes())
            self.assertEqual(run("all", str(path), cwd=tmp).returncode, 0)
            self.assertEqual(path.read_bytes(), V1.read_bytes())

    def test_an_unknown_schema_names_both_accepted_ones(self) -> None:
        plan = load(V1)
        plan["schema"] = "magician.plan/3"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            p = run("check", str(path))
        self.assertEqual(p.returncode, 2)
        self.assertIn("schema: expected 'magician.plan/1' or 'magician.plan/2', got 'magician.plan/3'", p.stdout)


class SpecFormatExamples(unittest.TestCase):
    """The reference Claude reads when it writes a spec: its own examples obey its rules."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = SPEC_FORMAT.read_text(encoding="utf-8")
        cls.example = fenced(cls.text, "### Example")
        cls.m_template = fenced(cls.text, "## M: the Design brief")
        cls.l_template = fenced(cls.text, "## L: the Spec")

    def test_the_m_example_fits_the_brief_and_the_example_budget(self) -> None:
        lines = self.example.split("\n")
        self.assertLessEqual(len(lines), 60, "an M brief is at most 60 lines")
        # W11 (final flow critic F11): the example reached 40 lines by joining two criteria in one table
        # row and two files on one Components line. It is now written one fact per line, and the lint
        # below holds it to that, so the compact bound moved from 40 to 45.
        self.assertLessEqual(len(lines), 45, "the reference keeps its example compact")
        self.assertLessEqual(len(self.m_template.split("\n")), 60)
        self.assertIn("at most 60 lines", self.text)
        self.assertIn(f"A complete brief of {len(lines)} lines", self.text, "the reference states its example's real length")

    def test_the_brief_lint_passes_the_example_and_a_real_brief(self) -> None:
        self.assertEqual(brief_problems(self.example), [])
        real = REAL_BRIEF.read_text(encoding="utf-8")
        self.assertEqual(brief_problems(real), [], "a realistic M brief fits the 60-line cap with one fact per line")
        # the real brief is not a toy: three approaches, a user-facing section, five requirements
        self.assertGreaterEqual(len(real.rstrip("\n").split("\n")), 50)
        self.assertIn("## Users and stories\n", real)
        self.assertGreaterEqual(len(re.findall(r"(?m)^- R\d+ \((?:must|should)\)", real)), 5)
        for line in re.findall(r"(?m)^\s*- R\d+\.\d+ (.*)$", real):
            self.assertRegex(line, EARS)

    def test_the_brief_lint_refuses_the_ways_a_brief_hides_its_length(self) -> None:
        real = REAL_BRIEF.read_text(encoding="utf-8")
        long = real.replace("## Assumptions\n", "## Assumptions\n- a\n- b\n", 1)
        self.assertEqual(len(long.rstrip("\n").split("\n")), 61)
        self.assertEqual(brief_problems(long), ["lines: 61 > 60"])
        joined = self.example.replace("| Rows supported | any | about 10,000 |\n", "", 1).replace(
            "| Effort | about 1 day, 3 files |", "| Rows supported, effort | any, about 1 day |", 1)
        self.assertNotEqual(joined, self.example)
        problems = brief_problems(joined)
        self.assertTrue(any("joins two criteria" in p for p in problems), problems)
        self.assertTrue(any("criterion rows" in p for p in problems), problems)
        packed = self.example.replace("report rows to CSV lines\n- `src/app", "report rows to CSV lines; `src/app", 1)
        self.assertNotEqual(packed, self.example)
        self.assertTrue(any("more than one path" in p for p in brief_problems(packed)))
        self.assertTrue(any("is missing or empty" in p for p in brief_problems(self.example.replace("## Assumptions\n", "", 1))))

    def test_the_reference_states_the_one_fact_per_line_rule_and_the_criteria_count(self) -> None:
        self.assertIn("one criterion per table row, one path per Components line", self.text)
        self.assertIn("Count the lines of the file (`wc -l`)", self.text)
        self.assertIn("three to seven rows, one criterion each", self.text)
        companion = (ROOT / "skills" / "spec" / "references" / "visual-companion.md").read_text(encoding="utf-8")
        self.assertIn("Three to seven criteria", companion)
        self.assertNotIn("Five to seven criteria", companion)
        self.assertIn("count them with `wc -l`", SPEC_RUBRIC.read_text(encoding="utf-8"))

    def test_every_criterion_in_the_reference_is_ears(self) -> None:
        seen = 0
        for body in re.findall(r"```markdown\n(.*?)\n```", self.text, flags=re.S) + [SPEC.read_text(encoding="utf-8")]:
            for line in body.split("\n"):
                m = re.match(r"^\s*- (R\d+\.\d+) (.*)$", line)
                if m:
                    seen += 1
                    with self.subTest(criterion=m.group(1), line=line.strip()[:60]):
                        self.assertRegex(m.group(2), EARS)
        self.assertGreaterEqual(seen, 12)

    def test_the_m_example_shows_all_five_patterns_and_a_mockup_citation(self) -> None:
        crit = [m.group(1) for m in re.finditer(r"(?m)^\s*- R\d+\.\d+ (.*)$", self.example)]
        for start in ("THE SYSTEM SHALL ", "WHEN ", "WHILE ", "WHERE ", "IF "):
            with self.subTest(pattern=start.strip()):
                self.assertTrue(any(c.startswith(start) for c in crit), crit)
        self.assertTrue(any(re.search(r"\(mockup: [\w-]+\)\.?$", c) for c in crit))
        for row in ("| Ubiquitous |", "| Event |", "| State |", "| Unwanted |", "| Optional |"):
            self.assertIn(row, self.text)

    def test_the_m_example_has_the_required_sections_of_a_brief(self) -> None:
        for needle in ("**Goal:** ", "**Size:** M · **Status:** ", "**Problem:** ", "## Goals and non-goals\n",
                       "- Non-goal: ", "- Do not change: ", "## Approaches\n", "(recommended)", "## Architecture\n",
                       "## Requirements\n", "## Components\n", "## Assumptions\n", "## Risks and open questions\n",
                       "- Open questions: none"):
            for name, body in (("example", self.example), ("template", self.m_template)):
                with self.subTest(part=name, needle=needle.strip()):
                    self.assertIn(needle, body)
        for needle in ("## Problem and evidence\n", "## Users and stories\n", "## Error Handling\n", "## Testing Strategy\n",
                       "## Rollout\n", "## Success metric\n", "- Do not change"):
            with self.subTest(part="L template", needle=needle.strip()):
                self.assertIn(needle, self.l_template)

    def test_every_requirement_in_the_examples_has_a_priority_and_every_must_a_criterion(self) -> None:
        for name, body in (("example", self.example), ("fixture", SPEC.read_text(encoding="utf-8"))):
            reqs = re.findall(r"(?m)^- (R\d+) (\(must\)|\(should\))? ?", body)
            self.assertGreaterEqual(len(reqs), 3, name)
            for rid, prio in reqs:
                with self.subTest(part=name, requirement=rid):
                    self.assertIn(prio, ("(must)", "(should)"))
                    if prio == "(must)":
                        self.assertRegex(body, rf"(?m)^\s+- {rid}\.\d+ ")

    def test_the_size_table_gives_xs_and_s_no_spec_and_m_no_new_gate(self) -> None:
        self.assertIn("- **XS and S** write no spec.", self.text)
        self.assertIn("It is the same single approval as before. The extra sections add no gate and no question.", self.text)
        self.assertIn("there is no second document", self.text)

    def test_ids_are_stable_and_removed_requirements_are_struck(self) -> None:
        self.assertIn("**Ids are stable once the spec is approved.**", self.text)
        self.assertIn("~~R3 (should) <text>~~ removed YYYY-MM-DD: <reason>", self.text)
        self.assertIn("Never renumber", self.text)
        skill = (ROOT / "skills" / "spec" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Requirement ids are stable once approved", skill)
        self.assertIn("struck through, never renumbered", skill)

    def test_the_rubric_grades_the_prd(self) -> None:
        rubric = SPEC_RUBRIC.read_text(encoding="utf-8")
        claims = {int(m.group(1)): m.group(2) for m in re.finditer(r"(?m)^(\d+)\. (.*)$", rubric)}
        self.assertEqual(sorted(claims), list(range(1, 11)), "a rubric holds at most ten claims")
        self.assertIn("at most 60 lines", claims[1])
        self.assertRegex(claims[2], r"`- R1 \(must\) …` or `- R2 \(should\) …`")
        self.assertIn("struck through, not deleted", claims[2])
        self.assertIn("Every `must` requirement has at least one acceptance criterion", claims[3])
        self.assertIn("a test or a manual check can prove", claims[3])
        self.assertIn("EARS", claims[3])
        banned = re.findall(r'"([a-z-]+)"', claims[4].split("Write ", 1)[0])
        self.assertEqual(banned, ["fast", "user-friendly", "robust", "easy", "scalable", "secure"])
        self.assertIn("a number with a unit or an observable result", claims[4])
        self.assertIn("at least one non-goal", claims[8])
        self.assertIn("measurable", claims[8])
        self.assertRegex(claims[9], r"\*\*Assumptions\*\* lists every product default")
        self.assertIn("`Open questions: none`", claims[9])
        # the example passes the vague-word claim it teaches
        for word in banned:
            for line in re.findall(r"(?m)^\s*- R\d+\.\d+ .*$", self.example):
                self.assertNotRegex(line, rf"\b{word}\b")

    def test_the_plan_example_was_planned_from_the_m_example(self) -> None:
        plan = load(EXAMPLE_PLAN)
        self.assertEqual(plan["schema"], "magician.plan/2")
        self.assertEqual(plan["spec_sha256"], documented_hash(self.example))
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / plan["spec"]
            spec.parent.mkdir(parents=True)
            spec.write_text(self.example + "\n", encoding="utf-8")
            folder = Path(tmp) / ".workspace" / "shared" / "plans" / "2026-11-01-csv-export"
            folder.mkdir(parents=True)
            (folder / "plan.json").write_bytes(EXAMPLE_PLAN.read_bytes())
            p = run("check", str(folder / "plan.json"), cwd=tmp)
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)

    def test_the_legacy_plan_format_has_the_covers_line_and_a_self_check(self) -> None:
        legacy = PLAN_LEGACY.read_text(encoding="utf-8")
        self.assertIn("Parallel: YES | NO (depends on Task M)\nCovers: R1, R2.1\n", legacy)
        check = legacy.split("## Coverage self-check", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.findall(r"(?m)^(\d)\. ", check), ["1", "2", "3"])
        self.assertIn("## Requirement coverage", legacy)


if __name__ == "__main__":
    unittest.main()
