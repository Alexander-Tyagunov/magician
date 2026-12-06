"""tools/jira and tools/confluence: which REST endpoints each product flavour calls.

Atlassian Cloud removed the old JQL search (`/rest/api/3/search`) and deprecated the Confluence v1
content endpoints that have a v2 equivalent. Cloud (an account email is set) must use
`/rest/api/3/search/jql` and `/wiki/api/v2/...`; Server/Data-Center (no email) must keep the old
paths. Every request goes to a stub HTTP server on 127.0.0.1 (the CLIs accept plain http for a
loopback host only), so no test touches the network.
"""
from __future__ import annotations

import base64
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BINS = {"jira": ROOT / "tools" / "jira", "confluence": ROOT / "tools" / "confluence"}
TOKEN = "tok-cli-0123456789abcdef"
EMAIL = "user@example.test"
BASIC = "Basic " + base64.b64encode(f"{EMAIL}:{TOKEN}".encode()).decode()


def _issue(n: int) -> dict:
    return {"id": str(10000 + n), "key": f"PROJ-{n}",
            "fields": {"summary": f"Issue {n}", "status": {"name": "Open"},
                       "assignee": {"displayName": "Ada"}, "issuetype": {"name": "Story"}}}


class _Stub(http.server.BaseHTTPRequestHandler):
    """A small Jira + Confluence. Records (method, path, Authorization, body) for each request."""
    seen: list[tuple[str, str, str, str]] = []
    cloud_issues = 250          # how many issues the Cloud JQL search holds
    removed_v1 = False          # True: answer the deprecated Confluence v1 content paths with 410

    def _reply(self, code: int, obj) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(self, method: str, body: str):
        url = urllib.parse.urlsplit(self.path)
        path, q = url.path, {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        cls = type(self)
        # ---- Jira ----
        if path == "/rest/api/3/search":
            return 410, {"errorMessages": ["The requested API has been removed. Please migrate to the "
                                           "/rest/api/3/search/jql API."]}
        if path == "/rest/api/3/search/jql":
            if "fields" not in q:           # the real endpoint returns ids only without `fields`
                return 200, {"issues": [{"id": "10001"}], "isLast": True}
            start = int(q.get("nextPageToken", "t0")[1:])
            size = min(int(q.get("maxResults", "50")), 100)
            end = min(start + size, cls.cloud_issues)
            out = {"issues": [_issue(n) for n in range(start + 1, end + 1)], "isLast": end >= cls.cloud_issues}
            if end < cls.cloud_issues:
                out["nextPageToken"] = f"t{end}"
            return 200, out
        if path == "/rest/api/2/search":
            n = int(q.get("maxResults", "50"))
            return 200, {"total": 321, "startAt": 0, "issues": [_issue(i) for i in range(1, min(n, 3) + 1)]}
        if path.startswith("/rest/agile/1.0/board/") and path.endswith("/sprint"):
            return 200, {"values": [{"id": 77, "name": "Sprint 77"}]}
        # ---- Confluence Cloud v2 ----
        if path == "/wiki/api/v2/pages/123":
            return 200, {"id": "123", "title": "Runbook", "spaceId": "9001", "version": {"number": 4},
                         "body": {"storage": {"value": "<p>Hello <b>v2</b></p>", "representation": "storage"}},
                         "_links": {"base": "https://stub.example.test/wiki", "webui": "/spaces/OPS/pages/123/Runbook"}}
        if path == "/wiki/api/v2/pages/555":
            return 404, {"errors": [{"status": 404, "title": "Not Found"}]}
        if path == "/wiki/api/v2/blogposts/555":
            return 200, {"id": "555", "title": "Release notes", "spaceId": "9001", "version": {"number": 1},
                         "body": {"storage": {"value": "<p>Post</p>"}}, "_links": {"webui": "/spaces/OPS/blog/555"}}
        if path in ("/wiki/api/v2/pages/404", "/wiki/api/v2/blogposts/404"):
            return 404, {"errors": [{"status": 404, "title": "Not Found"}]}
        if path == "/wiki/api/v2/spaces/9001":
            return 200, {"id": "9001", "key": "OPS", "name": "Operations"}
        if path == "/wiki/api/v2/pages/123/direct-children":
            if not q.get("cursor"):
                return 200, {"results": [{"id": "201", "title": "Child A", "type": "page"},
                                         {"id": "301", "title": "A folder", "type": "folder"}],
                             "_links": {"next": "/wiki/api/v2/pages/123/direct-children?limit=2&cursor=CUR%3D2"}}
            return 200, {"results": [{"id": "202", "title": "Child B", "type": "page"}], "_links": {}}
        if path == "/wiki/api/v2/pages/123/footer-comments":
            if not q.get("cursor"):
                return 200, {"results": [{"id": "c2", "version": {"createdAt": "2026-03-02T10:00:00.000Z", "authorId": "acc-2"},
                                          "body": {"storage": {"value": "<p>Second</p>"}}}],
                             "_links": {"next": "/wiki/api/v2/pages/123/footer-comments?cursor=NEXT1"}}
            return 200, {"results": [{"id": "c3", "version": {"createdAt": "2026-03-03T10:00:00.000Z", "authorId": "acc-1"},
                                      "body": {"storage": {"value": "<p>Third</p>"}}}], "_links": {}}
        if path == "/wiki/api/v2/pages/123/inline-comments":
            return 200, {"results": [{"id": "c1", "version": {"createdAt": "2026-03-01T10:00:00.000Z", "authorId": "acc-1"},
                                      "body": {"storage": {"value": "<p>First, inline</p>"}}}], "_links": {}}
        if path == "/wiki/api/v2/users-bulk" and method == "POST":
            ids = json.loads(body or "{}").get("accountIds", [])
            return 200, {"results": [{"accountId": i, "displayName": {"acc-1": "Ada L", "acc-2": "Grace H"}.get(i, i)}
                                     for i in ids]}
        if path == "/wiki/api/v2/footer-comments" and method == "POST":
            return 200, {"id": "c9"}
        # ---- Confluence v1 (Server/DC, and the Cloud paths that have no v2 equivalent) ----
        if path == "/wiki/rest/api/user/current":
            return 200, {"displayName": "Stub User", "accountId": "acc-1"}
        if path == "/wiki/rest/api/content/search":
            return 200, {"results": [{"id": "123", "type": "page", "title": "Runbook", "space": {"key": "OPS"}}]}
        if path.startswith("/wiki/rest/api/content"):
            if cls.removed_v1:
                return 410, {"message": "GoneException: This deprecated endpoint has been removed"}
            if path.endswith("/child/page"):
                return 200, {"results": [{"id": "201", "title": "Child A"}]}
            if path.endswith("/child/comment"):
                return 200, {"results": [{"version": {"by": {"displayName": "Ada L"}, "when": "2026-03-01T10:00:00.000Z"},
                                          "body": {"storage": {"value": "<p>DC comment</p>"}}}], "_links": {}}
            return 200, {"id": "123", "title": "Runbook", "space": {"key": "OPS"}, "version": {"number": 4},
                         "body": {"storage": {"value": "<p>Hello <b>v1</b></p>"}},
                         "_links": {"base": "https://dc.example.test/wiki", "webui": "/display/OPS/Runbook"}}
        return 404, {"message": f"no stub route for {path}"}

    def _handle(self, method: str) -> None:
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        type(self).seen.append((method, self.path, self.headers.get("Authorization", ""), body))
        self._reply(*self._route(method, body))

    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def log_message(self, *args) -> None:
        pass


@unittest.skipUnless(shutil.which("curl"), "the CLIs make their requests with curl")
class _CliCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="magician-atl-cli-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        _Stub.seen = []
        _Stub.cloud_issues = 250
        _Stub.removed_v1 = False

    def cli(self, name: str, *args: str, cloud: bool, **extra: str) -> subprocess.CompletedProcess:
        base = f"http://127.0.0.1:{self.port}" + ("/wiki" if name == "confluence" else "")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.tmp), "MAGICIAN_DATA": str(self.tmp / "data"),
               "MAGICIAN_USERCONFIG_BRIDGE": "1", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
               "JIRA_CACHE_TTL": "0", "JIRA_MIN_INTERVAL_MS": "0", "JIRA_RETRIES": "0", "JIRA_TIMEOUT": "10",
               "CONFLUENCE_CACHE_TTL": "0", "CONFLUENCE_MIN_INTERVAL_MS": "0", "CONFLUENCE_RETRIES": "0",
               "CONFLUENCE_TIMEOUT": "10",
               f"CLAUDE_PLUGIN_OPTION_{name.upper()}_BASE_URL": base,
               f"CLAUDE_PLUGIN_OPTION_{name.upper()}_API_TOKEN": TOKEN}
        if cloud:
            env[f"CLAUDE_PLUGIN_OPTION_{name.upper()}_EMAIL"] = EMAIL
        env.update(extra)
        return subprocess.run([sys.executable, str(BINS[name]), *args], env=env, cwd=self.tmp,
                              capture_output=True, text=True, timeout=60)

    def paths(self) -> list[str]:
        return [urllib.parse.urlsplit(p).path for _, p, _, _ in _Stub.seen]

    def queries(self) -> list[dict[str, str]]:
        return [{k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(p).query).items()}
                for _, p, _, _ in _Stub.seen]

    def assert_no_secret(self, p: subprocess.CompletedProcess) -> None:
        for text in (p.stdout, p.stderr):
            self.assertNotIn(TOKEN, text)
            self.assertNotIn(BASIC.split()[1], text)
            self.assertNotIn(urllib.parse.quote(TOKEN, safe=""), text)


class JiraSearchTests(_CliCase):
    def test_cloud_search_uses_search_jql_and_sends_fields(self) -> None:
        for cmd in ("search", "jql"):
            with self.subTest(cmd=cmd):
                _Stub.seen = []
                p = self.cli("jira", cmd, "project = PROJ ORDER BY updated DESC", "--max", "7", cloud=True)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(self.paths(), ["/rest/api/3/search/jql"])
                q = self.queries()[0]
                self.assertEqual(q["jql"], "project = PROJ ORDER BY updated DESC")
                self.assertEqual(q["maxResults"], "7")
                self.assertEqual(set(q["fields"].split(",")), {"summary", "status", "assignee", "issuetype"})
                self.assertNotIn("startAt", q)
                self.assertEqual(_Stub.seen[0][0], "GET")
                self.assertEqual(_Stub.seen[0][2], BASIC)
                lines = p.stdout.splitlines()
                # 250 issues match and 7 were asked for: the header says more exist.
                self.assertTrue(lines[0].startswith("total: 7+"), lines[0])
                self.assertEqual(len(lines), 8)
                self.assertRegex(lines[1], r"^  PROJ-1 +\[Open\] Ada · Issue 1$")
                self.assert_no_secret(p)

    def test_cloud_search_follows_next_page_token_up_to_the_cap(self) -> None:
        p = self.cli("jira", "search", "project = PROJ", "--max", "230", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/rest/api/3/search/jql"] * 3)
        qs = self.queries()
        self.assertEqual([q.get("nextPageToken") for q in qs], [None, "t100", "t200"])
        self.assertEqual([q["maxResults"] for q in qs], ["100", "100", "30"])
        self.assertTrue(all(q["fields"] for q in qs))
        lines = p.stdout.splitlines()
        self.assertTrue(lines[0].startswith("total: 230+"), lines[0])
        self.assertEqual(len(lines), 231)
        self.assertIn("PROJ-230 ", lines[-1])

    def test_cloud_search_stops_at_the_last_page(self) -> None:
        _Stub.cloud_issues = 130
        p = self.cli("jira", "search", "project = PROJ", "--max", "500", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(_Stub.seen), 2)
        self.assertEqual(p.stdout.splitlines()[0], "total: 130")
        self.assertEqual(len(p.stdout.splitlines()), 131)

    def test_cloud_search_with_no_match(self) -> None:
        _Stub.cloud_issues = 0
        p = self.cli("jira", "search", "project = NONE", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(), "total: 0")
        self.assertEqual(len(_Stub.seen), 1)

    def test_cloud_mine_and_sprint_use_search_jql(self) -> None:
        p = self.cli("jira", "mine", "--max", "5", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/rest/api/3/search/jql"])
        self.assertIn("assignee = currentUser()", self.queries()[0]["jql"])
        self.assertTrue(p.stdout.startswith("total: 5+"))

        _Stub.seen = []
        p = self.cli("jira", "sprint", "12", "--max", "4", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/rest/agile/1.0/board/12/sprint", "/rest/api/3/search/jql"])
        q = self.queries()[1]
        self.assertIn("sprint = 77", q["jql"])
        self.assertEqual(set(q["fields"].split(",")), {"summary", "status", "issuetype"})
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0], "active sprint: 77 — Sprint 77")
        self.assertTrue(lines[1].startswith("my pending: 4+"), lines[1])
        self.assertRegex(lines[2], r"^  PROJ-1 +\[Open\] Story · Issue 1$")

    def test_cloud_never_calls_the_removed_search_path(self) -> None:
        for args in (("search", "project = PROJ"), ("mine",), ("sprint", "12")):
            self.cli("jira", *args, cloud=True)
        self.assertNotIn("/rest/api/3/search", self.paths())
        self.assertNotIn("/rest/api/2/search", self.paths())

    def test_server_search_path_is_unchanged(self) -> None:
        p = self.cli("jira", "search", "project = PROJ ORDER BY updated DESC", "--max", "7", cloud=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(_Stub.seen), 1)
        method, path, auth, _ = _Stub.seen[0]
        self.assertEqual((method, auth), ("GET", "Bearer " + TOKEN))
        self.assertEqual(urllib.parse.urlsplit(path).path, "/rest/api/2/search")
        self.assertEqual(self.queries()[0], {"jql": "project = PROJ ORDER BY updated DESC", "maxResults": "7",
                                             "fields": "summary,status,assignee,issuetype"})
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0], "total: 321")
        self.assertEqual(len(lines), 4)

        _Stub.seen = []
        p = self.cli("jira", "sprint", "12", cloud=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/rest/agile/1.0/board/12/sprint", "/rest/api/2/search"])
        self.assertIn("my pending: 321", p.stdout)
        self.assert_no_secret(p)

    def test_an_error_reply_does_not_print_the_token(self) -> None:
        # A raw call to the removed path shows the remote error text and nothing of the credential.
        p = self.cli("jira", "raw", "GET", "rest/api/3/search?jql=x", cloud=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("HTTP 410", p.stderr)
        self.assertIn("/rest/api/3/search/jql", p.stderr)
        self.assert_no_secret(p)


class ConfluenceCloudTests(_CliCase):
    def setUp(self) -> None:
        super().setUp()
        _Stub.removed_v1 = True      # any call to a deprecated v1 content path fails the command

    def test_get_reads_the_page_through_v2(self) -> None:
        p = self.cli("confluence", "get", "123", "body", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/wiki/api/v2/pages/123", "/wiki/api/v2/spaces/9001"])
        self.assertEqual(self.queries()[0], {"body-format": "storage"})
        self.assertEqual(_Stub.seen[0][2], BASIC)
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0], "Runbook | space: OPS | v4")
        self.assertEqual(lines[1], "  https://stub.example.test/wiki/spaces/OPS/pages/123/Runbook")
        self.assertEqual(lines[-1], "Hello v2")
        self.assert_no_secret(p)

        p = self.cli("confluence", "get", "123", "storage", cloud=True)
        self.assertEqual(p.stdout.splitlines()[-1], "<p>Hello <b>v2</b></p>")

    def test_get_falls_back_to_a_blog_post_and_reports_a_missing_id(self) -> None:
        p = self.cli("confluence", "get", "555", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths()[:2], ["/wiki/api/v2/pages/555", "/wiki/api/v2/blogposts/555"])
        self.assertTrue(p.stdout.startswith("Release notes | space: OPS | v1"))

        p = self.cli("confluence", "get", "404", cloud=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("HTTP 404", p.stderr)
        self.assert_no_secret(p)

    def test_children_use_direct_children_and_follow_the_cursor(self) -> None:
        p = self.cli("confluence", "children", "123", "--max", "2", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/wiki/api/v2/pages/123/direct-children"] * 2)
        self.assertEqual(self.queries(), [{"limit": "2"}, {"limit": "2", "cursor": "CUR=2"}])
        self.assertEqual(p.stdout.splitlines(), ["children: 2", "  201  Child A", "  202  Child B"])

    def test_comments_read_footer_and_inline_lists_and_resolve_names(self) -> None:
        p = self.cli("confluence", "comments", "123", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/wiki/api/v2/pages/123/footer-comments"] * 2 +
                         ["/wiki/api/v2/pages/123/inline-comments", "/wiki/api/v2/users-bulk"])
        self.assertEqual(self.queries()[0], {"body-format": "storage", "limit": "100"})
        self.assertEqual(self.queries()[1]["cursor"], "NEXT1")
        self.assertEqual(json.loads(_Stub.seen[-1][3]), {"accountIds": ["acc-1", "acc-2"]})
        self.assertEqual(p.stdout.splitlines(), [
            "comments: 3", "", "[2026-03-01 10:00] Ada L:", "First, inline",
            "", "[2026-03-02 10:00] Grace H:", "Second", "", "[2026-03-03 10:00] Ada L:", "Third"])
        self.assert_no_secret(p)

    def test_search_and_whoami_stay_on_v1(self) -> None:
        p = self.cli("confluence", "search", 'title ~ "Runbook"', "--max", "3", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/wiki/rest/api/content/search"])
        self.assertEqual(self.queries()[0], {"cql": 'title ~ "Runbook"', "limit": "3", "expand": "space"})
        self.assertEqual(p.stdout.splitlines(), ["results: 1", "  123  [OPS] page · Runbook"])

        _Stub.seen = []
        p = self.cli("confluence", "whoami", cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths(), ["/wiki/rest/api/user/current"])

    def test_raw_reaches_v2_with_an_api_v2_prefix(self) -> None:
        body = {"pageId": "123", "body": {"representation": "storage", "value": "<p>hi</p>"}}
        p = self.cli("confluence", "raw", "POST", "api/v2/footer-comments", json.dumps(body), cloud=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        method, path, auth, sent = _Stub.seen[0]
        self.assertEqual((method, path, auth), ("POST", "/wiki/api/v2/footer-comments", BASIC))
        self.assertEqual(json.loads(sent), body)

        _Stub.seen = []
        p = self.cli("confluence", "raw", "GET", "user/current", cloud=True)
        self.assertEqual(self.paths(), ["/wiki/rest/api/user/current"])
        self.assert_no_secret(p)

    def test_confluence_reuses_the_jira_cloud_token_on_v2(self) -> None:
        site = f"http://127.0.0.1:{self.port}"
        p = self.cli("confluence", "get", "123", cloud=False,
                     CLAUDE_PLUGIN_OPTION_CONFLUENCE_API_TOKEN="",
                     CLAUDE_PLUGIN_OPTION_JIRA_BASE_URL=site, CLAUDE_PLUGIN_OPTION_JIRA_EMAIL=EMAIL,
                     CLAUDE_PLUGIN_OPTION_JIRA_API_TOKEN=TOKEN)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.paths()[0], "/wiki/api/v2/pages/123")
        self.assertEqual(_Stub.seen[0][2], BASIC)


class ConfluenceServerTests(_CliCase):
    def test_server_paths_are_unchanged(self) -> None:
        p = self.cli("confluence", "get", "123", "body", cloud=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([(m, path, a) for m, path, a, _ in _Stub.seen],
                         [("GET", "/wiki/rest/api/content/123?expand=space,version,body.storage", "Bearer " + TOKEN)])
        self.assertEqual(p.stdout.splitlines()[0], "Runbook | space: OPS | v4")
        self.assertEqual(p.stdout.splitlines()[-1], "Hello v1")

        _Stub.seen = []
        p = self.cli("confluence", "children", "123", "--max=9", cloud=False)
        self.assertEqual([s[1] for s in _Stub.seen], ["/wiki/rest/api/content/123/child/page?limit=9"])
        self.assertEqual(p.stdout.splitlines(), ["children: 1", "  201  Child A"])

        _Stub.seen = []
        p = self.cli("confluence", "comments", "123", cloud=False)
        self.assertEqual([s[1] for s in _Stub.seen],
                         ["/wiki/rest/api/content/123/child/comment?expand=body.storage,version&limit=100&start=0"])
        self.assertEqual(p.stdout.splitlines(), ["comments: 1", "", "[2026-03-01 10:00] Ada L:", "DC comment"])
        self.assertNotIn("/wiki/api/v2", " ".join(s[1] for s in _Stub.seen))
        self.assert_no_secret(p)


class SourceTests(unittest.TestCase):
    """Static checks that hold whether or not curl is installed."""

    def test_request_rules_are_still_in_both_tools(self) -> None:
        for name, path in BINS.items():
            src = path.read_text(encoding="utf-8")
            with self.subTest(cli=name):
                self.assertIn('"-H", "@-"', src)                      # auth header on stdin
                self.assertIn("must start with https://", src)        # plain http refused off loopback
                self.assertIn("redirects aren't followed", src)
                for flag in ('"-L"', '"--location"', "--location-trusted", "--insecure", '"-k"'):
                    self.assertNotIn(flag, src)

    def test_cloud_and_server_endpoints_in_source(self) -> None:
        jira = BINS["jira"].read_text(encoding="utf-8")
        self.assertIn('f"rest/api/{V}/search/jql?', jira)
        self.assertIn('f"rest/api/{V}/search?{q}"', jira)
        self.assertEqual(jira.count('/search?{q}"'), 1)       # one Server/DC call site, behind `not CLOUD`
        conf = BINS["confluence"].read_text(encoding="utf-8")
        for needle in ('V1, V2 = "rest/api", "api/v2"', "direct-children", "footer-comments", "inline-comments",
                       'f"content/{a[0]}?expand=space,version,body.storage"', 'f"content/search?{q}"'):
            self.assertIn(needle, conf)


if __name__ == "__main__":
    unittest.main()
