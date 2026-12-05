"""Contract for `tools/evidence`: one verification run per commit (flow critique F14).

Each test builds a temporary git repository and drives the tool as a subprocess. The clock comes
from MAGICIAN_EVIDENCE_NOW, so expiry needs no sleep. What is pinned: a passing row is fresh only
for the code it ran on (head plus the content of every changed or untracked, unignored file); a
failed run never counts; nothing older than 24 hours counts; the tool runs no command itself;
outside git it answers "no evidence" with exit 1; the record is a local file under
`.workspace/local/` that survives a corrupt line.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "evidence"
T0 = 1_800_000_000
RECORD = Path(".workspace") / "local" / "evidence.jsonl"


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class EvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.tmp),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}
        self.git("init", "-q", ".")
        (self.repo / ".gitignore").write_text(".workspace/local/\n.env\n", encoding="utf-8")
        (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        p = subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def ev(self, *args: str, at: int = T0, cwd: Path | None = None) -> subprocess.CompletedProcess:
        env = dict(self.env, MAGICIAN_EVIDENCE_NOW=str(at))
        return subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd or self.repo, env=env,
                              capture_output=True, text=True, timeout=60)

    def record(self, kind: str = "tests", cmd: str = "pytest -q", code: int = 0, at: int = T0, **kw) -> None:
        extra = ["--summary", kw["summary"]] if "summary" in kw else []
        p = self.ev("record", "--kind", kind, "--cmd", cmd, "--exit", str(code), *extra, at=at)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def rows(self) -> list[dict]:
        return [json.loads(l) for l in (self.repo / RECORD).read_text(encoding="utf-8").splitlines()]

    # ── the happy path and the label ──
    def test_record_then_check_is_fresh_and_labelled_as_a_claim(self) -> None:
        self.assertEqual(self.ev("check").returncode, 1, "nothing recorded yet")
        self.record(summary="12 passed")
        p = self.ev("check", "--kind", "tests", at=T0 + 600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("Recorded by this session", p.stdout)
        self.assertIn("tests: fresh for this commit (ran ", p.stdout)
        self.assertIn("`pytest -q`", p.stdout)
        self.assertIn("12 passed", p.stdout)
        self.assertEqual(self.ev("check", at=T0 + 600).returncode, 0, "no --kind asks for tests")

    def test_record_is_a_local_file_under_workspace_local(self) -> None:
        self.record()
        self.assertTrue((self.repo / RECORD).is_file())
        self.assertEqual(self.git("status", "--porcelain").strip(), "", "the record is ignored, never committed")
        row = self.rows()[0]
        self.assertEqual(row["head"], self.git("rev-parse", "HEAD").strip())
        self.assertEqual({"v", "ts", "kind", "cmd", "exit", "summary", "head", "tree", "wt"}, set(row))
        self.assertEqual(row["wt"], str(self.repo), "the worktree the check ran in")
        self.assertEqual(sorted(p.name for p in (self.repo / RECORD).parent.iterdir()), ["evidence.jsonl"])

    def test_the_tool_never_runs_the_command(self) -> None:
        marker = self.tmp / "ran"
        self.record(cmd=f"touch {marker}")
        self.ev("check")
        self.ev("show")
        self.assertFalse(marker.exists())
        src = TOOL.read_text(encoding="utf-8")
        self.assertNotIn("shell=True", src)
        self.assertNotIn("os.system", src)
        self.assertEqual(src.count("subprocess.run("), 1, "one call site, and it runs git")
        self.assertIn('subprocess.run(["git", "-C", root, *args]', src)

    # ── what makes a row stale ──
    def test_edit_to_a_tracked_file_is_tree_changed(self) -> None:
        self.record()
        (self.repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        p = self.ev("check", "--kind", "tests")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: stale (tree changed", p.stdout)
        (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(self.ev("check").returncode, 0, "the same content again is the same tree")

    def test_new_commit_is_head_moved(self) -> None:
        self.record()
        (self.repo / "app.py").write_text("x = 2\n", encoding="utf-8")
        self.git("commit", "-q", "-am", "two")
        p = self.ev("check", "--kind", "tests")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: stale (head moved", p.stdout)

    def test_untracked_source_file_changes_the_tree(self) -> None:
        self.record()
        (self.repo / "new_module.py").write_text("y = 1\n", encoding="utf-8")
        p = self.ev("check")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tree changed", p.stdout)
        self.record()
        self.assertEqual(self.ev("check").returncode, 0)
        (self.repo / "new_module.py").write_text("y = 2\n", encoding="utf-8")
        self.assertEqual(self.ev("check").returncode, 1, "the content of an untracked file is hashed")

    def test_ignored_file_is_the_documented_gap(self) -> None:
        self.record()
        (self.repo / ".env").write_text("A=1\n", encoding="utf-8")
        self.assertEqual(self.ev("check").returncode, 0)
        self.assertIn("ignores", TOOL.read_text(encoding="utf-8"))

    def test_staging_alone_changes_nothing_and_an_exact_commit_keeps_the_row(self) -> None:
        (self.repo / "app.py").write_text("x = 3\n", encoding="utf-8")
        (self.repo / "added.py").write_text("z = 1\n", encoding="utf-8")
        self.record()
        self.git("add", "-A")
        self.assertEqual(self.ev("check").returncode, 0, "staging is not a content change")
        self.git("commit", "-q", "-m", "exactly what the suite ran on")
        p = self.ev("check")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("committed since, same content", p.stdout)
        (self.repo / "app.py").write_text("x = 4\n", encoding="utf-8")
        self.assertEqual(self.ev("check").returncode, 1)

    def test_mode_change_and_deletion_change_the_tree(self) -> None:
        self.record()
        os.chmod(self.repo / "app.py", 0o755)
        if self.git("status", "--porcelain").strip():
            self.assertEqual(self.ev("check").returncode, 1)
        os.chmod(self.repo / "app.py", 0o644)
        self.assertEqual(self.ev("check").returncode, 0)
        (self.repo / "app.py").unlink()
        self.assertEqual(self.ev("check").returncode, 1)

    # ── only a passing, recent run counts ──
    def test_failing_run_never_counts(self) -> None:
        self.record(code=1)
        p = self.ev("check", "--kind", "tests")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: last run failed (exit 1", p.stdout)
        self.record(code=0, at=T0 + 10)
        self.assertEqual(self.ev("check", at=T0 + 20).returncode, 0, "a later pass on the same code counts")
        self.record(code=2, at=T0 + 30)
        self.assertEqual(self.ev("check", at=T0 + 40).returncode, 1, "the newest run for this code decides")

    def test_expiry_after_24_hours_and_max_age(self) -> None:
        self.record()
        self.assertEqual(self.ev("check", at=T0 + 24 * 3600 - 5).returncode, 0)
        p = self.ev("check", at=T0 + 24 * 3600 + 5)
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: expired", p.stdout)
        self.assertEqual(self.ev("check", "--max-age", "1h", at=T0 + 3500).returncode, 0)
        self.assertEqual(self.ev("check", "--max-age", "1h", at=T0 + 3700).returncode, 1)
        self.assertEqual(self.ev("check", "--max-age", "30m", at=T0 + 1900).returncode, 1)
        self.assertEqual(self.ev("check", "--max-age", "72h", at=T0 + 25 * 3600).returncode, 1,
                         "--max-age never exceeds 24 hours")
        self.assertEqual(self.ev("check", "--max-age", "soon").returncode, 2)
        self.assertEqual(self.ev("check", at=T0 - 3600).returncode, 1, "a row from the future does not count")

    def test_two_kinds_required_one_missing_names_it(self) -> None:
        self.record(kind="tests")
        p = self.ev("check", "--kind", "tests", "--kind", "lint")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: fresh", p.stdout)
        self.assertIn("lint: no evidence (never recorded)", p.stdout)
        self.assertIn("no fresh evidence for: lint.", p.stdout)
        self.assertEqual(self.ev("check", "--kind", "tests,lint").returncode, 1, "a comma list is the same")
        self.record(kind="lint", cmd="ruff check .")
        self.assertEqual(self.ev("check", "--kind", "tests", "--kind", "lint").returncode, 0)

    def test_no_kind_asks_for_tests_and_every_kind_on_record(self) -> None:
        self.record(kind="lint", cmd="ruff check .")
        p = self.ev("check")
        self.assertEqual(p.returncode, 1)
        self.assertIn("tests: no evidence", p.stdout)
        self.record(kind="tests")
        self.assertEqual(self.ev("check").returncode, 0)
        (self.repo / "app.py").write_text("x = 5\n", encoding="utf-8")
        self.record(kind="tests")
        p = self.ev("check")
        self.assertEqual(p.returncode, 1, "lint ran on the old tree")
        self.assertIn("lint: stale (tree changed", p.stdout)

    # ── robustness ──
    def test_outside_git_is_no_evidence_without_an_error(self) -> None:
        plain = self.tmp / "plain"
        plain.mkdir()
        env_git_off = {"GIT_CEILING_DIRECTORIES": str(self.tmp)}
        self.env.update(env_git_off)
        for args in (["check"], ["check", "--kind", "tests"], ["show"], ["clear"],
                     ["record", "--kind", "tests", "--cmd", "pytest", "--exit", "0"]):
            with self.subTest(args=args):
                p = self.ev(*args, cwd=plain)
                self.assertEqual(p.returncode, 1)
                self.assertIn("no evidence", p.stdout)
                self.assertEqual(p.stderr, "")
        self.assertEqual(list(plain.iterdir()), [], "nothing is written outside a repository")

    def test_corrupt_lines_are_skipped(self) -> None:
        self.record()
        path = self.repo / RECORD
        good = path.read_text(encoding="utf-8")
        path.write_text('{"kind": "tests", "exit": 0\n' + "not json\n" + '["a list"]\n'
                        + '{"kind": "tests", "exit": "0", "ts": 1, "cmd": "x", "head": "h", "tree": "t"}\n'
                        + good + '{"torn": ', encoding="utf-8")
        p = self.ev("check")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        self.record(kind="lint", cmd="ruff check .")  # appended after the torn line, on its own line
        self.assertEqual(self.ev("check", "--kind", "tests,lint").returncode, 0)
        self.assertEqual(self.ev("show").returncode, 0)

    def test_text_fields_are_cleaned_and_capped(self) -> None:
        self.record(cmd="pytest\n\x1b[31m -q‮", summary="s" * 500)
        row = self.rows()[0]
        self.assertEqual(row["cmd"], "pytest [31m -q")
        self.assertEqual(len(row["summary"]), 200)
        self.assertNotIn("\x1b", self.ev("check").stdout)

    def test_show_clear_and_usage_errors(self) -> None:
        self.assertEqual(self.ev("show").returncode, 1)
        self.record()
        self.record(kind="build", cmd="npm run build", code=1)
        p = self.ev("show")
        self.assertEqual(p.returncode, 0)
        self.assertIn("fresh", p.stdout)
        self.assertIn("failed (exit 1)", p.stdout)
        p = self.ev("clear")
        self.assertEqual(p.returncode, 0)
        self.assertIn("cleared 2 rows", p.stdout)
        self.assertFalse((self.repo / RECORD).exists())
        self.assertEqual(self.ev("check").returncode, 1)
        for bad in (["record", "--kind", "deploy", "--cmd", "x", "--exit", "0"],
                    ["record", "--kind", "tests", "--exit", "0"],
                    ["record", "--kind", "tests", "--cmd", "x", "--exit", "ok"],
                    ["check", "--kind", "nope"], ["check", "--run"], ["frobnicate"]):
            with self.subTest(args=bad):
                self.assertEqual(self.ev(*bad).returncode, 2)
        self.assertFalse((self.repo / RECORD).exists(), "a usage error writes nothing")

    def test_old_rows_are_dropped_on_write_and_a_subfolder_uses_the_repo_root(self) -> None:
        self.record(at=T0)
        self.record(kind="lint", cmd="ruff check .", at=T0 + 8 * 24 * 3600)
        self.assertEqual([r["kind"] for r in self.rows()], ["lint"], "rows older than 7 days go at the next write")
        sub = self.repo / "pkg"
        sub.mkdir()
        p = self.ev("record", "--kind", "tests", "--cmd", "pytest", "--exit", "0", cwd=sub)
        self.assertEqual(p.returncode, 0)
        self.assertFalse((sub / ".workspace").exists())
        self.assertEqual(len(self.rows()), 2)

    def test_a_record_git_does_not_ignore_is_excluded_locally(self) -> None:
        """A6/A16: when /setup never ran, the record is still kept out of git: the rule goes into
        .git/info/exclude, a local file, and .gitignore is not touched."""
        (self.repo / ".gitignore").write_text(".env\n", encoding="utf-8")
        self.git("commit", "-q", "-am", "no ignore rule")
        p = self.ev("record", "--kind", "tests", "--cmd", "pytest", "--exit", "0")
        self.assertEqual(p.returncode, 0)
        self.assertIn("was added to .git/info/exclude", p.stderr)
        self.assertEqual((self.repo / ".gitignore").read_text(encoding="utf-8"), ".env\n")
        exclude = (self.repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertEqual(exclude.count("/.workspace/local/\n"), 1)
        self.assertEqual(self.git("status", "--porcelain"), "", "the record is not an untracked file")
        self.assertEqual(self.ev("check").returncode, 0, "the record itself is never part of the tree hash")
        again = self.ev("record", "--kind", "lint", "--cmd", "ruff check .", "--exit", "0")
        self.assertEqual(again.stderr, "", "added once")
        self.assertEqual((self.repo / ".git" / "info" / "exclude").read_text(encoding="utf-8"), exclude)

    def test_an_ignored_record_changes_no_git_file(self) -> None:
        info = self.repo / ".git" / "info" / "exclude"
        before = info.read_text(encoding="utf-8") if info.exists() else None
        p = self.ev("record", "--kind", "tests", "--cmd", "pytest", "--exit", "0")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(info.read_text(encoding="utf-8") if info.exists() else None, before)

    # ── a linked worktree (final review W1 / A16) ──
    def test_a_linked_worktree_shares_the_record_and_keeps_its_own_tree(self) -> None:
        wt = self.tmp / "repo-wt"
        self.git("worktree", "add", "-q", str(wt), "-b", "feature/x")
        self.record(cmd="pytest -q main")                      # in the main checkout, at commit one
        (wt / "app.py").write_text("x = 2\n", encoding="utf-8")  # the worktree's tree now differs
        p = self.ev("check", cwd=wt)
        self.assertEqual(p.returncode, 1, "the main checkout's row does not hold for the worktree's edit")
        self.assertIn("tests: stale (tree changed", p.stdout)
        p = self.ev("record", "--kind", "tests", "--cmd", "pytest -q wt", "--exit", "0", cwd=wt)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((wt / ".workspace").exists(), "the record stays in the main checkout")
        rows = self.rows()
        self.assertEqual([r["cmd"] for r in rows], ["pytest -q main", "pytest -q wt"])
        self.assertEqual((rows[0]["wt"], rows[1]["wt"]), (str(self.repo), str(wt)))
        self.assertNotEqual(rows[0]["tree"], rows[1]["tree"], "each row hashes the tree of the worktree it ran in")
        found = self.ev("check", cwd=wt)
        self.assertEqual(found.returncode, 0, found.stdout)
        self.assertIn("`pytest -q wt`", found.stdout)
        main = self.ev("check")
        self.assertEqual(main.returncode, 0)
        self.assertIn("`pytest -q main`", main.stdout, "the main checkout still matches its own row")
        self.assertNotIn("pytest -q wt", main.stdout)
        # a commit in the worktree: head and tree are the worktree's, never the main checkout's
        subprocess.run(["git", "commit", "-q", "-am", "two"], cwd=wt, env=self.env, check=True, capture_output=True)
        (wt / "pkg").mkdir()
        p = self.ev("record", "--kind", "lint", "--cmd", "ruff wt", "--exit", "0", cwd=wt / "pkg")
        self.assertEqual(p.returncode, 0, p.stderr)
        wt_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, env=self.env, capture_output=True, text=True).stdout.strip()
        self.assertEqual(self.rows()[-1]["head"], wt_head)
        self.assertNotEqual(wt_head, self.git("rev-parse", "HEAD").strip())
        self.assertEqual(self.ev("check", "--kind", "lint", cwd=wt).returncode, 0)
        refused = self.ev("check", "--kind", "lint")
        self.assertEqual(refused.returncode, 1, "a worktree's row is not accepted for the main checkout's different tree")
        self.assertIn("lint: stale (head moved", refused.stdout)
        self.assertIn("pytest -q wt", self.ev("show", cwd=wt).stdout)
        # the same content checked out elsewhere is the same code: the row holds and names its worktree
        self.git("merge", "-q", "--ff-only", "feature/x")
        same = self.ev("check", "--kind", "lint")
        self.assertEqual(same.returncode, 0, same.stdout)
        self.assertIn(f"recorded in the worktree {wt}, same content", same.stdout)

    def test_tool_is_stdlib_python_and_executable(self) -> None:
        src = TOOL.read_text(encoding="utf-8")
        self.assertTrue(src.startswith("#!/usr/bin/env python3\n"))
        self.assertTrue(os.access(TOOL, os.X_OK))
        for banned in ("import requests", "urllib", "socket", "http.client"):
            self.assertNotIn(banned, src)
        p = self.ev("help")
        self.assertEqual(p.returncode, 0)
        for word in ("record", "check", "show", "clear", "Known gaps", "never runs a command"):
            self.assertIn(word, p.stdout)


if __name__ == "__main__":
    unittest.main()
