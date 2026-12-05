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
        self.assertLessEqual(imports, {"__future__", "argparse", "datetime", "json", "os", "re", "secrets", "sys",
                                       "tempfile", "time"})
        for banned in ("subprocess", "os.system", "eval(", "exec(", "urllib", "socket"):
            self.assertNotIn(banned, src)


class FinalReviewTests(RunStateTests):
    """Final review K4, S7b, S9c, W1/A16 and the A6 guarantee for run-state."""

    def git(self, *args: str, cwd: Path | None = None) -> str:
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@example.test", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")
        p = subprocess.run(["git", *args], cwd=cwd or self.cwd, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def repo(self, ignore: str | None = ".workspace/local/\n") -> None:
        self.git("init", "-q", "-b", "main", ".")
        (self.cwd / "app.py").write_text("x = 1\n", encoding="utf-8")
        if ignore is not None:
            (self.cwd / ".gitignore").write_text(ignore, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")

    # K4
    def test_a_result_for_a_stage_that_is_not_current_is_refused_unless_forced(self) -> None:
        self.start()
        rc, out, err = self.run_tool("stage", "breakdown", "--result", "plan approved")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("the current stage is spec", err)
        self.assertIn("--force", err)
        self.assertEqual([s["status"] for s in self.data()["stages"]], ["running", "pending", "pending", "pending", "pending"])
        rc, out, err = self.run_tool("stage", "breakdown", "--result", "plan approved", "--force")
        self.assertEqual((rc, err), (0, ""))
        self.assertRegex(out.strip(), STATUS_LINE)
        d = self.data()
        self.assertEqual([s["status"] for s in d["stages"]], ["skipped", "done", "running", "pending", "pending"])
        self.assertEqual(d["stage"], "build")
        # the critic's sequence: the last stage finished out of order never leaves a stage `running`
        rc, _, _ = self.run_tool("stage", "land", "--result", "PR opened")
        self.assertEqual(rc, 1)
        self.assertEqual(self.data()["status"], "running")
        self.assertEqual(self.run_tool("stage", "land", "--result", "PR opened", "--force")[0], 0)
        d = self.data()
        self.assertEqual(d["status"], "done")
        self.assertNotIn("running", [s["status"] for s in d["stages"]])
        self.assertEqual([s["status"] for s in d["stages"]], ["skipped", "done", "skipped", "skipped", "done"])

    def test_parallel_writers_lose_nothing(self) -> None:
        self.start()
        e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        e.pop("MAGICIAN_RUN_STATE", None)
        procs = [subprocess.Popen([sys.executable, "-I", str(TOOL), "gate", f"g{i}", "--object", f"object {i}"],
                                  cwd=self.cwd, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for i in range(8)]
        for p in procs:
            _, err = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, err)
        self.assertEqual(sorted(g["name"] for g in self.data()["gates"]), [f"g{i}" for i in range(8)])
        self.assertEqual(sorted(p.name for p in self.file.parent.iterdir()), ["run.json"], "no lock or temp file left")

    def test_a_stale_lock_does_not_block_and_a_held_lock_is_reported(self) -> None:
        self.start()
        lock = self.file.parent / "run.json.lock"
        lock.write_text("", encoding="utf-8")
        old = os.path.getmtime(lock) - 120
        os.utime(lock, (old, old))
        self.assertEqual(self.run_tool("gate", "a", "--object", "x")[0], 0, "a lock older than 30 s is a dead writer's")
        lock.write_text("", encoding="utf-8")
        rc, _, err = self.run_tool("gate", "b", "--object", "x", env={"MAGICIAN_RUN_STATE_LOCK_WAIT": "0.3"})
        self.assertEqual(rc, 1)
        self.assertIn("another run-state command holds", err)
        self.assertNotIn("Traceback", err)

    # K4 + S9c
    def test_a_damaged_record_is_reported_without_a_traceback(self) -> None:
        self.file.parent.mkdir(parents=True)
        damaged = ('{"stages": [1, 2]}', '{"stages": [{"name": 5, "status": "running"}]}', "not json",
                   '{"stages": [{"name": "spec"}]}', '{"stages": [{"name": "spec", "status": "odd", "result": null}]}',
                   '{"stages": "spec"}', "[]", '{"run_id": 7, "stages": [{"name": "a", "status": "running", "result": {}}]}')
        for text in damaged:
            self.file.write_text(text, encoding="utf-8")
            for args, want in ((("show",), 1), (("show", "--json"), 1), (("show", "--line"), 0),
                               (("stage", "spec", "--result", "x"), 1), (("gate", "g", "--object", "o"), 1),
                               (("done",), 1)):
                with self.subTest(text=text, args=args):
                    rc, out, err = self.run_tool(*args)
                    self.assertEqual(rc, want, err)
                    self.assertNotIn("Traceback", err)
                    self.assertEqual(out, "")
                    if want:
                        self.assertIn("run-state:", err)
            self.assertEqual(self.file.read_text(encoding="utf-8"), text, "a damaged record is never rewritten")
        self.assertEqual(self.start("--force")[0], 0, "start --force replaces a damaged record")

    # S7b
    def test_file_outside_workspace_local_is_refused(self) -> None:
        victim = self.cwd / "victim.rc"
        victim.write_text("export KEEP=1\n", encoding="utf-8")
        outside = Path(tempfile.mkdtemp(dir=self._tmp.name)) / "x.json"
        for target in (str(victim), "victim.rc", str(outside), "../x.json", ".workspace/local/../../victim.rc",
                       ".workspace/shared/run.json"):
            with self.subTest(target=target):
                rc, _, err = self.start("--file", target)
                self.assertEqual(rc, 2)
                self.assertIn("--file must be inside .workspace/local/", err)
        self.assertEqual(victim.read_text(encoding="utf-8"), "export KEEP=1\n")
        self.assertFalse(outside.exists())
        (self.cwd / ".workspace" / "local").mkdir(parents=True, exist_ok=True)
        os.symlink(self.cwd, self.cwd / ".workspace" / "local" / "out")
        self.assertEqual(self.start("--file", ".workspace/local/out/victim.rc")[0], 2, "not through a link either")
        self.assertEqual(victim.read_text(encoding="utf-8"), "export KEEP=1\n")
        rc, _, err = self.start("--file", ".workspace/local/other-run.json")
        self.assertEqual(rc, 0, err)
        self.assertTrue((self.cwd / ".workspace" / "local" / "other-run.json").is_file())

    # W1 / A16
    @unittest.skipUnless(__import__("shutil").which("git"), "git is not installed")
    def test_a_linked_worktree_uses_the_main_checkouts_record(self) -> None:
        self.repo()
        self.assertEqual(self.start()[0], 0)
        self.assertEqual(self.run_tool("stage", "spec", "--result", "brief approved")[0], 0)
        self.assertEqual(self.run_tool("stage", "breakdown", "--result", "plan approved")[0], 0)
        wt = self.cwd.parent / (self.cwd.name + "-wt")
        self.git("worktree", "add", "-q", str(wt), "-b", "feature/x")
        try:
            e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            e.pop("MAGICIAN_RUN_STATE", None)

            def in_wt(*args: str, cwd: Path = wt):
                p = subprocess.run([sys.executable, "-I", str(TOOL), *args], cwd=cwd, env=e, capture_output=True,
                                   text=True, encoding="utf-8", timeout=30, check=False)
                return p.returncode, p.stdout, p.stderr

            rc, out, err = in_wt("stage", "build", "--result", "7 of 7 tasks done")
            self.assertEqual((rc, err), (0, ""))
            self.assertEqual(out, "Stage 3/5 build: 7 of 7 tasks done \u2192 check\n")
            self.assertEqual(self.data()["stage"], "check", "the main checkout's record moved")
            self.assertFalse((wt / ".workspace").exists(), "nothing is written in the worktree")
            (wt / "pkg").mkdir()
            rc, out, _ = in_wt("show", cwd=wt / "pkg")
            self.assertEqual(rc, 0)
            self.assertIn("Current: stage 4/5 check", out)
            self.assertEqual(in_wt("gate", "ship", "--object", "PR summary")[0], 0)
            self.assertEqual([g["name"] for g in self.data()["gates"]], ["ship"])
            rc, _, err = in_wt("start", "--request", "x", "--size", "S", "--stages", "build", "--file",
                               ".workspace/local/w.json")
            self.assertEqual(rc, 0, err)
            self.assertTrue((self.cwd / ".workspace" / "local" / "w.json").is_file(), "--file is read against the main checkout")
        finally:
            self.git("worktree", "remove", "--force", str(wt))

    # A6 / A16: the state folder is kept out of git without touching .gitignore
    @unittest.skipUnless(__import__("shutil").which("git"), "git is not installed")
    def test_state_is_excluded_locally_when_git_does_not_ignore_it(self) -> None:
        self.repo(ignore=None)
        self.assertEqual(self.start()[0], 0)
        self.assertEqual(self.git("status", "--porcelain"), "", "the record is not an untracked file")
        self.assertFalse((self.cwd / ".gitignore").exists(), ".gitignore is never created or edited")
        exclude = (self.cwd / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertEqual(exclude.count("/.workspace/local/\n"), 1)
        self.run_tool("gate", "g", "--object", "o")
        self.assertEqual((self.cwd / ".git" / "info" / "exclude").read_text(encoding="utf-8"), exclude, "added once")

    @unittest.skipUnless(__import__("shutil").which("git"), "git is not installed")
    def test_an_ignore_rule_in_gitignore_leaves_the_exclude_file_alone(self) -> None:
        for rule in (".workspace/local/\n", ".workspace/\n", "/.workspace\n"):
            with self.subTest(rule=rule):
                self._tmp.cleanup()
                self._tmp = tempfile.TemporaryDirectory()
                self.cwd = Path(self._tmp.name)
                self.file = self.cwd / ".workspace" / "local" / "run.json"
                self.repo(ignore=rule)
                info = self.cwd / ".git" / "info" / "exclude"
                before = info.read_text(encoding="utf-8") if info.exists() else None
                self.assertEqual(self.start()[0], 0)
                self.assertEqual(info.read_text(encoding="utf-8") if info.exists() else None, before)
                self.assertEqual((self.cwd / ".gitignore").read_text(encoding="utf-8"), rule)

    def test_help_states_the_rules(self) -> None:
        doc = TOOL.read_text(encoding="utf-8").split('"""')[1]
        for needle in ("linked git worktree", "main checkout", "--force", ".git/info/exclude", "inside .workspace/local/",
                       "run.json.lock"):
            self.assertIn(needle, doc)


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
