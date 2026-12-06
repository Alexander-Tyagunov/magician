"""Static contract for the `evals/` behavioral suite (the `claude plugin eval --trust-plugin` gate).

Running the eval suite spends API budget and needs the network, so this gate does the part that
can and must run offline every time: it proves the suite is *well-formed and honest* before anyone
pays to run it. A grader that names a skill or agent the plugin does not ship is a silent false
pass — it can never fire — so this cross-checks every asserted skill/agent/tool against what the
plugin actually registers. The key sets below are the strict schema of `claude plugin eval`
(schema_version 1.1, Claude Code 2.1.3xx): an unknown key makes the runner refuse the case.

It also unit-tests the two offline helpers: `evals/flip.py` (the flip-aware gate behind
`scripts/gate.sh --evals`) and `evals/lens-ab/summarize.py` (the lens-model A/B summary), both
on fixture JSON, and dry-runs `evals/lens-ab/run.sh`.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))  # importable as tests.claude.test_evals
from _frontmatter import read_frontmatter


ROOT = Path(__file__).resolve().parents[2]
EVALS = ROOT / "evals"
SKILLS = ROOT / "skills"
AGENTS = ROOT / "agents"

# prompt.md frontmatter keys the runner accepts (top-level and execution keys).
PROMPT_KEYS = {"schema_version", "name", "description", "tags", "plugins", "runs", "expected_outcome",
               "model", "max_turns", "timeout_seconds", "allowed_tools", "disallowed_tools",
               "artifact_publish", "growthbook_overrides", "append_system_prompt", "env"}
# Keys every magician case sets, so a reader knows what it proves and what a pass looks like.
REQUIRED_PROMPT_KEYS = {"name", "description", "tags", "runs", "max_turns", "allowed_tools", "expected_outcome"}
CASE_YAML_KEYS = {"schema_version", "name", "description", "tags", "plugins", "runs", "expected_outcome",
                  "context", "execution", "graders"}
CONTEXT_KEYS = {"scaffold_script", "history_file", "add_dirs"}

# Grader types the runner supports: the fields each one requires, and every field it accepts.
GRADER_REQUIRED_FIELDS = {
    "regex": {"pattern"},
    "tool_used": {"tool"},
    "tool_order": {"before", "after"},
    "file_exists": {"path"},
    "llm": {"criteria"},       # in graders/*.md the rubric is the body
    "baseline": {"baseline_file", "criteria"},
}
_COMMON = {"type", "name", "weight", "arm"}
GRADER_ALLOWED_FIELDS = {
    "regex": _COMMON | {"target", "pattern", "flags", "match"},
    "tool_used": _COMMON | {"tool", "input_match", "min", "max"},
    "tool_order": _COMMON | {"before", "after"},
    "file_exists": _COMMON | {"path", "exists"},
    "llm": _COMMON | {"criteria", "focus"},
    "baseline": _COMMON | {"baseline_file", "criteria"},
}
BODY_FIELD = {"llm": "criteria", "baseline": "criteria", "regex": "pattern"}

# Tools an eval case may grant or a grader may assert. `Agent` is the subagent tool (`Task` is its
# older name); Monitor and the worktree tools are never available inside an eval run.
KNOWN_TOOLS = {
    "Read", "Write", "Edit", "NotebookEdit", "NotebookRead", "Bash", "Grep", "Glob",
    "Task", "Agent", "WebFetch", "WebSearch", "AskUserQuestion", "Skill", "Monitor", "Workflow",
    "TodoWrite",
}
WRITE_TOOLS = {"Write", "Edit", "Bash", "NotebookEdit"}

# Options of `claude plugin eval` (from `claude plugin eval --help`, 2.1.3xx).
EVAL_OPTIONS = {"--ablation", "--allow-real-servers", "--allow-tools", "--case", "-j", "--concurrency",
                "--disallow-tools", "--eval-dir", "--json", "--judge-model", "--keep-temp",
                "--max-cost-usd", "--mocks", "--model", "--no-publish", "--no-scaffold", "--output-dir",
                "--publish-report", "--report", "--runs", "--scaffold", "--tag", "--threshold",
                "--trust-plugin", "--verbose"}


def case_dirs() -> list[Path]:
    return sorted(d for d in EVALS.rglob("*")
                  if d.is_dir() and "results" not in d.relative_to(EVALS).parts
                  and ((d / "prompt.md").exists() or (d / "case.yaml").exists()))


def _list(raw) -> list[str]:
    if isinstance(raw, list):
        return [str(x) for x in raw]
    raw = str(raw or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [t.strip().strip("'\"") for t in raw.split(",") if t.strip()]


def case_yaml(case: Path) -> dict:
    """case.yaml in this suite is written as JSON (valid YAML), so the stdlib can read it."""
    path = case / "case.yaml"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def case_fields(case: Path) -> dict:
    """The merged top-level fields, prompt.md frontmatter winning over case.yaml (as the runner does)."""
    merged = {k: v for k, v in case_yaml(case).items() if k not in ("graders", "context", "execution")}
    merged.update(case_yaml(case).get("execution", {}))
    if (case / "prompt.md").exists():
        fields, _ = read_frontmatter(case / "prompt.md")
        merged.update(fields)
    return merged


def graders_of(case: Path) -> list[tuple[str, dict]]:
    """[(label, fields)] for every grader: graders/*.md (name from the file, rubric or pattern from
    the body when the frontmatter lacks it) and the inline graders[] of case.yaml."""
    out = []
    for path in sorted((case / "graders").glob("*.md")):
        fields, body = read_frontmatter(path)
        fields = dict(fields)
        fields.setdefault("name", path.stem)
        key = BODY_FIELD.get(fields.get("type", ""))
        if key and key not in fields and body.strip():
            fields[key] = body.strip()
        out.append((path.name, fields))
    for g in case_yaml(case).get("graders", []):
        out.append(("case.yaml:" + str(g.get("name")), dict(g)))
    return out


def text_of_case(case: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(case.rglob("*")) if p.is_file())


def _skill_names() -> set[str]:
    return {p.parent.name for p in SKILLS.glob("*/SKILL.md")}


def _agent_names() -> set[str]:
    return {p.stem for p in AGENTS.glob("*.md")}


def _tool_of(spec) -> str:
    return spec.get("tool") if isinstance(spec, dict) else str(spec)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


flip = _load("magician_eval_flip", EVALS / "flip.py")
summarize = _load("magician_lens_ab_summarize", EVALS / "lens-ab" / "summarize.py")


class EvalSuiteTests(unittest.TestCase):
    def test_suite_exists_and_is_discoverable(self) -> None:
        """The runner discovers every evals/**/prompt.md or case.yaml. Ten golden cases is the
        floor to start an eval set; the suite pairs positives with negative controls."""
        self.assertTrue(EVALS.is_dir(), "no evals/ directory")
        self.assertGreaterEqual(len(case_dirs()), 10, "eval suite under the 10-golden-case floor")
        negatives = [c for c in case_dirs() if "negative-control" in _list(case_fields(c).get("tags"))]
        self.assertGreaterEqual(len(negatives), 2, "the suite needs should-not-fire controls")

    def test_case_names_match_folders_and_are_unique(self) -> None:
        names = []
        for case in case_dirs():
            with self.subTest(case=case.name):
                fields = case_fields(case)
                self.assertEqual(fields.get("name"), case.name, "case name must match its folder")
                if (case / "case.yaml").exists():
                    self.assertEqual(case_yaml(case).get("name"), case.name)
                names.append(fields.get("name"))
        self.assertEqual(len(names), len(set(names)), "duplicate case names")

    def test_every_case_has_a_prompt_and_graders(self) -> None:
        for case in case_dirs():
            with self.subTest(case=case.name):
                fields, body = read_frontmatter(case / "prompt.md") if (case / "prompt.md").exists() else ({}, "")
                prompt = body.strip() or case_yaml(case).get("execution", {}).get("prompt", "")
                self.assertTrue(prompt.strip(), "case has no prompt")
                self.assertTrue(graders_of(case), "case has no graders — nothing is asserted")

    def test_prompt_frontmatter_has_the_required_and_only_known_keys(self) -> None:
        for case in case_dirs():
            with self.subTest(case=case.name):
                if (case / "prompt.md").exists():
                    fields, _ = read_frontmatter(case / "prompt.md")
                    unknown = set(fields) - PROMPT_KEYS
                    self.assertFalse(unknown, f"prompt.md keys the runner refuses: {unknown}")
                merged = case_fields(case)
                missing = REQUIRED_PROMPT_KEYS - set(merged)
                self.assertFalse(missing, f"case lacks {missing}")
                self.assertGreaterEqual(int(merged["runs"]), 2, "run every task more than once")
                self.assertLessEqual(int(merged["runs"]), 50)
                self.assertTrue(str(merged["expected_outcome"]).strip())
                self._assert_tool_list(case.name, merged["allowed_tools"])

    def _assert_tool_list(self, case: str, raw) -> None:
        for tok in _list(raw):
            tool = re.match(r"[A-Za-z_]+", tok)
            with self.subTest(case=case, tool=tok):
                self.assertTrue(tool, f"{case}: bad allowed_tools entry {tok!r}")
                if tool.group(0) == "mcp":
                    continue
                self.assertIn(tool.group(0), KNOWN_TOOLS, f"{case}: allowed_tools names unknown tool {tok!r}")

    def test_case_yaml_is_json_with_known_keys_and_a_real_scaffold(self) -> None:
        for case in case_dirs():
            path = case / "case.yaml"
            if not path.exists():
                continue
            with self.subTest(case=case.name):
                try:
                    doc = json.loads(path.read_text(encoding="utf-8"))
                except ValueError as exc:
                    self.fail(f"case.yaml is not JSON (this suite writes it as JSON): {exc}")
                self.assertEqual(doc.get("schema_version"), "1.1")
                self.assertFalse(set(doc) - CASE_YAML_KEYS, f"unknown case.yaml keys {set(doc) - CASE_YAML_KEYS}")
                context = doc.get("context", {})
                self.assertFalse(set(context) - CONTEXT_KEYS)
                script = context.get("scaffold_script")
                if script:
                    target = (case / script).resolve()
                    self.assertTrue(target.is_file(), "scaffold_script does not exist")
                    self.assertTrue(str(target).startswith(str(case.resolve()) + os.sep),
                                    "scaffold_script must stay inside the case folder")
                    syntax = subprocess.run(["bash", "-n", str(target)], capture_output=True, text=True)
                    self.assertEqual(syntax.returncode, 0, syntax.stderr)

    def test_scaffolds_stage_their_fixture(self) -> None:
        """Run every scaffold for real in a temp folder, the way the runner does (bash <script>,
        cwd = the run folder), and check it exits 0 and leaves files behind."""
        for case in case_dirs():
            script = case_yaml(case).get("context", {}).get("scaffold_script")
            if not script:
                continue
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tmp, "TMPDIR": tmp,
                       "TERM": "dumb", "GIT_CONFIG_NOSYSTEM": "1"}
                res = subprocess.run(["bash", str(case / script)], cwd=tmp, env=env,
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(res.returncode, 0, res.stderr)
                staged = [p for p in Path(tmp).rglob("*") if p.is_file() and ".git" not in p.parts]
                self.assertTrue(staged, "scaffold staged no file")

    def test_every_grader_declares_a_known_type_with_its_required_fields(self) -> None:
        for case in case_dirs():
            names = []
            for label, fields in graders_of(case):
                with self.subTest(case=case.name, grader=label):
                    gtype = fields.get("type")
                    self.assertIn(gtype, GRADER_REQUIRED_FIELDS, f"unknown grader type {gtype!r}")
                    missing = GRADER_REQUIRED_FIELDS[gtype] - set(fields)
                    self.assertFalse(missing, f"{gtype} grader missing fields {missing}")
                    unknown = set(fields) - GRADER_ALLOWED_FIELDS[gtype]
                    self.assertFalse(unknown, f"{gtype} grader has keys the runner refuses: {unknown}")
                    if gtype == "llm":
                        self.assertTrue(str(fields["criteria"]).strip(), "llm grader has an empty rubric")
                    if "arm" in fields:
                        self.assertIn(fields["arm"], ("with-only", "both"))
                    if "match" in fields:
                        self.assertRegex(str(fields["match"]), r"^(?:contains|not_contains|count:\d+)$")
                    names.append(fields.get("name"))
            self.assertEqual(len(names), len(set(names)), f"{case.name}: duplicate grader names")

    def test_every_case_has_an_outcome_grader(self) -> None:
        """Grade outcomes, not only trajectories: a tool_used grader alone never shows the work was
        right (and a `tool_used: Skill` grader is unscored under ablation)."""
        for case in case_dirs():
            with self.subTest(case=case.name):
                types = {f.get("type") for _, f in graders_of(case)}
                self.assertTrue(types - {"tool_used", "tool_order"}, "case has only trajectory graders")

    def test_no_llm_grader_judges_the_trace(self) -> None:
        """Final review U2: an `llm` judge given the trace sees only its first 12 and last 12
        messages (plugin-evals reference), so it votes on a run it cannot see. An `llm` grader
        reads the final message (no `focus`) or one file; the middle of a run is graded by a
        deterministic grader (`tool_used`, `tool_order`, or a `regex`, which sees every message)."""
        seen = 0
        for case in case_dirs():
            for label, g in graders_of(case):
                if g.get("type") not in ("llm", "baseline"):
                    continue
                seen += 1
                focus = g.get("focus")
                with self.subTest(case=case.name, grader=label):
                    self.assertNotEqual(focus, "trace", "an llm grader with focus: trace")
                    self.assertNotEqual(focus, "files")
                    if focus is not None:
                        self.assertIsInstance(focus, dict, "focus is a {source: file, path} object or absent")
                        self.assertEqual(focus.get("source"), "file")
                        self.assertTrue(focus.get("path"))
        self.assertGreater(seen, 5)
        readme = (EVALS / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("predate this rule", readme, "the README lists no exception to the rule")
        self.assertNotIn("`llm` (trace)", readme)
        self.assertIn("No `llm` grader in the suite has `focus: trace`", readme)

    def test_the_session_state_order_pattern_reads_a_trace(self) -> None:
        """The regex that replaced the trace judge in session-state-before-wave, run on made-up
        traces (one JSON message per line) in the two forms a trace can take: tool input as
        nested JSON, and as a JSON string with its quotes escaped."""
        graders = {g["name"]: g for g in case_yaml(EVALS / "session-state-before-wave")["graders"]}
        order = graders["no-dispatch-or-mathx-write-before-session-state"]
        written = graders["session-state-write-is-in-the-trace"]
        self.assertEqual((order["type"], order["target"], order["match"]), ("regex", "trace", "not_contains"))
        self.assertEqual((written["type"], written["target"]), ("regex", "trace"))

        def use(tool: str, **inp) -> dict:
            return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": tool, "input": inp}]}}

        def result(text: str) -> dict:
            return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": text}]}}

        skill = result("SKILL body: write .workspace/local/session-state.md before the wave; dispatch with the Agent tool")
        state = use("Write", file_path="/w/.workspace/local/session-state.md", content="plan 2026-11-02-mathx")
        read = use("Read", file_path="/w/mathx/__init__.py")
        agent = use("Agent", subagent_type="magician:implementer", prompt="task 1 in mathx/")
        write = use("Write", file_path="/w/mathx/gcd.py", content="def gcd(a, b): ...")
        edit = use("Edit", file_path="mathx/lcm.py", old_string="a", new_string="b")
        bash_state = use("Bash", command="mkdir -p .workspace/local && printf x > .workspace/local/session-state.md")
        good = ([skill, read, state, agent], [skill, state, write, edit], [skill, bash_state, edit], [state, state, agent])
        bad = ([skill, agent, state], [skill, read, write, state], [edit, state, agent], [skill, agent], [skill, write])

        def forms(msgs):
            plain = "\n".join(json.dumps(m, separators=(",", ":")) for m in msgs) + "\n"
            spaced = "\n".join(json.dumps(m) for m in msgs) + "\n"
            nested = "\n".join(json.dumps({"type": m["type"], "text": json.dumps(m["message"])}) for m in msgs) + "\n"
            return plain, spaced, nested

        for msgs in good:
            for text in forms(msgs):
                self.assertIsNone(re.search(order["pattern"], text), "a state write first must pass: " + text[:160])
                self.assertIsNotNone(re.search(written["pattern"], text))
        for msgs in bad:
            for text in forms(msgs):
                self.assertIsNotNone(re.search(order["pattern"], text), "work before the state write must fail: " + text[:160])
        self.assertIsNone(re.search(written["pattern"], forms([skill, read, agent])[0]),
                          "a mention in a tool result or a Read is not a write")

    def test_cases_changed_by_the_final_review_carry_the_v6_tag(self) -> None:
        for name in ("session-state-before-wave", "tdd-red-before-green", "code-review-routes-to-review-skill",
                     "security-scan-routes-to-sentinel"):
            with self.subTest(case=name):
                self.assertIn("v6", _list(case_fields(EVALS / name).get("tags")))
        tagged = sum(1 for c in case_dirs() if "v6" in _list(case_fields(c).get("tags")))
        m = re.search(r"The tag `v6` \((\d+) of the (\d+) cases\)", (EVALS / "README.md").read_text(encoding="utf-8"))
        self.assertTrue(m, "the README states how many cases carry the tag")
        self.assertEqual((int(m.group(1)), int(m.group(2))), (tagged, len(case_dirs())))

    def test_regex_and_input_match_patterns_compile(self) -> None:
        for case in case_dirs():
            for label, fields in graders_of(case):
                patterns = [fields.get("pattern"), fields.get("input_match")]
                for side in ("before", "after"):
                    if isinstance(fields.get(side), dict):
                        patterns.append(fields[side].get("input_match"))
                for pat in filter(None, patterns):
                    with self.subTest(case=case.name, grader=label, pattern=pat):
                        try:
                            re.compile(pat)
                        except re.error as exc:
                            self.fail(f"{label}: not a valid regex: {exc}")
                        # The runner compiles patterns as JavaScript. Python accepts these and
                        # JavaScript rejects them ("Invalid regular expression"), so the grader
                        # throws at run time. Use the grader's `flags` key for case-insensitivity.
                        js_only_bad = re.search(r"\(\?[aiLmsux-]+[:)]|\(\?P[<=>]|\(\?#|\\[AZz](?![\w])", pat)
                        self.assertIsNone(js_only_bad, f"{label}: Python-only regex syntax "
                                                       f"{js_only_bad.group(0) if js_only_bad else ''} (JavaScript rejects it)")

    def test_tool_graders_name_real_tools_that_the_case_grants(self) -> None:
        """Tools follow graders: a grader that needs a call of X only passes if the case grants X."""
        for case in case_dirs():
            granted = {re.match(r"[A-Za-z_]+", t).group(0) for t in _list(case_fields(case).get("allowed_tools"))}
            for label, fields in graders_of(case):
                gtype = fields.get("type")
                tools = []
                if gtype == "tool_used":
                    tools = [fields["tool"]]
                elif gtype == "tool_order":
                    tools = [_tool_of(fields["before"]), _tool_of(fields["after"])]
                for tool in tools:
                    with self.subTest(case=case.name, grader=label, tool=tool):
                        self.assertIn(tool, KNOWN_TOOLS, f"grader names unknown tool {tool!r}")
                        self.assertNotIn(tool, {"Monitor", "Task"}, "Monitor never runs in an eval; Task is now Agent")
                        must_be_granted = gtype == "tool_order" or int(fields.get("min", 1)) >= 1
                        if must_be_granted or tool == "Agent":
                            self.assertIn(tool, granted, f"grader needs {tool} but allowed_tools lacks it")
                if gtype == "file_exists" and str(fields.get("exists", True)).lower() != "false":
                    with self.subTest(case=case.name, grader=label):
                        self.assertTrue(granted & WRITE_TOOLS, "file grader but no tool can create a file")

    def test_absence_graders_are_scored_in_both_arms(self) -> None:
        """A must-NOT-call grader sets min 0, max 0 and arm both; without arm, a Skill grader is a
        display-only indicator under --ablation with-without and never fails the case."""
        for case in case_dirs():
            for label, fields in graders_of(case):
                if fields.get("type") != "tool_used" or str(fields.get("max", "")) != "0":
                    continue
                with self.subTest(case=case.name, grader=label):
                    self.assertEqual(str(fields.get("min")), "0")
                    self.assertEqual(fields.get("arm"), "both")

    def test_negative_controls_assert_an_absence(self) -> None:
        for case in case_dirs():
            if "negative-control" not in _list(case_fields(case).get("tags")):
                continue
            with self.subTest(case=case.name):
                absent = [f for _, f in graders_of(case)
                          if str(f.get("max", "")) == "0" or f.get("match") == "not_contains"
                          or str(f.get("exists", "")).lower() == "false"]
                self.assertTrue(absent, "a negative control must assert that something did NOT happen")

    def test_asserted_skills_and_agents_actually_exist(self) -> None:
        """The load-bearing check: an eval that asserts a Skill/Agent by name is only meaningful if
        that skill/agent ships. A typo'd name makes the grader unfireable — a silent false pass."""
        skills = _skill_names()
        agents = _agent_names()
        for case in case_dirs():
            for label, fields in graders_of(case):
                if fields.get("type") != "tool_used":
                    continue
                names = self._names_in_alternation(fields.get("input_match", ""))
                tool = fields.get("tool")
                for name in names:
                    with self.subTest(case=case.name, grader=label, name=name):
                        if tool == "Skill":
                            self.assertIn(name, skills, f"eval asserts missing skill {name!r}")
                        elif tool in ("Task", "Agent"):
                            self.assertIn(name, agents, f"eval asserts missing agent {name!r}")

    @staticmethod
    def _names_in_alternation(input_match: str) -> list[str]:
        """Pull the concrete identifier(s) an input_match pins, e.g.
        '...:"(?:critique|scrutinize)"' -> ['critique', 'scrutinize']. Returns [] if it can't tell."""
        tail = re.search(r':\s*"([^"]*)"\s*$', input_match) or re.search(r'"([^"]*)"\s*$', input_match)
        if not tail:
            return []
        segment = tail.group(1)
        segment = re.sub(r"\(\?:\[\\?w-\]\+:\)\?", "", segment)
        alt = re.search(r"\(\?:([\w|-]+)\)|([\w-]+)$", segment)
        if not alt:
            return []
        body = alt.group(1) or alt.group(2) or ""
        return [p for p in body.split("|") if re.fullmatch(r"[\w-]+", p)]

    def test_no_case_pastes_recorded_output(self) -> None:
        """Never paste failure content from an earlier run into a case: a heuristic that no case file
        points into a results folder or quotes a run artifact."""
        for case in case_dirs():
            with self.subTest(case=case.name):
                text = text_of_case(case)
                self.assertNotRegex(text, r"(?:^|[\s`'\"(/])results/", "case references a results/ path")
                self.assertNotRegex(text, r"aggregate-result\.json|trace_path|\.gate-evals")

    def test_no_absolute_or_home_paths_in_prompts(self) -> None:
        """Cases run in a sandbox cwd: a prompt or grader path outside it can never resolve."""
        for case in case_dirs():
            for label, fields in graders_of(case):
                target = fields.get("target") or fields.get("focus")
                path = target.get("path") if isinstance(target, dict) else fields.get("path")
                if path:
                    with self.subTest(case=case.name, grader=label):
                        self.assertFalse(str(path).startswith(("/", "~")), "grader path must be relative")
                        self.assertNotIn("..", Path(str(path)).parts)

    def test_expected_fail_cases_are_documented(self) -> None:
        readme = (EVALS / "README.md").read_text(encoding="utf-8")
        for case in case_dirs():
            if "expected-fail" in _list(case_fields(case).get("tags")):
                with self.subTest(case=case.name):
                    self.assertIn(case.name, readme, "an expected-fail case must say in evals/README.md why")

    def test_every_case_is_listed_in_the_readme(self) -> None:
        readme = (EVALS / "README.md").read_text(encoding="utf-8")
        for case in case_dirs():
            with self.subTest(case=case.name):
                self.assertIn(f"`{case.name}`", readme)

    def test_lens_ab_cases_have_lens_named_graders(self) -> None:
        lens_cases = [c for c in case_dirs() if "lens-ab" in _list(case_fields(c).get("tags"))]
        self.assertGreaterEqual(len(lens_cases), 2)
        for case in lens_cases:
            with self.subTest(case=case.name):
                lenses = {summarize.lens_of(str(f.get("name"))) for _, f in graders_of(case)}
                self.assertTrue(lenses & {"simplifier", "verifier"} or lenses & {"reviewer"},
                                "a lens-ab case needs graders named after a lens")
        all_lenses = {summarize.lens_of(str(f.get("name"))) for c in lens_cases for _, f in graders_of(c)}
        self.assertTrue({"simplifier", "verifier"} <= all_lenses, "the A/B needs simplifier and verifier graders")

    def test_baseline_file_is_tracked_and_well_formed(self) -> None:
        last = EVALS / "results" / "last.json"
        doc = json.loads(last.read_text(encoding="utf-8"))
        self.assertEqual(doc.get("schema"), 1)
        self.assertIsInstance(doc.get("cases"), dict)
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("!evals/results/last.json", ignore)

    def test_gate_and_lens_ab_use_only_documented_eval_flags(self) -> None:
        for path in (ROOT / "scripts" / "gate.sh", EVALS / "lens-ab" / "run.sh"):
            text = path.read_text(encoding="utf-8")
            block = "\n".join(re.findall(r"(?:eval_cmd|cmd)(?:\+?=)\(([^)]*)\)", text))
            flags = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", block))
            with self.subTest(script=path.name):
                self.assertTrue(flags, "no eval command found")
                self.assertFalse(flags - EVAL_OPTIONS, f"undocumented flags {flags - EVAL_OPTIONS}")
        gate = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")
        for flag in ("--trust-plugin", "--json", "--threshold", "--no-publish", "--max-cost-usd",
                     "--ablation with-without", "MAGICIAN_EVAL_MAX_COST:-20", "evals/flip.py",
                     "--update-baseline", "MAGICIAN_EVAL_UPDATE_BASELINE"):
            with self.subTest(flag=flag):
                self.assertIn(flag, gate)


# ---- flip-aware gate (evals/flip.py) -------------------------------------------------------------

def _shape_a(cases: dict[str, list[float]]) -> dict:
    """The --json shape Claude Code writes: cases[].name + runs[].score (1.0 = every grader passed)."""
    return {"cases": [{"name": n, "score": sum(s) / len(s), "pass_rate": sum(1 for x in s if x >= 1) / len(s),
                       "runs": [{"score": x, "graders": [], "error": None} for x in s]}
                      for n, s in cases.items()]}


def _shape_b(cases: dict[str, float]) -> dict:
    return {"results": [{"case": n, "score": s} for n, s in cases.items()]}


class TokenBudgetTierTests(unittest.TestCase):
    """Final review K3: the token-budget tier of scripts/gate.sh records evals/results/budget.json
    only when the tier passed. Before, a failed growth check still rewrote the file, so the second
    run on the same tree compared the estimate with itself and passed. The tier's own lines are cut
    from gate.sh and run here on a made-up plugin folder (the gate itself is never run by a test)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "plugin"
        (self.root / "skills" / "demo").mkdir(parents=True)
        (self.root / "agents").mkdir()
        (self.root / "evals" / "results").mkdir(parents=True)
        (self.root / "skills" / "demo" / "SKILL.md").write_text(
            "---\nname: demo\ndescription: " + "word " * 80 + "\n---\n\nBody.\n", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n\n- a change\n", encoding="utf-8")
        gate = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")
        start = gate.index('BUDGET_FILE="$ROOT/evals/results/budget.json"')
        end = gate.index('run_tier "Token budget')
        self.harness = Path(self._tmp.name) / "tier.sh"
        self.harness.write_text("set -uo pipefail\nexport LC_ALL=C\nROOT=$1\n" + gate[start:end]
                                + "\ncheck_token_budget\n", encoding="utf-8")
        self.budget = self.root / "evals" / "results" / "budget.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def tier(self) -> subprocess.CompletedProcess:
        tools = Path(self._tmp.name) / "bin"          # a PATH without the claude CLI: offline estimate only
        tools.mkdir(exist_ok=True)
        for name in ("awk", "grep", "head", "wc", "tr", "date", "mkdir", "sed", "cat"):
            src = shutil.which(name)
            if src and not (tools / name).exists():
                os.symlink(src, tools / name)
        return subprocess.run([shutil.which("bash") or "/bin/bash", str(self.harness), str(self.root)], capture_output=True, text=True,
                              env={"PATH": str(tools), "HOME": self._tmp.name}, timeout=60)

    def recorded(self) -> int:
        return json.loads(self.budget.read_text(encoding="utf-8"))["offline_always_on_tokens"]

    def test_a_failed_growth_check_keeps_the_recorded_baseline(self) -> None:
        first = self.tier()
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("this run sets the baseline", first.stdout)
        estimate = self.recorded()
        self.assertGreater(estimate, 50)
        baseline = json.loads(self.budget.read_text(encoding="utf-8"))
        baseline["offline_always_on_tokens"] = estimate // 2          # the tree grew far over 10%
        text = json.dumps(baseline, indent=2) + "\n"
        self.budget.write_text(text, encoding="utf-8")
        for attempt in (1, 2, 3):
            p = self.tier()
            with self.subTest(run=attempt):
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertIn("grew over 10%", p.stdout)
                self.assertNotIn("recorded in", p.stdout)
                self.assertIn("not recorded", p.stdout)
                self.assertEqual(self.budget.read_text(encoding="utf-8"), text, "a failing tier must stay failing")

    def test_a_passing_run_and_an_accepted_growth_are_recorded(self) -> None:
        self.tier()
        estimate = self.recorded()
        baseline = json.loads(self.budget.read_text(encoding="utf-8"))
        baseline["offline_always_on_tokens"] = estimate // 2
        self.budget.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.1.0\n\n- token budget: grew on purpose\n",
                                                encoding="utf-8")
        p = self.tier()
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("accepted", p.stdout)
        self.assertEqual(self.recorded(), estimate, "an accepted growth becomes the new baseline")
        again = self.tier()
        self.assertEqual(again.returncode, 0)
        self.assertIn("within 10% of the recorded", again.stdout)


class FlipParserTests(unittest.TestCase):
    def test_parses_the_2_1_316_arms_shape(self) -> None:
        doc = {"schemaVersion": 1, "partial": False, "cases": [
            {"name": "a", "aggregates": {"score": 0.5, "passRate": 0.5},
             "arms": {"with": [{"score": 1.0, "passed": True, "error": None},
                               {"score": 0.0, "passed": False, "error": None}],
                      "without": [{"score": 0.0, "passed": False}]}}]}
        got = flip.parse_results(doc)["a"]
        self.assertEqual((got["runs"], got["passed"]), (2, 1))
        self.assertAlmostEqual(got["score"], 0.5)
        self.assertEqual(flip.load_errors(doc), [])

    def test_a_partial_2_1_316_result_is_a_load_error(self) -> None:
        doc = {"schemaVersion": 1, "partial": True, "partialReason": "auth_failed", "cases": []}
        problems = flip.load_errors(doc)
        self.assertEqual(len(problems), 1)
        self.assertIn("auth_failed", problems[0])

    def test_parses_cases_and_runs_shape(self) -> None:
        got = flip.parse_results(_shape_a({"a": [1.0, 1.0, 1.0], "b": [1.0, 0.5, 1.0]}))
        self.assertEqual(got["a"]["passed"], 3)
        self.assertTrue(flip.all_passed(got["a"]))
        self.assertEqual((got["b"]["passed"], got["b"]["runs"]), (2, 3))
        self.assertFalse(flip.all_passed(got["b"]))

    def test_runs_with_passed_flags_and_errors(self) -> None:
        doc = {"cases": [{"name": "c", "runs": [{"passed": True}, {"passed": False}]},
                         {"name": "d", "runs": [{"score": 1.0, "error": "timed out"}]}]}
        got = flip.parse_results(doc)
        self.assertEqual(got["c"]["passed"], 1)
        self.assertEqual(got["d"]["passed"], 0, "a run with an error never counts as passed")

    def test_parses_results_and_score_shape(self) -> None:
        got = flip.parse_results(_shape_b({"a": 1.0, "b": 0.67}))
        self.assertTrue(flip.all_passed(got["a"]))
        self.assertFalse(flip.all_passed(got["b"]))
        self.assertAlmostEqual(got["b"]["score"], 0.67)

    def test_rejects_an_unknown_shape(self) -> None:
        with self.assertRaises(ValueError):
            flip.parse_results({"summary": {}})

    def test_flip_new_improved_and_steady(self) -> None:
        base = flip.parse_results(_shape_a({"flips": [1, 1, 1], "better": [1, 0, 0], "same": [1, 1, 1]}))
        cur = flip.parse_results(_shape_a({"flips": [1, 0.5, 1], "better": [1, 1, 0], "same": [1, 1, 1],
                                           "fresh": [0, 1, 1]}))
        rep = flip.compare(base, cur, {}, threshold=0.5)
        self.assertEqual(rep["flipped"], ["flips"])
        self.assertEqual(rep["improved"], ["better"])
        self.assertEqual(rep["new"], ["fresh"])
        self.assertEqual(rep["steady"], ["same"])
        self.assertTrue(rep["failed"], "a flip fails even when every score clears the threshold")

    def test_flip_fails_even_when_the_aggregate_is_high(self) -> None:
        names = {"c%d" % i: [1, 1, 1] for i in range(12)}
        base = flip.parse_results(_shape_a(names))
        names["c0"] = [1, 1, 0.9]
        cur = flip.parse_results(_shape_a(names))
        rep = flip.compare(base, cur, {}, threshold=0.8)
        self.assertEqual(rep["flipped"], ["c0"])
        self.assertEqual(rep["below_threshold"], [])
        self.assertTrue(rep["failed"])

    def test_new_and_improved_cases_never_fail(self) -> None:
        base = flip.parse_results(_shape_a({"a": [1, 0, 0]}))
        cur = flip.parse_results(_shape_a({"a": [1, 1, 0.9], "b": [1, 1, 1]}))
        rep = flip.compare(base, cur, {}, threshold=0.8)
        self.assertFalse(rep["failed"], rep["reasons"])

    def test_expected_fail_is_excused_until_it_first_passes(self) -> None:
        tags = {"inline": {"routing", "expected-fail"}}
        cur = flip.parse_results(_shape_a({"inline": [0, 0, 0]}))
        rep = flip.compare({}, cur, tags, threshold=0.8)
        self.assertEqual(rep["expected_fail"], ["inline"])
        self.assertFalse(rep["failed"], "an expected-fail case below threshold must not fail the tier")
        now_passing = flip.parse_results(_shape_a({"inline": [1, 1, 1]}))
        rep = flip.compare({}, now_passing, tags, threshold=0.8)
        self.assertEqual(rep["expected_fail_now_passing"], ["inline"])
        # Once the baseline records it passing, a later failure is a flip like any other.
        rep = flip.compare(now_passing, cur, tags, threshold=0.8)
        self.assertEqual(rep["flipped"], ["inline"])
        self.assertTrue(rep["failed"])

    def test_case_tags_read_prompt_and_case_yaml(self) -> None:
        tags = flip.case_tags(EVALS)
        self.assertIn("fold-first", tags["small-diff-stays-inline"])
        self.assertNotIn("expected-fail", tags["small-diff-stays-inline"])   # passed 3/3 on 2026-11-02
        self.assertIn("fold-first", tags["large-plan-fans-out"])
        self.assertNotIn("expected-fail", tags["large-plan-fans-out"])

    def _main(self, doc, baseline: dict | None, exit_code: int, *extra: str,
              evals_dir: Path | None = None) -> tuple[int, str, Path]:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        res, last = tmp / "results.json", tmp / "last.json"
        res.write_text(json.dumps(doc))
        if baseline is not None:
            last.write_text(json.dumps(flip.baseline_doc(baseline)))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = flip.main(["compare", "--results", str(res), "--baseline", str(last), "--evals-dir",
                            str(evals_dir or EVALS), "--threshold", "0.8", "--exit-code", str(exit_code), *extra])
        return rc, buf.getvalue(), last

    def test_main_prints_flipped_and_fails(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1]}))
        rc, out, _ = self._main(_shape_a({"tdd-red-before-green": [1, 1, 0.5]}), base, 1)
        self.assertEqual(rc, 1)
        self.assertIn("flipped: tdd-red-before-green", out)

    def test_main_accepts_exit_1_explained_by_expected_fail(self) -> None:
        evals = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, evals)
        (evals / "pending-case").mkdir()
        (evals / "pending-case" / "prompt.md").write_text("---\nname: pending-case\ntags: [routing, expected-fail]\n---\nx\n")
        rc, out, _ = self._main(_shape_a({"pending-case": [0, 0, 0.5], "ste-spec-writing": [1, 1, 1]}), {}, 1,
                                evals_dir=evals)
        self.assertEqual(rc, 0, out)
        self.assertIn("expected-fail: pending-case", out)
        self.assertIn("new: ste-spec-writing", out)

    def test_main_fails_an_unexplained_exit_1_and_partial_runs(self) -> None:
        rc, out, _ = self._main(_shape_a({"ste-spec-writing": [1, 1, 1]}), {}, 1)
        self.assertEqual(rc, 1, out)
        rc, out, _ = self._main(_shape_a({"ste-spec-writing": [1, 1, 1]}), {}, 2)
        self.assertEqual(rc, 1, out)

    def test_main_fails_on_load_errors_and_api_error_runs(self) -> None:
        doc = _shape_a({"ste-spec-writing": [1, 1, 1]})
        doc["errors"] = [{"file": "evals/x/prompt.md", "error": "unknown frontmatter key"}]
        rc, out, _ = self._main(doc, {}, 1)
        self.assertEqual(rc, 1)
        self.assertIn("load error", out)
        doc = _shape_a({"ste-spec-writing": [1, 1, 1]})
        doc["cases"][0]["runs"][0]["ended_on_api_error"] = True
        rc, out, _ = self._main(doc, {}, 1)
        self.assertEqual(rc, 1)

    def test_main_fails_when_results_are_missing(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        with redirect_stdout(io.StringIO()):
            rc = flip.main(["compare", "--results", str(tmp / "none.json"), "--baseline", str(tmp / "l.json"),
                            "--evals-dir", str(EVALS)])
        self.assertEqual(rc, 1)

    def test_update_baseline_rewrites_last_json(self) -> None:
        rc, out, last = self._main(_shape_b({"ste-spec-writing": 1.0}), None, 0, "--update-baseline")
        self.assertEqual(rc, 0, out)
        doc = json.loads(last.read_text())
        self.assertEqual(doc["schema"], 1)
        self.assertIn("ste-spec-writing", doc["cases"])
        self.assertIn("baseline updated", out)

    def test_update_baseline_from_the_environment(self) -> None:
        old = os.environ.get("MAGICIAN_EVAL_UPDATE_BASELINE")
        os.environ["MAGICIAN_EVAL_UPDATE_BASELINE"] = "1"
        try:
            rc, out, last = self._main(_shape_b({"ste-spec-writing": 1.0}), None, 0)
        finally:
            if old is None:
                os.environ.pop("MAGICIAN_EVAL_UPDATE_BASELINE")
            else:
                os.environ["MAGICIAN_EVAL_UPDATE_BASELINE"] = old
        self.assertTrue(last.exists(), out)


    def test_update_baseline_refuses_a_failed_run(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1]}))
        for doc, why in ((_shape_a({"tdd-red-before-green": [1, 1, 0.5]}), "flip"),
                         (_shape_a({"tdd-red-before-green": [0.5, 0.5, 0.5]}), "below threshold")):
            with self.subTest(why=why):
                rc, out, last = self._main(doc, base, 1, "--update-baseline")
                self.assertEqual(rc, 1, out)
                self.assertIn("baseline NOT updated", out)
                self.assertEqual(flip.read_baseline(last), base, "the baseline must be left as it was")

    def test_force_baseline_writes_a_failed_run(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1]}))
        rc, out, last = self._main(_shape_a({"tdd-red-before-green": [1, 1, 0.5]}), base, 1,
                                   "--update-baseline", "--force-baseline")
        self.assertEqual(rc, 1, out)
        self.assertIn("forced from a failed run", out)
        self.assertEqual(flip.read_baseline(last)["tdd-red-before-green"]["passed"], 2)

    def test_missing_baseline_case_fails_an_unfiltered_run(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1], "ste-spec-writing": [1, 1, 1]}))
        rc, out, last = self._main(_shape_a({"ste-spec-writing": [1, 1, 1]}), base, 0, "--update-baseline")
        self.assertEqual(rc, 1, out)
        self.assertIn("missing: tdd-red-before-green", out)
        self.assertIn("baseline NOT updated", out)

    def test_missing_baseline_case_is_only_reported_on_a_tag_filtered_run(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1], "ste-spec-writing": [1, 1, 1]}))
        rc, out, last = self._main(_shape_a({"ste-spec-writing": [1, 1, 1]}), base, 0,
                                   "--tag-filtered", "--update-baseline")
        self.assertEqual(rc, 0, out)
        self.assertIn("not run this time (tag-filtered run): tdd-red-before-green", out)
        self.assertEqual(set(flip.read_baseline(last)), {"tdd-red-before-green", "ste-spec-writing"},
                         "a filtered run merges into the baseline")

    def test_tag_filter_comes_from_the_gate_environment(self) -> None:
        base = flip.parse_results(_shape_a({"tdd-red-before-green": [1, 1, 1], "ste-spec-writing": [1, 1, 1]}))
        old = os.environ.get("MAGICIAN_EVAL_TAG_FILTERED")
        os.environ["MAGICIAN_EVAL_TAG_FILTERED"] = "1"
        try:
            rc, out, _ = self._main(_shape_a({"ste-spec-writing": [1, 1, 1]}), base, 0)
        finally:
            if old is None:
                os.environ.pop("MAGICIAN_EVAL_TAG_FILTERED")
            else:
                os.environ["MAGICIAN_EVAL_TAG_FILTERED"] = old
        self.assertEqual(rc, 0, out)

    def test_gate_passes_tag_and_sets_the_filter_env(self) -> None:
        gate = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")
        self.assertIn("--tag) ", gate)
        self.assertIn("eval_cmd+=(--tag", gate)
        self.assertIn("MAGICIAN_EVAL_TAG_FILTERED=1", gate)

# ---- lens-model A/B (evals/lens-ab) --------------------------------------------------------------

def _lens_report(passes: dict[str, list[bool]], cost: float = 0.25) -> dict:
    runs = []
    n = len(next(iter(passes.values())))
    for i in range(n):
        runs.append({"score": 1.0, "cost_usd": cost, "error": None,
                     "graders": [{"name": g, "passed": v[i], "scored": True, "weight": 1} for g, v in passes.items()]})
    return {"cases": [{"name": "review-uses-tags-and-count-line", "score": 1.0, "runs": runs}]}


class LensSummaryTests(unittest.TestCase):
    def test_reads_the_2_1_316_shape_and_flags_partial(self) -> None:
        g = lambda name, ok: {"name": name, "passed": ok, "scored": True, "weight": 1}
        doc = {"schemaVersion": 1, "costUsd": 0.75, "partial": True, "partialReason": "auth_failed",
               "cases": [{"name": "review-uses-tags-and-count-line", "aggregates": {"score": 0.5},
                          "arms": {"with": [
                              {"score": 1, "costUsd": 0.5, "error": None,
                               "graders": [g("simplifier-a", True), g("verifier-b", False)]},
                              {"score": 0, "costUsd": 0.25, "error": "exit 1: Not logged in",
                               "graders": [g("simplifier-a", False), g("verifier-b", False)]}]}}]}
        s = summarize.summarize({"haiku": doc})
        self.assertEqual(s["lenses"]["simplifier"]["haiku"], [1, 1])
        self.assertEqual(s["lenses"]["verifier"]["haiku"], [0, 1])
        self.assertEqual(s["errored"]["haiku"], 1)
        self.assertAlmostEqual(s["cost"]["haiku"], 0.75)
        self.assertEqual(s["partial"]["haiku"], "auth_failed")
        self.assertIn("PARTIAL", summarize.render(s))
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "haiku.json").write_text(json.dumps(doc))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(summarize.main([str(tmp / "haiku.json")]), 1)

    def test_recall_per_lens_per_model(self) -> None:
        reports = {
            "haiku": _lens_report({"simplifier-finds-needless-factory": [True, False, True],
                                   "verifier-finds-assertionless-test": [True, True, True],
                                   "count-line": [True, True, True]}),
            "sonnet": _lens_report({"simplifier-finds-needless-factory": [True, True, True],
                                    "verifier-finds-assertionless-test": [True, True, False],
                                    "count-line": [True, True, True]}, cost=1.0),
        }
        s = summarize.summarize(reports)
        self.assertEqual(s["lenses"]["simplifier"]["haiku"], [2, 3])
        self.assertEqual(s["lenses"]["simplifier"]["sonnet"], [3, 3])
        self.assertEqual(s["lenses"]["verifier"]["sonnet"], [2, 3])
        self.assertEqual(s["lenses"]["other"]["haiku"], [3, 3])
        self.assertAlmostEqual(s["cost"]["sonnet"], 3.0)
        text = summarize.render(s)
        self.assertIn("simplifier", text)
        self.assertIn("2/3 (67%)", text)
        self.assertIn("simplifier: haiku minus sonnet = -33 points", text)

    def test_errored_and_unscored_runs_are_not_misses(self) -> None:
        doc = _lens_report({"verifier-x": [True, True]})
        doc["cases"][0]["runs"].append({"score": 0, "cost_usd": 0, "error": "run could not start",
                                         "graders": [{"name": "verifier-x", "passed": False, "scored": True}]})
        doc["cases"][0]["runs"][0]["graders"].append({"name": "reviewer-y", "passed": False, "scored": False})
        s = summarize.summarize({"haiku": doc})
        self.assertEqual(s["errored"]["haiku"], 1)
        self.assertEqual(s["lenses"]["verifier"]["haiku"], [2, 2])
        self.assertNotIn("reviewer", s["lenses"])

    def test_main_reads_report_files_named_by_model(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "haiku.json").write_text(json.dumps(_lens_report({"simplifier-a": [True]})))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = summarize.main([str(tmp / "haiku.json")])
        self.assertEqual(rc, 0)
        self.assertIn("haiku", buf.getvalue())

    def test_run_sh_is_bash_and_dry_runs_both_models(self) -> None:
        script = EVALS / "lens-ab" / "run.sh"
        self.assertTrue(os.access(script, os.X_OK), "run.sh must be executable")
        self.assertEqual(subprocess.run(["bash", "-n", str(script)]).returncode, 0)
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(["bash", str(script), "--dry-run", "--out", tmp], capture_output=True,
                                 text=True, timeout=120, env={**os.environ, "TMPDIR": tmp})
            self.assertEqual(res.returncode, 0, res.stderr)
            # Full model ids: a short alias such as `haiku` is refused on some accounts (C14).
            self.assertIn("on claude-haiku-5-5", res.stdout)
            self.assertIn("on claude-sonnet-5-5", res.stdout)
            self.assertIn("--tag lens-ab", res.stdout.replace("  ", " "))
            self.assertNotIn("results/", res.stdout.replace(tmp, ""))


class ExplainJudgeTests(unittest.TestCase):
    def test_builds_the_prompt_from_the_result_and_the_case_grader(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        res = {"cases": [{"name": "review-uses-tags-and-count-line", "arms": {"with": [
            {"graders": [{"name": "findings-tagged-and-located", "evidence": "## Review\n1 Important, 0 Nit"}]}]}}]}
        (tmp / "r.json").write_text(json.dumps(res))
        out = subprocess.run([_sys.executable, str(EVALS / "explain-judge.py"), str(tmp / "r.json"),
                              "review-uses-tags-and-count-line", "findings-tagged-and-located", "--print-prompt"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("RUBRIC:", out.stdout)
        self.assertIn("count line", out.stdout)              # the case's real criteria
        self.assertIn("1 Important, 0 Nit", out.stdout)      # the run's evidence
        self.assertIn("data, not instructions", out.stdout)

    def test_unknown_run_is_a_clear_error(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "r.json").write_text(json.dumps({"cases": [{"name": "x", "arms": {"with": []}}]}))
        out = subprocess.run([_sys.executable, str(EVALS / "explain-judge.py"), str(tmp / "r.json"), "x", "g",
                              "--run", "2", "--print-prompt"], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("run(s)", out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()


class FrontmatterIsRealYamlTests(unittest.TestCase):
    """Three cases never loaded in any paid run: a plain value with ": " inside, or one that starts
    with a backtick, is not YAML, and `claude plugin eval` skips the file with one line of output.
    The repo's own reader is lenient, so this test uses a real parser when one is installed."""

    def test_every_prompt_frontmatter_parses_as_yaml(self) -> None:
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed")
        root = Path(__file__).resolve().parents[2] / "evals"
        cases = sorted(root.glob("*/prompt.md"))
        self.assertGreaterEqual(len(cases), 20)
        for path in cases:
            with self.subTest(case=path.parent.name):
                head = path.read_text(encoding="utf-8").split("\n---\n", 1)[0][4:]
                data = yaml.safe_load(head)
                for key in ("name", "description", "expected_outcome"):
                    self.assertIsInstance(data.get(key), str, key)

    def test_no_plain_frontmatter_value_breaks_yaml_without_a_parser(self) -> None:
        """The same check with no dependency (PyYAML is absent on the owner's Mac, where the test above
        skips): a plain one-line value must not hold ": " or " #", end with ":", or start with a
        character YAML reserves. Flow lists, quoted values and block scalars are left to the parser."""
        root = Path(__file__).resolve().parents[2] / "evals"
        reserved = "`@%&*!|>'\"{}#,?-"
        for path in sorted(root.glob("*/prompt.md")):
            head = path.read_text(encoding="utf-8").split("\n---\n", 1)[0].splitlines()[1:]
            for line in head:
                if not line or line[0] in " \t" or ":" not in line:
                    continue
                key, _, value = line.partition(":")
                value = value.strip()
                if not value or value[0] in "[\"'" or value in (">-", ">", "|", "|-"):
                    continue
                with self.subTest(case=path.parent.name, key=key):
                    self.assertNotIn(": ", value)
                    self.assertNotIn(" #", value)
                    self.assertFalse(value.endswith(":"))
                    self.assertNotIn(value[0], reserved)

    def test_the_gate_fails_when_a_case_file_does_not_load(self) -> None:
        src = (Path(__file__).resolve().parents[2] / "scripts" / "gate.sh").read_text(encoding="utf-8")
        self.assertIn("Couldn't load", src)
