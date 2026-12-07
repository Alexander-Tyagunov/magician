"""The directory (skills-only) edition: scripts/build-directory.sh builds it, these tests hold it to
the plugin directory's rules for an organization that is not Verified.

One test per rule. The rule numbers are those of the distribution review (rules 1-11 and 17), and
each comes from a refusal the directory gave v5.0.0:

  1  only Markdown, text, JSON, YAML and raster images; no file without an extension (the licence is LICENSE.md)
  2  at most 486,400 non-image bytes, every file under 256 KiB, at most 512 files
  3  no hooks, monitors, mods, scripts, tools, bin, output styles or .mcp.json; a manifest that declares none
  4  tool grants within Read, Grep, Glob, LS; no variable in frontmatter
  5  frontmatter keys within ALLOWED_KEYS; every frontmatter line a plain `key: value`
  6  no shebang, no plugin variable, no path into tools/ or scripts/
  7  no text shaped like a provider key
  8  no download handed to an interpreter; no package launcher, @latest or registry setting
  9  README (40 words, three example prompts, install, "no guard hook"), LICENSE, listing fields
  10 every relative link resolves inside the edition
  11 two builds are byte-identical
  17 always-on estimate at most 1,100 tokens; no skill body over 6,000

The checks here are written apart from the generator's own lint, so one does not vouch for the
other. The edition is built once for the module, into a temporary folder.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build-directory.sh"

sys.dont_write_bytecode = True      # importing the generator must not leave scripts/__pycache__ behind
_spec = importlib.util.spec_from_file_location("magician_build_directory", ROOT / "scripts" / "build_directory.py")
gen = importlib.util.module_from_spec(_spec)
sys.modules["magician_build_directory"] = gen
_spec.loader.exec_module(gen)

TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
PLAIN_TOOLS = {"Read", "Grep", "Glob", "LS"}
DROPPED_SKILLS = ("status-bar", "knowledge-graph", "jira", "confluence", "remember", "migrate")
KEPT_SKILLS = ("perf", "setup", "postmortem", "breakdown", "check", "spec", "ci-pipeline", "critique", "make-skill",
               "research", "deliver", "build", "worktree", "land", "security-scan", "diagnose", "tdd")
KEPT_AGENTS = ("guardian", "reviewer", "sentinel", "simplifier", "verifier")
FENCE = re.compile(r"(?ms)^[ \t]*```.*?^[ \t]*```[^\n]*$")
LINK = re.compile(r"\]\(([^)\s]+)\)")

_tmp: tempfile.TemporaryDirectory | None = None
OUT: Path = Path()
BUILD_LOG = ""


def run_build(out: Path, *extra: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(["bash", str(SCRIPT), "--out", str(out), *extra], capture_output=True, text=True,
                          timeout=300, env=env)


def setUpModule() -> None:
    global _tmp, OUT, BUILD_LOG
    _tmp = tempfile.TemporaryDirectory(prefix="magician-directory-")
    OUT = Path(_tmp.name) / "magician"
    res = run_build(OUT, "--no-validate")
    BUILD_LOG = res.stdout + res.stderr
    if res.returncode != 0:
        raise AssertionError("scripts/build-directory.sh failed:\n" + BUILD_LOG)


def tearDownModule() -> None:
    if _tmp:
        _tmp.cleanup()


def files() -> list[Path]:
    return sorted(p for p in OUT.rglob("*") if p.is_file())


def rel(p: Path) -> str:
    return p.relative_to(OUT).as_posix()


def text_files() -> list[Path]:
    return [p for p in files() if p.suffix.lower() not in IMAGE_EXT]


def frontmatter(p: Path) -> tuple[list[str], str]:
    lines = p.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "---", f"{rel(p)}: no frontmatter"
    end = lines.index("---", 1)
    return lines[1:end], "\n".join(lines[end + 1:])


def components() -> list[tuple[str, Path]]:
    return ([("skill", p) for p in sorted(OUT.glob("skills/*/SKILL.md"))]
            + [("agent", p) for p in sorted(OUT.glob("agents/*.md"))])


def tools_of(value: str) -> list[str]:
    return [t.strip() for t in re.split(r",\s*(?![^()]*\))", value) if t.strip()]


def digest(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


class DirectoryRules(unittest.TestCase):
    """Rules 1-11 and 17, one test each."""

    def test_rule_01_only_accepted_file_types(self) -> None:
        for p in files():
            with self.subTest(file=rel(p)):
                self.assertIn(p.suffix.lower(), TEXT_EXT | IMAGE_EXT,
                              "only .md .txt .json .yaml .yml and PNG/JPEG/GIF/WebP ship; no .svg .ico .html .js "
                              ".py .sh and no file without an extension (final review E2: the licence is LICENSE.md)")
                self.assertFalse(os.access(p, os.X_OK), "no file is executable")

    def test_rule_02_size_and_count_limits(self) -> None:
        all_files = files()
        self.assertLessEqual(len(all_files), 512, "at most 512 files")
        total = 0
        for p in all_files:
            size = p.stat().st_size
            with self.subTest(file=rel(p)):
                self.assertLess(size, 262_144, "every file is under 256 KiB")
            if p.suffix.lower() not in IMAGE_EXT:
                total += size
        self.assertLessEqual(total, 486_400, f"{total} non-image bytes; the gate is 475 KiB (the directory's is 500 KiB)")

    def test_rule_03_nothing_that_runs(self) -> None:
        for d in ("hooks", "monitors", "mods", "scripts", "tools", "bin", "output-styles", "extras", "tests", "evals"):
            with self.subTest(folder=d):
                self.assertFalse((OUT / d).exists(), f"{d}/ must not ship")
        self.assertFalse((OUT / ".mcp.json").exists())
        self.assertEqual(list(OUT.glob("skills/*/scripts")), [], "a skill's scripts folder must not ship")
        manifest = json.loads((OUT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        for key in ("hooks", "mcpServers", "userConfig", "monitors", "network", "experimental", "outputStyles",
                    "lspServers", "commands", "agents", "skills"):
            with self.subTest(key=key):
                self.assertNotIn(key, manifest)
        self.assertEqual(manifest["name"], "magician")
        self.assertEqual(sorted(p.name for p in (OUT / ".claude-plugin").iterdir()), ["icon.png", "plugin.json"],
                         "no marketplace file: the directory lists the plugin itself")

    def test_rule_04_tool_grants_are_read_only_and_plain(self) -> None:
        for kind, p in components():
            fm, _ = frontmatter(p)
            with self.subTest(file=rel(p)):
                for line in fm:
                    self.assertNotIn("${", line, "no variable in frontmatter")
                    key, _, value = line.partition(": ")
                    if key in ("allowed-tools", "tools"):
                        tools = tools_of(value)
                        self.assertTrue(tools, "an empty grant line must be dropped, not kept")
                        self.assertLessEqual(set(tools), PLAIN_TOOLS, "grants beyond Read, Grep, Glob, LS are refused")
                if kind == "agent":
                    self.assertIn("tools: Read, Grep, Glob", fm, "every shipped agent is read-only")

    def test_rule_05_frontmatter_keys_and_plain_lines(self) -> None:
        allowed = {"skill": {"name", "description", "allowed-tools", "argument-hint", "disable-model-invocation"},
                   "agent": {"name", "description", "tools", "model"}}
        self.assertEqual({k: set(v) for k, v in gen.ALLOWED_KEYS.items()}, allowed,
                         "ALLOWED_KEYS changed: confirm the new list with the portal's Validate, then update this test")
        for kind, p in components():
            fm, _ = frontmatter(p)
            with self.subTest(file=rel(p)):
                self.assertTrue(fm)
                for line in fm:
                    self.assertRegex(line, r"^[a-z-]+: \S.*$", "no lists, no block scalars, no blank lines")
                keys = [line.split(":", 1)[0] for line in fm]
                self.assertEqual(len(keys), len(set(keys)), "no key twice")
                self.assertLessEqual(set(keys), allowed[kind])
                self.assertEqual(keys[:2], ["name", "description"])
                name = dict(line.split(": ", 1) for line in fm)["name"]
                self.assertEqual(name, p.parent.name if kind == "skill" else p.stem)

    def test_rule_06_no_shebang_plugin_variable_or_tool_path(self) -> None:
        tool_path = re.compile(r"(?<![\w./-])(?:tools|scripts)/[\w.-]")
        for p in text_files():
            text = p.read_text(encoding="utf-8")
            with self.subTest(file=rel(p)):
                self.assertIsNone(re.search(r"(?m)^\s*#!\s*/", text), "shebang line")
                self.assertNotIn("${CLAUDE_", text, "plugin variable")
                m = tool_path.search(text)
                self.assertIsNone(m, f"path into tools/ or scripts/: {m.group(0) if m else ''}")

    def test_rule_07_no_provider_key_shapes(self) -> None:
        an = "A-Za-z0-9"
        shapes = {
            "AWS access key id": r"(?<![" + an + r"])(?:AK" + r"IA|AS" + r"IA)[0-9A-Z]{16}(?![" + an + r"])",
            "GitHub token": r"(?<![" + an + r"_])gh" + r"[pousr]_[" + an + r"]{36,}",
            "GitHub fine-grained token": r"(?<![" + an + r"_])github" + r"_pat_[" + an + r"_]{22,}",
            "Slack token": r"(?<![" + an + r"])xo" + r"x[abeprs]-[" + an + r"-]{10,}",
            "PEM private-key header": r"-----BEG" + r"IN (?:[A-Z0-9]+ )*PRIV" + r"ATE KEY(?: BLOCK)?-----",
        }
        for p in text_files():
            text = p.read_text(encoding="utf-8")
            for name, pattern in shapes.items():
                with self.subTest(file=rel(p), shape=name):
                    self.assertIsNone(re.search(pattern, text))

    def test_rule_08_no_download_and_run_and_no_package_launchers(self) -> None:
        fetch = r"(?:cu" + r"rl|wg" + r"et|Invoke-WebRequest|iwr)"
        interp = r"(?:(?:ba|z|k|da|fi)?sh|python[0-9.]*|node|perl|ruby|php|pwsh|powershell|iex)"
        banned = {
            "a download piped into an interpreter": r"\b" + fetch + r"\b[^\n|]*\|\s*(?:sudo\s+)?" + interp + r"\b",
            "a download substituted into an interpreter": r"\b(?:" + interp + r"|eval)\s+(?:-c\s+)?[\"']?(?:\$|<)\(\s*" + fetch + r"\b",
            "a package launcher": r"\bn" + r"px\b|\bu" + r"vx\b|\bbun" + r"x\b|\bpip" + r"x\s+run\b",
            "a floating version": r"@lat" + r"est\b",
            "a registry or index setting": r"--regi" + r"stry\b|\bregi" + r"stry\s*=|npm\s+config\s+set|"
                                           r"--(?:extra-)?index" + r"-url\b|\bindex" + r"-url\s*=|\.npm" + r"rc\b|pip\.conf\b",
        }
        for p in text_files():
            text = p.read_text(encoding="utf-8")
            for name, pattern in banned.items():
                with self.subTest(file=rel(p), what=name):
                    m = re.search(pattern, text)
                    self.assertIsNone(m, m.group(0) if m else "")

    def test_rule_09_readme_license_and_listing_fields(self) -> None:
        readme = (OUT / "README.md").read_text(encoding="utf-8")
        prose = FENCE.sub("", readme)
        self.assertGreaterEqual(len(re.findall(r"[A-Za-z][A-Za-z'-]*", prose)), 40, "40 words outside code fences")
        first = [b for b in prose.split("\n\n") if b.strip() and not b.startswith("#")][0]
        for needle in ("skills-only edition", "the hooks", "command guard", "bundled command-line tools",
                       "not part of it", "permission prompts"):
            with self.subTest(first_paragraph=needle):
                self.assertIn(needle, first)
        prompts = readme.split("## Example prompts", 1)[1].split("\n## ", 1)[0]
        self.assertGreaterEqual(len(re.findall(r'(?m)^- "', prompts)), 3, "three example prompts")
        for needle in ("## Install", "## No guard hook in this edition", "## What is missing compared with the full edition",
                       "/plugin marketplace add Alexander-Tyagunov/magician", "/plugin install magician@magician"):
            with self.subTest(readme=needle):
                self.assertIn(needle, readme)
        for dropped in DROPPED_SKILLS:
            with self.subTest(missing=dropped):
                self.assertIn(f"`/{dropped}`", readme, "the README names each skill that only the full edition has")
        self.assertFalse((OUT / "LICENSE").exists(), "E2: no extensionless file ships")
        self.assertEqual((OUT / "LICENSE.md").read_text(encoding="utf-8").strip(),
                         (ROOT / "LICENSE").read_text(encoding="utf-8").strip())
        self.assertIn("`LICENSE.md`", readme, "the README names the licence file that ships")
        self.assertNotRegex(readme, r"`LICENSE`")
        privacy = (OUT / "PRIVACY.md").read_text(encoding="utf-8")
        # The portal refused builds for "a safety or privacy claim that the tools contradict". The edition
        # text states what Claude does when a skill runs and makes no absolute claim about itself.
        self.assertIn("use the network", privacy)
        self.assertIn("create and edit files", privacy)
        manifest_text = (OUT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        for claim in ("read-only", "Read-only", "sends nothing", "reads and writes nothing", "runs nothing",
                      "no telemetry", "pre-approves only"):
            for name, text in (("PRIVACY.md", privacy), ("README.md", readme), ("plugin.json", manifest_text)):
                self.assertNotIn(claim, text, f"{claim!r} in {name}")
        self.assertLess(len(privacy), 3000, "the edition's privacy text is short and its own")
        manifest = json.loads((OUT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        source = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], source["version"], "the edition carries the core's version")
        # The directory refuses manifest fields outside its list from a non-Verified organization.
        for key in ("displayName", "supportUrl", "documentationUrl", "engines"):
            self.assertNotIn(key, manifest)
        self.assertEqual(manifest["license"], "MIT")
        self.assertEqual(manifest["author"], source["author"])
        for key in ("description", "homepage", "repository", "keywords"):
            self.assertTrue(manifest.get(key), key)
        for key in ("privacyPolicyUrl",):
            with self.subTest(key=key):
                self.assertTrue(manifest[key].startswith(source["repository"] + "/"))
        self.assertTrue(manifest["privacyPolicyUrl"].endswith("/blob/claude-directory/PRIVACY.md"),
                        "the privacy link points at the edition's own text on its branch")
        for word in ("Jira", "Confluence", "code index", "session start"):
            self.assertNotIn(word, manifest["description"], "the listing must not promise a part the edition lacks")
        # The icon locks at first submission, so the owner chooses it: when the source has one it ships as PNG.
        if "icon" in manifest:
            self.assertTrue((OUT / manifest["icon"]).is_file())
            self.assertEqual(Path(manifest["icon"]).suffix, ".png")
        else:
            self.assertFalse((ROOT / "assets" / "icon.png").exists())

    def test_rule_10_every_relative_link_resolves_inside_the_edition(self) -> None:
        root = OUT.resolve()
        seen = 0
        for p in files():
            if p.suffix != ".md":
                continue
            for target in LINK.findall(FENCE.sub("", p.read_text(encoding="utf-8"))):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith(("#", "<")):
                    continue
                path = target.split("#", 1)[0]
                if not re.match(r"^(?:[\w.-]*/[\w./<>-]*|[\w-][\w.-]*\.[A-Za-z0-9]+)$", path):
                    continue        # code such as `](href)`, not a file
                seen += 1
                resolved = (p.parent / path).resolve()
                with self.subTest(file=rel(p), link=target):
                    self.assertTrue(resolved.is_relative_to(root), "the link leaves the edition")
                    self.assertTrue(resolved.exists(), "the link names a file that does not ship")
        self.assertGreater(seen, 100, "the link scan found too few links to be working")

    def test_rule_11_two_builds_are_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory(prefix="magician-directory-2-") as tmp:
            second = Path(tmp) / "elsewhere" / "magician"
            res = run_build(second, "--no-validate")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(digest(OUT), digest(second))
        for p in text_files():
            data = p.read_bytes()
            with self.subTest(file=rel(p)):
                self.assertNotIn(b"\r", data, "LF line ends only")
                self.assertTrue(data.endswith(b"\n") and not data.endswith(b"\n\n"), "one final newline")
                self.assertEqual(p.stat().st_mode & 0o777, 0o644)
        self.assertNotIn(str(OUT), "".join(p.read_text(encoding="utf-8") for p in text_files()), "no build path in the output")

    def test_rule_17_token_estimates(self) -> None:
        always = 0
        for _, p in components():
            fm, _ = frontmatter(p)
            always += sum(len(line.encode("utf-8")) + 1 for line in fm if line.startswith(("name:", "description:")))
        self.assertLessEqual(always // 4, 1100, f"always-on estimate {always // 4} tokens (names and descriptions, bytes / 4)")
        for p in sorted(OUT.glob("skills/*/SKILL.md")):
            body = frontmatter(p)[1]
            with self.subTest(skill=p.parent.name):
                self.assertLessEqual(len(body.encode("utf-8")) // 4, 6000)
        # The edition never states more than the source does about a component.
        for kind, p in components():
            src = ROOT / rel(p)
            src_desc = next(line for line in src.read_text(encoding="utf-8").split("\n") if line.startswith("description:"))
            out_desc = next(line for line in frontmatter(p)[0] if line.startswith("description:"))
            with self.subTest(file=rel(p)):
                self.assertLessEqual(len(out_desc), len(src_desc), "an edition description is never longer than the source's")


class EditionContents(unittest.TestCase):
    def test_the_skills_agents_and_lore_that_ship(self) -> None:
        self.assertEqual(sorted(p.parent.name for p in OUT.glob("skills/*/SKILL.md")), sorted(KEPT_SKILLS))
        self.assertEqual(len(KEPT_SKILLS), 17)
        self.assertEqual(sorted(p.stem for p in OUT.glob("agents/*.md")), sorted(KEPT_AGENTS))
        for dropped in DROPPED_SKILLS:
            self.assertFalse((OUT / "skills" / dropped).exists(), dropped)
        for agent in ("fixer", "gatekeeper"):
            self.assertFalse((OUT / "agents" / f"{agent}.md").exists(), agent)
        lore = sorted(p.relative_to(OUT / "lore").as_posix() for p in (OUT / "lore").rglob("*.md"))
        self.assertEqual(lore, sorted(gen.LORE))
        self.assertLessEqual(len(lore), 20, "doctrine lore only; stack lore has no delivery path without the hook")
        source_skills = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(sorted(KEPT_SKILLS + DROPPED_SKILLS), source_skills,
                         "a new skill must be listed as kept or dropped in scripts/build_directory.py")
        source_agents = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
        self.assertEqual(sorted(gen.AGENTS + gen.DROPPED_AGENTS), source_agents)

    def test_every_lore_file_that_ships_is_linked_from_a_skill_or_an_agent(self) -> None:
        linked: set[str] = set()
        pending = [p for p in files() if p.suffix == ".md" and rel(p).startswith(("skills/", "agents/"))]
        seen: set[Path] = set()
        while pending:
            p = pending.pop()
            if p in seen:
                continue
            seen.add(p)
            text = p.read_text(encoding="utf-8")
            targets = [t.split("#", 1)[0] for t in LINK.findall(text)]
            targets += re.findall(r"lore/[a-z-]+(?:/[a-z-]+)?\.md", text)
            for t in targets:
                for base in (p.parent, OUT):
                    q = (base / t).resolve()
                    if q.is_file() and q.is_relative_to((OUT / "lore").resolve()):
                        linked.add(q.relative_to(OUT.resolve()).as_posix())
                        pending.append(q)
        shipped = {rel(p) for p in files() if rel(p).startswith("lore/")}
        self.assertEqual(shipped - linked, set(), "lore that nothing links to costs bytes for nothing")

    def test_no_dropped_skill_is_named_as_an_instruction(self) -> None:
        names = "|".join(re.escape(s) for s in DROPPED_SKILLS)
        mention = re.compile(r"(?<![\w/.-])/(?:magician:)?(?:" + names + r")\b(?![\w/.-])|magician:(?:" + names + r")\b")
        for p in files():
            if p.suffix != ".md":
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
                if mention.search(line):
                    with self.subTest(file=rel(p), line=n):
                        self.assertIn("full edition", line.lower(), "a dropped skill may be named only as part of the full edition")

    def test_no_text_depends_on_a_part_the_edition_lacks(self) -> None:
        """The bundled commands, the renderer, the local server, the hooks and the two dropped agents are
        gone, so no skill, agent or lore file may tell Claude to use one."""
        gone = {
            "the kg command": r"(?<![\w-])kg(?![\w-])",
            "the plan renderer": r"plan-render|plan\.json|plan\.html|plan\.workflow\.js",
            "the local companion": r"vc-start|vc-stop|server\.cjs|screen-diff|[Ll]ocal companion|visual[- ]companion",
            "a bundled command": r"magician-scan|ste-lint|magician-ui|magician-statusline|"
                                 r"\bctx (?:learn|recall|signal|memory|stats|pct|log)\b|`ctx`|run-state|wait-event|run\.json",
            "the evidence command": r"`evidence(?: (?:check|record|show|clear|help))?\b|evidence\.jsonl",
            "a hook": r"destructive[- ]guard|PostModelSwitch hook|`UserPromptSubmit` hook|SessionStart hook|production-gate",
            "a monitor": r"ci-watch|plan-watch|gate-watch",
            "a dropped agent": r"magician:(?:fixer|gatekeeper)|\bgatekeeper\b|\bfixers?\b",
            "plugin options": r"userConfig|user_config",
        }
        for p in files():
            if p.suffix != ".md" or rel(p) in ("README.md", "PRIVACY.md"):
                continue
            text = p.read_text(encoding="utf-8")
            for what, pattern in gone.items():
                with self.subTest(file=rel(p), needs=what):
                    m = re.search(pattern, text)
                    self.assertIsNone(m, m.group(0) if m else "")

    def test_the_degrade_text_is_in_place(self) -> None:
        def read(path: str) -> str:
            return (OUT / path).read_text(encoding="utf-8")
        find = "Find the definition with Grep on the symbol name, then callers with Grep on its uses"
        for path in ("skills/diagnose/SKILL.md", "skills/research/SKILL.md", "skills/perf/SKILL.md",
                     "agents/reviewer.md", "agents/guardian.md", "lore/subagent-context.md"):
            with self.subTest(kg=path):
                self.assertIn(find, read(path))
        breakdown = read("skills/breakdown/SKILL.md")
        self.assertIn("Write `plan.md` directly", breakdown)
        self.assertIn("check 10 rules", breakdown)
        # 6.0: the edition keeps the requirement trace by hand, with no renderer to check it.
        self.assertIn("Give each task a `Covers:` line", breakdown)
        self.assertIn("every `must` requirement of the spec is on the `Covers:` line of at least one task", breakdown)
        self.assertIn("Covers:", read("skills/breakdown/references/plan-format-legacy.md"))
        # 6.0: no evidence record, no run record, no memory store and no browser gate in the edition.
        check = read("skills/check/SKILL.md")
        self.assertIn("This edition has no record of past runs", check)
        self.assertIn("This edition has no record of past runs", read("lore/verification.md"))
        deliver = read("skills/deliver/SKILL.md")
        self.assertIn("Keep a short list in the reply of which checks ran on which commit", deliver)
        self.assertIn("`Stage n/N <name>: <result> → <next>`", deliver)
        self.assertIn("Never ask whether to continue", deliver)
        self.assertIn("Then call `AskUserQuestion` once with the recommended approach first", read("skills/spec/SKILL.md"))
        self.assertIn("run it again on this code", read("skills/tdd/SKILL.md"))
        self.assertIn("do not run the suite again", read("skills/land/SKILL.md"))
        self.assertIn("one plan approval, in chat", breakdown)
        self.assertIn("AskUserQuestion", breakdown)
        spec = read("skills/spec/SKILL.md")
        self.assertIn("each approach as a short table plus an ASCII or Mermaid sketch in the reply", spec)
        self.assertIn("Present each approach as a short table plus an ASCII or Mermaid sketch in the reply",
                      read("skills/spec/references/design-mode.md"))
        sentinel = read("skills/security-scan/SKILL.md")
        self.assertIn("Run each pattern in the table below with Grep", sentinel)
        self.assertIn("propose the ecosystem's audit command", sentinel)
        self.assertIn("This edition has no guard hook", sentinel)
        self.assertIn("This edition has no guard hook", read("skills/setup/SKILL.md"))
        self.assertIn("permissions.deny", read("skills/setup/references/setup-questions.md"))
        fix = read("skills/critique/references/fix.md")
        self.assertIn("Fixes run in the main conversation", fix)
        self.assertIn("run the repository's gates in the main conversation", fix)
        build = read("skills/build/SKILL.md")
        self.assertIn("run /check.", build)
        self.assertIn("(references/engine-waves.md)", build)
        self.assertIn("(references/engine-workflow.md)", build)
        self.assertTrue((OUT / "skills/build/references/template.md").is_file())

    def test_work_tools_are_still_named(self) -> None:
        """Bash, Edit, Agent and AskUserQuestion still work in the edition (they prompt), so the
        instructions to run tests, edit files, dispatch lenses and ask at a gate must survive."""
        def read(path: str) -> str:
            return (OUT / path).read_text(encoding="utf-8")
        self.assertIn("npm test", read("skills/check/SKILL.md"))
        self.assertIn("AskUserQuestion", read("skills/spec/SKILL.md"))
        self.assertIn("`Agent`", read("skills/critique/SKILL.md"))
        self.assertIn("git commit", read("skills/land/SKILL.md"))
        self.assertIn("../../agents/<lens>.md", read("skills/critique/references/dispatch.md"),
                      "the lens files are named by a path relative to the skill")
        self.assertTrue((OUT / "skills/critique" / "../../agents/reviewer.md").resolve().is_file())

    def test_claude_plugin_validate_strict(self) -> None:
        claude = shutil.which("claude")
        if not claude:
            self.skipTest("claude CLI not on PATH")
        res = subprocess.run([claude, "plugin", "validate", str(OUT), "--strict"], capture_output=True, text=True,
                             timeout=180)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_the_generator_lint_agrees(self) -> None:
        self.assertEqual(gen.lint(OUT), [])

    # ---- final review E1: text that is true in the full plugin and false in the edition ----
    def _lint_with(self, relpath: str, change) -> list[str]:
        """The lint's findings on a copy of the edition with one file changed by `change(text) -> text`."""
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "magician"
            shutil.copytree(OUT, copy)
            target = copy / relpath
            target.write_text(change(target.read_text(encoding="utf-8")), encoding="utf-8")
            return gen.lint(copy)

    def test_the_four_passages_are_gone(self) -> None:
        deliver = (OUT / "skills" / "deliver" / "SKILL.md").read_text(encoding="utf-8")
        hint = [l for l in frontmatter(OUT / "skills" / "deliver" / "SKILL.md")[0] if l.startswith("argument-hint:")]
        self.assertEqual(len(hint), 1)
        self.assertNotIn("resume", hint[0], "the edition has no run record to resume from")
        self.assertNotRegex(deliver.split("---", 2)[2], r"(?i)/deliver resume")
        postmortem = (OUT / "skills" / "postmortem" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("write grant", postmortem)
        self.assertIn(".eval.md", postmortem, "the step stays; only the grant claim goes")
        models = (OUT / "lore" / "models.md").read_text(encoding="utf-8")
        self.assertNotIn("llm-sdks", models)
        self.assertNotIn("security.md", models)
        for name in ("models.md", "model-behavior.md"):
            text = (OUT / "lore" / name).read_text(encoding="utf-8")
            with self.subTest(lore=name):
                self.assertNotRegex(text, r"(?i)status ?bar|statusline|voice setting|`warrior`|`scribe`|`bard`")

    def test_lint_fails_on_an_argument_hint_word_no_step_uses(self) -> None:
        problems = self._lint_with("skills/deliver/SKILL.md", lambda t: re.sub(
            r'(?m)^argument-hint: "?(.*?)"?$', r'argument-hint: "\1 | resume"', t, count=1))
        self.assertTrue(any("argument-hint offers `resume`" in p for p in problems), problems)

    def test_lint_fails_on_a_grant_the_frontmatter_lacks(self) -> None:
        for claim in ("Write the file (inside this skill's write grant).", "The commit is pre-approved for this skill.",
                      "This skill pre-approves `git add` for the three paths.", "It runs under the skill's own Edit grant."):
            with self.subTest(claim=claim):
                problems = self._lint_with("skills/postmortem/SKILL.md", lambda t: t + "\n" + claim + "\n")
                self.assertTrue(any("claims a grant" in p for p in problems), problems)
        for fine in ("The push is not pre-approved: Claude Code prompts for it.",
                     "This edition pre-approves none of the commands below.",
                     "This skill pre-approves reads and searches only."):
            with self.subTest(fine=fine):
                self.assertEqual(self._lint_with("skills/postmortem/SKILL.md", lambda t: t + "\n" + fine + "\n"), [])

    def test_lint_fails_on_a_path_or_pointer_to_a_file_that_is_not_shipped(self) -> None:
        problems = self._lint_with("lore/models.md", lambda t: t + "\nThe full table is in `lore/deep/llm-sdks.md#deprecations`.\n")
        self.assertTrue(any("names lore/deep/llm-sdks.md" in p for p in problems), problems)
        problems = self._lint_with("lore/models.md", lambda t: t + "\nSee llm-sdks.md (available in the full edition).\n")
        self.assertTrue(any("points to llm-sdks.md" in p for p in problems), problems)
        problems = self._lint_with("skills/check/SKILL.md", lambda t: t + "\nSee [the notes](references/absent-notes.md).\n")
        self.assertTrue(any("broken link references/absent-notes.md" in p for p in problems), problems)
        self.assertEqual(self._lint_with("lore/models.md", lambda t: t + "\nThe rules are in `lore/gates.md`.\n"), [])

    def test_lint_fails_on_the_status_bar_and_the_voice_setting(self) -> None:
        for text in ("Magician's status bar renders locally.", "The statusline shows the context.",
                     "Magician's voice setting is the lever.", "Set the voice to `scribe`."):
            with self.subTest(text=text):
                problems = self._lint_with("lore/model-behavior.md", lambda t: t + "\n" + text + "\n")
                self.assertTrue(any("status bar or the voice setting" in p for p in problems), problems)
        self.assertEqual(self._lint_with("lore/model-behavior.md",
                                         lambda t: t + "\nReturn the fact for its status line, one line.\n"), [])

    def test_lint_fails_on_a_file_without_an_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "magician"
            shutil.copytree(OUT, copy)
            (copy / "LICENSE.md").rename(copy / "LICENSE")
            problems = gen.lint(copy)
        self.assertIn("LICENSE: file type the directory refuses (no extension)", problems)
        self.assertIn("LICENSE.md is missing", problems)

    # ---- final review U8: every stated count equals what a build ships ----
    def test_every_stated_count_equals_the_build(self) -> None:
        skills = len(list(OUT.glob("skills/*/SKILL.md")))
        agents = len(list(OUT.glob("agents/*.md")))
        lore = len(list((OUT / "lore").rglob("*.md")))
        self.assertEqual((skills, agents, lore), (len(gen.SKILLS), len(gen.AGENTS), len(gen.LORE)))
        self.assertFalse((OUT / "tools").exists(), "the edition ships no tools")
        stated = {
            "edition README.md": (OUT / "README.md").read_text(encoding="utf-8"),
            "README.md": (ROOT / "README.md").read_text(encoding="utf-8"),
            "CHANGELOG.md (6.0.0)": (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## [5.0.0]", 1)[0],
            "tests/claude/README.md": next(l for l in (ROOT / "tests" / "claude" / "README.md").read_text(
                encoding="utf-8").splitlines() if l.startswith("| `test_directory_edition.py`")),
        }
        seen = 0
        for where, text in stated.items():
            for sentence in text.split("\n"):          # a line: one paragraph, list item or table row
                if not re.search(r"(?i)skills[- ]only edition|directory edition|the edition\b|\bthis edition\b", sentence) \
                        and where != "tests/claude/README.md":
                    continue
                for n, noun in re.findall(r"\b(\d+) (?:of the |read-only |review |doctrine )*(skills?|agents?|lore files?|tools?)\b",
                                          sentence):
                    want = {"skill": skills, "agent": agents, "lore file": lore, "tool": 0}[noun.rstrip("s")]
                    seen += 1
                    with self.subTest(where=where, sentence=sentence.strip()[:90]):
                        self.assertEqual(int(n), want, f"{where} states {n} {noun}; a build ships {want}")
        self.assertGreaterEqual(seen, 4, "the count statements in README, the edition README and tests/claude/README.md")

    def test_the_build_leaves_the_repository_alone(self) -> None:
        self.assertIn("/dist/", (ROOT / ".gitignore").read_text(encoding="utf-8"),
                      "the default output folder dist/directory/ is not committed on main")
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "dist"], capture_output=True, text=True)
        if tracked.returncode == 0:
            self.assertEqual(tracked.stdout.strip(), "")
        res = run_build(ROOT)
        self.assertNotEqual(res.returncode, 0, "the build must refuse to write over the repository")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "keep.txt").write_text("mine\n")
            res = run_build(Path(tmp))
            self.assertNotEqual(res.returncode, 0, "the build must not replace a folder it did not write")
            self.assertTrue((Path(tmp) / "keep.txt").exists())


class GateTests(unittest.TestCase):
    """scripts/gate.sh: the directory's limits bind the edition (tier 3b), not the repository root."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.gate = (ROOT / "scripts" / "gate.sh").read_text(encoding="utf-8")

    def test_gate_is_valid_bash_and_has_the_edition_tier(self) -> None:
        self.assertEqual(subprocess.run(["bash", "-n", str(ROOT / "scripts" / "gate.sh")]).returncode, 0)
        tier = self.gate[self.gate.index("check_directory_edition() {"):self.gate.index("# Prints the folder of every marketplace")]
        for needle in ("scripts/build-directory.sh", "--lint-only", "tests/claude/test_directory_edition.py",
                       'claude plugin validate "$tmp/magician" --strict', "mktemp -d"):
            with self.subTest(needle=needle):
                self.assertIn(needle, tier)
        self.assertIn('run_tier "Directory edition', self.gate)
        self.assertNotIn("dist/directory", tier, "the gate builds into a temporary folder, never into the tree")

    def test_root_limits_are_size_junk_and_a_sanity_cap(self) -> None:
        self.assertRegex(self.gate, r"(?m)^MAX_FILES=600\b")
        self.assertIn("MAX_BYTES=262144", self.gate)
        self.assertIn("check_os_junk", self.gate)
        self.assertNotIn("check_file_types", self.gate, "file types are checked on the edition, not on the root")
        self.assertEqual(gen.MAX_FILES, 512, "the directory's own count limit stays on the edition")

    def test_gate_validates_every_marketplace_plugin(self) -> None:
        self.assertIn("marketplace.json", self.gate)
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        extra = [p["source"] for p in market["plugins"] if p["source"].strip("./")]
        self.assertTrue(extra, "the HUD plugin is listed, so the gate has a second folder to validate")
        code = self.gate.split("MARKET_SOURCES='", 1)[1].split("\n'\n", 1)[0]
        out = subprocess.run([sys.executable, "-c", code, str(ROOT / ".claude-plugin" / "marketplace.json")],
                             capture_output=True, text=True)
        self.assertEqual(out.stdout.split(), [s[2:] if s.startswith("./") else s for s in extra])

    def test_eval_models_are_pinned_by_full_id(self) -> None:
        m = re.search(r'(?m)^EVAL_MODEL="\$\{MAGICIAN_EVAL_MODEL:-(claude-[a-z]+-\d+-\d+)\}"$', self.gate)
        j = re.search(r'(?m)^JUDGE_MODEL="\$\{MAGICIAN_JUDGE_MODEL:-(claude-[a-z]+-\d+-\d+)\}"$', self.gate)
        self.assertTrue(m and j, "both eval models default to a full model id and can be set from the environment")
        self.assertNotEqual(m.group(1), j.group(1), "the judge is never the evaluated model")
        self.assertIn('eval_cmd+=(--model "$EVAL_MODEL" --judge-model "$JUDGE_MODEL")', self.gate, "both are always passed")
        self.assertIn('--eval-model) EVAL_MODEL="$2"', self.gate)
        self.assertIn('--judge-model) JUDGE_MODEL="$2"', self.gate)
        lens = (ROOT / "evals" / "lens-ab" / "run.sh").read_text(encoding="utf-8")
        self.assertRegex(lens, r'(?m)^MODELS="claude-[a-z]+-\d+-\d+ claude-[a-z]+-\d+-\d+"$')
        self.assertRegex(lens, r'(?m)^JUDGE_MODEL="\$\{MAGICIAN_JUDGE_MODEL:-claude-[a-z]+-\d+-\d+\}"$')


class GeneratorRules(unittest.TestCase):
    """The rule engine fails closed: a rule whose source text moved stops the build."""

    def setUp(self) -> None:
        self.rules = gen.Rules()

    def test_a_missing_passage_fails_the_build(self) -> None:
        text = "one\ntwo. three.\nfour\n"
        for rule in (("sub", "absent", "x"), ("re", r"abs+ent", "x"), ("line", "absent", None),
                     ("cut", "absent", "four", ""), ("cut", "one", "absent", ""), ("sentence", "absent", ""),
                     ("body", "absent", "x")):
            with self.subTest(rule=rule[0]):
                with self.assertRaises(gen.BuildError):
                    self.rules.one(rule, text, "t.md")
        with self.assertRaises(gen.BuildError):
            self.rules.one(("line", "t", None), "two\nthree\n", "t.md")      # two lines match: ambiguous

    def test_rule_kinds(self) -> None:
        one = self.rules.one
        self.assertEqual(one(("line", "b", "B"), "a\nb x\nc", "t"), "a\nB\nc")
        self.assertEqual(one(("line", "b", None), "a\n\nb x\n\nc", "t"), "a\n\nc")
        self.assertEqual(one(("cut", "b", "d", "X"), "a\nb\nc\nd\ne", "t"), "a\nX\ne")
        self.assertEqual(one(("cut", "b", "<d", ""), "a\nb\nc\nd\ne", "t"), "a\nd\ne")
        self.assertEqual(one(("cut", "b", None, "X"), "a\nb\nc", "t"), "a\nX")
        self.assertEqual(one(("sentence", "kg", "Use Grep."), "1. **Read.** Keep. With `kg query` go. Then stop.", "t"),
                         "1. **Read.** Keep. Use Grep. Then stop.")
        self.assertEqual(one(("sentence", "kg", ""), "- First with kg. Second stays.", "t"), "- Second stays.")
        self.assertEqual(one(("sentence", "gone.", ""), "Keep this. This is gone. And this stays.", "t"),
                         "Keep this. And this stays.")

    def test_markers(self) -> None:
        src = "keep\n<!-- full-only:start -->\ncut me\n<!-- full-only:end -->\n<!-- directory: use Grep -->\nend"
        self.assertEqual(gen.apply_markers(src, "t.md"), "keep\nuse Grep\nend")
        for bad in ("a\n<!-- full-only:start -->\nb", "a\n<!-- full-only:end -->\nb",
                    "<!-- full-only:start -->\n<!-- full-only:start -->\nx\n<!-- full-only:end -->",
                    "text <!-- full-only:start --> on a line\nx"):
            with self.subTest(text=bad[:30]):
                with self.assertRaises(gen.BuildError):
                    gen.apply_markers(bad, "t.md")

    def test_no_source_file_carries_a_marker_the_codex_build_would_ship(self) -> None:
        """Markers are HTML comments, and scripts/build_codex.py does not strip them. Today the rule
        table does all the work; a marker added to a source file needs the strip there first."""
        codex = (ROOT / "scripts" / "build_codex.py").read_text(encoding="utf-8")
        if "full-only" in codex:
            self.skipTest("build_codex.py handles the markers")
        for folder in ("skills", "agents", "lore"):
            for p in sorted((ROOT / folder).rglob("*.md")):
                with self.subTest(file=p.relative_to(ROOT).as_posix()):
                    text = p.read_text(encoding="utf-8")
                    self.assertNotIn("<!-- full-only:", text)
                    self.assertNotIn("<!-- directory:", text)

    def test_frontmatter_conversion(self) -> None:
        fm = ["name: x", "description: Does a thing; use it.", "allowed-tools: Read, Bash(kg query *), Grep, Edit(./a/**), LS",
              'argument-hint: "[a] [b, c]"', "effort: high", "paths:", '  - ".github/**"', "disable-model-invocation: true"]
        out = gen.edition_frontmatter("skills/x/SKILL.md", fm, "skill").split("\n")
        self.assertEqual(out, ["---", "name: x", "description: Does a thing; use it.", "allowed-tools: Read, Grep, LS",
                               'argument-hint: "[a] [b, c]"', "disable-model-invocation: true", "---", ""])
        out = gen.edition_frontmatter("skills/x/SKILL.md", ["name: x", "description: d", "allowed-tools: Bash(a *), Agent"], "skill")
        self.assertNotIn("allowed-tools", out, "an empty grant is dropped")
        out = gen.edition_frontmatter("agents/x.md", ["name: x", "description: d", "tools: Read, Bash", "model: opus",
                                                      "memory: project", "color: red"], "agent")
        self.assertEqual(out, "---\nname: x\ndescription: d\ntools: Read\nmodel: opus\n---\n")
        with self.assertRaises(gen.BuildError):
            gen.edition_frontmatter("skills/x/SKILL.md", ["name: x", "description: ${CLAUDE_PLUGIN_ROOT}/x"], "skill")


if __name__ == "__main__":
    unittest.main()
