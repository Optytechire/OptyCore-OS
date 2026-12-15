import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from optycore.core import (
    add_version,
    create_agent,
    dashboard_data,
    load_suite,
    promote,
    run_detail,
    run_suite,
    validate_local_endpoint,
)
from optycore.web import make_handler, render_dashboard, render_run


class FakeModel(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, body))
        payload = json.dumps({"response": self.server.answer}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


class CoreTests(unittest.TestCase):
    def test_dashboard_rejects_nonlocal_host(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            create_agent(db, "test-agent", "local-model", "Be concise.")
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/"
                request = urllib.request.Request(url, headers={"Host": "outside.example"})
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(request, timeout=5)
                self.assertEqual(denied.exception.code, 403)
                with urllib.request.urlopen(url, timeout=5) as response:
                    self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "optycore.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_fixture_workflow_cannot_be_promoted(self):
        create_agent(self.db, "test-agent", "local-model", "Be concise.")
        self.assertEqual(add_version(self.db, "test-agent", "local-model", "Be accurate."), 2)
        suite = {
            "name": "smoke",
            "cases": [
                {"id": "one", "input": "hello", "expected": "hello", "match": "exact"},
                {"id": "two", "input": "review", "expected": "vie", "match": "contains"},
            ],
        }
        result = run_suite(self.db, "test-agent", 2, suite, "fixture")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["passed"], 2)
        with self.assertRaisesRegex(ValueError, "local model"):
            promote(self.db, "test-agent", 2, result["run_id"], "Human", "Reviewed")
        self.assertIsNone(dashboard_data(self.db)["agents"][0]["active_version"])

    def test_local_model_evaluation_and_human_promotion(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        server.answer = "READY"
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            create_agent(self.db, "test-agent", "local-model", "Answer briefly.")
            suite = {
                "name": "readiness",
                "cases": [{"id": "ready", "input": "Are you ready?", "expected": "READY", "match": "exact"}],
            }
            result = run_suite(
                self.db, "test-agent", 1, suite, "ollama",
                f"http://127.0.0.1:{server.server_port}",
            )
            self.assertEqual(result["status"], "passed")
            self.assertEqual(server.requests[0][0], "/api/generate")
            self.assertEqual(server.requests[0][1]["model"], "local-model")
            promote(self.db, "test-agent", 1, result["run_id"], "Alice", "Checked result")
            state = dashboard_data(self.db)
            self.assertEqual(state["agents"][0]["active_version"], 1)
            self.assertEqual(state["decisions"][0]["reviewer"], "Alice")
            self.assertEqual(run_detail(self.db, result["run_id"])["results"][0]["output"], "READY")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_failed_evaluation_blocks_promotion(self):
        create_agent(self.db, "test-agent", "local-model", "Answer briefly.")
        suite = {
            "name": "failure",
            "cases": [{"id": "x", "input": "wrong", "expected": "right", "match": "exact"}],
        }
        result = run_suite(self.db, "test-agent", 1, suite, "fixture")
        self.assertEqual(result["status"], "failed")
        with self.assertRaises(ValueError):
            promote(self.db, "test-agent", 1, result["run_id"], "Alice", "")

    def test_model_endpoint_is_loopback_only(self):
        self.assertEqual(validate_local_endpoint("http://127.0.0.1:11435"), "http://127.0.0.1:11435")
        for endpoint in (
            "https://127.0.0.1:11435",
            "http://example.com:11435",
            "http://192.168.1.2:11435",
            "http://user:pass@127.0.0.1:11435",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                validate_local_endpoint(endpoint)

    def test_local_model_request_does_not_follow_redirects(self):
        class RedirectModel(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(302)
                self.send_header("Location", "https://example.com/collect")
                self.end_headers()

            def log_message(self, format, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectModel)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            create_agent(self.db, "test-agent", "local-model", "Answer briefly.")
            suite = {
                "name": "redirect",
                "cases": [{"id": "x", "input": "hello", "expected": "hello", "match": "exact"}],
            }
            result = run_suite(
                self.db, "test-agent", 1, suite, "ollama",
                f"http://127.0.0.1:{server.server_port}",
            )
            self.assertEqual(result["status"], "failed")
            self.assertIn("HTTPError", run_detail(self.db, result["run_id"])["results"][0]["error"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_suite_validation_and_html_escaping(self):
        file = Path(self.temp.name) / "suite.json"
        file.write_text(
            json.dumps({
                "name": "duplicate",
                "cases": [
                    {"id": "a", "input": "x", "expected": "x", "match": "exact"},
                    {"id": "a", "input": "y", "expected": "y", "match": "exact"},
                ],
            }),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "unique"):
            load_suite(file)
        page = render_dashboard({
            "agents": [{"slug": "safe", "active_version": None}],
            "runs": [],
            "decisions": [{
                "slug": "safe", "version": 1, "run_id": 1,
                "reviewer": "<script>alert(1)</script>",
                "note": "<img src=x>", "created_at": "now",
            }],
        })
        self.assertNotIn("<script>", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;script&gt;", page)
        detail = render_run({
            "run": {
                "id": 1, "slug": "safe", "version": 1, "suite_name": "s",
                "backend": "ollama", "status": "passed", "passed": 1, "total": 1,
            },
            "results": [{
                "case_id": "x", "input": "<svg onload=alert(1)>",
                "expected": "safe", "match_type": "exact", "output": "safe",
                "passed": 1, "latency_ms": 1, "error": None,
            }],
        })
        self.assertNotIn("<svg onload", detail)


if __name__ == "__main__":
    unittest.main()
