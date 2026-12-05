"""Manifest-integrity contract for the Claude-side plugin.

A plugin that fails to load is invisible: a malformed `.claude-plugin/plugin.json`, a marketplace
entry that redeclares `version` (which the manifest silently overrides), or a manifest that names a
component directory that does not exist all fail silently at install time. This gate makes the
manifest itself testable, and keeps the version stamped in every place a release must bump it in
lock-step.

Reads declarative config + the filesystem only; runs nothing.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
PLUGIN_DIR = ROOT / ".claude-plugin"
PLUGIN_JSON = PLUGIN_DIR / "plugin.json"
MARKETPLACE_JSON = PLUGIN_DIR / "marketplace.json"

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


class ManifestIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plugin = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
        cls.marketplace = json.loads(MARKETPLACE_JSON.read_text(encoding="utf-8"))

    def test_plugin_manifest_has_required_identity(self) -> None:
        for key in ("name", "version", "description"):
            with self.subTest(key=key):
                self.assertIn(key, self.plugin)
                self.assertTrue(str(self.plugin[key]).strip(), f"empty {key}")
        self.assertEqual(self.plugin["name"], "magician")

    def test_version_is_semver(self) -> None:
        self.assertRegex(self.plugin["version"], SEMVER)

    def test_marketplace_is_well_formed(self) -> None:
        self.assertEqual(self.marketplace["name"], "magician")
        plugins = self.marketplace.get("plugins")
        self.assertTrue(plugins and isinstance(plugins, list), "no plugins listed")
        self.assertEqual(plugins[0]["name"], "magician")

    def test_marketplace_entry_omits_version(self) -> None:
        """Single source of truth: the version lives only in plugin.json. Claude Code always uses the
        manifest value and silently ignores a marketplace `version`, so carrying it in both risks a
        stale marketplace value masking a real bump (see code.claude.com/docs version management)."""
        self.assertNotIn("version", self.marketplace["plugins"][0],
                         "marketplace entry must not carry version; plugin.json is authoritative")

    def test_marketplace_description_matches_manifest(self) -> None:
        """The marketplace entry and the manifest describe the same plugin in the same words, so a
        listing never advertises less (or more) than the plugin that installs."""
        self.assertEqual(self.marketplace["plugins"][0].get("description"), self.plugin["description"])

    def test_version_is_synchronized_across_release_surfaces(self) -> None:
        """Every place a release stamps its version must agree, so `4.x` never means two things."""
        version = self.plugin["version"]
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        top = re.search(r"(?m)^## \[([^]]+)\]", changelog)
        self.assertIsNotNone(top, "no versioned heading in CHANGELOG.md")
        self.assertEqual(top.group(1), version, "CHANGELOG top entry != plugin version")

        # The README carries no version stamp to keep in sync: it has no badges and no remote images
        # (the plugin directory accepts Markdown images of bundled files only).
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotRegex(readme, r"(?i)shields\.io", "README.md must not carry a shields.io badge")
        remote = re.findall(r"!\[[^\]]*\]\(\s*<?((?:https?:)?//[^)\s>]+)", readme)
        remote += re.findall(r"(?i)<img\b[^>]*\bsrc\s*=\s*[\"']?((?:https?:)?//[^\"'\s>]+)", readme)
        self.assertEqual(remote, [], f"README.md must not reference remote images: {remote}")

    def test_engines_floor_is_declared(self) -> None:
        """C5: the plugin needs Claude Code 2.1.330 or later (the shape strict validate accepts on
        2.1.337). Clients from 2.1.323 skip the plugin below the floor; scripts/session-start.sh
        prints one line on older ones, which ignore the key (tests/claude/test_session_start.py)."""
        self.assertEqual(self.plugin.get("engines"), {"claude-code": ">=2.1.330"})

    def test_network_hosts_are_declared_as_plain_host_strings(self) -> None:
        """C6, D16: every host a bundled command reaches is listed, as a plain string. A bare *
        and objects are not accepted. Self-hosted Jira or Confluence hosts are the user's own
        and cannot be listed here; the README says so."""
        hosts = self.plugin.get("network", {}).get("hosts")
        self.assertEqual(set(self.plugin["network"]), {"hosts"})
        self.assertIsInstance(hosts, list)
        self.assertEqual(len(hosts), len(set(hosts)))
        for host in hosts:
            with self.subTest(host=host):
                self.assertIsInstance(host, str)
                self.assertRegex(host, r"^(\*\.)?[a-z0-9-]+(\.[a-z0-9-]+)*$")
                self.assertNotEqual(host, "*")
        # Atlassian Cloud (tools/jira, tools/confluence), GitHub and GitLab through the user's own
        # gh and glab (scripts/ci-watch.sh, /land, /critique), and the local companion and plan pages.
        self.assertEqual(sorted(hosts), sorted(["*.atlassian.net", "api.github.com", "github.com", "gitlab.com",
                                                "localhost", "127.0.0.1"]))
        self.assertNotIn("cdn.jsdelivr.net", hosts, "the views load nothing from a CDN")

    def test_every_literal_host_in_bundled_code_is_declared(self) -> None:
        """A new http(s) host written into a tool, script or monitor fails here until it is
        declared (documentation links in comments and help text are not requests, so only the
        host-shaped ones outside the known documentation sites count)."""
        hosts = set(self.plugin["network"]["hosts"])
        docs = {"code.claude.com", "docs.claude.com", "claude.com", "www.w3.org", "json-schema.org",
                "example.com", "example.test", "example.org", "id.atlassian.com", "developer.atlassian.com",
                "modelcontextprotocol.io", "spdx.org", "semver.org", "keepachangelog.com", "www.anthropic.com"}
        found = set()
        for folder in ("tools", "scripts", "monitors"):
            for path in (ROOT / folder).rglob("*"):
                if not path.is_file() or path.suffix in {".md", ".pyc"} or path.name in {"build_codex.py", "gate.sh"}:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for m in re.finditer(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,}|localhost|127\.0\.0\.1)", text):
                    found.add(m.group(1).lower())
        def declared(host: str) -> bool:
            return host in hosts or any(h.startswith("*.") and host.endswith(h[1:]) for h in hosts)
        undeclared = sorted(h for h in found if not declared(h) and h not in docs)
        self.assertEqual(undeclared, [], f"hosts in bundled code that plugin.json does not declare: {undeclared}")

    def test_listing_fields_point_at_the_repository(self) -> None:
        """D17: the directory listing reads these from plugin.json. Each is an https URL into the
        plugin's own repository, and the file it names exists."""
        repo = self.plugin["repository"]
        self.assertEqual(self.plugin.get("privacyPolicyUrl"), repo + "/blob/main/PRIVACY.md")
        self.assertEqual(self.plugin.get("documentationUrl"), repo + "/blob/main/README.md")
        self.assertEqual(self.plugin.get("supportUrl"), repo + "/issues")
        for name in ("PRIVACY.md", "README.md", "LICENSE"):
            self.assertTrue((ROOT / name).is_file(), name)
        self.assertEqual(self.plugin.get("license"), "MIT")
        # No icon yet: the directory takes a square PNG or JPEG only, and it locks at first
        # submission, so the owner adds it. A path that does not exist would fail validation.
        if "icon" in self.plugin:
            icon = ROOT / self.plugin["icon"].lstrip("./")
            self.assertTrue(icon.is_file())
            self.assertIn(icon.suffix.lower(), {".png", ".jpg", ".jpeg"})

    def test_marketplace_lists_the_optional_hud_second(self) -> None:
        plugins = self.marketplace["plugins"]
        self.assertEqual([p["name"] for p in plugins], ["magician", "magician-hud", "magician-atlassian"])
        hud = plugins[1]
        self.assertEqual(hud["source"], "./extras/magician-hud")
        self.assertNotIn("version", hud)
        self.assertTrue((ROOT / "extras" / "magician-hud" / ".claude-plugin" / "plugin.json").is_file())
        for key in ("icon", "privacyPolicyUrl", "supportUrl", "documentationUrl"):
            self.assertNotIn(key, hud, "listing fields belong in plugin.json only")

    def test_marketplace_lists_the_optional_atlassian_plugin_third(self) -> None:
        entry = self.marketplace["plugins"][2]
        self.assertEqual(entry["source"], "./extras/magician-atlassian")
        self.assertNotIn("version", entry)
        manifest = json.loads((ROOT / "extras" / "magician-atlassian" / ".claude-plugin" / "plugin.json")
                              .read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], entry["name"])
        self.assertEqual(manifest["version"], self.plugin["version"], "the add-on is released with the core")
        self.assertEqual(entry["description"], manifest["description"])
        for key in ("icon", "privacyPolicyUrl", "supportUrl", "documentationUrl", "mcpServers", "userConfig"):
            self.assertNotIn(key, entry, "listing and component fields belong in plugin.json only")
        self.assertNotIn("mcpServers", self.plugin, "the core registers no MCP server (amendment A10)")

    def test_declared_component_dirs_exist(self) -> None:
        """The runtime discovers agents/, skills/, and hooks/ by convention. If the manifest names a
        component path explicitly, it must resolve inside the plugin; the conventional dirs must exist."""
        for field in ("agents", "skills", "hooks", "commands"):
            value = self.plugin.get(field)
            if not value:
                continue
            rel = value.lstrip("./") if isinstance(value, str) else None
            if rel is None:
                continue
            resolved = (ROOT / rel).resolve()
            with self.subTest(field=field):
                self.assertTrue(resolved.exists(), f"manifest {field} -> missing {value}")
                self.assertTrue(resolved.is_relative_to(ROOT.resolve()),
                                f"manifest {field} escapes plugin root: {value}")

        # Conventional component dirs the plugin actually ships.
        for conventional in ("agents", "skills", "hooks", "scripts"):
            with self.subTest(dir=conventional):
                self.assertTrue((ROOT / conventional).is_dir(),
                                f"missing conventional component dir: {conventional}/")

    def test_codex_marketplace_points_at_codex_plugin_branch(self) -> None:
        """Codex installs from the generated package on the `codex-plugin` branch. Main keeps only the
        marketplace entry that points there, so no Codex build output may come back onto main."""
        codex = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(len(codex["plugins"]), 1)
        source = codex["plugins"][0]["source"]
        self.assertEqual(source["source"], "git-subdir")
        self.assertEqual(source["ref"], "codex-plugin")
        self.assertEqual(source["path"], "./plugins/magician")
        self.assertEqual(source["url"], self.plugin["repository"] + ".git")
        for rel in (".codex-plugin", "plugins", "tests/codex", "hooks/codex-hooks.json",
                    "scripts/codex-destructive-guard.sh", "scripts/codex_destructive_guard.py"):
            path = ROOT / rel
            files = [path] if path.is_file() else [
                p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
            with self.subTest(path=rel):
                self.assertEqual(files, [], f"Codex build output belongs on the codex-plugin branch: {rel}")

    def test_no_forbidden_artifacts_are_tracked(self) -> None:
        """The plugin folder is the repo root, so every tracked file ships. Scratch and marketing
        drafts, local tool state and OS junk must never be tracked anywhere in it, nor sit untracked
        where .gitignore misses them (the next `git add -A` would stage them)."""
        forbidden_name = re.compile(r"^(X-|MEDIUM-|PRESENTATION|TRANSMUTE-)|^gemini_generated\.png$"
                                    r"|^(\.DS_Store|Thumbs\.db|desktop\.ini)$")
        forbidden_dir = {".workspace", ".claude", ".codex", "__MACOSX", "__pycache__"}
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others",
                                  "--exclude-standard"], capture_output=True, text=True, check=True).stdout.split("\0")
        self.assertGreater(len(tracked), 50)
        for rel in filter(None, tracked):
            parts = rel.split("/")
            with self.subTest(path=rel):
                self.assertFalse(forbidden_name.search(parts[-1]), f"scratch or junk file tracked: {rel}")
                self.assertFalse(forbidden_dir & set(parts[:-1]), f"local state tracked: {rel}")

    def test_gitignore_keeps_local_scratch_out(self) -> None:
        """A plain `git add -A` (which a user may run; /land stages by path since 5.1) must not pick up
        the local drafts and tool state."""
        names = ["X-thread.md", "MEDIUM-post.md", "PRESENTATION_v2.md", "TRANSMUTE-notes.md",
                 "gemini_generated.png", ".workspace/shared/specs/a.md", ".claude/launch.json",
                 ".codex/CODEX-TEST.md", "skills/x/.DS_Store", "__MACOSX/a", "desktop.ini",
                 "skills/research/MEDIUM-notes.md", "agents/X-thread.md", "lore/PRESENTATION.md",
                 "docs/TRANSMUTE-x.md", "assets/gemini_generated.png"]
        out = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "--no-index", *names],
                             capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(out), sorted(names))


if __name__ == "__main__":
    unittest.main()
