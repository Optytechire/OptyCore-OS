import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from optycore.core import create_agent, database, run_detail
from optycore.queue import (
    cancel_job, claim_job, job_detail, submit_job, worker_once,
)


SUITE = {
    "name": "worker smoke",
    "cases": [{"id": "one", "input": "hello", "expected": "hello", "match": "exact"}],
}


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "optycore.sqlite3"
        create_agent(self.db, "test-agent", "local-model", "Be concise.")

    def tearDown(self):
        self.temp.cleanup()

    def test_worker_records_a_durable_run(self):
        job_id = submit_job(self.db, "test-agent", 1, SUITE, "fixture")
        self.assertEqual(job_detail(self.db, job_id)["status"], "queued")
        result = worker_once(self.db, "worker-a", lease_seconds=30)
        self.assertEqual(result["job_id"], job_id)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(job_detail(self.db, job_id)["status"], "passed")
        self.assertEqual(run_detail(self.db, result["run_id"])["results"][0]["output"], "hello")
        self.assertIsNone(worker_once(self.db, "worker-a", lease_seconds=30))

    def test_two_workers_cannot_claim_the_same_job(self):
        job_id = submit_job(self.db, "test-agent", 1, SUITE, "fixture")
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(lambda name: claim_job(self.db, name, 30), ("one", "two")))
        self.assertEqual([claim["id"] for claim in claims if claim], [job_id])

    def test_expired_lease_is_reclaimed_and_bounded(self):
        job_id = submit_job(self.db, "test-agent", 1, SUITE, "fixture", max_attempts=2)
        first = claim_job(self.db, "worker-a", 30)
        with database(self.db) as db:
            db.execute("UPDATE jobs SET lease_until = 0 WHERE id = ?", (job_id,))
        second = claim_job(self.db, "worker-b", 30)
        self.assertEqual(second["id"], job_id)
        self.assertNotEqual(first["lease_token"], second["lease_token"])
        self.assertEqual(second["attempts"], 2)
        with database(self.db) as db:
            db.execute("UPDATE jobs SET lease_until = 0 WHERE id = ?", (job_id,))
        self.assertIsNone(claim_job(self.db, "worker-c", 30))
        self.assertEqual(job_detail(self.db, job_id)["status"], "failed")

    def test_cancellation_prevents_execution(self):
        job_id = submit_job(self.db, "test-agent", 1, SUITE, "fixture")
        self.assertEqual(cancel_job(self.db, job_id)["status"], "cancelled")
        self.assertIsNone(worker_once(self.db, "worker-a", 30))
        self.assertIsNone(job_detail(self.db, job_id)["run_id"])

    def test_running_cancellation_stops_reclaim(self):
        job_id = submit_job(self.db, "test-agent", 1, SUITE, "fixture")
        claim_job(self.db, "worker-a", 30)
        self.assertEqual(cancel_job(self.db, job_id)["status"], "cancellation_requested")
        with database(self.db) as db:
            db.execute("UPDATE jobs SET lease_until = 0 WHERE id = ?", (job_id,))
        self.assertIsNone(claim_job(self.db, "worker-b", 30))
        self.assertEqual(job_detail(self.db, job_id)["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
