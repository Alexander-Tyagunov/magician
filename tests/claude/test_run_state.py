"""tools/run-state — the record of a delivery run (lore/progression.md).

Run for real on a temp folder: `start` writes `.workspace/local/run.json` with the run id, the size
class, the stage list and the current stage; `stage --result` finishes a stage, moves to the next
and prints the one status line in the fixed form `Stage n/N <name>: <result> → <next>`; `gate`
records a passed gate with its object, source and time, once per gate; `--artifact` records paths;
`show` prints a resume summary of 12 lines at most and `show --line` one line for the hooks (nothing
when no run is open); writes are atomic and leave no temp file; text is stored as data. The lore
file carries the same status-line form and the list of banned "shall I continue" phrasings that the
lint in this file applies to the lore itself.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "run-state"
LORE = ROOT / "lore" / "progression.md"
STATUS_LINE = re.compile(r"^Stage (\d+)/(\d+) ([a-z][a-z0-9-]*): (.+) \u2192 ([a-z][a-z0-9-]*)$")


class RunStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)
        self.file = self.cwd / ".workspace" / "local" / "run.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_tool(self, *args: str, env: dict | None = None):
        e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        e.pop("MAGICIAN_RUN_STATE", None)
        e.update(env or {})
        p = subprocess.run([sys.executable, "-I", str(TOOL), *args], cwd=self.cwd, env=e, capture_output=True,
                           text=True, encoding="utf-8", timeout=30, check=False)
        return p.returncode, p.stdout, p.stderr

    def start(self, *extra: str):
        return self.run_tool("start", "--request", "Add CSV export to the orders page", "--size", "M",
                             "--stages", "spec,breakdown,build,check,land", *extra)

    def data(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_start_writes_the_record(self) -> None:
        rc, out, err = self.start()
        self.assertEqual((rc, err), (0, ""))
        d = self.data()
        self.assertRegex(d["run_id"], r"^r-\d{8}-\d{4}-[0-9a-f]{4}$")
        self.assertEqual((d["size"], d["stage"], d["status"]), ("M", "spec", "running"))
        self.assertEqual([s["name"] for s in d["stages"]], ["spec", "breakdown", "build", "check", "land"])
        self.assertEqual([s["status"] for s in d["stages"]], ["running", "pending", "pending", "pending", "pending"])
        self.assertEqual((d["gates"], d["artifacts"], d["last_status"]), ([], {}, None))
        self.assertRegex(d["updated"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertIn(d["run_id"], out)

    def test_stage_result_prints_the_fixed_status_line_and_moves_on(self) -> None:
        self.start()
        rc, out, err = self.run_tool("stage", "spec", "--result", "design brief approved, 4 criteria",
                                     "--artifact", "spec=.workspace/shared/specs/2026-12-05-csv.md")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "Stage 1/5 spec: design brief approved, 4 criteria \u2192 breakdown\n")
        self.assertRegex(out.strip(), STATUS_LINE)
        d = self.data()
        self.assertEqual((d["stage"], d["last_status"]), ("breakdown", out.strip()))
        self.assertEqual(d["stages"][0]["status"], "done")
        self.assertEqual(d["stages"][1]["status"], "running")
        self.assertEqual(d["artifacts"], {"spec": ".workspace/shared/specs/2026-12-05-csv.md"})
        for name, result in (("breakdown", "plan approved, 7 tasks"), ("build", "7 of 7 tasks done"), ("check", "tests, types and lint pass")):
            rc, out, _ = self.run_tool("stage", name, "--result", result)
            self.assertRegex(out.strip(), STATUS_LINE)
        rc, out, _ = self.run_tool("stage", "land", "--result", "PR 41 opened")
        self.assertEqual(out, "Stage 5/5 land: PR 41 opened \u2192 done\n")
        d = self.data()
        self.assertEqual((d["status"], d["stage"]), ("done", None))

    def test_stage_without_a_result_only_moves_the_pointer(self) -> None:
        self.start()
        rc, out, err = self.run_tool("stage", "build")
        self.assertEqual((rc, out, err), (0, "", ""))
        d = self.data()
        self.assertEqual(d["stage"], "build")
        self.assertEqual([s["status"] for s in d["stages"]], ["pending", "pending", "running", "pending", "pending"])
        rc, _, err = self.run_tool("stage", "deploy", "--result", "x")
        self.assertEqual(rc, 1)
        self.assertIn("not a stage of this run", err)

    def test_gate_is_recorded_once_with_object_source_and_time(self) -> None:
        self.start()
        rc, out, err = self.run_tool("gate", "design-brief", "--object", "approaches, architecture, 4 criteria",
                                     "--choice", "b", "--source", "page")
        self.assertEqual((rc, err), (0, ""))
        g = self.data()["gates"][0]
        self.assertEqual((g["name"], g["object"], g["choice"], g["source"], g["stage"]),
                         ("design-brief", "approaches, architecture, 4 criteria", "b", "page", "spec"))
        self.assertRegex(g["time"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        rc, _, err = self.run_tool("gate", "design-brief", "--object", "again")
        self.assertEqual(rc, 1, "one approval per object")
        self.assertIn("already recorded", err)
        self.assertEqual(len(self.data()["gates"]), 1)
        rc, _, _ = self.run_tool("gate", "plan", "--object", "plan v1, 7 tasks, worktree")
        self.assertEqual(self.data()["gates"][1]["source"], "chat")
        self.assertEqual(self.run_tool("gate", "x", "--object", "y", "--source", "email")[0], 2)

    def test_show_is_a_resume_summary_of_at_most_12_lines(self) -> None:
        self.start()
        self.run_tool("gate", "design-brief", "--object", "approaches and criteria", "--source", "page")
        self.run_tool("stage", "spec", "--result", "design brief approved")
        self.run_tool("gate", "plan", "--object", "plan v1, 7 tasks")
        arts = []
        for i in range(8):
            arts += ["--artifact", f"file-{i}=.workspace/shared/x/{i}.md"]
        self.run_tool("stage", "breakdown", "--result", "plan approved, 7 tasks", *arts)
        rc, out, err = self.run_tool("show")
        self.assertEqual((rc, err), (0, ""))
        lines = out.splitlines()
        self.assertLessEqual(len(lines), 12)
        text = "\n".join(lines)
        self.assertRegex(lines[0], r"^Run r-\S+ \(M\): Add CSV export to the orders page$")
        self.assertIn("Current: stage 3/5 build", text)
        self.assertIn("Done: spec, breakdown", text)
        self.assertIn("Left: check, land", text)
        self.assertRegex(text, r"Gates passed: design-brief \(approaches and criteria; page, \d\d:\d\d UTC\); plan \(plan v1, 7 tasks; chat,")
        self.assertIn("Last: Stage 2/5 breakdown: plan approved, 7 tasks \u2192 build", text)
        self.assertIn("Next: continue build in this turn. A passed gate is not asked again.", text)
        self.assertIn("Artifacts not shown: 5", text)
        self.assertTrue(lines[-1].startswith("Updated: "))
        rc, out, _ = self.run_tool("show", "--json")
        self.assertEqual(json.loads(out)["stage"], "build")

    def test_show_line_is_for_hooks_and_is_silent_without_an_open_run(self) -> None:
        self.assertEqual(self.run_tool("show", "--line"), (0, "", ""))
        rc, _, err = self.run_tool("show")
        self.assertEqual(rc, 1)
        self.assertIn("no run", err)
        self.start()
        rc, out, err = self.run_tool("show", "--line")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(len(out.splitlines()), 1)
        self.assertRegex(out, r"^Magician run r-\S+ is open: stage 1/5 spec, size M, request \"Add CSV export to the orders page\"\. ")
        self.assertNotRegex(out.lower(), r"\bmust\b|\bdo not\b|\balways\b|\bnever\b", "a hook line states facts; it does not steer")
        # a run nobody touched for more than 72 hours is not announced
        d = self.data()
        d["updated"] = "2026-01-01T00:00:00Z"
        self.file.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(self.run_tool("show", "--line"), (0, "", ""))
        self.run_tool("stage", "spec")
        self.run_tool("done", "--result", "stopped by the user")
        self.assertEqual(self.run_tool("show", "--line"), (0, "", ""))
        self.assertIn("Finished", self.run_tool("show")[1])

    def test_an_open_run_is_not_overwritten_without_force(self) -> None:
        self.start("--id", "run-a")
        rc, _, err = self.start("--id", "run-b")
        self.assertEqual(rc, 1)
        self.assertIn("a run is open (run-a, stage 1/5 spec)", err)
        self.assertEqual(self.data()["run_id"], "run-a")
        self.assertEqual(self.start("--id", "run-b", "--force")[0], 0)
        self.assertEqual(self.data()["run_id"], "run-b")
        self.run_tool("done")
        self.assertEqual(self.start("--id", "run-c")[0], 0, "a finished run is replaced")

    def test_writes_are_atomic_and_leave_no_temp_file(self) -> None:
        self.start()
        procs = [subprocess.Popen([sys.executable, "-I", str(TOOL), "stage", "spec", "--artifact", f"a{i}=p{i}"], cwd=self.cwd,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(12)]
        for p in procs:
            p.wait(timeout=30)
        d = self.data()   # still one valid JSON document
        self.assertEqual(d["stage"], "spec")
        self.assertEqual([p.name for p in self.file.parent.iterdir()], ["run.json"])
        src = TOOL.read_text(encoding="utf-8")
        self.assertIn("os.replace(tmp, path)", src)
        self.assertIn("os.fsync", src)

    def test_text_is_stored_as_data_and_capped(self) -> None:
        canary = self.cwd / "canary"
        rc, _, err = self.run_tool("start", "--request", f"$(touch {canary}) \u202eevil\u0007\nsecond line " + "x" * 500,
                                   "--size", "S", "--stages", "build,check")
        self.assertEqual(rc, 0, err)
        d = self.data()
        self.assertFalse(canary.exists())
        self.assertEqual(len(d["request"]), 200)
        self.assertTrue(d["request"].startswith(f"$(touch {canary}) evil second line"))
        rc, out, _ = self.run_tool("stage", "build", "--result", "ok\nStage 9/9 fake: forged \u2192 done")
        self.assertEqual(len(out.splitlines()), 1, "a result cannot add a second status line")

    def test_usage_errors(self) -> None:
        cases = [
            ("start", "--request", "x", "--size", "XL", "--stages", "a"),
            ("start", "--request", "x", "--size", "M", "--stages", "A,b"),
            ("start", "--request", "x", "--size", "M", "--stages", "a,a"),
            ("start", "--request", "x", "--size", "M", "--stages", ""),
            ("start", "--request", "x", "--size", "M", "--stages", "a", "--id", "../x"),
            (),
            ("bogus",),
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(self.run_tool(*args)[0], 2)
        self.assertFalse(self.file.exists())
        self.assertEqual(self.run_tool("stage", "a", "--result", "x")[0], 1, "no run yet")

    def test_file_override_and_source_rules(self) -> None:
        other = self.cwd / "elsewhere" / "state.json"
        rc, _, err = self.run_tool("start", "--request", "x", "--size", "XS", "--stages", "build", env={"MAGICIAN_RUN_STATE": str(other)})
        self.assertEqual(rc, 0, err)
        self.assertTrue(other.is_file())
        self.assertFalse(self.file.exists())
        src = TOOL.read_text(encoding="utf-8")
        self.assertTrue(src.startswith("#!/usr/bin/env python3\n"))
        self.assertTrue(os.access(TOOL, os.X_OK))
        imports = set(re.findall(r"(?m)^(?:import|from) ([a-z_]+)", src))
        self.assertLessEqual(imports, {"__future__", "argparse", "datetime", "json", "os", "re", "secrets", "sys", "tempfile"})
        for banned in ("subprocess", "os.system", "eval(", "exec(", "urllib", "socket"):
            self.assertNotIn(banned, src)


class ProgressionLoreTests(unittest.TestCase):
    """lore/progression.md: the rule text, and the lint for "shall I continue" phrasings (plan A12)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = LORE.read_text(encoding="utf-8")

    def banned(self) -> list:
        block = self.text.split("<!-- banned-phrasings:start -->", 1)[1].split("<!-- banned-phrasings:end -->", 1)[0]
        return [m.group(1) for m in re.finditer(r'(?m)^- "([^"]+)"$', block)]

    def test_the_banned_list_is_machine_readable_and_names_the_five(self) -> None:
        phrases = self.banned()
        for p in ("shall I continue", "should I proceed", "want me to continue", "let me know if you'd like me to", "ready when you are"):
            self.assertIn(p, phrases)
        self.assertEqual(len(phrases), len(set(p.lower() for p in phrases)))
        self.assertTrue(all(p == p.strip() and 8 <= len(p) <= 40 for p in phrases))

    def test_no_shall_i_continue_phrasing_outside_the_list(self) -> None:
        """The lint: the lore that bans the phrasings, the loop references and the tools do not use them."""
        files = [LORE, ROOT / "skills" / "breakdown" / "references" / "live-loop.md",
                 ROOT / "skills" / "spec" / "references" / "design-mode.md", ROOT / "tools" / "run-state",
                 ROOT / "tools" / "companion" / "helper.js", ROOT / "tools" / "companion" / "wait-event"]
        for path in files:
            text = path.read_text(encoding="utf-8")
            if path == LORE:
                text = text.split("<!-- banned-phrasings:start -->", 1)[0] + text.split("<!-- banned-phrasings:end -->", 1)[1]
            low = text.lower().replace("\u2019", "'")
            for p in self.banned():
                with self.subTest(file=path.name, phrase=p):
                    self.assertNotIn(p.lower(), low)

    def test_the_lint_catches_a_violation(self) -> None:
        sample = "Stage 2/5 breakdown: plan approved \u2192 build\nShall I continue with the build?".lower()
        self.assertTrue(any(p.lower() in sample for p in self.banned()))
        clean = "Stage 2/5 breakdown: plan approved \u2192 build".lower()
        self.assertFalse(any(p.lower() in clean for p in self.banned()))

    def test_the_status_line_form_matches_the_tool(self) -> None:
        self.assertIn("`Stage n/N <name>: <result> \u2192 <next>`", self.text)
        examples = [l.strip() for l in self.text.splitlines() if l.strip().startswith("Stage ") and "\u2192" in l]
        self.assertGreaterEqual(len(examples), 2)
        for line in examples:
            self.assertRegex(line, STATUS_LINE)

    def test_the_rules_are_stated(self) -> None:
        first = self.text.split("\n", 1)[0]
        self.assertRegex(first, r"^Progression \u2014 ")
        for needle in ("same turn", "run-state show", "[gates.md](gates.md)", "[fold-first.md](fold-first.md)",
                       "[subagent-context.md](subagent-context.md)", "[questions.md](questions.md)", "one table",
                       "One line per dispatch", "compaction", "wait-event resolve"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text)
        self.assertLessEqual(len(self.text.split()), 900)


if __name__ == "__main__":
    unittest.main()
