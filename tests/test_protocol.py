import io
import json
import tempfile
import unittest
from pathlib import Path

from optycore.core import create_agent, dashboard_data
from optycore.protocol import dispatch, serve_stdio
from optycore.queue import worker_once


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "protocol.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_agent_can_propose_and_evaluate_but_cannot_promote(self):
        create_agent(self.db, "demo-agent", "local-model", "Baseline prompt.")
        hello = dispatch({"id": "h", "method": "hello"}, self.db)
        self.assertTrue(hello["ok"])
        self.assertEqual(hello["result"]["promotion"], "human CLI only")
        self.assertIn(
            "suite",
            hello["result"]["methods"]["evaluate"]["parameters"]["required"],
        )
        proposal = dispatch({
            "id": "p", "method": "versions.propose",
            "params": {
                "agent": "demo-agent", "model": "local-model",
                "prompt": "Candidate prompt.",
            },
        }, self.db)
        self.assertEqual(proposal["result"]["version"], 2)
        evaluation = dispatch({
            "id": "e", "method": "evaluate",
            "params": {
                "agent": "demo-agent", "version": 2, "backend": "fixture",
                "suite": {
                    "name": "protocol smoke",
                    "cases": [{
                        "id": "one", "input": "hello", "expected": "hello",
                        "match": "exact",
                    }],
                },
            },
        }, self.db)
        self.assertTrue(evaluation["ok"])
        self.assertEqual(evaluation["result"]["status"], "passed")
        run_id = evaluation["result"]["run_id"]
        detail = dispatch({
            "id": "r", "method": "runs.get", "params": {"run_id": run_id},
        }, self.db)
        self.assertEqual(detail["result"]["results"][0]["case_id"], "one")
        denied = dispatch({"id": "x", "method": "promote", "params": {}}, self.db)
        self.assertEqual(denied["error"]["code"], "unknown_method")
        self.assertIsNone(dashboard_data(self.db)["agents"][0]["active_version"])

    def test_stdio_is_one_json_response_per_request(self):
        requests = io.StringIO(
            '{"id":1,"method":"hello"}\n'
            'not json\n'
            '{"id":2,"method":"runs.get","params":{"run_id":0}}\n'
        )
        responses = io.StringIO()
        serve_stdio(self.db, requests, responses)
        lines = [json.loads(line) for line in responses.getvalue().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[1]["error"]["code"], "invalid_json")
        self.assertEqual(lines[2]["error"]["code"], "invalid_request")

    def test_request_size_is_bounded(self):
        output = io.StringIO()
        serve_stdio(self.db, io.StringIO("x" * 1_000_001 + "\n"), output)
        self.assertEqual(json.loads(output.getvalue())["error"]["code"], "too_large")

    def test_agent_can_queue_and_observe_worker_result(self):
        create_agent(self.db, "demo-agent", "local-model", "Baseline prompt.")
        queued = dispatch({
            "id": "q", "method": "jobs.submit",
            "params": {
                "agent": "demo-agent", "version": 1, "backend": "fixture",
                "suite": {"name": "async smoke", "cases": [
                    {"id": "one", "input": "hello", "expected": "hello", "match": "exact"},
                ]},
            },
        }, self.db)
        self.assertTrue(queued["ok"])
        job_id = queued["result"]["job_id"]
        self.assertEqual(worker_once(self.db, "test-worker", 30)["job_id"], job_id)
        detail = dispatch({
            "id": "g", "method": "jobs.get", "params": {"job_id": job_id},
        }, self.db)
        self.assertEqual(detail["result"]["status"], "passed")
        self.assertIsNone(dashboard_data(self.db)["agents"][0]["active_version"])


if __name__ == "__main__":
    unittest.main()
