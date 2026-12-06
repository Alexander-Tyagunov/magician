"""tools/companion/server.cjs in plan mode: the live review loop's transport (tools/companion/PROTOCOL.md).

`/breakdown` serves plan.html from a local token path; the page posts reviewer events and reads
state. This gate starts the real server (Node, skipped with a reason when `node` is absent) on a
temp copy of the valid plan fixture rendered by `tools/plan-render all`, and talks to it with
urllib only: the served page carries `window.__MAGICIAN_LIVE`, `GET state` has an ETag and answers
304, a valid POST appends one line with id/ts/v, oversized, unknown-type, unknown-step, foreign-origin,
foreign-host, wrong-nonce, wrong-token, non-JSON and wrong-method requests are refused with the
documented status, control characters are stripped from stored text, `..` and symlink escapes are
404, the event stream delivers a new event within 3 s, `plan.approved` and `plan.rejected` close the
gate `plan` (every later event is 409), and the server writes nothing but events.jsonl and, once the
plan is answered, resolved-plan under the state folder (plus gate.json at start, which records the
plan version the gate belongs to). The final 6.0.0 round added: an answer to plan v1 never answers
plan v2 in the same folder (K1), the approve buttons and their event choices (A15), the gate state
in `GET state` and on the stream (A14), the frame headers and the top-level nonce rule in plan mode
(S6), no folder created by a GET and owner-only state files (S5), a project name that is checked
in both modes (S3). Design mode: the address without the per-run
token is 404 and the record carries the token. `vc-start.sh --plan` prints the record and
`vc-stop.sh` stops the process; the /spec wrappers in skills/spec/scripts/ point at the moved files.
The click-to-session path (nonce, sandbox, first wins) is in test_decision_loop.py.

Without `node` these tests are skipped; with MAGICIAN_RELEASE_GATE=1 they fail instead.
"""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
COMPANION = ROOT / "tools" / "companion"
SERVER = COMPANION / "server.cjs"
RENDER = ROOT / "tools" / "plan-render"
FIXTURE = ROOT / "tests" / "claude" / "fixtures" / "plans" / "valid.json"
NODE = shutil.which("node")
BASH = "/bin/bash" if os.path.exists("/bin/bash") else (shutil.which("bash") or "bash")


def require_node() -> None:
    if NODE is None:
        if os.environ.get("MAGICIAN_RELEASE_GATE") == "1":
            raise AssertionError("node is not installed: the companion is untested (MAGICIAN_RELEASE_GATE=1)")
        raise unittest.SkipTest("node is not installed; the companion server needs Node >= 18")


def _snapshot(root: Path) -> dict:
    out = {}
    for p in root.rglob("*"):
        if p.is_file() or p.is_symlink():
            st = p.lstat()
            out[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
    return out


class _Server:
    """One plan-mode server on a temp tree; `base` is the page's LIVE.base (no trailing slash)."""

    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-companion-"))
        self.plan_dir = self.tmp / ".workspace" / "shared" / "plans" / "2026-11-01-demo"
        self.state_dir = self.tmp / ".workspace" / "local" / "plans" / "2026-11-01-demo" / "state"
        self.plan_dir.mkdir(parents=True)
        shutil.copy(FIXTURE, self.plan_dir / "plan.json")
        subprocess.run([str(RENDER), "all", str(self.plan_dir / "plan.json")], check=True,
                       capture_output=True, text=True, timeout=120)
        self.proc = subprocess.Popen([NODE, str(SERVER), "--plan", str(self.plan_dir), "demo", str(self.state_dir)],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        line = self.proc.stdout.readline()
        self.info = json.loads(line)
        self.port = self.info["port"]
        self.origin = f"http://127.0.0.1:{self.port}"
        self.token = self.info["token"]
        self.base = f"{self.origin}/magician/demo/{self.token}/plan"
        self.plan = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        self.proc.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def nonce(self) -> str:
        """The plan gate's nonce, read from the served page as a browser gets it."""
        if not getattr(self, "_nonce", None):
            html = self.request("/")[2].decode("utf-8")
            self._nonce = json.loads(html.split("window.__MAGICIAN_LIVE=", 1)[1].split(";</script>", 1)[0])["nonce"]
        return self._nonce

    def request(self, path: str, method: str = "GET", body=None, headers=None, origin=True, nonce=True):
        """(status, headers, body bytes); never raises on an HTTP error status. A JSON event posted to
        `/events` gets the page's nonce, as the 6.0 page sends it, unless the body names one or
        `nonce=False` asks for a page that sends none."""
        data = None
        hdrs = dict(headers or {})
        if nonce and method == "POST" and path == "/events" and isinstance(body, dict) and "nonce" not in body:
            body = dict(body, nonce=self.nonce())
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        if origin is True:
            hdrs.setdefault("Origin", self.origin)
        elif isinstance(origin, str):
            hdrs["Origin"] = origin
        url = path if path.startswith("http") else self.base + path
        req = urllib.request.Request(url, data=data,
                                     headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            with e:   # close the error's response, or Python 3.14 warns "Implicitly cleaning up <HTTPError>"
                return e.code, dict(e.headers), e.read()

    def events(self) -> list:
        f = self.state_dir / "events.jsonl"
        if not f.is_file():
            return []
        return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


class PlanServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        require_node()
        cls.s = _Server()

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "s", None):
            cls.s.stop()

    # ---- serving ----

    def test_page_is_served_with_live_mode_injected(self) -> None:
        for path in ("/", ""):
            with self.subTest(path=path or "<base>"):
                status, headers, body = self.s.request(path)
                self.assertEqual(status, 200)
                self.assertIn("text/html", headers["Content-Type"])
                self.assertEqual(headers.get("Cache-Control"), "no-store")
                html = body.decode("utf-8")
                self.assertIn("window.__MAGICIAN_LIVE=", html)
                head = html.split("</head>", 1)[0]
                self.assertIn("__MAGICIAN_LIVE", head, "the live script must be injected before </head>")
                live = json.loads(head.split("window.__MAGICIAN_LIVE=", 1)[1].split(";</script>", 1)[0])
                nonce = live.pop("nonce")
                self.assertRegex(nonce, r"^[0-9a-f]{32}$", "the plan gate's nonce reaches the page")
                self.assertNotEqual(nonce, self.s.token)
                self.assertEqual(live, {"v": self.s.plan["version"], "token": self.s.token, "base": self.s.base, "gate": "plan",
                                        "options": ["approve", "approve-stay"]})
        # the file on disk is untouched (static review from file:// stays possible): the served page
        # carries exactly one more assignment than the file
        disk = (self.s.plan_dir / "plan.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("window.__MAGICIAN_LIVE="), disk.count("window.__MAGICIAN_LIVE=") + 1)

    def test_plan_json_and_plan_md_are_served(self) -> None:
        status, headers, body = self.s.request("/plan.json")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertEqual(json.loads(body)["version"], self.s.plan["version"])
        status, headers, body = self.s.request("/plan.md")
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", headers["Content-Type"])
        self.assertEqual(body, (self.s.plan_dir / "plan.md").read_bytes())
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_state_has_an_etag_and_answers_304(self) -> None:
        status, headers, body = self.s.request("/state")
        self.assertEqual(status, 200)
        tag = headers["ETag"]
        self.assertTrue(tag.startswith('"') and tag.endswith('"'))
        state = json.loads(body)
        self.assertEqual(state["version"], self.s.plan["version"])
        self.assertEqual(state["status"], self.s.plan["status"])
        self.assertEqual(state["steps"], {})
        status, headers, body = self.s.request("/state", headers={"If-None-Match": tag})
        self.assertEqual(status, 304)
        self.assertEqual(body, b"")
        # Claude writes state.json; the ETag changes and the content is served verbatim
        (self.s.state_dir / "state.json").write_text('{"version": 1, "status": "in_review", "steps": {"T1": "revising"}, "hint": "hi"}', encoding="utf-8")
        try:
            status, headers2, body = self.s.request("/state", headers={"If-None-Match": tag})
            self.assertEqual(status, 200)
            self.assertNotEqual(headers2["ETag"], tag)
            self.assertEqual(json.loads(body)["steps"], {"T1": "revising"})
        finally:
            (self.s.state_dir / "state.json").unlink()

    def test_unknown_paths_wrong_token_and_escapes_are_404(self) -> None:
        wrong = f"{self.s.origin}/magician/demo/{'0' * 32}/plan/"
        outside = self.s.tmp / "secret.txt"
        outside.write_text("nope", encoding="utf-8")
        link = self.s.plan_dir / "plan.md"
        real = link.read_bytes()
        link.unlink()
        link.symlink_to(outside)
        try:
            for url in (wrong, wrong + "state", f"{self.s.origin}/magician/other/{self.s.token}/plan/",
                        self.s.base + "/../plan.json", self.s.base + "/plan.json/../plan.json",
                        self.s.base + "/%2e%2e/plan.json", self.s.base + "/history/plan.v1.json",
                        self.s.base + "/plan.html", self.s.base + "/nope", f"{self.s.origin}/magician/demo/",
                        f"{self.s.origin}/magician/demo/v1/", self.s.base + "/plan.md"):
                with self.subTest(url=url.replace(self.s.origin, "")):
                    status, headers, body = self.s.request(url)
                    self.assertEqual(status, 404)
                    self.assertNotIn(b"nope", body)
                    self.assertNotIn(self.s.token.encode(), body, "a 404 never echoes the token")
        finally:
            link.unlink()
            link.write_bytes(real)

    def test_wrong_method_is_405(self) -> None:
        status, headers, _ = self.s.request("/events")
        self.assertEqual(status, 405)
        self.assertEqual(headers.get("Allow"), "POST")
        for path in ("/", "/state", "/plan.json", "/plan.md", "/events-stream"):
            with self.subTest(path=path):
                status, headers, _ = self.s.request(path, method="POST", body={"type": "plan.change_request", "text": "x"})
                self.assertEqual(status, 405)
                self.assertEqual(headers.get("Allow"), "GET")

    def test_root_redirects_to_the_plan_page(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=10)
        conn.request("GET", "/")
        r = conn.getresponse()
        self.assertEqual(r.status, 302)
        self.assertEqual(r.getheader("Location"), self.s.base + "/")
        conn.close()

    # ---- POST events ----

    def test_valid_event_is_appended_with_id_ts_v(self) -> None:
        before = len(self.s.events())
        status, headers, body = self.s.request("/events", "POST",
                                               {"type": "step.review", "step": "T1", "status": "approved", "id": 7, "v": 1})
        self.assertEqual(status, 200, body)
        rid = json.loads(body)["id"]
        events = self.s.events()
        self.assertEqual(len(events), before + 1)
        rec = events[-1]
        self.assertEqual(list(rec)[:4], ["id", "ts", "type", "v"])
        self.assertEqual(rec["id"], rid)
        self.assertRegex(rec["id"], r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        self.assertRegex(rec["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
        self.assertEqual(rec["v"], 1)
        self.assertEqual(rec["client_id"], 7)
        self.assertEqual((rec["type"], rec["step"], rec["status"]), ("step.review", "T1", "approved"))

    def test_every_type_round_trips_and_v_defaults_to_the_plan_version(self) -> None:
        cases = [
            {"type": "step.change_request", "step": "T2", "text": "use redis"},
            {"type": "step.edit", "step": "T3", "fields": {"intent": "new intent", "files": ["a.py", "b.py"]}},
            {"type": "plan.change_request", "text": "re-plan around the queue"},
        ]
        for ev in cases:
            with self.subTest(type=ev["type"]):
                status, _, body = self.s.request("/events", "POST", ev)
                self.assertEqual(status, 200, body)
                rec = self.s.events()[-1]
                self.assertEqual(rec["v"], self.s.plan["version"])
                self.assertEqual(rec["type"], ev["type"])

    def test_approved_and_rejected_close_the_gate_and_later_events_are_409(self) -> None:
        """6.0: the plan gate is answered once. Each closing type runs on a server of its own."""
        closing = [
            ({"type": "plan.approved", "steps": {"T1": "approved", "T2": {"status": "deferred"}, "T3": "edited"}}, "approve"),
            ({"type": "plan.rejected", "reason": "wrong direction"}, "reject"),
        ]
        for ev, choice in closing:
            with self.subTest(type=ev["type"]):
                s = _Server()
                try:
                    status, _, body = s.request("/events", "POST", ev)
                    self.assertEqual(status, 200, body)
                    rec = s.events()[-1]
                    self.assertEqual((rec["type"], rec["v"]), (ev["type"], s.plan["version"]))
                    if ev["type"] == "plan.approved":
                        self.assertEqual(rec["steps"], {"T1": "approved", "T2": "deferred", "T3": "edited"})
                    marker = json.loads((s.state_dir / "resolved-plan").read_text(encoding="utf-8"))
                    self.assertEqual((marker["gate"], marker["type"], marker["choice"], marker["source"], marker["event_id"]),
                                     ("plan", ev["type"], choice, "page", rec["id"]))
                    for late in (ev, {"type": "plan.change_request", "text": "too late"},
                                 {"type": "step.review", "step": "T1", "status": "approved"}):
                        status, _, body = s.request("/events", "POST", late)
                        self.assertEqual(status, 409, body)
                        self.assertEqual(json.loads(body), {"error": "already answered", "gate": "plan", "source": "page"})
                    self.assertEqual(len(s.events()), 1, "a late event was stored")
                    # an invalid event is still 400, and a foreign origin still 403, after the answer
                    self.assertEqual(s.request("/events", "POST", {"type": "plan.bogus"})[0], 400)
                    self.assertEqual(s.request("/events", "POST", ev, origin="http://evil.example")[0], 403)
                finally:
                    s.stop()

    def test_a_nonce_that_is_sent_must_be_the_right_one(self) -> None:
        html = self.s.request("/")[2].decode("utf-8")
        nonce = json.loads(html.split("window.__MAGICIAN_LIVE=", 1)[1].split(";</script>", 1)[0])["nonce"]
        before = len(self.s.events())
        status, _, body = self.s.request("/events", "POST", {"type": "plan.change_request", "text": "x", "nonce": "0" * 32})
        self.assertEqual(status, 403, body)
        status, _, body = self.s.request("/events", "POST", {"type": "plan.change_request", "text": "x", "nonce": ["a"]})
        self.assertEqual(status, 403, body)
        self.assertEqual(len(self.s.events()), before)
        status, _, body = self.s.request("/events", "POST", {"type": "plan.change_request", "text": "with nonce", "nonce": nonce})
        self.assertEqual(status, 200, body)
        self.assertNotIn("nonce", self.s.events()[-1], "the nonce is never stored")

    def test_an_event_without_the_nonce_is_refused_and_told_to_render_again(self) -> None:
        """6.0 requires the nonce in plan mode. A page rendered by 5.x sends none: 403, nothing stored,
        and the body says what to do."""
        before = len(self.s.events())
        status, _, body = self.s.request("/events", "POST", {"type": "plan.change_request", "text": "old page"}, nonce=False)
        self.assertEqual(status, 403, body)
        error = json.loads(body)["error"]
        for needle in ("out of date", "Reload", "5.x", "plan-render all"):
            with self.subTest(needle=needle):
                self.assertIn(needle, error)
        self.assertEqual(len(self.s.events()), before)
        # an invalid event is still 400 before the nonce is looked at, so the page's own errors stay exact
        self.assertEqual(self.s.request("/events", "POST", {"type": "plan.bogus"}, nonce=False)[0], 400)

    def test_a_page_rendered_before_6_0_is_served_with_a_visible_notice(self) -> None:
        """The served copy of a plan.html that never sends the nonce says to render the plan again;
        a 6.0 page gets no such line, and the file on disk is never changed."""
        self.assertNotIn("rendered by an older magician", self.s.request("/")[2].decode("utf-8"))
        page = self.s.plan_dir / "plan.html"
        new = page.read_text(encoding="utf-8")
        self.assertIn("LIVE.nonce", new)
        old = new.replace("LIVE.nonce", "LIVE.n0nce")
        page.write_text(old, encoding="utf-8")
        try:
            html = self.s.request("/")[2].decode("utf-8")
            self.assertIn('setAttribute("role","alert")', html)
            self.assertIn("rendered by an older magician", html)
            self.assertIn("plan-render all", html)
            self.assertLess(html.index("rendered by an older magician"), html.index("</head>"))
            self.assertEqual(page.read_text(encoding="utf-8"), old)
        finally:
            page.write_text(new, encoding="utf-8")

    def test_unknown_keys_are_dropped_and_control_characters_stripped(self) -> None:
        ev = {"type": "step.change_request", "step": "T1", "text": "line\u0007 one\u0000\u001b[31m\ttab\nnext\u007f",
              "evil": "$(rm -rf /)", "__proto__": {"x": 1}}
        status, _, body = self.s.request("/events", "POST", ev)
        self.assertEqual(status, 200, body)
        rec = self.s.events()[-1]
        self.assertEqual(rec["text"], "line one[31m\ttab\nnext", "tab and newline stay; the rest goes")
        self.assertNotIn("evil", rec)
        self.assertEqual(set(rec), {"id", "ts", "type", "v", "step", "text"})

    def test_rejections(self) -> None:
        big = {"type": "plan.change_request", "text": "x" * 1500, "pad": "y" * 8000}
        cases = [
            ("over 8 KB", big, {}, True, 413),
            ("unknown type", {"type": "plan.deleted", "text": "x"}, {}, True, 400),
            ("missing type", {"text": "x"}, {}, True, 400),
            ("unknown step", {"type": "step.review", "step": "T99", "status": "approved"}, {}, True, 400),
            ("step not a string", {"type": "step.review", "step": ["T1"], "status": "approved"}, {}, True, 400),
            ("bad review status", {"type": "step.review", "step": "T1", "status": "merged"}, {}, True, 400),
            ("empty text", {"type": "step.change_request", "step": "T1", "text": "  "}, {}, True, 400),
            ("text over 2000", {"type": "step.change_request", "step": "T1", "text": "x" * 2001}, {}, True, 400),
            ("reason over 2000", {"type": "plan.rejected", "reason": "x" * 2001}, {}, True, 400),
            ("note over 2000", {"type": "step.review", "step": "T1", "status": "pending", "note": "x" * 2001}, {}, True, 400),
            ("unknown edit field", {"type": "step.edit", "step": "T1", "fields": {"verify_cmd": "rm"}}, {}, True, 400),
            ("empty edit", {"type": "step.edit", "step": "T1", "fields": {}}, {}, True, 400),
            ("approved with unknown step", {"type": "plan.approved", "steps": {"T99": "approved"}}, {}, True, 400),
            ("approved with bad status", {"type": "plan.approved", "steps": {"T1": "pending"}}, {}, True, 400),
            ("bad v", {"type": "plan.change_request", "text": "x", "v": "1"}, {}, True, 400),
            ("array body", [1, 2], {}, True, 400),
            ("non-JSON", b"not json", {}, True, 400),
            ("wrong content type", b'{"type":"plan.change_request","text":"x"}', {"Content-Type": "text/plain"}, True, 400),
            ("foreign origin", {"type": "plan.change_request", "text": "x"}, {}, "http://evil.example", 403),
            ("localhost origin", {"type": "plan.change_request", "text": "x"}, {}, f"http://localhost:{self.s.port}", 403),
            ("no origin", {"type": "plan.change_request", "text": "x"}, {}, False, 403),
            ("cross-site fetch", {"type": "plan.change_request", "text": "x"}, {"Sec-Fetch-Site": "cross-site"}, True, 403),
            ("sandboxed frame", {"type": "plan.change_request", "text": "x"}, {}, "null", 403),
            ("foreign host", {"type": "plan.change_request", "text": "x"}, {"Host": "evil.example"}, True, 403),
            ("localhost host", {"type": "plan.change_request", "text": "x"}, {"Host": f"localhost:{self.s.port}"}, True, 403),
        ]
        before = len(self.s.events())
        for name, body, headers, origin, want in cases:
            with self.subTest(case=name):
                status, _, resp = self.s.request("/events", "POST", body, headers=headers, origin=origin)
                self.assertEqual(status, want, resp)
                self.assertIn("error", json.loads(resp))
        self.assertEqual(len(self.s.events()), before, "a rejected event was stored")

    def test_oversized_body_without_content_length_is_413(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=10)
        path = self.s.base.replace(self.s.origin, "") + "/events"
        conn.putrequest("POST", path)
        conn.putheader("Origin", self.s.origin)
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Transfer-Encoding", "chunked")
        conn.endheaders()
        chunk = b'{"type":"plan.change_request","text":"' + b"x" * 9000 + b'"}'
        try:
            conn.send(b"%x\r\n" % len(chunk) + chunk + b"\r\n0\r\n\r\n")
            r = conn.getresponse()
            self.assertEqual(r.status, 413)
        except (ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected):
            pass  # the server closed the connection on the oversized body: also a refusal
        finally:
            conn.close()
        self.assertFalse([e for e in self.s.events() if len(e.get("text", "")) >= 9000])

    def test_step_check_uses_the_current_plan(self) -> None:
        plan_file = self.s.plan_dir / "plan.json"
        original = plan_file.read_text(encoding="utf-8")
        plan = json.loads(original)
        plan["steps"] = plan["steps"][:1]
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        try:
            status, _, _ = self.s.request("/events", "POST", {"type": "step.review", "step": "T2", "status": "approved"})
            self.assertEqual(status, 400)
        finally:
            plan_file.write_text(original, encoding="utf-8")
        status, _, _ = self.s.request("/events", "POST", {"type": "step.review", "step": "T2", "status": "approved"})
        self.assertEqual(status, 200)

    # ---- SSE ----

    def test_event_stream_delivers_a_new_event_within_3_s(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=10)
        conn.request("GET", self.s.base.replace(self.s.origin, "") + "/events-stream")
        r = conn.getresponse()
        self.assertEqual(r.status, 200)
        self.assertIn("text/event-stream", r.getheader("Content-Type"))
        self.assertNotIn("Access-Control-Allow-Origin", dict(r.getheaders()))
        sock = conn.sock
        sock.settimeout(3)
        status, _, body = self.s.request("/events", "POST", {"type": "step.change_request", "step": "T4", "text": "stream me"})
        self.assertEqual(status, 200)
        rid = json.loads(body)["id"]
        t0 = time.monotonic()
        buf = b""
        data = None
        while time.monotonic() - t0 < 3 and data is None:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
            for line in buf.split(b"\n"):
                if line.startswith(b"data: ") and rid.encode() in line:
                    data = json.loads(line[6:])
        self.assertIsNotNone(data, f"no event on the stream within 3 s: {buf[:300]!r}")
        self.assertEqual(data["id"], rid)
        self.assertEqual(data["text"], "stream me")
        # a state.json change is mirrored too
        (self.s.state_dir / "state.json").write_text('{"version": 1, "status": "in_review", "steps": {"T4": "revising"}}', encoding="utf-8")
        try:
            t0 = time.monotonic()
            got = None
            while time.monotonic() - t0 < 3 and got is None:
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    break
                if not chunk:
                    break
                buf += chunk
                for line in buf.split(b"\n"):
                    if line.startswith(b'data: {"type":"state"'):
                        got = json.loads(line[6:])
            self.assertIsNotNone(got, "no state change on the stream within 3 s")
            self.assertEqual(got["state"]["steps"], {"T4": "revising"})
        finally:
            (self.s.state_dir / "state.json").unlink()
            conn.close()

    # ---- footprint ----

    def test_server_writes_only_events_jsonl_and_the_answer_marker(self) -> None:
        """6.0 contract: events.jsonl while the review runs; resolved-plan is added by the answer
        (exclusive creation, so a terminal answer and a click cannot both win). Nothing else, and
        nothing in the plan folder."""
        events = str(Path(".workspace/local/plans/2026-11-01-demo/state/events.jsonl"))
        marker = str(Path(".workspace/local/plans/2026-11-01-demo/state/resolved-plan"))
        s = _Server()
        try:
            before = _snapshot(s.tmp)
            s.request("/")
            s.request("/state")
            s.request("/plan.json")
            s.request("/plan.md")
            s.request("/events", "POST", {"type": "plan.change_request", "text": "footprint"})
            s.request("/events", "POST", {"type": "plan.bogus"})
            s.request("/events", "POST", {"type": "plan.change_request", "text": "x", "nonce": "bad"})
            s.request(s.base + "/../x")
            time.sleep(0.3)
            during = _snapshot(s.tmp)
            self.assertEqual({k for k in set(before) | set(during) if before.get(k) != during.get(k)}, {events})
            self.assertEqual(s.request("/events", "POST", {"type": "plan.approved", "steps": {}})[0], 200)
            self.assertEqual(s.request("/events", "POST", {"type": "plan.approved", "steps": {}})[0], 409)
            time.sleep(0.3)
            after = _snapshot(s.tmp)
        finally:
            s.stop()
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {events, marker})
        self.assertEqual(set(after) - set(before), {events, marker}, "no temp file is left behind")

    def test_server_binds_loopback_only(self) -> None:
        table = Path("/proc/net/tcp")
        if table.is_file():
            rows = [l.split() for l in table.read_text().splitlines()[1:]]
            listening = [r[1] for r in rows if r[3] == "0A" and r[1].endswith(f":{self.s.port:04X}")]
            self.assertTrue(listening, "listener not found")
            self.assertEqual({r.split(":")[0] for r in listening}, {"0100007F"}, "must bind 127.0.0.1 only")
            return
        self.assertEqual(self._lsof_listeners(self.s.proc.pid, self.s.port), {"127.0.0.1"}, "must bind 127.0.0.1 only")

    def _lsof_listeners(self, pid: int, port: int) -> set:
        """macOS has no /proc: the addresses `lsof` shows this process listening on at this port."""
        lsof = shutil.which("lsof") or ("/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else None)
        if not lsof:
            self.skipTest("no /proc/net/tcp and no lsof to inspect listeners")
        out = subprocess.run([lsof, "-nP", "-iTCP", "-sTCP:LISTEN", "-a", "-p", str(pid)],
                             capture_output=True, text=True, timeout=30, check=False).stdout
        hosts = set()
        for line in out.splitlines()[1:]:
            m = re.search(r"TCP (\S+):(\d+) \(LISTEN\)", line)
            if m and int(m.group(2)) == port:
                hosts.add(m.group(1).strip("[]"))
        self.assertTrue(hosts, "listener not found in the lsof output:\n" + out)
        return hosts

    def test_the_lsof_fallback_reads_the_same_listener(self) -> None:
        """The macOS path of the test above, run wherever lsof exists, so it is not first run on a Mac."""
        if not (shutil.which("lsof") or os.path.exists("/usr/sbin/lsof")):
            self.skipTest("lsof is not installed")
        self.assertEqual(self._lsof_listeners(self.s.proc.pid, self.s.port), {"127.0.0.1"})

    def test_sources(self) -> None:
        text = SERVER.read_text(encoding="utf-8")
        self.assertNotIn("Access-Control-Allow", text, "no CORS headers, ever")
        self.assertIn('"127.0.0.1"', text)
        self.assertNotIn("require(", text.replace('require("http")', "").replace('require("fs")', "")
                         .replace('require("path")', "").replace('require("crypto")', ""), "no dependencies")
        self.assertTrue((COMPANION / "PROTOCOL.md").is_file())
        for name in ("helper.js", "frame-template.html", "vc-start.sh", "vc-stop.sh", "wait-event"):
            self.assertTrue((COMPANION / name).is_file(), name)


class DesignServerTests(unittest.TestCase):
    """6.0: design mode takes the plan-mode contract. Before, `/magician/<project>/v1/` was open."""

    def test_design_address_needs_the_token_and_the_record_carries_it(self) -> None:
        require_node()
        tmp = Path(tempfile.mkdtemp(prefix="magician-design-"))
        try:
            rel = ".workspace/shared/designs/2026-11-01-demo"
            proc = subprocess.run([BASH, str(COMPANION / "vc-start.sh"), rel, "demo"], cwd=tmp,
                                  capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            info = json.loads(proc.stdout)
            try:
                self.assertRegex(info["token"], r"^[0-9a-f]{32}$")
                origin = f"http://127.0.0.1:{info['port']}"
                self.assertEqual(info["url_base"], f"{origin}/magician/demo/{info['token']}")
                self.assertEqual(info["latest_url"], info["url_base"] + "/v1/")
                self.assertEqual(info["state_dir"], ".workspace/local/designs/2026-11-01-demo/state")
                with urllib.request.urlopen(info["latest_url"], timeout=10) as r:
                    page = r.read().decode("utf-8")
                self.assertTrue("No screen yet" in page and 'window.__VC_ROLE="chrome"' in page)
                for url in (f"{origin}/magician/demo/v1/", f"{origin}/magician/demo/latest/", f"{origin}/",
                            f"{origin}/magician/demo/v1/events.json", f"{origin}/magician/demo/{'f' * 32}/v1/"):
                    with self.subTest(url=url.replace(origin, "")):
                        try:
                            with urllib.request.urlopen(url, timeout=10) as r:
                                self.fail(f"{url} answered {r.status}")
                        except urllib.error.HTTPError as e:
                            with e:
                                self.assertEqual(e.code, 404)
                                self.assertFalse(info["token"].encode() in e.read(), "a 404 never echoes the token")
                # the old free-form event endpoint is gone: a POST needs the token path, the Origin and a gate nonce
                req = urllib.request.Request(info["url_base"] + "/v1/event", data=b'{"type":"event","anything":1}',
                                             headers={"Content-Type": "application/json", "Origin": origin}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        self.fail(f"free-form event answered {r.status}")
                except urllib.error.HTTPError as e:
                    with e:
                        self.assertEqual(e.code, 400)
                state = tmp / ".workspace" / "local" / "designs" / "2026-11-01-demo" / "state"
                self.assertFalse((state / "events.jsonl").exists(), "nothing was stored")
            finally:
                subprocess.run([BASH, str(COMPANION / "vc-stop.sh"), rel], cwd=tmp, capture_output=True, timeout=30, check=False)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class StartStopScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        require_node()

    def test_vc_start_plan_prints_the_record_and_vc_stop_stops_it(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="magician-vc-"))
        try:
            plan_dir = tmp / ".workspace" / "shared" / "plans" / "2026-11-01-demo"
            plan_dir.mkdir(parents=True)
            shutil.copy(FIXTURE, plan_dir / "plan.json")
            subprocess.run([str(RENDER), "all", str(plan_dir / "plan.json")], check=True, capture_output=True, timeout=120)
            rel = ".workspace/shared/plans/2026-11-01-demo"
            proc = subprocess.run([BASH, str(COMPANION / "vc-start.sh"), rel, "demo", "--plan"], cwd=tmp,
                                  capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            info = json.loads(proc.stdout)
            state_dir = tmp / ".workspace" / "local" / "plans" / "2026-11-01-demo" / "state"
            try:
                for key in ("pid", "port", "token", "url_base", "plan_url", "state_dir", "events_file", "state_file"):
                    self.assertIn(key, info)
                self.assertEqual(info["plan_url"], f"http://127.0.0.1:{info['port']}/magician/demo/{info['token']}/plan/")
                self.assertEqual(info["state_dir"], ".workspace/local/plans/2026-11-01-demo/state")
                self.assertEqual(info["events_file"], ".workspace/local/plans/2026-11-01-demo/state/events.jsonl")
                self.assertRegex(info["token"], r"^[0-9a-f]{32}$")
                self.assertEqual(json.loads((state_dir / "server.json").read_text(encoding="utf-8")), info)
                self.assertEqual((state_dir / "server.pid").read_text().strip(), str(info["pid"]))
                self.assertEqual((state_dir / ".gitignore").read_text(), "*\n")
                self.assertEqual(json.loads((state_dir / "gate.json").read_text()), {"id": "plan", "kind": "plan", "status": "open", "v": 1,
                                                                             "options": ["approve", "approve-stay"]},
                                 "plan mode has the one gate `plan`; wait-event and gate-watch.sh find it by this record; v is the plan version")
                self.assertTrue((state_dir / "gate.json").read_text().startswith('{"id":"plan",'), "gate-watch.sh reads this shape")
                # S5: the records hold the URL token, the log holds typed text: owner only
                self.assertEqual(state_dir.stat().st_mode & 0o777, 0o700)
                for name in ("server.json", "server.pid", "server.log", "gate.json"):
                    self.assertEqual((state_dir / name).stat().st_mode & 0o777, 0o600, name)
                self.assertFalse((plan_dir / "screens").exists(), "plan mode must not create design folders")
                with urllib.request.urlopen(info["plan_url"], timeout=10) as r:
                    self.assertIn("__MAGICIAN_LIVE", r.read().decode("utf-8"))
            finally:
                stop = subprocess.run([BASH, str(COMPANION / "vc-stop.sh"), rel], cwd=tmp,
                                      capture_output=True, text=True, timeout=30, check=False)
            self.assertIn("stopped", stop.stdout)
            for _ in range(50):
                try:
                    os.kill(info["pid"], 0)
                except OSError:
                    break
                time.sleep(0.1)
            else:
                os.kill(info["pid"], signal.SIGKILL)
                self.fail("vc-stop.sh did not stop the server")
            self.assertFalse((state_dir / "server.pid").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_vc_start_refuses_a_folder_without_plan_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([BASH, str(COMPANION / "vc-start.sh"), tmp, "demo", "--plan"],
                                  capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("plan.json", proc.stderr)
            self.assertEqual(proc.stdout, "")


def _vc(tmp: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, str(COMPANION / "vc-start.sh"), *args], cwd=tmp, capture_output=True, text=True,
                          timeout=60, check=False)


def _wait_event(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([NODE, str(COMPANION / "wait-event"), *args], capture_output=True, text=True, timeout=30, check=False)


class _PlanFolder:
    """A plan folder under .workspace/shared/ that is started, stopped and re-planned as /breakdown does."""

    REL = ".workspace/shared/plans/2026-12-05-demo"

    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-replan-"))
        self.plan_dir = self.tmp / self.REL
        self.state = self.tmp / ".workspace" / "local" / "plans" / "2026-12-05-demo" / "state"
        self.plan_dir.mkdir(parents=True)
        shutil.copy(FIXTURE, self.plan_dir / "plan.json")
        self.render()
        self.info = None

    def render(self) -> None:
        subprocess.run([str(RENDER), "all", str(self.plan_dir / "plan.json")], check=True, capture_output=True, text=True, timeout=120)

    def replan(self) -> int:
        """Writes the next plan version into the same folder, as a re-plan does."""
        plan = json.loads((self.plan_dir / "plan.json").read_text(encoding="utf-8"))
        plan["version"] += 1
        plan["status"] = "in_review"
        (self.plan_dir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        self.render()
        return plan["version"]

    def start(self, *extra: str) -> dict:
        p = _vc(self.tmp, self.REL, "demo", "--plan", *extra)
        assert p.returncode == 0, p.stderr
        self.info = json.loads(p.stdout)
        self.origin = f"http://127.0.0.1:{self.info['port']}"
        self.base = self.info["plan_url"].rstrip("/")
        return self.info

    def stop(self) -> None:
        subprocess.run([BASH, str(COMPANION / "vc-stop.sh"), self.REL], cwd=self.tmp, capture_output=True, timeout=30, check=False)

    def cleanup(self) -> None:
        self.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def http(self, path: str, method: str = "GET", body=None, headers=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        hdrs = dict(headers or {})
        if body is not None:
            hdrs.update({"Content-Type": "application/json", "Origin": self.origin})
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, dict(e.headers), e.read()

    def live(self, headers=None) -> dict:
        html = self.http("/", headers=headers)[2].decode("utf-8")
        return json.loads(html.split("window.__MAGICIAN_LIVE=", 1)[1].split(";</script>", 1)[0])

    def approve(self, **more) -> tuple:
        live = self.live()
        plan = json.loads((self.plan_dir / "plan.json").read_text(encoding="utf-8"))
        body = dict({"type": "plan.approved", "v": live["v"], "steps": {s["id"]: "approved" for s in plan["steps"]},
                     "nonce": live["nonce"]}, **more)
        status, _, raw = self.http("/events", "POST", body)
        return status, json.loads(raw)

    def reader(self, timeout: int = 2) -> subprocess.CompletedProcess:
        return _wait_event(str(self.state), "--gate", "plan", "--follow", "--timeout", str(timeout))

    def state_json(self) -> dict:
        return json.loads(self.http("/state")[2])


class PlanVersionGateTests(unittest.TestCase):
    """K1: the gate `plan` belongs to one plan version. An answer to v1 (a marker, its log, its
    cursor) is history once plan.json is v2; it neither answers nor blocks the next review."""

    def setUp(self) -> None:
        require_node()
        self.f = _PlanFolder()

    def tearDown(self) -> None:
        self.f.cleanup()

    def test_reject_then_replan_then_approve_works(self) -> None:
        f = self.f
        f.start()
        r = _wait_event("resolve", str(f.state), "--gate", "plan", "--choice", "reject")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads((f.state / "resolved-plan").read_text())["v"], 1, "the answer records the version it is for")
        f.stop()
        self.assertEqual(f.replan(), 2)
        f.start()
        self.assertFalse((f.state / "resolved-plan").exists(), "the v1 rejection is history")
        self.assertEqual(json.loads((f.state / "gate.json").read_text()),
                         {"id": "plan", "kind": "plan", "status": "open", "v": 2, "options": ["approve", "approve-stay"]})
        self.assertEqual([p.name for p in sorted((f.state / "history").iterdir()) if (p / "resolved-plan").is_file()][0][:3], "v1-")
        rd = f.reader()
        self.assertEqual(rd.returncode, 3, "the reader waits for v2 (timeout), it is not answered at once: " + rd.stderr)
        self.assertEqual(f.state_json()["gate"], {"state": "open", "source": None, "choice": None, "v": 2})
        status, body = f.approve()
        self.assertEqual(status, 200, body)
        rd = f.reader()
        self.assertEqual(rd.returncode, 0, rd.stderr)
        event = json.loads(rd.stdout.splitlines()[-1])
        self.assertEqual((event["type"], event["choice"], event["v"]), ("plan.approved", "approve", 2))

    def test_approve_then_replan_does_not_auto_approve_and_the_new_approve_is_accepted(self) -> None:
        f = self.f
        f.start()
        self.assertEqual(f.approve()[0], 200)
        # the session never read that click (it died, or the user asked for a re-plan in the terminal)
        f.stop()
        f.replan()
        f.start()
        rd = f.reader()
        self.assertEqual((rd.returncode, [json.loads(l)["type"] for l in rd.stdout.splitlines()]), (3, ["timeout"]),
                         "neither the old marker nor the old plan.approved line approves v2")
        self.assertEqual(_wait_event("status", str(f.state), "--gate", "plan").stdout.strip(),
                         '{"gate":"plan","state":"open","source":null,"choice":null}')
        status, body = f.approve(choice="approve-stay")
        self.assertEqual(status, 200, body)
        rd = f.reader()
        lines = [json.loads(l) for l in rd.stdout.splitlines()]
        self.assertEqual([(l["type"], l["choice"], l["v"]) for l in lines], [("plan.approved", "approve-stay", 2)])
        self.assertEqual(f.approve()[0], 409, "v2 is answered now")

    def test_a_replan_while_the_server_runs_reopens_the_gate(self) -> None:
        """No restart: /breakdown writes plan.json v2 into the folder of a server that saw v1 answered."""
        f = self.f
        f.start()
        self.assertEqual(f.approve()[0], 200)
        self.assertEqual(f.state_json()["gate"]["state"], "resolved")
        f.replan()
        gate = f.state_json()["gate"]
        self.assertEqual(gate, {"state": "open", "source": None, "choice": None, "v": 2})
        self.assertEqual(f.reader().returncode, 3)
        self.assertEqual(f.approve()[0], 200)
        self.assertEqual(json.loads((f.state / "resolved-plan").read_text())["v"], 2)

    def test_the_same_version_stays_answered_across_a_restart(self) -> None:
        f = self.f
        f.start()
        self.assertEqual(f.approve()[0], 200)
        f.stop()
        f.start()
        self.assertTrue((f.state / "resolved-plan").is_file())
        self.assertEqual(f.approve()[0], 409, "the same plan version is not asked again")

    def test_an_answer_for_an_older_version_of_the_page_is_refused(self) -> None:
        f = self.f
        f.start()
        live = f.live()
        f.replan()
        plan = json.loads((f.plan_dir / "plan.json").read_text(encoding="utf-8"))
        status, _, raw = f.http("/events", "POST", {"type": "plan.approved", "v": 1, "nonce": live["nonce"],
                                                   "steps": {s["id"]: "approved" for s in plan["steps"]}})
        self.assertEqual(status, 400)
        self.assertIn("plan is v2", json.loads(raw)["error"])
        self.assertFalse((f.state / "resolved-plan").exists())


class PlanApproveChoiceTests(unittest.TestCase):
    """A15/A11: which approve buttons the page shows, and the choice each one sends."""

    def setUp(self) -> None:
        require_node()
        self.f = _PlanFolder()

    def tearDown(self) -> None:
        self.f.cleanup()

    def test_default_options_and_the_choice_reaches_the_reader_and_the_marker(self) -> None:
        f = self.f
        f.start()
        self.assertEqual(f.live()["options"], ["approve", "approve-stay"])
        status, body = f.approve(choice="approve-build")
        self.assertEqual(status, 400, "a button this page does not show")
        self.assertIn("approve, approve-stay", body["error"])
        self.assertEqual(f.approve(choice="approve-stay")[0], 200)
        self.assertEqual(json.loads((f.state / "resolved-plan").read_text())["choice"], "approve-stay")
        line = json.loads(f.reader().stdout.splitlines()[-1])
        self.assertEqual((line["gate"], line["type"], line["choice"], line["source"]), ("plan", "plan.approved", "approve-stay", "page"))
        self.assertEqual(f.state_json()["gate"], {"state": "resolved", "source": "page", "choice": "approve-stay", "v": 1})

    def test_a_terminal_answer_is_held_to_the_buttons_of_the_page(self) -> None:
        """6.0 re-check N10: the plan gate record carries the --options in force, so wait-event
        refuses a typed approve-stay on a page started without that button, as a click is refused."""
        f = self.f
        f.start("--options", "approve-build,approve")
        self.assertEqual(json.loads((f.state / "gate.json").read_text())["options"], ["approve-build", "approve"])
        r = _wait_event("resolve", str(f.state), "--gate", "plan", "--choice", "approve-stay")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("approve-build, approve, reject", r.stderr)
        self.assertFalse((f.state / "resolved-plan").exists())
        r = _wait_event("resolve", str(f.state), "--gate", "plan", "--choice", "approve-build")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_options_for_a_standalone_run_put_approve_and_build_first(self) -> None:
        f = self.f
        f.start("--options", "approve-build,approve,approve-stay")
        self.assertEqual(f.live()["options"], ["approve-build", "approve", "approve-stay"])
        self.assertEqual(f.approve(choice="approve-build")[0], 200)
        self.assertEqual(json.loads(f.reader().stdout.splitlines()[-1])["choice"], "approve-build")

    def test_a_click_without_a_choice_is_plain_approve(self) -> None:
        f = self.f
        f.start("--options=approve")
        self.assertEqual(f.live()["options"], ["approve"])
        self.assertEqual(f.approve()[0], 200)
        self.assertEqual(json.loads(f.reader().stdout.splitlines()[-1])["choice"], "approve")

    def test_bad_options_are_refused_before_anything_starts(self) -> None:
        for bad in ("approve-stay", "approve,merge", "approve,,approve-stay", "approve,approve", ""):
            with self.subTest(options=bad):
                p = _vc(self.f.tmp, self.f.REL, "demo", "--plan", "--options", bad)
                self.assertEqual(p.returncode, 1)
                self.assertEqual(p.stdout, "")
                self.assertIn('{"error":', p.stderr)
        p = _vc(self.f.tmp, ".workspace/shared/designs/x", "demo", "--options", "approve")
        self.assertEqual(p.returncode, 1, "--options is for plan mode")
        self.assertFalse((self.f.tmp / ".workspace/shared/designs").exists())


class PlanTerminalAnswerTests(unittest.TestCase):
    """A14: an answer typed in the terminal reaches the open page through GET state and the stream."""

    def setUp(self) -> None:
        require_node()
        self.f = _PlanFolder()

    def tearDown(self) -> None:
        self.f.cleanup()

    def test_state_and_stream_carry_the_terminal_answer(self) -> None:
        f = self.f
        f.start()
        first = f.http("/state")
        self.assertEqual(json.loads(first[2])["gate"], {"state": "open", "source": None, "choice": None, "v": 1})
        conn = http.client.HTTPConnection("127.0.0.1", f.info["port"], timeout=10)
        conn.request("GET", f.base.replace(f.origin, "") + "/events-stream")
        resp = conn.getresponse()
        try:
            r = _wait_event("resolve", str(f.state), "--gate", "plan", "--choice", "approve-stay")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout), {"gate": "plan", "type": "resolved", "choice": "approve-stay", "text": None, "source": "chat"})
            got = None
            deadline = time.time() + 5
            while time.time() < deadline and got is None:
                line = resp.fp.readline().decode("utf-8")
                if line.startswith("data: ") and '"type":"state"' in line:
                    got = json.loads(line[6:])
            self.assertIsNotNone(got, "the stream sent no state message within 5 s")
            self.assertEqual(got["state"]["gate"], {"state": "resolved", "source": "chat", "choice": "approve-stay", "v": 1})
        finally:
            conn.close()
        status, headers, body = f.http("/state", headers={"If-None-Match": first[1]["ETag"]})
        self.assertEqual(status, 200, "the ETag changes with the gate, so a polling page sees the answer")
        self.assertEqual(json.loads(body)["gate"]["source"], "chat")

    def test_state_json_cannot_forge_the_gate(self) -> None:
        f = self.f
        f.start()
        (f.state / "state.json").write_text(json.dumps({"version": 1, "status": "in_review", "steps": {},
                                                         "gate": {"state": "resolved", "source": "chat"}}), encoding="utf-8")
        self.assertEqual(f.state_json()["gate"]["state"], "open")


class PlanPageHeaderTests(unittest.TestCase):
    """S6: the plan page gets the frame headers of the design page, and the nonce only as a top-level document."""

    def setUp(self) -> None:
        require_node()
        self.f = _PlanFolder()

    def tearDown(self) -> None:
        self.f.cleanup()

    def test_frame_headers_and_top_level_nonce(self) -> None:
        f = self.f
        f.start()
        status, headers, _ = f.http("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Content-Security-Policy"), "frame-ancestors 'none'")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
        self.assertRegex(f.live(headers={"Sec-Fetch-Dest": "document"})["nonce"], r"^[0-9a-f]{32}$")
        self.assertRegex(f.live()["nonce"], r"^[0-9a-f]{32}$", "a client that sends no Sec-Fetch-Dest is not a frame")
        for dest in ("iframe", "frame", "embed", "object", "image", "script", "empty"):
            with self.subTest(dest=dest):
                self.assertNotIn("nonce", f.live(headers={"Sec-Fetch-Dest": dest}))
        # and without the nonce nothing can be posted
        status, _, _ = f.http("/events", "POST", {"type": "plan.change_request", "text": "x"})
        self.assertEqual(status, 403)
        status, _, _ = f.http("/events", "POST", {"type": "plan.change_request", "text": "x", "nonce": 7})
        self.assertEqual(status, 403)


class PrivateStateTests(unittest.TestCase):
    """S5: a GET creates nothing, and every state file is owner-only. S3: the project name."""

    def setUp(self) -> None:
        require_node()
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-private-"))
        self.rel = ".workspace/shared/designs/2026-12-05-demo"
        self.state = self.tmp / ".workspace" / "local" / "designs" / "2026-12-05-demo" / "state"
        self.info = None

    def tearDown(self) -> None:
        subprocess.run([BASH, str(COMPANION / "vc-stop.sh"), self.rel], cwd=self.tmp, capture_output=True, timeout=30, check=False)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def get(self, url: str) -> tuple:
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read().decode("utf-8")

    def start(self) -> dict:
        p = _vc(self.tmp, self.rel, "demo")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_a_get_never_creates_a_screen_set(self) -> None:
        info = self.start()
        screens = self.tmp / self.rel / "screens"
        self.assertEqual(list(screens.iterdir()), [])
        for path in ("/v31337/", "/v31337/x.html", "/v31337/x.png", "/v2/", "/v1/x.html"):
            with self.subTest(path=path):
                self.assertEqual(self.get(info["url_base"] + path)[0], 404)
        status, page = self.get(info["url_base"] + "/v1/")
        self.assertEqual(status, 200)
        self.assertIn("No screen yet", page)
        self.assertEqual(list(screens.iterdir()), [], "no folder was created by a GET")
        status, page = self.get(info["url_base"] + "/latest/")
        self.assertIn("No screen yet", page, "latest still points at v1")
        # the session writes the first screen; the page then shows it
        (screens / "v1").mkdir()
        (screens / "v1" / "a.html").write_text("<h1>A</h1>", encoding="utf-8")
        self.assertIn('id="__vc_screen"', self.get(info["url_base"] + "/v1/")[1])

    def test_state_files_are_owner_only(self) -> None:
        info = self.start()
        (self.tmp / self.rel / "screens" / "v1").mkdir()
        (self.tmp / self.rel / "screens" / "v1" / "a.html").write_text("<h1>A</h1>", encoding="utf-8")
        self.assertEqual(_wait_event("open", str(self.state), "--gate", "mock", "--kind", "approve").returncode, 0)
        page = self.get(info["url_base"] + "/v1/")[1]
        nonce = json.loads(page.split("window.__VC_GATE=", 1)[1].split(";", 1)[0])["nonce"]
        origin = f"http://127.0.0.1:{info['port']}"
        req = urllib.request.Request(info["url_base"] + "/v1/event", data=json.dumps({"type": "feedback", "gate": "mock", "nonce": nonce, "text": "more contrast"}).encode(),
                                     headers={"Content-Type": "application/json", "Origin": origin}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200)
        rd = _wait_event(str(self.state), "--gate", "mock", "--timeout", "2")
        self.assertEqual(rd.returncode, 0, rd.stderr)
        self.assertEqual(_wait_event("resolve", str(self.state), "--gate", "mock", "--choice", "approve").returncode, 0)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)
        names = ("server-info", "server.pid", "server.log", "events.jsonl", "gate.json", "cursor", "resolved-mock")
        for name in names:
            with self.subTest(file=name):
                self.assertEqual((self.state / name).stat().st_mode & 0o777, 0o600)
        # the shared design folder keeps the user's own umask (it is committed)
        self.assertNotEqual((self.tmp / self.rel / "screens").stat().st_mode & 0o777, 0o700)

    def test_a_project_name_with_markup_is_refused_in_both_modes(self) -> None:
        evil = "<img src=x onerror=alert(document.domain)>"
        for mode in ((), ("--plan",)):
            with self.subTest(mode=mode or "design"):
                p = _vc(self.tmp, self.rel, evil, *mode)
                self.assertEqual(p.returncode, 1)
                self.assertEqual(p.stdout, "")
                self.assertIn("project-name", p.stderr)
        self.assertFalse((self.tmp / ".workspace").exists(), "refused before anything is created")
        # the server itself refuses too (it can be started without the script) ...
        design = self.tmp / "d"
        p = subprocess.run([NODE, str(SERVER), str(design), evil, str(self.tmp / "s")], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 1)
        self.assertIn("project-name", p.stderr)
        self.assertFalse(design.exists())
        # ... and the frame escapes the name wherever it is written
        src = SERVER.read_text(encoding="utf-8")
        self.assertIn(".replace(/\\{\\{PROJECT\\}\\}/g, () => escapeHtml(PROJECT_NAME))", src)
        self.assertNotIn("() => PROJECT_NAME)", src)
        info = self.start()
        page = self.get(info["url_base"] + "/v1/")[1]
        self.assertIn('Project <span class="path">demo</span>', page)


class ConjureWrapperTests(unittest.TestCase):
    """The /spec skill grants `${CLAUDE_SKILL_DIR}/scripts/vc-start.sh *`; those paths stay."""

    def test_wrappers_point_at_the_moved_companion(self) -> None:
        scripts = ROOT / "skills" / "spec" / "scripts"
        for name in ("vc-start.sh", "vc-stop.sh"):
            with self.subTest(script=name):
                p = scripts / name
                text = p.read_text(encoding="utf-8")
                self.assertTrue(os.access(p, os.X_OK), f"{name} is not executable")
                self.assertLessEqual(len(text.splitlines()), 5)
                self.assertIn(f"tools/companion/{name}", text)
                self.assertEqual(subprocess.run([BASH, "-n", str(p)], capture_output=True).returncode, 0)
        cjs = (scripts / "server.cjs").read_text(encoding="utf-8")
        self.assertLessEqual(len(cjs.splitlines()), 3)
        self.assertIn('require("../../../tools/companion/server.cjs")', cjs)
        for name in ("helper.js", "frame-template.html"):
            self.assertFalse((scripts / name).exists(), f"{name} moved to tools/companion/")

    def test_wrapper_runs_the_real_script(self) -> None:
        proc = subprocess.run([BASH, str(ROOT / "skills" / "spec" / "scripts" / "vc-stop.sh"), "/nonexistent/dir"],
                              capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "not running")


if __name__ == "__main__":
    unittest.main()
