"""tools/companion/wait-event — the one reader of a companion state folder.

Run for real (Node, no server): an event of the gate comes back as one JSON line with the five
fixed keys and exit 0; no event is exit 3 with a timeout line; `resolve` records a terminal answer
by exclusive creation, so of a click and a typed answer exactly one wins and the other gets exit 4,
in both orders and under a real race; two readers that wait at once never both print an event (one
cursor file, changed under a lock); and page text is treated as data: capped, with control,
bidirectional and zero-width characters removed, and never interpreted.

Loud by design: without `node` these tests are skipped, but with MAGICIAN_RELEASE_GATE=1 they fail.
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
WAIT = ROOT / "tools" / "companion" / "wait-event"
NODE = shutil.which("node")


def run(*args: str, timeout: float = 30):
    p = subprocess.run([NODE, str(WAIT), *args], capture_output=True, text=True, timeout=timeout, check=False)
    return p.returncode, [json.loads(l) for l in p.stdout.splitlines() if l.strip()], p.stderr


def spawn(*args: str):
    return subprocess.Popen([NODE, str(WAIT), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


class WaitEventTests(unittest.TestCase):
    def setUp(self) -> None:
        if NODE is None:
            if os.environ.get("MAGICIAN_RELEASE_GATE") == "1":
                self.fail("node is not installed: wait-event is untested (MAGICIAN_RELEASE_GATE=1)")
            self.skipTest("node is not installed; wait-event needs Node >= 18")
        self._tmp = tempfile.TemporaryDirectory()
        self.state = Path(self._tmp.name) / "state"
        self.state.mkdir()
        self.n = 0

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def append(self, **ev) -> str:
        self.n += 1
        ev = dict({"id": f"e-{self.n}", "ts": "2026-12-05T10:00:00.000Z"}, **ev)
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev) + "\n")
        return ev["id"]

    def click(self, gate: str, type_: str = "decision", **fields) -> str:
        """What the server does on a click: the marker first, then the event line."""
        self.n += 1
        eid = f"e-{self.n}"
        marker = self.state / f"resolved-{gate}"
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, json.dumps({"gate": gate, "type": type_, "choice": fields.get("choice", "approve"),
                                 "source": "page", "event_id": eid, "ts": "2026-12-05T10:00:00.000Z"}).encode())
        os.close(fd)
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"id": eid, "ts": "t", "type": type_, "gate": gate}, **fields)) + "\n")
        return eid

    # ---- event, timeout ----

    def test_an_event_is_one_json_line_and_exit_0(self) -> None:
        self.append(type="decision", gate="brief", choice="b", text="Stream page by page", version=1)
        rc, lines, err = run(str(self.state), "--gate", "brief", "--timeout", "5")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(len(lines), 1)
        self.assertEqual(list(lines[0]), ["gate", "type", "choice", "text", "source", "id"])
        self.assertEqual(lines[0], {"gate": "brief", "type": "decision", "choice": "b", "text": "Stream page by page",
                                    "source": "page", "id": "e-1"})

    def test_a_waiting_reader_gets_an_event_that_arrives_later(self) -> None:
        p = spawn(str(self.state), "--gate", "mockup", "--timeout", "20")
        time.sleep(0.8)
        self.assertIsNone(p.poll())
        self.append(type="approve", gate="mockup")
        out, err = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, err)
        self.assertEqual(json.loads(out)["type"], "approve")
        self.assertEqual(json.loads(out)["choice"], None)

    def test_timeout_is_exit_3_with_one_line(self) -> None:
        t0 = time.monotonic()
        rc, lines, err = run(str(self.state), "--gate", "brief", "--timeout", "1")
        self.assertEqual(rc, 3)
        self.assertEqual(lines, [{"gate": "brief", "type": "timeout", "choice": None, "text": None, "source": None}])
        self.assertLess(time.monotonic() - t0, 5)

    def test_timeout_is_capped_at_80_minutes(self) -> None:
        text = WAIT.read_text(encoding="utf-8")
        self.assertIn("const MAX_TIMEOUT = 4800;", text)
        self.assertIn("Math.min(MAX_TIMEOUT, parseInt(opt.timeout, 10))", text)
        rc, _, err = run(str(self.state), "--gate", "brief", "--timeout", "soon")
        self.assertEqual(rc, 2)
        self.assertIn("--timeout", err)

    def test_only_the_named_gate_and_type_are_delivered(self) -> None:
        self.append(type="click", version=1, choice="a", text="A")
        self.append(type="chat", version=1, text="approve it")
        self.append(type="decision", gate="other", choice="x")
        self.append(type="feedback", gate="brief", text="smaller title")
        self.append(type="decision", gate="brief", choice="a")
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--type", "decision", "--timeout", "2")
        self.assertEqual((rc, lines[0]["type"], lines[0]["choice"]), (0, "decision", "a"))
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--type", "any", "--timeout", "2")
        self.assertEqual((rc, lines[0]["type"], lines[0]["text"]), (0, "feedback", "smaller title"))
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--timeout", "1")
        self.assertEqual(rc, 3, "everything of this gate was delivered")
        rc, _, err = run(str(self.state), "--gate", "brief", "--type", "click")
        self.assertEqual(rc, 2)

    def test_follow_prints_every_event_until_the_gate_closes(self) -> None:
        self.append(type="feedback", gate="mockup", text="one")
        self.append(type="feedback", gate="mockup", text="two")
        self.click("mockup", "approve")
        self.append(type="feedback", gate="mockup", text="late")
        rc, lines, _ = run(str(self.state), "--gate", "mockup", "--follow", "--timeout", "5")
        self.assertEqual(rc, 0)
        self.assertEqual([(l["type"], l["text"]) for l in lines], [("feedback", "one"), ("feedback", "two"), ("approve", None)])

    def test_plan_events_belong_to_the_gate_plan_and_keep_their_fields(self) -> None:
        self.append(type="step.review", v=2, step="T1", status="approved", note="ok")
        self.append(type="step.edit", v=2, step="T2", fields={"intent": "new‮ intent", "files": ["a.py"]})
        self.append(type="plan.approved", v=2, steps={"T1": "approved", "T2": "edited"})
        rc, lines, _ = run(str(self.state), "--gate", "plan", "--follow", "--timeout", "5")
        self.assertEqual(rc, 0)
        self.assertEqual([l["type"] for l in lines], ["step.review", "step.edit", "plan.approved"])
        self.assertEqual((lines[0]["step"], lines[0]["status"], lines[0]["note"], lines[0]["v"]), ("T1", "approved", "ok", 2))
        self.assertEqual(lines[1]["fields"], {"intent": "new intent", "files": ["a.py"]})
        self.assertEqual(lines[2]["steps"], {"T1": "approved", "T2": "edited"})
        self.assertTrue(all(l["gate"] == "plan" and l["source"] == "page" for l in lines))

    def test_a_line_still_being_written_waits(self) -> None:
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write('{"id":"e-9","type":"approve",')
        rc, lines, _ = run(str(self.state), "--gate", "mockup", "--timeout", "1")
        self.assertEqual(rc, 3)
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write('"gate":"mockup"}\nnot json\n[1,2]\n')
        rc, lines, _ = run(str(self.state), "--gate", "mockup", "--timeout", "2")
        self.assertEqual((rc, lines[0]["id"]), (0, "e-9"))

    # ---- first wins ----

    def test_terminal_first_then_reader_and_second_answer_get_exit_4(self) -> None:
        rc, lines, err = run("resolve", str(self.state), "--gate", "brief", "--choice", "b")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(lines, [{"gate": "brief", "type": "resolved", "choice": "b", "text": None, "source": "chat"}])
        rc, lines, err = run(str(self.state), "--gate", "brief", "--timeout", "5")
        self.assertEqual((rc, lines), (4, []))
        self.assertIn("already answered (chat)", err)
        rc, lines, _ = run("resolve", str(self.state), "--gate", "brief", "--choice", "c")
        self.assertEqual(rc, 4)
        self.assertEqual((lines[0]["choice"], lines[0]["source"]), ("b", "chat"), "the loser is told the winning answer")
        self.assertEqual(json.loads((self.state / "resolved-brief").read_text())["choice"], "b")

    def test_click_first_then_the_terminal_answer_gets_exit_4(self) -> None:
        self.click("brief", "decision", choice="a")
        rc, lines, _ = run("resolve", str(self.state), "--gate", "brief", "--choice", "b")
        self.assertEqual(rc, 4)
        self.assertEqual((lines[0]["type"], lines[0]["choice"], lines[0]["source"]), ("decision", "a", "page"))
        # the click itself is still delivered, once
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--timeout", "5")
        self.assertEqual((rc, lines[0]["choice"], lines[0]["source"]), (0, "a", "page"))
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--timeout", "5")
        self.assertEqual((rc, lines), (4, []))

    def test_a_typed_answer_stops_a_waiting_reader(self) -> None:
        p = spawn(str(self.state), "--gate", "brief", "--follow", "--timeout", "30")
        time.sleep(0.6)
        rc, _, _ = run("resolve", str(self.state), "--gate", "brief", "--choice", "a")
        self.assertEqual(rc, 0)
        out, err = p.communicate(timeout=10)
        self.assertEqual((p.returncode, out), (4, ""))

    def test_racing_answers_have_exactly_one_winner(self) -> None:
        for round_ in range(6):
            gate = f"race-{round_}"
            procs = [spawn("resolve", str(self.state), "--gate", gate, "--choice", f"c{i}") for i in range(8)]
            results = [(p.communicate(timeout=30)[0], p.returncode) for p in procs]
            codes = sorted(rc for _, rc in results)
            self.assertEqual(codes, [0] + [4] * 7, f"round {round_}: exactly one winner")
            winner = next(json.loads(out)["choice"] for out, rc in results if rc == 0)
            for out, rc in results:
                self.assertEqual(json.loads(out)["choice"], winner, "every caller reports the same winning answer")
            self.assertEqual([p.name for p in self.state.iterdir() if p.name.endswith(".tmp")], [])

    # ---- cursor ----

    def test_two_readers_never_both_print_an_event(self) -> None:
        for round_ in range(4):
            gate = f"dup-{round_}"
            readers = [spawn(str(self.state), "--gate", gate, "--timeout", "3") for _ in range(2)]
            time.sleep(0.5)
            self.append(type="feedback", gate=gate, text="once")
            results = [(p.communicate(timeout=20)[0], p.returncode) for p in readers]
            self.assertEqual(sorted(rc for _, rc in results), [0, 3], f"round {round_}: one reader gets it, one times out")
            got = [l for out, _ in results for l in out.splitlines() if '"feedback"' in l]
            self.assertEqual(len(got), 1)
        self.assertFalse((self.state / "cursor.lock").exists())

    def test_two_following_readers_share_a_burst_without_duplicates(self) -> None:
        readers = [spawn(str(self.state), "--gate", "plan", "--follow", "--timeout", "6") for _ in range(2)]
        time.sleep(0.4)
        ids = []
        for i in range(30):
            ids.append(self.append(type="step.review", step="T1", status="approved"))
            if i % 5 == 0:
                time.sleep(0.15)
        outs = [p.communicate(timeout=30)[0] for p in readers]
        printed = [json.loads(l)["id"] for out in outs for l in out.splitlines() if '"timeout"' not in l]
        self.assertEqual(sorted(printed), sorted(ids), "every event exactly once across the two readers")
        self.assertEqual(sorted((self.state / "cursor").read_text().split()), sorted(ids))

    def test_a_stale_lock_does_not_block_forever(self) -> None:
        lock = self.state / "cursor.lock"
        lock.write_text("99999")
        old = time.time() - 60
        os.utime(lock, (old, old))
        self.append(type="approve", gate="mockup")
        rc, lines, _ = run(str(self.state), "--gate", "mockup", "--timeout", "5")
        self.assertEqual(rc, 0)
        self.assertFalse(lock.exists())

    # ---- untrusted text ----

    def test_page_text_is_capped_and_cleaned(self) -> None:
        nasty = ("ok\u0000\u0007\u001b[31m ‮evil‬ ⁦x⁩ zero​‌‍﻿width "
                 "­soft \U000E0041tag  line\u0085 keep\ttab\nnewline")
        self.append(type="feedback", gate="g", text=nasty)
        self.append(type="decision", gate="g", choice="a\nb‮" + "c" * 500, text="x" * 5000)
        rc, lines, _ = run(str(self.state), "--gate", "g", "--follow", "--timeout", "3")
        self.assertEqual(lines[0]["text"], "ok[31m evil x zerowidth soft tag line keep\ttab\nnewline")
        self.assertEqual(len(lines[1]["text"]), 2000)
        self.assertEqual(len(lines[1]["choice"]), 200)
        self.assertTrue(lines[1]["choice"].startswith("a bccc"), "a choice is one line")
        raw = subprocess.run([NODE, str(WAIT), str(self.state), "--gate", "none", "--timeout", "1"], capture_output=True)
        self.assertEqual(raw.stdout.count(b"\n"), 1, "one line per event, whatever the text holds")

    def test_text_is_never_interpreted(self) -> None:
        canary = Path(self._tmp.name) / "canary"
        payload = f'$(touch {canary}); `touch {canary}`; \\"; touch {canary} #'
        self.append(type="feedback", gate="g", text=payload)
        self.append(type="decision", gate="g", choice=f"--gate x; touch {canary}", text="../../etc/passwd")
        rc, lines, _ = run(str(self.state), "--gate", "g", "--follow", "--timeout", "3")
        self.assertEqual(lines[0]["text"], payload)
        self.assertEqual(lines[1]["text"], "../../etc/passwd")
        self.assertFalse(canary.exists())
        src = WAIT.read_text(encoding="utf-8")
        for banned in ("child_process", "eval(", "new Function", "require(ev", "execSync"):
            self.assertNotIn(banned, src)
        self.assertEqual(sorted(set(__import__("re").findall(r'require\("([^"]+)"\)', src))), ["crypto", "fs", "path"])

    def test_wrong_typed_fields_and_odd_ids_do_not_break_a_reader(self) -> None:
        with (self.state / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": {"x": 1}, "type": "feedback", "gate": "g", "text": ["a"], "choice": 7}) + "\n")
            f.write(json.dumps({"id": "bad id\nwith newline", "type": "approve", "gate": "g", "__proto__": {"p": 1}}) + "\n")
            f.write(json.dumps({"type": "decision", "gate": "../../g", "choice": "a"}) + "\n")
            f.write("x" * 20000 + "\n")
        rc, lines, _ = run(str(self.state), "--gate", "g", "--follow", "--timeout", "3")
        self.assertEqual(rc, 0)
        self.assertEqual([(l["type"], l["text"], l["choice"]) for l in lines], [("feedback", None, None), ("approve", None, None)])
        self.assertTrue(all(l["id"].startswith("h") for l in lines), "an unusable id is replaced by a hash of the line")
        for line in (self.state / "cursor").read_text().splitlines():
            self.assertRegex(line, r"^[A-Za-z0-9._-]+$")

    def test_gate_ids_cannot_leave_the_state_folder(self) -> None:
        for bad in ("../x", "a/b", "", ".hidden", "x" * 65, "a b"):
            with self.subTest(gate=bad):
                rc, _, err = run("resolve", str(self.state), "--gate", bad, "--choice", "a")
                self.assertEqual(rc, 2)
                rc, _, err = run(str(self.state), "--gate", bad, "--timeout", "1")
                self.assertEqual(rc, 2)
        self.assertEqual([p.name for p in Path(self._tmp.name).iterdir()], ["state"])
        self.assertEqual(list(self.state.iterdir()), [])

    # ---- gate records ----

    def test_open_pause_done_and_status(self) -> None:
        rc, lines, _ = run("status", str(self.state))
        self.assertEqual(lines[0]["state"], "none")
        rc, lines, err = run("open", str(self.state), "--gate", "brief", "--kind", "decision", "--title", "Pick‮ one")
        self.assertEqual(rc, 0, err)
        gate = json.loads((self.state / "gate.json").read_text())
        self.assertEqual((gate["id"], gate["kind"], gate["status"], gate["title"]), ("brief", "decision", "open", "Pick one"))
        self.assertNotIn("nonce", gate, "the nonce lives in the server, never on disk")
        self.assertTrue((self.state / "gate.json").read_text().startswith('{"id":"brief",'), "gate-watch.sh reads this shape")
        self.assertEqual(run("status", str(self.state))[1][0], {"gate": "brief", "state": "open", "source": None, "choice": None})
        run("pause", str(self.state), "--gate", "brief")
        self.assertEqual(run("status", str(self.state))[1][0]["state"], "paused")
        run("resolve", str(self.state), "--gate", "brief", "--choice", "a")
        self.assertEqual(run("status", str(self.state))[1][0], {"gate": "brief", "state": "resolved", "source": "chat", "choice": "a"})
        rc, _, err = run("open", str(self.state), "--gate", "brief", "--kind", "decision")
        self.assertEqual(rc, 2, "an answered gate id is not reused")
        self.assertIn("brief-2", err)
        run("done", str(self.state))
        self.assertEqual(run("status", str(self.state))[1][0]["state"], "done")

    def test_resolve_choices_by_gate_kind(self) -> None:
        """A14: what a typed answer may say. approve gate: approve | reject | change. plan gate:
        approve | approve-stay | approve-build | reject. decision gate: the option key."""
        run("open", str(self.state), "--gate", "mock", "--kind", "approve")
        rc, lines, err = run("resolve", str(self.state), "--gate", "mock", "--choice", "approved")
        self.assertEqual((rc, lines), (2, []))
        self.assertIn("approve, reject, change", err)
        self.assertFalse((self.state / "resolved-mock").exists(), "a refused choice answers nothing")
        for i, choice in enumerate(("approve", "reject", "change")):
            gate = f"mock-{i}"
            run("open", str(self.state), "--gate", gate, "--kind", "approve")
            rc, lines, err = run("resolve", str(self.state), "--gate", gate, "--choice", choice)
            self.assertEqual((rc, lines[0]["choice"], lines[0]["source"]), (0, choice, "chat"), err)
        # the plan gate (its record is written by the server; the id alone is enough)
        (self.state / "gate.json").write_text('{"id":"plan","kind":"plan","status":"open","v":3}\n', encoding="utf-8")
        rc, lines, err = run("resolve", str(self.state), "--gate", "plan", "--choice", "change")
        self.assertEqual(rc, 2)
        self.assertIn("approve, approve-stay, approve-build, reject", err)
        rc, lines, err = run("resolve", str(self.state), "--gate", "plan", "--choice", "approve-stay")
        self.assertEqual((rc, lines[0]), (0, {"gate": "plan", "type": "resolved", "choice": "approve-stay", "text": None, "source": "chat"}))
        self.assertEqual(json.loads((self.state / "resolved-plan").read_text())["v"], 3, "the answer is for the plan version of the gate")
        (self.state / "gate.json").unlink()
        self.assertEqual(run("resolve", str(self.state), "--gate", "plan", "--choice", "yes")[0], 2, "the gate plan is a plan gate without a record too")
        # a decision gate takes the option key
        run("open", str(self.state), "--gate", "brief", "--kind", "decision")
        self.assertEqual(run("resolve", str(self.state), "--gate", "brief", "--choice", "b")[0], 0)

    def test_a_plan_answer_is_one_of_the_buttons_the_page_was_started_with(self) -> None:
        """6.0 re-check N10: the server records the --options of the page in the plan gate record,
        and a typed answer is held to them as a click is: approve-stay on a page started with
        --options approve-build,approve is refused and answers nothing; reject is always there."""
        gate = self.state / "gate.json"
        gate.write_text('{"id":"plan","kind":"plan","status":"open","v":2,"options":["approve-build","approve"]}\n',
                        encoding="utf-8")
        rc, lines, err = run("resolve", str(self.state), "--gate", "plan", "--choice", "approve-stay")
        self.assertEqual((rc, lines), (2, []))
        self.assertIn("approve-build, approve, reject", err)
        self.assertFalse((self.state / "resolved-plan").exists(), "a refused choice answers nothing")
        rc, lines, err = run("resolve", str(self.state), "--gate", "plan", "--choice", "approve-build")
        self.assertEqual((rc, lines[0]["choice"]), (0, "approve-build"), err)
        other = Path(self._tmp.name) / "other"
        other.mkdir()
        (other / "gate.json").write_text('{"id":"plan","kind":"plan","status":"open","v":1,"options":["approve"]}\n',
                                         encoding="utf-8")
        self.assertEqual(run("resolve", str(other), "--gate", "plan", "--choice", "approve-build")[0], 2)
        self.assertEqual(run("resolve", str(other), "--gate", "plan", "--choice", "reject")[0], 0)

    def test_then_plan_is_recorded_by_open_resolve_and_the_reader(self) -> None:
        """A11: --then plan = the second button, "... and plan the tasks"."""
        rc, lines, err = run("open", str(self.state), "--gate", "brief", "--kind", "decision", "--then", "plan")
        self.assertEqual((rc, lines[0]["then"]), (0, "plan"), err)
        self.assertEqual(json.loads((self.state / "gate.json").read_text())["then"], "plan")
        self.assertTrue((self.state / "gate.json").read_text().startswith('{"id":"brief",'))
        self.append(type="decision", gate="brief", choice="b", text="B", then="plan")
        rc, lines, _ = run(str(self.state), "--gate", "brief", "--timeout", "2")
        self.assertEqual(lines[0], {"gate": "brief", "type": "decision", "choice": "b", "text": "B", "source": "page", "id": "e-1", "then": "plan"})
        run("open", str(self.state), "--gate", "mock", "--kind", "approve")
        self.assertNotIn("then", json.loads((self.state / "gate.json").read_text()))
        rc, lines, _ = run("resolve", str(self.state), "--gate", "mock", "--choice", "approve", "--then", "plan")
        self.assertEqual((rc, lines[0]), (0, {"gate": "mock", "type": "resolved", "choice": "approve", "text": None, "source": "chat", "then": "plan"}))
        self.append(type="approve", gate="mock2", then="build")
        rc, lines, _ = run(str(self.state), "--gate", "mock2", "--timeout", "2")
        self.assertNotIn("then", lines[0], "only the documented value is printed")
        for args in (("open", str(self.state), "--gate", "g", "--kind", "approve", "--then", "build"),
                     ("open", str(self.state), "--gate", "plan", "--kind", "plan", "--then", "plan"),
                     ("resolve", str(self.state), "--gate", "g2", "--choice", "a", "--then", "ship")):
            with self.subTest(args=args[0::2]):
                self.assertEqual(run(*args)[0], 2)

    def test_help_documents_the_choices(self) -> None:
        p = subprocess.run([NODE, str(WAIT), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        for needle in ("approve | reject | change", "approve | approve-stay | approve-build | reject", "--then plan",
                       "Answered in the terminal", "the key of the chosen option"):
            self.assertIn(needle, p.stdout)

    def test_usage_errors_are_exit_2(self) -> None:
        for args in ((), (str(self.state),), (str(self.state), "--gate", "g", "--bogus"), ("/nonexistent/state", "--gate", "g"),
                     ("resolve", str(self.state), "--gate", "g"), ("resolve", str(self.state), "--gate", "g", "--choice", "a", "--source", "page")):
            with self.subTest(args=args):
                p = subprocess.run([NODE, str(WAIT), *args], capture_output=True, text=True, timeout=30)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, "")
        self.assertTrue(os.access(WAIT, os.X_OK))
        self.assertTrue(WAIT.read_text(encoding="utf-8").startswith("#!/usr/bin/env node\n"))


if __name__ == "__main__":
    unittest.main()
