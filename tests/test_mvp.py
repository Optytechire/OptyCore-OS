"""The 0.0.2 vertical slice: GGUF, placement, providers, workflow."""

from __future__ import annotations

import json
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from optycore.gguf import read_gguf
from optycore.apps import plan as app_plan, install as app_install
from optycore.control import create_server
from optycore.hardware import placement
from optycore.models import list_models, register
from optycore.providers import chat, validate_endpoint
from optycore.workflow import _messages, approve, cancel, detail, list_tasks, submit, worker_once


def tiny_gguf(path: Path) -> None:
    values = {
        "general.architecture": (8, "llama"), "general.name": (8, "tiny"),
        "llama.embedding_length": (4, 128), "llama.block_count": (4, 2),
        "llama.attention.head_count": (4, 4), "llama.attention.head_count_kv": (4, 2),
    }
    data = b"GGUF" + struct.pack("<IQQ", 3, 0, len(values))
    for key, (kind, value) in values.items():
        encoded = key.encode()
        data += struct.pack("<Q", len(encoded)) + encoded + struct.pack("<I", kind)
        if kind == 8:
            encoded = value.encode()
            data += struct.pack("<Q", len(encoded)) + encoded
        else:
            data += struct.pack("<I", value)
    path.write_bytes(data + b"\x00" * 1024)


class GGUFTests(unittest.TestCase):
    def test_metadata_registry_and_placement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "tiny.gguf"
            tiny_gguf(file)
            manifest = read_gguf(file)
            self.assertEqual(manifest["architecture"], "llama")
            self.assertFalse(manifest["load_verified"])
            db = root / "state.sqlite3"
            register(db, "tiny", file)
            self.assertEqual(list_models(db)[0]["name"], "tiny")
            plan = placement(manifest, {"memory_available_bytes": 2**30}, context_tokens=512)
            self.assertEqual(plan["verdict"], "fits_estimate")
            self.assertFalse(plan["measured"])

    def test_bad_files_and_bounds(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "bad.gguf"
            file.write_bytes(b"not a model")
            with self.assertRaises(ValueError):
                read_gguf(file)
            tiny_gguf(file)
            with self.assertRaises(ValueError):
                placement(read_gguf(file), {"memory_available_bytes": 0}, context_tokens=0)
            with self.assertRaises(ValueError):
                register(Path(temp) / "db", "bad/name", file)


class ProviderTests(unittest.TestCase):
    def test_endpoint_rules(self):
        for endpoint in ("http://example.com:8080", "http://127.0.0.1:8080/path", "https://127.0.0.1:8080"):
            with self.assertRaises(ValueError):
                validate_endpoint(endpoint, "llama_cpp")
        with self.assertRaises(ValueError):
            validate_endpoint("http://provider.example", "openai_compatible")

    def test_loopback_chat(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                request = json.loads(self.rfile.read(length))
                self.server.seen = (self.path, request)
                self.server.attempts += 1
                if self.server.starting:
                    self.server.starting = False
                    self.send_error(503, "Loading model")
                    return
                raw = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.attempts = 0
        server.starting = False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for starting, expected_attempts in ((False, 1), (True, 2)):
                with self.subTest(starting=starting):
                    server.starting = starting
                    server.attempts = 0
                    answer = chat("llama_cpp", f"http://127.0.0.1:{server.server_port}", "tiny",
                                  [{"role": "user", "content": "hello"}])
                    self.assertEqual(answer, "ok")
                    self.assertEqual(server.attempts, expected_attempts)
            self.assertEqual(server.seen[0], "/v1/chat/completions")
            self.assertFalse(server.seen[1]["stream"])
            self.assertEqual(server.seen[1]["max_tokens"], 512)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


class WorkflowTests(unittest.TestCase):
    def test_agent_handoff_and_generation_budgets(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            task_id = submit(db, "Write a report", provider_kind="llama_cpp",
                             endpoint="http://127.0.0.1:8080", model="test",
                             idempotency_key="handoff-001")
            with patch("optycore.workflow.chat", side_effect=["Plan A", "Draft B", "Review C", "Final D"]) as model:
                for _ in range(4):
                    worker_once(db)
            self.assertEqual([call.kwargs["max_tokens"] for call in model.call_args_list],
                             [256, 512, 256, 512])
            self.assertIn("Plan A", model.call_args_list[2].args[3][1]["content"])
            self.assertIn("Review C", model.call_args_list[3].args[3][1]["content"])
            state = detail(db, task_id, include_draft=True)
            self.assertEqual(state["status"], "awaiting_approval")
            self.assertEqual(state["artifact"]["content"], "Final D")

    def test_reviewer_and_reviser_receive_prior_handoffs_with_bounded_context(self):
        prior = ["plan " * 7000, "draft " * 7000, "review " * 7000]
        reviewer = _messages("request", 2, prior)[1]["content"]
        reviser = _messages("request", 3, prior)[1]["content"]
        self.assertIn("Plan:", reviewer)
        self.assertIn("Draft:", reviewer)
        self.assertIn("Review:", reviser)
        self.assertIn("[truncated", reviser)
        self.assertLessEqual(len(reviewer), 32_000)
        self.assertLessEqual(len(reviser), 32_000)

    def test_persistence_idempotency_approval_and_cancel(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            args = dict(provider_kind="fixture", endpoint="", model="fixture", idempotency_key="task-one-001")
            task_id = submit(db, "Write a short report", **args)
            self.assertEqual(submit(db, "Write a short report", **args), task_id)
            with self.assertRaises(ValueError):
                submit(db, "Different request", **args)
            self.assertEqual(len(list_tasks(db)), 1)
            for _ in range(4):
                worker_once(db)
            state = detail(db, task_id, include_draft=True)
            self.assertEqual(state["status"], "awaiting_approval")
            self.assertEqual([m["role"] for m in state["messages"]], ["planner", "writer", "reviewer", "reviser"])
            self.assertIn("Fixture revision", state["artifact"]["content"])
            self.assertNotIn("artifact", detail(db, task_id))
            approve(db, task_id, "human-reviewer")
            self.assertEqual(detail(db, task_id)["artifact"]["approved_by"], "human-reviewer")
            with self.assertRaises(ValueError):
                approve(db, task_id, "second-reviewer")
            other = submit(db, "Cancel me", provider_kind="fixture", endpoint="", model="fixture",
                           idempotency_key="task-two-002")
            cancel(db, other)
            self.assertEqual(detail(db, other)["status"], "canceled")


class ControlTests(unittest.TestCase):
    def test_control_page_does_not_disclose_operator_token(self):
        with tempfile.TemporaryDirectory() as temp:
            token = "dummy-control-token-0123456789abcdef"
            server = create_server(Path(temp) / "db.sqlite3", 0, token)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                with urllib.request.urlopen(origin + "/", timeout=5) as response:
                    page = response.read().decode()
                self.assertIn("Operator token", page)
                self.assertNotIn(token, page)
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(origin + "/api/tasks", timeout=5)
                self.assertEqual(denied.exception.code, 401)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_operator_auth_and_approval_api(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            token = "0123456789abcdef0123456789abcdef"
            server = create_server(db, 0, token)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"

            def request(path, method="GET", data=None, authorized=True):
                headers = {"Content-Type": "application/json"}
                if authorized:
                    headers["Authorization"] = "Bearer " + token
                raw = json.dumps(data).encode() if data is not None else None
                req = urllib.request.Request(origin + path, data=raw, headers=headers, method=method)
                with urllib.request.urlopen(req, timeout=5) as response:
                    return json.loads(response.read())

            try:
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    request("/api/tasks", authorized=False)
                self.assertEqual(denied.exception.code, 401)
                body = dict(instruction="Create a report", provider_kind="fixture", endpoint="",
                            model="fixture", idempotency_key="api-task-001")
                task_id = request("/api/tasks", "POST", body)["task_id"]
                self.assertEqual(request("/api/tasks/" + task_id)["status"], "queued")
                for _ in range(4):
                    worker_once(db)
                self.assertEqual(request("/api/tasks/" + task_id)["status"], "awaiting_approval")
                request("/api/tasks/" + task_id + "/approve", "POST", {"reviewer": "owner"})
                self.assertEqual(request("/api/tasks/" + task_id)["artifact"]["approved_by"], "owner")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


class ApplicationTests(unittest.TestCase):
    def test_package_name_and_explicit_confirmation(self):
        with patch("optycore.apps._apt"):
            with self.assertRaises(ValueError):
                app_plan("hello; touch /tmp/x")
            with patch("optycore.apps.subprocess.run") as run:
                run.return_value.returncode = 0
                run.return_value.stdout = "Inst hello (1.0 Ubuntu:24.04)\n"
                self.assertIn("Inst hello", app_plan("hello"))
                self.assertEqual(run.call_args.args[0][:2], ["apt-get", "-s"])
                with self.assertRaises(ValueError):
                    app_install("hello")
                with patch("optycore.apps.os.geteuid", return_value=1000):
                    with self.assertRaises(ValueError):
                        app_install("hello", confirmed=True)
                self.assertEqual(run.call_count, 3)  # Simulations only; no install performed.


if __name__ == "__main__":
    unittest.main()
