"""Static contract for the optional HUD plugin (extras/magician-hud) and for the core loading no mod.

5.1 moved the experimental Claude Code mod out of the core plugin (C4, D14, D15). The core's
hooks/hooks.json has no `modules` key, so installing magician loads no in-process code. The mod is
its own plugin, listed in the same marketplace, and opt-in is by install: no environment switch.
The HUD only observes and draws. It registers no hook on a tool call or a permission check, runs
one fixed read-only command, and its agent.spawn hook has a catch handler that hands the event on.
The blast-radius confirm it carried in 5.0 is now the guard's own permissionDecision "ask"
(tests/claude/test_destructive_guard.py).

These tests read files only (and run node when it is on PATH); the behaviour tests are
extras/magician-hud/hooks/register.test.ts, run by `claude plugin test extras/magician-hud`.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE_HOOKS = ROOT / "hooks" / "hooks.json"
CORE_MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
HUD = ROOT / "extras" / "magician-hud"
HUD_MANIFEST = HUD / ".claude-plugin" / "plugin.json"
HUD_HOOKS = HUD / "hooks" / "hooks.json"
MOD = HUD / "hooks" / "register.js"
MOD_TEST = HUD / "hooks" / "register.test.ts"
HUD_README = HUD / "README.md"
GUARD = ROOT / "scripts" / "destructive-guard.sh"
STATUSLINE = ROOT / "tools" / "magician-statusline"
OLD_SWITCH = "MAGICIAN" + "_MODS"


def _code(src: str) -> str:
    """The module without // line comments and /* */ blocks (string contents are kept)."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$", "", line) for line in src.splitlines())


class CoreLoadsNoModTests(unittest.TestCase):
    def test_core_hooks_json_has_no_modules_key(self) -> None:
        config = json.loads(CORE_HOOKS.read_text(encoding="utf-8"))
        self.assertEqual(set(config), {"hooks"})

    def test_core_has_no_mods_folder_and_no_module_file(self) -> None:
        self.assertFalse((ROOT / "mods").exists(), "mods/ is back in the core plugin")
        for path in (ROOT / "hooks").iterdir():
            self.assertEqual(path.name, "hooks.json", f"unexpected file in hooks/: {path.name}")

    def test_no_core_file_runs_or_names_the_hud_module(self) -> None:
        """Nothing the core ships at run time reaches into extras/ or reads the old switch."""
        for folder in ("hooks", "scripts", "tools", "monitors", "skills", "agents"):
            for path in (ROOT / folder).rglob("*"):
                if not path.is_file():
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                rel = str(path.relative_to(ROOT))
                self.assertNotIn(OLD_SWITCH, text, rel)
                self.assertNotIn("register.js", text, rel)
                self.assertNotIn("extras/magician-hud", text, rel)

    def test_the_guard_no_longer_has_a_mode_for_the_mod(self) -> None:
        self.assertNotIn("ALL_SOFT", GUARD.read_text(encoding="utf-8"))


class HudPluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(HUD_MANIFEST.read_text(encoding="utf-8"))

    def test_manifest_fields(self) -> None:
        m = self.manifest
        self.assertEqual(m["name"], "magician-hud")
        self.assertEqual(m["license"], "MIT")
        self.assertTrue(m["description"].strip())
        self.assertTrue(m["author"]["name"].strip())
        self.assertEqual(m["engines"], json.loads(CORE_MANIFEST.read_text(encoding="utf-8"))["engines"])
        self.assertEqual(m["network"], {"hosts": []}, "the HUD reaches no host")
        for key in ("userConfig", "hooks", "mcpServers", "dependencies"):
            self.assertNotIn(key, m)

    def test_version_matches_the_core(self) -> None:
        core = json.loads(CORE_MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(self.manifest["version"], core["version"])

    def test_hooks_json_names_the_module_beside_it(self) -> None:
        config = json.loads(HUD_HOOKS.read_text(encoding="utf-8"))
        self.assertEqual(config, {"modules": ["./register.js"]})
        self.assertNotIn("..", config["modules"][0])
        self.assertEqual((HUD_HOOKS.parent / config["modules"][0]).resolve(), MOD.resolve())
        self.assertTrue(MOD.is_file())
        self.assertTrue(MOD_TEST.is_file(), "the claude plugin test file is missing")

    def test_hud_folder_holds_only_its_own_files(self) -> None:
        files = sorted(str(p.relative_to(HUD)) for p in HUD.rglob("*") if p.is_file())
        self.assertEqual(files, [".claude-plugin/plugin.json", "README.md", "hooks/hooks.json",
                                 "hooks/register.js", "hooks/register.test.ts"])

    def test_marketplace_lists_the_three_plugins(self) -> None:
        plugins = json.loads(MARKETPLACE.read_text(encoding="utf-8"))["plugins"]
        self.assertEqual([(p["name"], p["source"]) for p in plugins],
                         [("magician", "./"), ("magician-hud", "./extras/magician-hud"),
                          ("magician-atlassian", "./extras/magician-atlassian")])

    def test_core_does_not_depend_on_the_hud(self) -> None:
        core = json.loads(CORE_MANIFEST.read_text(encoding="utf-8"))
        self.assertNotIn("magician-hud", json.dumps(core.get("dependencies", [])))

    def test_readme_says_what_it_is_and_what_it_runs(self) -> None:
        text = HUD_README.read_text(encoding="utf-8")
        prose = re.sub(r"```.*?```", "", text, flags=re.S)
        self.assertGreaterEqual(len(prose.split()), 40)
        for needle in ("optional", "experimental", "git branch --show-current",
                       ".workspace/local/session-state.md", "no network request",
                       "/plugin install magician-hud@magician", "research preview"):
            self.assertIn(needle, text, needle)
        self.assertIn(OLD_SWITCH, text, "the README says the old switch is no longer read")


class ObserveOnlyTests(unittest.TestCase):
    """The HUD never decides anything: no gating event without a catch, no verdict of its own."""

    def setUp(self) -> None:
        self.src = MOD.read_text(encoding="utf-8")
        self.code = _code(self.src)

    def test_module_is_an_es_module_exporting_register(self) -> None:
        self.assertRegex(self.src, r"(?m)^export function register\(on\)", "register must be exported")
        self.assertNotRegex(self.code, r"\brequire\(|\bimport\(", "ES module imports only")
        self.assertNotRegex(self.code, r"(?m)^import ", "the module imports nothing")

    def test_registered_events_are_exactly_the_observing_set(self) -> None:
        events = re.findall(r"\bon\('([a-z.]+)'", self.code)
        self.assertEqual(sorted(events), ["agent.spawn", "session.start", "turn.complete", "turn.start",
                                          "turn.step", "ui.render", "ui.render"])
        for gone in ("tool.check", "tool.call", "prompt.submit", "http.fetch", "config.set"):
            self.assertNotIn(gone, self.code)

    def test_no_verdict_and_no_changed_event(self) -> None:
        for word in ("decision", "decider", "deny", "allow", "permissionDecision"):
            self.assertNotRegex(self.code, r"\b" + word + r"\b", word)
        # every next(...) call hands on the event it received, unchanged
        calls = re.findall(r"\bnext\(([^)]*)\)", self.code)
        self.assertTrue(calls)
        self.assertEqual(set(calls), {"e"})

    def test_agent_spawn_has_a_catch_that_hands_the_event_on(self) -> None:
        block = self.code.split("on('agent.spawn'", 1)[1].split("\n\n", 1)[0]
        self.assertIn("}).catch(async ($, e, next) => next(e))", block)
        self.assertEqual(self.code.count(".catch("), 1)

    def test_api_calls_are_the_declared_small_set(self) -> None:
        calls = set(re.findall(r"\$\.([a-z]+\.[a-zA-Z]+)\(", self.code))
        self.assertEqual(calls, {"session.usage", "session.model", "process.run", "ui.invalidate", "fs.exists",
                                 "fs.read", "agent.list", "ui.open", "ui.resolve"})
        for banned in ("http.", "fs.write", "store.", "model.complete", "prompt.", "env."):
            self.assertNotIn("$." + banned, self.code, banned)

    def test_the_only_process_is_the_fixed_branch_read(self) -> None:
        runs = re.findall(r"\$\.process\.run\((\[[^\]]*\])", self.code)
        self.assertEqual(runs, ["['git', 'branch', '--show-current']"])
        self.assertNotIn("plugin.root", self.code)
        self.assertNotIn("destructive-guard", self.src)

    def test_no_environment_switch(self) -> None:
        self.assertNotIn(OLD_SWITCH, self.code)
        self.assertNotIn("isEnabled", self.code)
        self.assertNotIn(OLD_SWITCH, MOD_TEST.read_text(encoding="utf-8"))

    def test_rot_thresholds_match_the_statusline(self) -> None:
        sl = STATUSLINE.read_text(encoding="utf-8")
        rot = re.search(r"def _rot\(pct\):(.*?)\n\n", sl, flags=re.S).group(1)
        severe, warn = (int(x) for x in re.findall(r"pct >= (\d+)", rot))
        self.assertIn(f"export const ROT_WARN = {warn}", self.src)
        self.assertIn(f"export const ROT_SEVERE = {severe}", self.src)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NodeTests(unittest.TestCase):
    def _run(self, script: str) -> dict:
        r = subprocess.run(["node", "--input-type=module", "-e", script, MOD.as_uri()],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_node_check(self) -> None:
        r = subprocess.run(["node", "--check", str(MOD)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_pure_helpers(self) -> None:
        out = self._run(
            "const m = await import(process.argv[1]);"
            "const out = {"
            " st: m.parseSessionState('Phase 2: Planning\\nPhase 4: Implementation\\nWave 1/3'),"
            " rot: [m.rotWarning(79), m.rotWarning(80), m.rotWarning(92)],"
            " label: m.spawnLabel({ subagentType: 'magician:reviewer', description: 'a\\u202eb\\nc' + 'x'.repeat(200) }),"
            " bare: m.spawnLabel({}) };"
            "console.log(JSON.stringify(out));"
        )
        self.assertEqual(out["st"], {"phase": "4 Implementation", "wave": "1/3"})
        self.assertEqual(out["rot"], ["", "⚠ context rot", "🔴 context rot"])
        self.assertTrue(out["label"].startswith("magician:reviewer: a b c"))
        self.assertEqual(len(out["label"]), 80)
        self.assertEqual(out["bare"], "agent")

    def test_agent_spawn_and_its_catch_hand_the_event_on_when_every_call_fails(self) -> None:
        out = self._run(
            "const m = await import(process.argv[1]);"
            "const hooks = {}, catches = {};"
            "m.register((name, a, b) => { hooks[name] = b ?? a; return { catch(c) { catches[name] = c } } });"
            "const broken = new Proxy({}, { get() { throw new Error('no api') } });"
            "const e = { subagentType: 'x', description: 'y' };"
            "const seen = [];"
            "const next = async (ev) => { seen.push(ev === e); return { started: true } };"
            "const a = await hooks['agent.spawn'](broken, e, next);"
            "const b = await catches['agent.spawn'](broken, e, next);"
            "console.log(JSON.stringify({ a, b, seen, catches: Object.keys(catches) }));"
        )
        self.assertEqual(out, {"a": {"started": True}, "b": {"started": True}, "seen": [True, True],
                               "catches": ["agent.spawn"]})


if __name__ == "__main__":
    unittest.main()
