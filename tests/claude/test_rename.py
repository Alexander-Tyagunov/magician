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


# Every command and bundled skill name on Claude Code's commands reference (code.claude.com/docs/en/commands,
# read 2026-12-06; the page names versions up to 2.1.334), aliases included. `/ship` also has the
# sub-commands `/ship:review` and `/ship:steward`. A plugin skill is typed as `/magician:<name>` too,
# so a clash does not hide it, but the short name would open the built-in: 6.0 keeps the two apart.
BUILT_IN_COMMANDS = frozenset("""
    access add-dir adddir advisor agents allowed-tools android app artifact-capabilities
    artifact-diagramming artifacts auto-mode-setup autocompact autofix-pr background bashes batch bg branch
    btw bug cd checkpoint checkup chrome claude-api claude-approvals claude-in-chrome clear code-review
    color compact config context continue copy cost dataviz debug deep-research design design-login
    design-sync desktop diff doctor effort exit export extra-usage fast feedback fewer-permission-prompts
    focus fork goal heapdump help hooks ide import init insights install-github-app install-slack-app ios
    keybindings list-agents login logout loop mcp memory mobile model motion new output-style passes peers
    permissions plan plugin plugin-authoring powerup pr-comments privacy-settings proactive quit radio
    rate-limit-options rc recap release-notes reload-plugins reload-skills remote-control remote-env rename
    reset restart resume review rewind routines run run-skill-generator sandbox schedule scroll-speed
    security-review settings setup-bedrock setup-vertex share ship simplify skill-doctor skills slides stats
    status statusline steward stickers stop subtask tasks team-onboarding teleport terminal-setup theme tp
    tui ultraplan ultrareview undo update update-config upgrade usage usage-credits verify vim voice
    web-setup whiteboard workflow-authoring workflows
""".split())


class BuiltInNameTests(unittest.TestCase):
    """Final ledger L12 (AP7): no skill folder has the name of a Claude Code command or bundled skill."""

    def skill_names(self) -> list[str]:
        core = [p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()]
        extras = [p.parent.name for p in (ROOT / "extras").glob("*/skills/*/SKILL.md")]
        return sorted(core + extras)

    def test_the_list_is_the_documented_one(self) -> None:
        self.assertEqual(len(BUILT_IN_COMMANDS), 149)
        for name in ("ship", "review", "code-review", "security-review", "simplify", "verify", "plan", "memory", "status",
                     "statusline", "deep-research", "setup-bedrock", "checkup", "loop", "init", "skills"):
            self.assertIn(name, BUILT_IN_COMMANDS)
        for name in BUILT_IN_COMMANDS:
            self.assertRegex(name, r"^[a-z][a-z0-9-]*$")

    def test_no_skill_folder_is_a_built_in_command_name(self) -> None:
        names = self.skill_names()
        self.assertGreaterEqual(len(names), len(EXPECTED_SKILLS))
        self.assertEqual(sorted(set(names) & BUILT_IN_COMMANDS), [])

    def test_the_names_6_0_moved_away_from_are_on_the_list(self) -> None:
        """`ship` was the first choice for /land and `statusline` was a 5.x skill: both are built-ins, which is
        why the release has `land` and `status-bar`. The check above would have caught either."""
        self.assertIn("ship", BUILT_IN_COMMANDS)
        self.assertEqual(RENAMED["statusline"], "status-bar")
        self.assertEqual(RENAMED["seal"], "land")
        self.assertEqual(sorted(set(RENAMED) & BUILT_IN_COMMANDS), ["statusline"])


if __name__ == "__main__":
    unittest.main()
