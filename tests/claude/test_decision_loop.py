"""The decision loop end to end, without a model: a click on the page reaches `wait-event`.

Starts the real companion (`tools/companion/server.cjs`, Node) on a temp folder and talks to it with
urllib only. Design mode: the page is a frame around the screen, the screen sits in an
`<iframe sandbox>` without `allow-same-origin`, the gate nonce is in the top-level page only, a POST
needs the nonce, the server's own Origin and Host, only the documented fields are stored, the first
answer wins (a second click and a click after a terminal answer get 409), and `wait-event` prints
the click as one JSON line. Plan mode: `plan.approved` closes the gate `plan` the same way.

Loud by design: without `node` these tests are skipped, but with MAGICIAN_RELEASE_GATE=1 they fail,
so a release is never cut with the loop untested.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
COMPANION = ROOT / "tools" / "companion"
SERVER = COMPANION / "server.cjs"
WAIT = COMPANION / "wait-event"
RENDER = ROOT / "tools" / "plan-render"
FIXTURE = ROOT / "tests" / "claude" / "fixtures" / "plans" / "valid.json"
NODE = shutil.which("node")

FRAGMENT = """<h1>Export</h1>
<table class="compare"><thead><tr><th></th>
<th scope="col"><label data-choice="a" data-text="Buffer"><input type="radio" name="approach" value="a">Buffer</label></th>
<th scope="col"><label data-choice="b" data-text="Stream"><input type="radio" name="approach" value="b" checked>Stream</label></th>
</tr></thead></table>
"""
MOCKUP = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Mockup</title><link rel="stylesheet" href="mockup.css"></head>
<body><h1>Orders</h1><script>fetch("event", {method: "POST", body: "{}"})</script></body></html>
"""


def require_node() -> None:
    if NODE is None:
        if os.environ.get("MAGICIAN_RELEASE_GATE") == "1":
            raise AssertionError("node is not installed: the decision loop is untested (MAGICIAN_RELEASE_GATE=1)")
        raise unittest.SkipTest("node is not installed; the companion needs Node >= 18")


def http(url: str, method: str = "GET", body=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, dict(e.headers), e.read()


def wait_event(*args: str, timeout: float = 30):
    p = subprocess.run([NODE, str(WAIT), *args], capture_output=True, text=True, timeout=timeout, check=False)
    lines = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
    return p.returncode, lines, p.stderr


class _Design:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-loop-"))
        self.design = self.tmp / "design"
        self.state = self.tmp / "state"
        screens = self.design / "screens" / "v1"
        screens.mkdir(parents=True)
        (screens / "approaches.html").write_text(FRAGMENT, encoding="utf-8")
        self.proc = subprocess.Popen([NODE, str(SERVER), str(self.design), "demo", str(self.state)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        info_file = self.state / "server-info"
        for _ in range(100):
            if info_file.is_file() and info_file.stat().st_size:
                try:
                    self.info = json.loads(info_file.read_text(encoding="utf-8"))
                    break
                except ValueError:
                    pass
            time.sleep(0.05)
        else:
            self.stop()
            raise AssertionError("the design server did not start")
        self.port = self.info["port"]
        self.origin = f"http://127.0.0.1:{self.port}"
        self.base = self.info["url_base"]
        self.page = self.base + "/v1/"

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_gate(self, gate: str, kind: str = "decision") -> str:
        """Opens the gate as the session does and returns the nonce the top-level page carries."""
        rc, lines, err = wait_event("open", str(self.state), "--gate", gate, "--kind", kind)
        assert rc == 0, err
        return self.gate_in_page()["nonce"]

    def gate_in_page(self, headers=None) -> dict:
        status, _, body = http(self.page, headers=headers)
        assert status == 200, status
        m = re.search(r"window\.__VC_GATE=(\{.*?\}|null);", body.decode("utf-8"))
        assert m, "the page carries no __VC_GATE"
        return json.loads(m.group(1)) or {}

    def post(self, body, origin=True, headers=None, path="/v1/event"):
        hdrs = dict(headers or {})
        if origin is True:
            hdrs["Origin"] = self.origin
        elif isinstance(origin, str):
            hdrs["Origin"] = origin
        return http(self.base + path, "POST", body, hdrs)

    def events(self) -> list:
        f = self.state / "events.jsonl"
        if not f.is_file():
            return []
        return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


class DesignLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        require_node()
        cls.s = _Design()

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "s", None):
            cls.s.stop()

    # ---- the page and the sandbox ----

    def test_url_carries_the_token_and_the_old_address_is_gone(self) -> None:
        self.assertRegex(self.s.info["token"], r"^[0-9a-f]{32}$")
        self.assertEqual(self.s.base, f"{self.s.origin}/magician/demo/{self.s.info['token']}")
        for url in (f"{self.s.origin}/magician/demo/v1/", f"{self.s.origin}/magician/demo/{'0' * 32}/v1/",
                    f"{self.s.origin}/", f"{self.s.origin}/magician/demo/v1/event"):
            with self.subTest(url=url.replace(self.s.origin, "")):
                status, _, body = http(url)
                self.assertEqual(status, 404)
                self.assertNotIn(self.s.info["token"].encode(), body)

    def test_screen_is_in_a_sandboxed_frame_without_same_origin(self) -> None:
        nonce = self.s.open_gate("sandbox-1")
        status, headers, body = http(self.s.page)
        html = body.decode("utf-8")
        frames = re.findall(r"<iframe\s[^>]*>", html)
        self.assertEqual(len(frames), 1, "the page holds exactly one frame: the screen")
        sandbox = re.search(r'sandbox="([^"]*)"', frames[0])
        self.assertIsNotNone(sandbox, "the screen frame has a sandbox attribute")
        tokens = sandbox.group(1).split()
        self.assertIn("allow-scripts", tokens)
        self.assertNotIn("allow-same-origin", tokens, "a model-written screen must not share the page's origin")
        self.assertNotIn("allow-top-navigation", tokens)
        self.assertNotIn("allow-popups", tokens)
        self.assertIn('src="approaches.html"', frames[0])
        self.assertFalse('data-choice="a"' in html, "the screen's markup is not inlined into the page")
        self.assertTrue(nonce in html, "the top-level page carries the gate nonce")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", headers.get("Content-Security-Policy", ""))
        for needle in ('id="__vc_gate_ok"', 'id="__vc_gate_send"', 'id="__vc_gate_text"', 'id="__vc_selection"'):
            self.assertTrue(needle in html, needle)

    def test_mockup_document_never_holds_the_nonce(self) -> None:
        nonce = self.s.open_gate("sandbox-2", "approve")
        screens = self.s.design / "screens" / "v1"
        (screens / "mockup.css").write_text("body{margin:0}", encoding="utf-8")
        (screens / "mockup.html").write_text(MOCKUP, encoding="utf-8")
        try:
            for name in ("mockup.html", "approaches.html"):
                with self.subTest(screen=name):
                    status, headers, body = http(f"{self.s.base}/v1/{name}")
                    self.assertEqual(status, 200)
                    doc = body.decode("utf-8")
                    self.assertFalse(nonce in doc, "the nonce is in a screen document")
                    self.assertFalse("window.__VC_GATE=" in doc, "no gate is injected into a screen")
                    self.assertFalse("window.__VC_BASE=" in doc, "no base path is injected into a screen")
                    self.assertFalse('nonce":' in doc)
                    self.assertTrue('window.__VC_ROLE="screen"' in doc)
                    csp = headers.get("Content-Security-Policy", "")
                    self.assertRegex(csp, r"^sandbox allow-scripts allow-forms$")
                    self.assertNotIn("allow-same-origin", csp)
            status, headers, body = http(f"{self.s.base}/v1/mockup.css")
            self.assertEqual((status, headers["Content-Type"]), (200, "text/css; charset=utf-8"))
            # the page as a frame inside something else gets no nonce either
            self.assertNotIn("nonce", self.s.gate_in_page({"Sec-Fetch-Dest": "iframe"}))
            self.assertEqual(self.s.gate_in_page({"Sec-Fetch-Dest": "document"})["nonce"], nonce)
        finally:
            (screens / "mockup.html").unlink()
            (screens / "mockup.css").unlink()

    def test_a_post_from_the_sandbox_is_refused(self) -> None:
        """A sandboxed frame has an opaque origin: its requests say `Origin: null`."""
        nonce = self.s.open_gate("sandbox-3", "approve")
        before = len(self.s.events())
        status, _, body = self.s.post({"type": "approve", "gate": "sandbox-3", "nonce": nonce}, origin="null")
        self.assertEqual(status, 403, body)
        self.assertEqual(len(self.s.events()), before)
        self.assertFalse((self.s.state / "resolved-sandbox-3").exists())

    # ---- the click ----

    def test_decision_with_the_right_nonce_reaches_wait_event(self) -> None:
        nonce = self.s.open_gate("brief")
        status, _, body = self.s.post({"type": "decision", "gate": "brief", "nonce": nonce, "choice": "b", "text": "Stream",
                                       "evil": "$(rm -rf /)", "path": "/etc/passwd", "__proto__": {"x": 1}, "source": "chat"})
        self.assertEqual(status, 200, body)
        rec = self.s.events()[-1]
        self.assertEqual(set(rec), {"id", "ts", "type", "gate", "version", "choice", "text"}, "unknown keys are dropped")
        self.assertNotIn("nonce", json.dumps(self.s.events()), "the nonce is never stored")
        rc, lines, err = wait_event(str(self.s.state), "--gate", "brief", "--type", "decision", "--timeout", "5")
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(lines), 1)
        self.assertEqual(list(lines[0])[:5], ["gate", "type", "choice", "text", "source"])
        self.assertEqual((lines[0]["gate"], lines[0]["type"], lines[0]["choice"], lines[0]["text"], lines[0]["source"]),
                         ("brief", "decision", "b", "Stream", "page"))
        # delivered once: a second reader finds the gate answered
        rc, lines, _ = wait_event(str(self.s.state), "--gate", "brief", "--timeout", "2")
        self.assertEqual((rc, lines), (4, []))
        # second click after the answer
        status, _, body = self.s.post({"type": "decision", "gate": "brief", "nonce": nonce, "choice": "a"})
        self.assertEqual(status, 409, body)
        self.assertEqual(json.loads(body)["source"], "page")
        self.assertEqual(self.s.gate_in_page().get("state"), "resolved")
        self.assertNotIn("nonce", self.s.gate_in_page(), "an answered gate hands out no nonce")

    def test_a_waiting_reader_is_woken_by_the_click(self) -> None:
        nonce = self.s.open_gate("mockup", "approve")
        waiter = subprocess.Popen([NODE, str(WAIT), str(self.s.state), "--gate", "mockup", "--timeout", "20"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(0.6)
            self.assertIsNone(waiter.poll(), "the reader waits while nobody has clicked")
            t0 = time.monotonic()
            status, _, body = self.s.post({"type": "approve", "gate": "mockup", "nonce": nonce})
            self.assertEqual(status, 200, body)
            out, err = waiter.communicate(timeout=10)
        finally:
            if waiter.poll() is None:
                waiter.kill()
                waiter.communicate()
        self.assertEqual(waiter.returncode, 0, err)
        self.assertLess(time.monotonic() - t0, 3, "the click reaches the session within 3 s")
        ev = json.loads(out)
        self.assertEqual((ev["gate"], ev["type"], ev["source"]), ("mockup", "approve", "page"))

    def test_wrong_or_missing_nonce_origin_and_host_are_403(self) -> None:
        nonce = self.s.open_gate("guard")
        other = self.s.open_gate("guard-other")   # replaces the open gate; both nonces exist now
        good = {"type": "decision", "gate": "guard-other", "nonce": other, "choice": "a"}
        cases = [
            ("wrong nonce", dict(good, nonce="0" * 32), True, {}),
            ("missing nonce", {k: v for k, v in good.items() if k != "nonce"}, True, {}),
            ("nonce of another gate", dict(good, nonce=nonce), True, {}),
            ("nonce not a string", dict(good, nonce=["x"]), True, {}),
            ("unknown gate", dict(good, gate="nope"), True, {}),
            ("gate is a path", dict(good, gate="../../x"), True, {}),
            ("foreign origin", good, "http://evil.example", {}),
            ("localhost origin", good, f"http://localhost:{self.s.port}", {}),
            ("no origin", good, False, {}),
            ("cross-site fetch", good, True, {"Sec-Fetch-Site": "cross-site"}),
            ("foreign host", good, True, {"Host": "evil.example"}),
            ("rebound host", good, True, {"Host": f"localhost:{self.s.port}"}),
        ]
        before = len(self.s.events())
        for name, body, origin, headers in cases:
            with self.subTest(case=name):
                status, _, resp = self.s.post(body, origin=origin, headers=headers)
                self.assertEqual(status, 403, resp)
        self.assertEqual(len(self.s.events()), before, "a refused event was stored")
        self.assertFalse((self.s.state / "resolved-guard-other").exists())
        # the old gate is closed (replaced), not answerable any more
        status, _, _ = self.s.post({"type": "decision", "gate": "guard", "nonce": nonce, "choice": "a"})
        self.assertEqual(status, 409)
        status, _, resp = self.s.post(good)
        self.assertEqual(status, 200, resp)

    def test_schema_is_enforced(self) -> None:
        nonce = self.s.open_gate("schema")
        g = {"gate": "schema", "nonce": nonce}
        cases = [
            ("unknown type", dict(g, type="click", choice="a"), 400),
            ("old free-form event", dict(g, type="event", anything="x"), 400),
            ("decision without a choice", dict(g, type="decision"), 400),
            ("choice not a string", dict(g, type="decision", choice={"a": 1}), 400),
            ("feedback without text", dict(g, type="feedback", text="  "), 400),
            ("feedback over 2000", dict(g, type="feedback", text="x" * 2001), 400),
            ("array body", [1], 400),
            ("non-JSON", b"nope", 400),
            ("over 8 KB", dict(g, type="feedback", text="x", pad="y" * 9000), 413),
        ]
        before = len(self.s.events())
        for name, body, want in cases:
            with self.subTest(case=name):
                status, _, resp = self.s.post(body)
                self.assertEqual(status, want, resp)
        status, _, resp = self.s.post(b'{"type":"approve"}', headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.s.events()), before)
        self.assertEqual(http(self.s.base + "/v1/event")[0], 405)

    def test_feedback_is_an_event_and_does_not_close_the_gate(self) -> None:
        nonce = self.s.open_gate("fb", "approve")
        text = "move the title‮ up​\u0007\nplease"
        status, _, body = self.s.post({"type": "feedback", "gate": "fb", "nonce": nonce, "text": text})
        self.assertEqual(status, 200, body)
        self.assertFalse((self.s.state / "resolved-fb").exists())
        rc, lines, err = wait_event(str(self.s.state), "--gate", "fb", "--timeout", "5")
        self.assertEqual(rc, 0, err)
        self.assertEqual((lines[0]["type"], lines[0]["text"], lines[0]["choice"]), ("feedback", "move the title up\nplease", None))
        # the gate is still open: the same nonce approves
        status, _, body = self.s.post({"type": "approve", "gate": "fb", "nonce": nonce})
        self.assertEqual(status, 200, body)

    def test_answer_in_the_terminal_wins_and_the_click_gets_409(self) -> None:
        nonce = self.s.open_gate("race")
        rc, lines, err = wait_event("resolve", str(self.s.state), "--gate", "race", "--choice", "a")
        self.assertEqual(rc, 0, err)
        self.assertEqual(lines[0]["source"], "chat")
        before = len(self.s.events())
        status, _, body = self.s.post({"type": "decision", "gate": "race", "nonce": nonce, "choice": "b"})
        self.assertEqual(status, 409, body)
        self.assertEqual(json.loads(body), {"error": "already answered", "gate": "race", "source": "chat"})
        self.assertEqual(len(self.s.events()), before, "the late click is not stored")
        gate = self.s.gate_in_page()
        self.assertEqual((gate["state"], gate["source"]), ("resolved", "chat"))
        helper = (COMPANION / "helper.js").read_text(encoding="utf-8")
        for words in ('"Already answered in the terminal"', '"Sent to Claude. If the session stays idle, reply in the terminal."', '"Done here. You can close this tab."'):
            self.assertTrue(words in helper, words)

    def test_click_wins_and_the_terminal_answer_gets_exit_4(self) -> None:
        nonce = self.s.open_gate("race-2")
        status, _, body = self.s.post({"type": "decision", "gate": "race-2", "nonce": nonce, "choice": "b"})
        self.assertEqual(status, 200, body)
        rc, lines, _ = wait_event("resolve", str(self.s.state), "--gate", "race-2", "--choice", "a")
        self.assertEqual(rc, 4)
        self.assertEqual((lines[0]["choice"], lines[0]["source"]), ("b", "page"))

    def test_then_plan_is_offered_only_at_a_gate_opened_with_it(self) -> None:
        """A11: `wait-event open --then plan` adds the second button. The page learns it from the
        gate record, sends "then":"plan" with its answer, and the reader prints it."""
        rc, _, err = wait_event("open", str(self.s.state), "--gate", "then-a", "--kind", "approve")
        self.assertEqual(rc, 0, err)
        gate = self.s.gate_in_page()
        self.assertIsNone(gate["then"])
        status, _, body = self.s.post({"type": "approve", "gate": "then-a", "nonce": gate["nonce"], "then": "plan"})
        self.assertEqual(status, 400, "a gate that does not offer it refuses it")
        self.assertFalse((self.s.state / "resolved-then-a").exists())
        self.assertEqual(self.s.post({"type": "approve", "gate": "then-a", "nonce": gate["nonce"]})[0], 200)
        rc, _, err = wait_event("open", str(self.s.state), "--gate", "then-b", "--kind", "decision", "--then", "plan")
        self.assertEqual(rc, 0, err)
        gate = self.s.gate_in_page()
        self.assertEqual((gate["id"], gate["kind"], gate["then"]), ("then-b", "decision", "plan"))
        for bad in ("build", 1, ""):
            self.assertEqual(self.s.post({"type": "decision", "gate": "then-b", "nonce": gate["nonce"], "choice": "b", "then": bad})[0], 400)
        self.assertEqual(self.s.post({"type": "feedback", "gate": "then-b", "nonce": gate["nonce"], "text": "x", "then": "plan"})[0], 400)
        status, _, body = self.s.post({"type": "decision", "gate": "then-b", "nonce": gate["nonce"], "choice": "b", "text": "B", "then": "plan"})
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads((self.s.state / "resolved-then-b").read_text())["then"], "plan")
        rc, lines, _ = wait_event(str(self.s.state), "--gate", "then-b", "--timeout", "2")
        self.assertEqual((lines[0]["type"], lines[0]["choice"], lines[0]["then"]), ("decision", "b", "plan"))
        page = http(self.s.page)[2].decode("utf-8")
        self.assertIn('<button type="button" id="__vc_gate_then" hidden>Approve and plan the tasks</button>', page)
        helper = (COMPANION / "helper.js").read_text(encoding="utf-8")
        self.assertIn('then.textContent = GATE.kind === "decision" ? "Send choice and plan the tasks" : "Approve and plan the tasks";', helper)

    def test_a_terminal_answer_is_announced_to_the_open_page(self) -> None:
        """A14: after `wait-event resolve` the server tells the open page (WebSocket `gate`
        message, no nonce), and a reload shows the same; the page writes "Answered in the terminal"."""
        rc, _, err = wait_event("open", str(self.s.state), "--gate", "typed", "--kind", "approve")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.s.gate_in_page()["state"], "open")
        rc, lines, err = wait_event("resolve", str(self.s.state), "--gate", "typed", "--choice", "change", "--text", "more contrast")
        self.assertEqual((rc, lines[0]["choice"], lines[0]["text"]), (0, "change", "more contrast"), err)
        gate = self.s.gate_in_page()
        self.assertEqual((gate["state"], gate["source"]), ("resolved", "chat"))
        self.assertNotIn("nonce", gate)
        helper = (COMPANION / "helper.js").read_text(encoding="utf-8")
        self.assertEqual(helper.count('"Answered in the terminal"'), 2, "on the gate message and on a reload")
        self.assertIn("setInterval(announceGate, 1000)", SERVER.read_text(encoding="utf-8"))

    def test_selection_clicks_and_chat_are_capped_and_origin_checked(self) -> None:
        status, _, _ = self.s.post({"text": "hello"}, path="/v1/chat", origin="http://evil.example")
        self.assertEqual(status, 403)
        status, _, body = self.s.post({"text": "hello‮ there", "type": "decision", "gate": "x"}, path="/v1/chat")
        self.assertEqual(status, 200, body)
        rec = self.s.events()[-1]
        self.assertEqual((rec["type"], rec["text"]), ("chat", "hello there"))
        self.assertNotIn("gate", rec)
        # a chat line is not a gate event
        self.s.open_gate("chat-gate", "approve")
        rc, lines, _ = wait_event(str(self.s.state), "--gate", "chat-gate", "--timeout", "1")
        self.assertEqual((rc, lines[0]["type"]), (3, "timeout"))

    def test_sources(self) -> None:
        server = SERVER.read_text(encoding="utf-8")
        self.assertTrue('const SANDBOX = "allow-scripts allow-forms";' in server)
        self.assertEqual(re.findall(r'sandbox="(?!\$\{SANDBOX\})', server.split("const SANDBOX", 1)[1]), [],
                         "every frame the server writes uses the one sandbox value")
        self.assertFalse("Access-Control-Allow" in server, "no CORS headers")
        self.assertFalse("...obj, type" in server or "...body" in server or "...msg" in server,
                         "posted keys are never spread into a stored event")
        self.assertTrue('"127.0.0.1"' in server)
        self.assertTrue("90 * 60 * 1000" in server, "the 90-minute idle exit stays")


class PlanLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        require_node()
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-loop-plan-"))
        self.plan_dir = self.tmp / "plan"
        self.state = self.tmp / "state"
        self.plan_dir.mkdir()
        shutil.copy(FIXTURE, self.plan_dir / "plan.json")
        subprocess.run([str(RENDER), "all", str(self.plan_dir / "plan.json")], check=True, capture_output=True, timeout=120)
        self.proc = subprocess.Popen([NODE, str(SERVER), "--plan", str(self.plan_dir), "demo", str(self.state)],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.info = json.loads(self.proc.stdout.readline())
        self.origin = f"http://127.0.0.1:{self.info['port']}"
        self.base = self.info["plan_url"].rstrip("/")
        steps = [s["id"] for s in json.loads(FIXTURE.read_text(encoding="utf-8"))["steps"]]
        self.approved = {"type": "plan.approved", "steps": {i: "approved" for i in steps}}

    def tearDown(self) -> None:
        self.proc.terminate()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def post(self, body, headers=None, nonce=True):
        """Posts an event as the 6.0 page does: with the plan gate's nonce, unless the body names one
        or `nonce=False` asks for a page that sends none."""
        if nonce and isinstance(body, dict) and "nonce" not in body:
            body = dict(body, nonce=self.live()["nonce"])
        return http(self.base + "/events", "POST", body, dict({"Origin": self.origin}, **(headers or {})))

    def live(self) -> dict:
        html = http(self.base + "/")[2].decode("utf-8")
        return json.loads(html.split("window.__MAGICIAN_LIVE=", 1)[1].split(";</script>", 1)[0])

    def test_approve_on_the_page_reaches_wait_event_and_a_second_click_is_409(self) -> None:
        live = self.live()
        self.assertEqual(live["gate"], "plan")
        self.assertRegex(live["nonce"], r"^[0-9a-f]{32}$")
        status, _, body = self.post({"type": "step.change_request", "step": "T1", "text": "use redis", "nonce": live["nonce"]})
        self.assertEqual(status, 200, body)
        status, _, body = self.post(dict(self.approved, nonce="0" * 32))
        self.assertEqual(status, 403, body)
        status, _, body = self.post(dict(self.approved, nonce=live["nonce"]))
        self.assertEqual(status, 200, body)
        rc, lines, err = wait_event(str(self.state), "--gate", "plan", "--follow", "--timeout", "5")
        self.assertEqual(rc, 0, err)
        self.assertEqual([l["type"] for l in lines], ["step.change_request", "plan.approved"])
        self.assertEqual((lines[0]["step"], lines[0]["text"], lines[0]["source"]), ("T1", "use redis", "page"))
        self.assertEqual(set(lines[1]["steps"].values()), {"approved"})
        self.assertNotIn("nonce", (self.state / "events.jsonl").read_text(encoding="utf-8"))
        for late in (self.approved, {"type": "plan.rejected", "reason": "no"}, {"type": "step.review", "step": "T1", "status": "approved"}):
            status, _, body = self.post(late)
            self.assertEqual(status, 409, body)
        self.assertEqual(len((self.state / "events.jsonl").read_text(encoding="utf-8").splitlines()), 2)

    def test_approval_typed_in_the_terminal_wins(self) -> None:
        rc, lines, err = wait_event("resolve", str(self.state), "--gate", "plan", "--choice", "approve")
        self.assertEqual(rc, 0, err)
        status, _, body = self.post(self.approved)
        self.assertEqual(status, 409, body)
        self.assertEqual(json.loads(body)["source"], "chat")
        rc, lines, _ = wait_event(str(self.state), "--gate", "plan", "--timeout", "2")
        self.assertEqual((rc, lines), (4, []))

    def test_a_page_without_the_nonce_is_refused_and_told_to_render_again(self) -> None:
        """6.0: the nonce is required in plan mode. A plan page rendered by 5.x sends none, so its
        approval is refused with 403 and a body that says to render the plan again; nothing is
        stored and the gate stays open for the 6.0 page and for the terminal."""
        status, _, body = self.post(self.approved, nonce=False)
        self.assertEqual(status, 403, body)
        error = json.loads(body)["error"]
        self.assertIn("plan-render all", error)
        self.assertIn("5.x", error)
        self.assertFalse((self.state / "resolved-plan").exists())
        self.assertFalse((self.state / "events.jsonl").exists() and (self.state / "events.jsonl").read_text(encoding="utf-8").strip())
        status, _, body = self.post(self.approved)
        self.assertEqual(status, 200, body)
        self.assertTrue((self.state / "resolved-plan").is_file())


if __name__ == "__main__":
    unittest.main()
