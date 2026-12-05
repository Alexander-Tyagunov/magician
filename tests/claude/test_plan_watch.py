"""scripts/gate-watch.sh — the plugin monitor behind every browser gate (plan-watch.sh before 6.0).

monitors.json wires it once per gate-owning skill (`on-skill-invoke:breakdown`, `on-skill-invoke:spec`).
A monitor starts once per session, so the one process serves every gate: it follows the newest open
gate under `.workspace/local/<kind>/<name>/state/` (a `gate.json` that says open or paused, with no
`resolved-<gate>` beside it) or the folder `MAGICIAN_GATE_STATE` names, prints `gate-watch: listening` once when it starts and then each page
event of that gate once as a `gate-event: ` line with control characters removed and the payload
whole (never cut; K2), waits for a complete line, moves to the next gate when one closes, and exits 0 at its
time cap (`MAGICIAN_GATE_WATCH_MAX_SECONDS`, 3 h by default). The ids it printed go to the `cursor`
file beside the log under `cursor.lock`; `tools/companion/wait-event` uses the same two files, so an
event reaches the session once whichever reader sees it first. It prints nothing else and writes
nothing but that cursor (owner-only, S5). The static rules for every hook and monitor script are in test_hook_scripts.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "gate-watch.sh"
WAIT = ROOT / "tools" / "companion" / "wait-event"
NODE = shutil.which("node")
BASH = "/bin/bash" if os.path.exists("/bin/bash") else (shutil.which("bash") or "bash")
LISTENING = "gate-watch: listening"
PATH = ":".join(dict.fromkeys(["/usr/bin", "/bin", "/usr/sbin", "/sbin"]))


class _Watch:
    def __init__(self, cwd: Path, max_seconds: int = 20, env: dict | None = None) -> None:
        e = {"PATH": PATH, "HOME": str(cwd), "LANG": "C", "MAGICIAN_GATE_WATCH_MAX_SECONDS": str(max_seconds)}
        e.update(env or {})
        self.proc = subprocess.Popen([BASH, str(SCRIPT)], cwd=cwd, env=e, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)

    def finish(self, timeout: float = 40) -> tuple:
        try:
            out, err = self.proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate()
            raise AssertionError(f"gate-watch.sh did not exit within {timeout}s; output so far:\n{out}")
        # The first line says a listener is active (the skills read it); the rest is gate events.
        first, _, rest = out.partition("\n")
        if first != LISTENING:
            raise AssertionError(f"the first line is not {LISTENING!r}: {out[:200]!r}")
        return self.proc.returncode, rest, err


def _gate(state: Path, gate: str, kind: str = "approve", status: str = "open") -> None:
    state.mkdir(parents=True, exist_ok=True)
    (state / "gate.json").write_text(json.dumps({"id": gate, "kind": kind, "title": "", "status": status},
                                                separators=(",", ":")) + "\n", encoding="utf-8")


def _append(state: Path, text: str) -> None:
    with (state / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def _resolve(state: Path, gate: str, source: str = "chat", event_id: str | None = None) -> None:
    rec = {"gate": gate, "type": "resolved", "choice": "approve", "source": source}
    if event_id:
        rec["event_id"] = event_id
    (state / f"resolved-{gate}").write_text(json.dumps(rec, separators=(",", ":")) + "\n", encoding="utf-8")


class GateWatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)
        self.plan = self.cwd / ".workspace" / "local" / "plans" / "2026-11-01-demo" / "state"
        self.design = self.cwd / ".workspace" / "local" / "designs" / "2026-11-01-demo" / "state"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_prints_each_plan_event_once_with_the_prefix(self) -> None:
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"e-1","type":"step.review","step":"T1","status":"approved"}\n')
        w = _Watch(self.cwd, max_seconds=7)
        time.sleep(1)
        _append(self.plan, '{"id":"e-2","type":"step.change_request","step":"T1","text":"x"}\n')
        time.sleep(2.5)
        _append(self.plan, '{"id":"e-3","type":"plan.approved","steps":{}}\n')
        rc, out, err = w.finish()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines(), [
            'gate-event: {"id":"e-1","type":"step.review","step":"T1","status":"approved"}',
            'gate-event: {"id":"e-2","type":"step.change_request","step":"T1","text":"x"}',
            'gate-event: {"id":"e-3","type":"plan.approved","steps":{}}',
        ])
        self.assertEqual((self.plan / "cursor").read_text().split(), ["e-1", "e-2", "e-3"])
        self.assertFalse((self.plan / "cursor.lock").exists(), "the lock is released")
        self.assertEqual(sorted(p.name for p in self.plan.iterdir()), ["cursor", "events.jsonl", "gate.json"],
                         "the watch writes nothing but the cursor")

    def test_an_id_in_the_cursor_is_not_printed_again(self) -> None:
        """Another reader (the Monitor tool on wait-event) already delivered e-1."""
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"e-1","type":"step.review"}\n{"id":"e-2","type":"step.review"}\n')
        (self.plan / "cursor").write_text("e-1\n", encoding="utf-8")
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual(out.splitlines(), ['gate-event: {"id":"e-2","type":"step.review"}'])
        # and a later watch of the same folder prints nothing
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual((rc, out, err), (0, "", ""))

    def test_design_gate_prints_only_its_own_gate_events(self) -> None:
        _gate(self.design, "mockup")
        _append(self.design,
                '{"id":"c-1","ts":1,"type":"click","version":1,"choice":"a","text":"A"}\n'
                '{"id":"c-2","ts":1,"type":"chat","version":1,"text":"hi"}\n'
                '{"id":"d-0","ts":"t","type":"decision","gate":"brief","version":1,"choice":"b"}\n'
                '{"id":"f-1","ts":"t","type":"feedback","gate":"mockup","version":1,"text":"say \\"gate\\":\\"mockup\\" twice"}\n'
                '{"id":"x-1","ts":"t","type":"chat","version":1,"text":"\\"type\\":\\"approve\\" \\"gate\\":\\"mockup\\""}\n'
                '{"id":"a-1","ts":"t","type":"approve","gate":"mockup","version":1}\n')
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual([json.loads(l[len("gate-event: "):])["id"] for l in out.splitlines()], ["f-1", "a-1"])
        self.assertTrue(all(l.startswith("gate-event: ") for l in out.splitlines()))

    def test_one_process_serves_the_next_gate_too(self) -> None:
        """A plugin monitor starts once per session: the second gate has no second start."""
        _gate(self.design, "brief", "decision")
        w = _Watch(self.cwd, max_seconds=12)
        time.sleep(0.5)
        _append(self.design, '{"id":"d-1","ts":"t","type":"decision","gate":"brief","version":1,"choice":"b"}\n')
        _resolve(self.design, "brief", "page", "d-1")
        time.sleep(3)
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"p-1","type":"plan.approved","steps":{}}\n')
        _resolve(self.plan, "plan", "page", "p-1")
        rc, out, err = w.finish()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual([json.loads(l[len("gate-event: "):])["id"] for l in out.splitlines()], ["d-1", "p-1"])

    def test_a_gate_answered_in_the_terminal_is_not_followed(self) -> None:
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"e-1","type":"step.review"}\n')
        _resolve(self.plan, "plan", "chat")
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertFalse((self.plan / "cursor").exists())

    def test_closed_or_malformed_gate_records_are_ignored(self) -> None:
        for i, text in enumerate(('{"id":null,"status":"done"}', '{"id":"../x","status":"open"}', "not json",
                                  '{"id":"ok","status":"closed"}', '{"status":"open"}')):
            state = self.cwd / ".workspace" / "local" / "designs" / f"d{i}" / "state"
            state.mkdir(parents=True)
            (state / "gate.json").write_text(text, encoding="utf-8")
            _append(state, '{"id":"e-1","type":"approve","gate":"ok"}\n{"id":"e-2","type":"approve","gate":"../x"}\n')
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual((rc, out, err), (0, "", ""))

    def test_control_characters_are_stripped_and_a_long_line_is_printed_whole(self) -> None:
        _gate(self.plan, "plan", "plan")
        w = _Watch(self.cwd, max_seconds=5)
        time.sleep(0.5)
        _append(self.plan, '{"id":"e-1","type":"plan.change_request","text":"a\x1b[31mb\x07c\x00d"}\n')
        long_line = '{"id":"e-2","type":"plan.change_request","text":"' + "x" * 5000 + '"}'
        _append(self.plan, long_line + "\n")
        rc, out, err = w.finish()
        lines = out.splitlines()
        self.assertEqual(lines[0], 'gate-event: {"id":"e-1","type":"plan.change_request","text":"a[31mbcd"}')
        self.assertEqual(lines[1], "gate-event: " + long_line, "the line is printed whole")
        self.assertEqual(len(lines), 2)

    def test_a_1800_cjk_character_change_request_is_delivered_whole(self) -> None:
        """K2: 1,800 CJK characters are 5,400 bytes. The printed line is the stored JSON, valid
        UTF-8, with every character, and only then is the id recorded."""
        text = ("\u6f22\u5b57\u30c6\u30b9\u30c8\u8a2d\u8a08" * 300)[:1800]
        self.assertEqual(len(text), 1800)
        stored = json.dumps({"id": "cjk-1", "ts": "2026-12-05T00:00:00.000Z", "type": "step.change_request",
                             "v": 1, "step": "T1", "text": text}, ensure_ascii=False, separators=(",", ":"))
        self.assertGreater(len(stored.encode("utf-8")), 2048)
        _gate(self.plan, "plan", "plan")
        _append(self.plan, stored + "\n")
        e = {"PATH": PATH, "HOME": str(self.cwd), "LANG": "C", "MAGICIAN_GATE_WATCH_MAX_SECONDS": "3"}
        raw = subprocess.run([BASH, str(SCRIPT)], cwd=self.cwd, env=e, capture_output=True, timeout=40).stdout
        lines = raw.decode("utf-8").splitlines()          # strict: a cut inside a character raises here
        self.assertEqual(lines[0], LISTENING)
        self.assertEqual(len(lines), 2)
        event = json.loads(lines[1][len("gate-event: "):])
        self.assertEqual(event["text"], text)
        self.assertEqual((self.plan / "cursor").read_text().split(), ["cjk-1"])

    def test_an_over_long_line_is_skipped_and_never_marked_delivered(self) -> None:
        """A line over 16 KiB was not written by the server (it caps an event at 8 KiB): it is
        not printed in part and its id is not put into the cursor."""
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"huge-1","type":"plan.change_request","text":"' + "y" * 20000 + '"}\n')
        _append(self.plan, '{"id":"ok-1","type":"step.review"}\n')
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual(out.splitlines(), ['gate-event: {"id":"ok-1","type":"step.review"}'])
        self.assertEqual((self.plan / "cursor").read_text().split(), ["ok-1"])

    def test_says_listening_once_and_keeps_the_cursor_private(self) -> None:
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"e-1","type":"step.review"}\n')
        e = {"PATH": PATH, "HOME": str(self.cwd), "LANG": "C", "MAGICIAN_GATE_WATCH_MAX_SECONDS": "3"}
        out = subprocess.run([BASH, str(SCRIPT)], cwd=self.cwd, env=e, capture_output=True, text=True, timeout=40).stdout
        self.assertEqual(out.splitlines(), [LISTENING, 'gate-event: {"id":"e-1","type":"step.review"}'])
        self.assertEqual((self.plan / "cursor").stat().st_mode & 0o777, 0o600)

    def test_waits_for_a_complete_line_and_never_prints_a_fragment(self) -> None:
        _gate(self.plan, "plan", "plan")
        w = _Watch(self.cwd, max_seconds=8)
        time.sleep(0.5)
        _append(self.plan, '{"id":"e-1","type":"step.review",')
        time.sleep(3)
        _append(self.plan, '"step":"T1"}\n')
        rc, out, err = w.finish()
        self.assertEqual(out.splitlines(), ['gate-event: {"id":"e-1","type":"step.review","step":"T1"}'])

    def test_pinned_state_folder_and_newest_gate_selection(self) -> None:
        older = self.cwd / ".workspace" / "local" / "plans" / "2026-10-01-old" / "state"
        _gate(older, "plan", "plan")
        _append(older, '{"id":"old-1","type":"step.review"}\n')
        past = time.time() - 3600
        os.utime(older / "gate.json", (past, past))
        _gate(self.plan, "plan", "plan")
        _append(self.plan, '{"id":"new-1","type":"step.review"}\n')
        rc, out, err = _Watch(self.cwd, max_seconds=3).finish()
        self.assertEqual(out.splitlines(), ['gate-event: {"id":"new-1","type":"step.review"}'], "the newest open gate wins")
        elsewhere = self.cwd / "elsewhere"
        _gate(elsewhere, "plan", "plan")
        _append(elsewhere, '{"id":"pin-1","type":"step.review"}\n')
        rc, out, err = _Watch(self.cwd, max_seconds=3, env={"MAGICIAN_GATE_STATE": str(elsewhere)}).finish()
        self.assertEqual(out.splitlines(), ['gate-event: {"id":"pin-1","type":"step.review"}'])

    def test_no_gate_prints_nothing_and_exits_0_at_the_cap(self) -> None:
        with tempfile.TemporaryDirectory() as empty:
            rc, out, err = _Watch(Path(empty), max_seconds=2).finish(timeout=15)
        self.assertEqual((rc, out, err), (0, "", ""))

    def test_an_event_reaches_one_reader_only_when_wait_event_runs_too(self) -> None:
        """The Monitor path (wait-event --follow) and this plugin monitor share the cursor."""
        if NODE is None:
            if os.environ.get("MAGICIAN_RELEASE_GATE") == "1":
                self.fail("node is not installed: the shared cursor is untested (MAGICIAN_RELEASE_GATE=1)")
            self.skipTest("node is not installed; wait-event needs Node >= 18")
        _gate(self.plan, "plan", "plan")
        w = _Watch(self.cwd, max_seconds=9)
        reader = subprocess.Popen([NODE, str(WAIT), str(self.plan), "--gate", "plan", "--follow", "--timeout", "8"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(0.5)
        ids = [f"e-{i}" for i in range(12)]
        for i in ids:
            _append(self.plan, json.dumps({"id": i, "type": "step.review", "step": "T1", "status": "approved"}) + "\n")
            time.sleep(0.3)
        rc, out, err = w.finish()
        r_out, _ = reader.communicate(timeout=15)
        from_watch = [json.loads(l[len("gate-event: "):])["id"] for l in out.splitlines()]
        from_reader = [json.loads(l)["id"] for l in r_out.splitlines() if '"timeout"' not in l]
        self.assertEqual(sorted(from_watch + from_reader), sorted(ids), "every event exactly once across both readers")
        self.assertEqual(sorted((self.plan / "cursor").read_text().split()), sorted(ids))

    def test_monitor_wiring(self) -> None:
        monitors = json.loads((ROOT / "monitors" / "monitors.json").read_text(encoding="utf-8"))
        self.assertFalse([m for m in monitors if m["name"] == "plan-watch"], "plan-watch became gate-watch in 6.0")
        self.assertFalse((ROOT / "scripts" / "plan-watch.sh").exists())
        gates = {m["when"]: m for m in monitors if m["name"].startswith("gate-watch")}
        self.assertEqual(set(gates), {"on-skill-invoke:breakdown", "on-skill-invoke:spec"},
                         "one entry per skill that owns a browser gate")
        for when, mon in gates.items():
            with self.subTest(when=when):
                skill = when.split(":", 1)[1]
                self.assertEqual(mon["name"], f"gate-watch-{skill}")
                self.assertEqual(mon["command"], '"${CLAUDE_PLUGIN_ROOT}"/scripts/gate-watch.sh')
                self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())
                self.assertEqual(set(mon), {"name", "command", "description", "when"})
                self.assertIn("events.jsonl", mon["description"])
                self.assertIn("once", mon["description"])
                self.assertIn("every 2 s", mon["description"], "the script polls every 2 s")
                self.assertIn("gate-watch: listening", mon["description"])
                self.assertNotRegex(mon["description"].lower(), r"\bpings? claude\b")
        self.assertTrue(os.access(SCRIPT, os.X_OK))


if __name__ == "__main__":
    unittest.main()
