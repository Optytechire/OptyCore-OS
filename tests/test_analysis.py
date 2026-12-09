import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from optycore.analysis import compare_runs, summarize_run
from optycore.core import add_version, create_agent, init_db, repeat_suite, run_detail, run_suite
from optycore.protocol import dispatch
from optycore.web import make_handler, render_comparison


SUITE = {
    "name": "same workload",
    "cases": [{"id": "one", "input": "hello", "expected": "hello", "match": "exact"}],
}


class TimedModel(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        duration = 2_000_000_000 if request["system"] == "Baseline" else 1_000_000_000
        payload = json.dumps({
            "response": request["prompt"],
            "prompt_eval_count": 5,
            "prompt_eval_cached_count": 2,
            "eval_count": 10,
            "eval_duration": duration,
            "total_duration": duration + 100_000_000,
            "load_duration": 50_000_000,
            "prompt_eval_duration": 50_000_000,
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "optycore.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_metrics_and_comparison_show_measured_change(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), TimedModel)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            create_agent(self.db, "test-agent", "local-model", "Baseline")
            add_version(self.db, "test-agent", "local-model", "Candidate")
            endpoint = f"http://127.0.0.1:{server.server_port}"
            first = run_suite(self.db, "test-agent", 1, SUITE, "ollama", endpoint, repetitions=3)
            second = run_suite(self.db, "test-agent", 2, SUITE, "ollama", endpoint, repetitions=3)
            summary = summarize_run(self.db, second["run_id"])
            self.assertEqual(summary["total"], 3)
            self.assertEqual(summary["token_metric_cases"], 3)
            self.assertEqual(summary["generation_tokens_per_second"], 10.0)
            self.assertIsInstance(summary["runner_cpu_ms_total"], int)
            self.assertGreater(summary["runner_peak_rss_kb"], 0)
            result = run_detail(self.db, second["run_id"])["results"][0]
            self.assertEqual(result["prompt_tokens"], 5)
            self.assertEqual(result["cached_prompt_tokens"], 2)
            self.assertEqual(result["case_id"], "one#1")
            self.assertIsInstance(result["runner_cpu_ms"], int)
            comparison = compare_runs(self.db, first["run_id"], second["run_id"])
            self.assertTrue(comparison["comparable"])
            self.assertEqual(comparison["change"]["generation_tokens_per_second"]["percent"], 100.0)
            through_protocol = dispatch({
                "id": "c", "method": "runs.compare",
                "params": {"baseline_id": first["run_id"], "candidate_id": second["run_id"]},
            }, self.db)
            self.assertTrue(through_protocol["ok"])
            self.assertIn("Pass rate", render_comparison(comparison))
            dashboard = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.db))
            dashboard_thread = threading.Thread(target=dashboard.serve_forever, daemon=True)
            dashboard_thread.start()
            try:
                base = f"http://127.0.0.1:{dashboard.server_port}/compare"
                with urllib.request.urlopen(
                    f"{base}?baseline={first['run_id']}&candidate={second['run_id']}"
                ) as response:
                    self.assertIn(b"Generation tokens/s", response.read())
                with self.assertRaises(urllib.error.HTTPError) as invalid:
                    urllib.request.urlopen(f"{base}?baseline=bad&candidate=1")
                self.assertEqual(invalid.exception.code, 400)
                invalid.exception.close()
            finally:
                dashboard.shutdown()
                dashboard.server_close()
                dashboard_thread.join(timeout=3)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_fixture_speed_is_not_labeled_model_performance(self):
        create_agent(self.db, "test-agent", "local-model", "Baseline")
        first = run_suite(self.db, "test-agent", 1, SUITE, "fixture")
        second = run_suite(self.db, "test-agent", 1, SUITE, "fixture")
        comparison = compare_runs(self.db, first["run_id"], second["run_id"])
        self.assertFalse(comparison["comparable"])
        self.assertIsNone(comparison["candidate"]["generation_tokens_per_second"])
        self.assertTrue(any("local-model" in item for item in comparison["limitations"]))

    def test_repetitions_are_bounded(self):
        self.assertEqual(len(repeat_suite(SUITE, 10)["cases"]), 10)
        with self.assertRaises(ValueError):
            repeat_suite(SUITE, 11)
        with self.assertRaises(ValueError):
            repeat_suite({"name": "many", "cases": [
                {"id": str(index), "input": "x", "expected": "x", "match": "exact"}
                for index in range(101)
            ]}, 2)

    def test_existing_database_gains_metric_columns(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY, agent_id INTEGER, version_id INTEGER, suite_name TEXT, backend TEXT, status TEXT, passed INTEGER, total INTEGER, started_at TEXT, finished_at TEXT)")
            db.execute("CREATE TABLE results (id INTEGER PRIMARY KEY, run_id INTEGER, case_id TEXT, input TEXT, expected TEXT, match_type TEXT, output TEXT, passed INTEGER, latency_ms INTEGER, error TEXT)")
        init_db(self.db)
        with closing(sqlite3.connect(self.db)) as db:
            run_columns = {row[1] for row in db.execute("PRAGMA table_info(runs)")}
            result_columns = {row[1] for row in db.execute("PRAGMA table_info(results)")}
        self.assertIn("host_arch", run_columns)
        self.assertIn("eval_duration_ns", result_columns)
        self.assertIn("runner_cpu_ms", result_columns)
        self.assertIn("runner_peak_rss_kb", result_columns)
        init_db(self.db)


if __name__ == "__main__":
    unittest.main()
