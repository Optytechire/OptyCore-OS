"""Exercise the packaged launcher and local queue on Linux."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "dist" / "optycore-os-0.0.7.pyz"


def command(database: Path, *args: str, input_text: str | None = None) -> dict:
    result = subprocess.run(
        [sys.executable, str(LAUNCHER), "--db", str(database), *args],
        cwd=ROOT, input=input_text, text=True, capture_output=True,
    )
    if result.returncode:
        print(result.stderr, file=sys.stderr, end="")
        result.check_returncode()
    return json.loads(result.stdout)


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("The VM smoke test runs on Linux.")
    if not LAUNCHER.is_file():
        raise SystemExit("Build the launcher before running the VM smoke test.")
    with tempfile.TemporaryDirectory(prefix="optycore-v002-") as temporary:
        database = Path(temporary) / "state.sqlite3"
        command(database, "init")
        created = command(
            database, "agent-create", "smoke-agent", "--model", "fixture-model",
            "--prompt-file", str(ROOT / "examples" / "agent-prompt.txt"),
        )
        if created != {"agent": "smoke-agent", "version": 1}:
            raise SystemExit("Agent creation failed.")
        suite = str(ROOT / "examples" / "fixture-suite.json")
        evaluated = command(
            database, "evaluate", "smoke-agent", "--version", "1",
            "--suite", suite, "--backend", "fixture", "--repeat", "2",
        )
        if evaluated["status"] != "passed" or evaluated["total"] != 4:
            raise SystemExit("Packaged evaluation failed.")
        summary = command(database, "run-summary", str(evaluated["run_id"]))
        if summary["host_arch"] is None or summary["runner_peak_rss_kb"] is None:
            raise SystemExit("Run measurements were not recorded.")
        queued = command(
            database, "queue-submit", "smoke-agent", "--version", "1",
            "--suite", suite, "--backend", "fixture",
        )
        processed = command(database, "worker", "--once")
        if processed.get("job_id") != queued["job_id"]:
            raise SystemExit("The worker did not process the queued job.")
        jobs = command(database, "jobs")["jobs"]
        if not jobs or jobs[0]["status"] != "passed":
            raise SystemExit("The queued result was not durable.")
        hello = command(database, "protocol", input_text='{"id":"smoke","method":"hello"}\n')
        if not hello["ok"] or hello["result"]["protocol"] != "optycore.ndjson.v1":
            raise SystemExit("The agent protocol did not respond.")
        task = command(database, "task-submit", "Write a test report", "--provider", "fixture",
                       "--model", "fixture", "--idempotency-key", "packaged-smoke-001")
        for _ in range(4):
            command(database, "task-worker", "--once")
        before = command(database, "task-show", task["task_id"])
        if before["status"] != "awaiting_approval" or len(before["messages"]) != 4:
            raise SystemExit("Packaged workflow did not reach human review.")
        command(database, "task-approve", task["task_id"], "--reviewer", "smoke-human")
        after = command(database, "task-show", task["task_id"])
        if after["status"] != "approved" or after["artifact"]["approved_by"] != "smoke-human":
            raise SystemExit("Packaged approval failed.")
    print("Packaged launcher smoke test passed: evaluation, metrics, queue, protocol, workflow, approval.")


if __name__ == "__main__":
    main()
