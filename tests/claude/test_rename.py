"""The 6.0 skill rename.

6.0 renamed 20 of the 25 skills, merged two more (scrutinize into critique, weave into build) and
removed the old names (no alias). 23 skills are left. These tests hold the result:

  a  the skill folders are exactly EXPECTED_SKILLS (edit that one constant when skills merge);
  b  no old slash name is left in skills/, lore/, agents/, the hints scripts/pattern-detect.sh
     routes to, or the README outside its "Upgrading to ..." sections;
  c  every SKILL.md `name:` equals its folder;
  d  scripts/pattern-detect.sh answers a prompt that starts with an old name with one line that
     names the new one.

Agent names did not change: `magician:sentinel` is the security agent, so only `/sentinel` (the old
skill) is checked. `/statusline` is Claude Code's own command, so only `magician:statusline` is.
Run: python3 -m unittest tests/claude/test_rename.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
BASH = shutil.which("bash")

# Old name -> new name, as released in 6.0.
RENAMED = {
    "manifest": "deliver", "almanac": "setup", "magic": "research", "conjure": "spec",
    "blueprint": "breakdown", "portal": "worktree", "ward": "tdd", "certify": "check", "seal": "land",
    "unravel": "diagnose", "accelerate": "perf", "autopsy": "postmortem", "deploy": "ci-pipeline",
    "inscribe": "make-skill", "chronicle": "remember", "transmute": "migrate",
    "statusline": "status-bar", "sentinel": "security-scan", "divine": "critique", "orchestrate": "build",
}
UNCHANGED = ("jira", "confluence", "knowledge-graph")
# Merged in 6.0: old name -> (the skill that holds it now, what to type instead).
MERGED = {"scrutinize": ("critique", "critique --fix"), "weave": ("build", "build")}
# The one constant a later merge of skills edits.
EXPECTED_SKILLS = frozenset(RENAMED.values()) | frozenset(UNCHANGED)
GONE = {**RENAMED, **{old: new for old, (new, _) in MERGED.items()}}

_SLASH = "|".join(sorted(n for n in GONE if n != "statusline"))
_PREFIXED = "|".join(sorted(n for n in GONE if n != "sentinel"))
# `/old` as a command (not a path segment such as ${CLAUDE_PLUGIN_DATA}/chronicle/ or deploy/prod.yaml),
# `magician:old` as a skill id, and `skills/old` as a folder.
OLD_REFERENCE = re.compile(
    rf"(?<![\w./}}$-])/(?:{_SLASH})\b(?![\w/-]|\.\w)"
    rf"|magician:(?:{_PREFIXED})\b(?![\w-])"
    rf"|(?<![\w.-])skills/(?:{'|'.join(sorted(GONE))})(?=/|\b)(?![\w-])")
UPGRADING = re.compile(r"(?ms)^## Upgrading (?:to|from) [^\n]*\n.*?(?=^## |\Z)")


def old_references(text: str) -> list[str]:
    return [f"{text.count(chr(10), 0, m.start()) + 1}: {m.group(0)}" for m in OLD_REFERENCE.finditer(text)]


def frontmatter_name(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---":
        return ""
    for line in lines[1:]:
        if line == "---":
            break
        if line.startswith("name:"):
            return line[len("name:"):].strip()
    return ""


class SkillFolderTests(unittest.TestCase):
    def test_skill_folders_are_exactly_the_expected_set(self) -> None:
        self.assertEqual(len(RENAMED), 20)
        self.assertEqual(len(set(RENAMED.values())), 20, "two old names map to one new name")
        found = {p.name for p in SKILLS.iterdir() if p.is_dir()}
        self.assertEqual(found, set(EXPECTED_SKILLS))
        self.assertEqual(len(found), 23)
        self.assertFalse(found & set(GONE), "an old skill folder is back")
        for old, (new, typed) in MERGED.items():
            self.assertIn(new, EXPECTED_SKILLS, f"{old} merged into a skill that does not exist")
            self.assertTrue(typed.startswith(new))

    def test_name_equals_folder(self) -> None:
        for folder in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
            with self.subTest(skill=folder.name):
                self.assertEqual(frontmatter_name(folder / "SKILL.md"), folder.name)


class NoOldNameTests(unittest.TestCase):
    def test_the_pattern_finds_old_references_and_skips_look_alikes(self) -> None:
        for text in ("run /conjure first", "`/magician:seal`", "(/sentinel)", "magician:divine skill",
                     "see skills/ward/SKILL.md", "Next: /deploy.", "Run `/scrutinize`.", "use `/weave` on the plan",
                     "magician:weave skill", "skills/scrutinize/SKILL.md", "skills/weave/references/template.md"):
            with self.subTest(text=text):
                self.assertTrue(old_references(text))
        for text in ("${CLAUDE_PLUGIN_DATA}/chronicle/x.json", "cat deploy/prod.yaml", "CI/deploy impact",
                     "`magician:sentinel` (security)", "the built-in /statusline command", "/spec then /land",
                     ".claude/skills/deploy-check/SKILL.md", "scripts/chronicle-stop.sh", "/deploy.sh prod",
                     "/critique --fix", "| scrutinize | Close without a fix |", "interweave the two lists"):
            with self.subTest(text=text):
                self.assertEqual(old_references(text), [])

    def test_skills_lore_and_agents_hold_no_old_name(self) -> None:
        for top in ("skills", "lore", "agents"):
            for path in sorted((ROOT / top).rglob("*")):
                if not path.is_file() or path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico"}:
                    continue
                with self.subTest(file=path.relative_to(ROOT).as_posix()):
                    self.assertEqual(old_references(path.read_text(encoding="utf-8", errors="replace")), [])

    def test_readme_names_old_skills_only_in_its_upgrade_sections(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(old_references(UPGRADING.sub("", readme)), [])
        m = re.search(r"(?ms)^## Upgrading to 6\.0\n(.*?)(?=^## )", readme)
        self.assertIsNotNone(m, "README has no \"Upgrading to 6.0\" section")
        rows = dict(re.findall(r"(?m)^\| `/([a-z-]+)` \| `/([a-z-]+(?: --fix)?)` \|$", m.group(1)))
        self.assertEqual(rows, {**RENAMED, **{old: typed for old, (_, typed) in MERGED.items()}})

    def test_pattern_detect_routes_only_to_current_skills(self) -> None:
        script = (ROOT / "scripts" / "pattern-detect.sh").read_text(encoding="utf-8")
        routed = re.findall(r"\bSKILL=([a-z][a-z-]*)", script)
        self.assertGreaterEqual(len(routed), 10)
        for name in routed:
            with self.subTest(skill=name):
                self.assertIn(name, EXPECTED_SKILLS)
        hints = re.findall(r'\bMSG="(Magician: [^"]*)"', script)
        self.assertGreaterEqual(len(hints), 10)
        for hint in hints:
            with self.subTest(hint=hint[:60]):
                self.assertEqual(old_references(hint), [])
                for name in re.findall(r"magician:([a-z][a-z-]*)", hint):
                    self.assertIn(name, EXPECTED_SKILLS)


@unittest.skipUnless(BASH, "bash not found")
class RenameHintTests(unittest.TestCase):
    def hint(self, prompt: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": os.environ.get("PATH", ""), "HOME": tmp, "CLAUDE_PLUGIN_DATA": str(Path(tmp) / "data")}
            proc = subprocess.run([BASH, str(ROOT / "scripts" / "pattern-detect.sh")],
                                  input=json.dumps({"session_id": "s1", "prompt": prompt}),
                                  capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        if not proc.stdout:
            return ""
        return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_old_slash_name_gets_the_new_name(self) -> None:
        for prompt, old in (("/conjure a settings page", "conjure"), ("/magician:orchestrate", "orchestrate"),
                            ("/ward task 3 of the plan", "ward")):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.hint(prompt), f"magician 6.0 renamed /{old} to /{RENAMED[old]}")

    def test_a_merged_skill_name_gets_what_to_type_instead(self) -> None:
        self.assertEqual(self.hint("/scrutinize main"), "magician 6.0 renamed /scrutinize to /critique --fix")
        self.assertEqual(self.hint("/magician:scrutinize"), "magician 6.0 renamed /scrutinize to /critique --fix")
        self.assertEqual(self.hint("/weave implement these 12 tickets"), "magician 6.0 renamed /weave to /build")
        self.assertEqual(self.hint("/magician:weave"), "magician 6.0 renamed /weave to /build")

    def test_a_batch_request_is_routed_to_build(self) -> None:
        hint = self.hint("please implement all of these tickets for the billing epic")
        self.assertIn("magician:build", hint)
        self.assertNotIn("weave", hint)

    def test_the_map_in_the_script_is_the_released_map(self) -> None:
        for old, new in RENAMED.items():
            if old == "statusline":   # bare /statusline is Claude Code's own command
                self.assertEqual(self.hint("/statusline"), "")
                self.assertEqual(self.hint("/magician:statusline"),
                                 "magician 6.0 renamed /magician:statusline to /magician:status-bar")
                continue
            with self.subTest(old=old):
                self.assertEqual(self.hint(f"/{old}"), f"magician 6.0 renamed /{old} to /{new}")

    def test_current_names_get_no_rename_line(self) -> None:
        for name in sorted(EXPECTED_SKILLS):
            with self.subTest(name=name):
                self.assertNotIn("renamed", self.hint(f"/{name} the reports page export"))


if __name__ == "__main__":
    unittest.main()
