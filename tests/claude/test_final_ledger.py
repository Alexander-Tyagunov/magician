"""Final callout-ledger items for magician 6.0.0 (fix list L1 to L15) that have no better home.

One class per ledger item. Each test failed before its fix.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class TestReferencesOneLevelDeep(unittest.TestCase):
    """L1 (F24, H-A0-4, H-A3-1): every reference of every skill is one step from its SKILL.md."""

    def test_every_reference_file_is_linked_from_its_skill(self) -> None:
        seen = 0
        for skill in sorted(p for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()):
            body = (skill / "SKILL.md").read_text(encoding="utf-8")
            folder = skill / "references"
            if not folder.is_dir():
                continue
            for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                rel = path.relative_to(skill).as_posix()
                seen += 1
                with self.subTest(skill=skill.name, reference=rel):
                    self.assertIn(f"]({rel}", body,
                                  f"skills/{skill.name}/SKILL.md does not link {rel}: a reader reaches it "
                                  "only through another reference")
        self.assertGreater(seen, 40, "the walk found the reference files")

    def test_a_link_between_references_points_at_a_file_the_skill_links_too(self) -> None:
        for skill in sorted(p for p in SKILLS.iterdir() if (p / "references").is_dir()):
            body = (skill / "SKILL.md").read_text(encoding="utf-8")
            for path in sorted((skill / "references").glob("*.md")):
                text = path.read_text(encoding="utf-8")
                for target in re.findall(r"\]\((?!\.\./|https?:|#|/)([^)#\s]+\.(?:md|json))", text):
                    name = target.split("/")[-1]
                    with self.subTest(skill=skill.name, reference=path.name, target=target):
                        self.assertTrue((skill / "references" / name).is_file(), "the link resolves")
                        self.assertIn(f"](references/{name}", body,
                                      "a see-also between references is allowed only when SKILL.md links both")


class TestCritiqueFixRoundRecordsEvidence(unittest.TestCase):
    """L2 (H-E2): the fix round's full-suite run is recorded, so /check and /land reuse it."""

    def test_fix_round_records_the_full_suite_and_the_skill_grants_it(self) -> None:
        fix = read("skills/critique/references/fix.md")
        self.assertRegex(fix, r'the full suite\. No regressions\. After the full suite, record it: '
                              r'`evidence record --kind tests --cmd "<suite command>" --exit <code>`')
        self.assertIn("never one test", fix)
        front = read("skills/critique/SKILL.md").split("---", 2)[1]
        self.assertIn("Bash(evidence record *)", front)
        row = next(l for l in read("lore/verification.md").splitlines() if l.startswith("| Who writes |"))
        self.assertIn("`/critique` fix round", row)


class TestNoSkillGrantsARepositoryDeletion(unittest.TestCase):
    """L16(c): no skill or agent pre-approves or instructs the deletion of a remote repository."""

    DELETIONS = ("gh repo delete o/r --yes", "gh api -X DELETE repos/o/r", "gh api --method DELETE /repos/o/r",
                 "glab repo delete o/r", "glab project delete o/r", "glab api -X DELETE projects/1",
                 "curl -X DELETE https://api.github.com/repos/o/r", "az repos delete --id 1")

    def test_no_grant_matches_a_repository_deletion(self) -> None:
        import fnmatch
        files = sorted(SKILLS.glob("*/SKILL.md")) + sorted((ROOT / "agents").glob("*.md")) \
            + sorted((ROOT / "extras").glob("*/skills/*/SKILL.md")) + sorted((ROOT / "extras").glob("*/agents/*.md"))
        self.assertGreater(len(files), 25)
        grants = 0
        for path in files:
            parts = path.read_text(encoding="utf-8").split("---", 2)
            if len(parts) < 3:
                continue
            for pattern in re.findall(r"Bash\(([^)]*)\)", parts[1]):
                grants += 1
                for command in self.DELETIONS:
                    with self.subTest(file=str(path.relative_to(ROOT)), grant=pattern, command=command):
                        self.assertFalse(fnmatch.fnmatchcase(command, pattern) or fnmatch.fnmatchcase(command, pattern + " *"),
                                         "this grant would pre-approve a repository deletion")
        self.assertGreater(grants, 80)

    def test_the_matcher_sees_a_wide_grant(self) -> None:
        import fnmatch
        for pattern in ("gh *", "gh repo *", "gh api *", "curl *", "glab *"):
            self.assertTrue(any(fnmatch.fnmatchcase(c, pattern) for c in self.DELETIONS), pattern)

    def test_no_skill_text_tells_claude_to_delete_a_repository(self) -> None:
        bad = re.compile(r"(?i)\b(gh|glab) (repo|project) delete\b|\baz repos delete\b|-X ?DELETE\b[^\n]*\brepos/[^/\s]+/[^/\s]+(?![/\w])")
        for path in sorted(list(SKILLS.rglob("*.md")) + list((ROOT / "agents").glob("*.md")) + list((ROOT / "lore").rglob("*.md"))
                           + list((ROOT / "extras").rglob("*.md"))):
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertIsNone(bad.search(path.read_text(encoding="utf-8")))


class TestSmallDocFixes(unittest.TestCase):
    """L14: two statements the docs lacked."""

    def test_plan_schema_says_continuation_lines_are_hashed(self) -> None:
        text = " ".join(read("skills/breakdown/references/plan-schema.md").split())
        self.assertIn("**`spec_sha256`.** Take the requirement lines only, each with its continuation lines", text)
        self.assertIn("the hash changes when a continuation line is added, edited or removed", text)
        tool = read("tools/plan-render")
        self.assertIn("is a continuation and is joined on with one space", tool, "the tool does what the schema says")

    def test_on_codex_table_has_the_security_review_row(self) -> None:
        lore = read("lore/skill-authoring.md")
        section = lore.split("On Codex", 1)[1]
        row = next((l for l in section.splitlines() if l.startswith("| `/security-review` |")), "")
        self.assertIn("bundled Claude Code command", row)
        self.assertIn("`guardian-lens` and `sentinel-lens`", row)
        self.assertIn("`guardian-lens` and `sentinel-lens` skills on the diff", read("scripts/build_codex.py"))


class TestChangelogAndReadmeLedgerItems(unittest.TestCase):
    """L5, L13, L14 (evidence placeholders), L15 (one wording of the learning threshold)."""

    def test_the_changelog_records_each_deferred_item_with_its_reason(self) -> None:
        text = " ".join(read("CHANGELOG.md").split("\n## [5.0.0]", 1)[0].split())
        deferred = text.split("**Deferred**", 1)[1]
        for needle in ("(JR-2)", "(H-A1-4)", "(H-A2-2)", "(H-D3)", "(H-M2)", "(H-C4)", "Plugin `workflows/`",
                       "lens agents without `Bash`"):
            self.assertIn(needle, deferred)
        for ref in ("JR-2", "H-A1-4", "H-A2-2", "H-D3", "H-C4"):
            line = deferred.split(f"({ref})", 1)[1].split(" - ", 1)[0]
            self.assertRegex(line[:400], r"because|would|needs|differs|cannot|source|still|unreachable|measured",
                             f"{ref} has no reason")

    def test_the_evidence_paragraph_states_measured_numbers(self) -> None:
        """A released entry reports what was measured: no unfilled placeholder is left in it."""
        para = next(l for l in read("CHANGELOG.md").splitlines() if l.startswith("**Evidence at release.**"))
        self.assertNotRegex(para, r"__[A-Z0-9]+__")
        self.assertRegex(para, r"\b\d,\d{3} tests")
        self.assertRegex(para, r"\b\d+ of \d+\b")

    def test_the_readme_has_the_directory_edition_runbook_and_does_not_say_listed(self) -> None:
        readme = read("README.md")
        body = readme.split("### Directory edition for maintainers", 1)[1].split("\n## ", 1)[0]
        for needle in ("bash scripts/build-directory.sh --out", "claude-directory", "git switch --orphan",
                       "Validate", "ALLOWED_KEYS", "never delete a rule"):
            self.assertIn(needle, body)
        self.assertIn("is built for the Claude plugin directory and is not listed there until it is published", body)
        self.assertNotRegex(readme, r"(?i)the directory lists (the|this|a skills)")

    def test_the_readme_stays_under_the_directory_size_limit(self) -> None:
        self.assertLess(len(read("README.md").encode("utf-8")), 60000)
        for name in ("PRIVACY.md", "SECURITY.md", "tests/claude/README.md"):
            self.assertTrue((ROOT / name).is_file())
        self.assertIn("](PRIVACY.md#hooks)", read("README.md"))
        self.assertIn("](SECURITY.md#what-skills-run-without-asking)", read("README.md"))

    def test_every_file_states_the_learning_threshold_as_three_sessions(self) -> None:
        for name in ("README.md", "PRIVACY.md", "lore/memory.md", "skills/remember/SKILL.md", "tools/ctx"):
            with self.subTest(file=name):
                text = " ".join(read(name).split())
                self.assertRegex(text, r"at least 3 sessions( within 30 days)?", name)
                self.assertNotRegex(text, r"(?i)(3 times|three times) (across|in) (at least )?(2|two) sessions")


if __name__ == "__main__":
    unittest.main()
