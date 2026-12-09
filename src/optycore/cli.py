"""Command-line entry point for the Linux prototype."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .core import (
    DEFAULT_DB,
    add_version,
    create_agent,
    dashboard_data,
    init_db,
    load_suite,
    promote,
    run_detail,
    run_suite,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="optycore",
        description="Local Linux foundation for improving AI agents with human review.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get("OPTYCORE_DB", DEFAULT_DB)),
        help="SQLite database path (default: project data directory).",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="Initialise the local database.")
    commands.add_parser("status", help="Show agents, runs, and decisions as JSON.")

    create = commands.add_parser("agent-create", help="Create an agent and version 1.")
    create.add_argument("slug")
    create.add_argument("--model", required=True)
    create.add_argument("--prompt-file", type=Path, required=True)

    version = commands.add_parser("agent-version", help="Create a candidate version.")
    version.add_argument("slug")
    version.add_argument("--model", required=True)
    version.add_argument("--prompt-file", type=Path, required=True)

    evaluate = commands.add_parser("evaluate", help="Evaluate one agent version.")
    evaluate.add_argument("slug")
    evaluate.add_argument("--version", type=int, required=True)
    evaluate.add_argument("--suite", type=Path, required=True)
    evaluate.add_argument("--backend", choices=("fixture", "ollama"), required=True)
    evaluate.add_argument(
        "--endpoint",
        default="http://127.0.0.1:11435",
        help="Loopback-only Ollama origin.",
    )
    evaluate.add_argument("--repeat", type=int, default=1, help="Repeat cases 1–10 times, up to 200 cases.")

    detail = commands.add_parser("run-show", help="Show one run and its case results.")
    detail.add_argument("run_id", type=int)
    summary = commands.add_parser("run-summary", help="Summarise quality and inference speed.")
    summary.add_argument("run_id", type=int)
    compare = commands.add_parser("run-compare", help="Compare two runs on the same workload.")
    compare.add_argument("baseline_id", type=int)
    compare.add_argument("candidate_id", type=int)

    approve = commands.add_parser("promote", help="Record human approval for a passing version.")
    approve.add_argument("slug")
    approve.add_argument("--version", type=int, required=True)
    approve.add_argument("--run", type=int, required=True)
    approve.add_argument("--reviewer", required=True)
    approve.add_argument("--note", default="")

    serve = commands.add_parser("serve", help="Serve the read-only mini visual engine.")
    serve.add_argument("--port", type=int, default=8765)
    submit = commands.add_parser("queue-submit", help="Queue an evaluation for a local worker.")
    submit.add_argument("slug")
    submit.add_argument("--version", type=int, required=True)
    submit.add_argument("--suite", type=Path, required=True)
    submit.add_argument("--backend", choices=("fixture", "ollama"), required=True)
    submit.add_argument("--endpoint", default="http://127.0.0.1:11435")
    submit.add_argument("--max-attempts", type=int, default=3)
    submit.add_argument("--repeat", type=int, default=1, help="Repeat cases 1–10 times, up to 200 cases.")
    commands.add_parser("jobs", help="List recent evaluation jobs.")
    job = commands.add_parser("job-show", help="Show one evaluation job.")
    job.add_argument("job_id", type=int)
    cancel = commands.add_parser("job-cancel", help="Cancel a queued or running job.")
    cancel.add_argument("job_id", type=int)
    worker = commands.add_parser("worker", help="Run a local evaluation worker.")
    worker.add_argument("--once", action="store_true", help="Process at most one job.")
    worker.add_argument("--poll-seconds", type=float, default=2.0)
    commands.add_parser("protocol", help="Read and write newline-delimited JSON on stdio.")
    return parser


def main(argv: list[str] | None = None) -> int:
    if sys.platform != "linux":
        print("This prototype runs on Linux.", file=sys.stderr)
        return 2
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            init_db(args.db)
            print(json.dumps({"database": str(args.db), "status": "ready"}))
        elif args.command == "agent-create":
            prompt = args.prompt_file.read_text(encoding="utf-8")
            number = create_agent(args.db, args.slug, args.model, prompt)
            print(json.dumps({"agent": args.slug, "version": number}))
        elif args.command == "agent-version":
            prompt = args.prompt_file.read_text(encoding="utf-8")
            number = add_version(args.db, args.slug, args.model, prompt)
            print(json.dumps({"agent": args.slug, "version": number}))
        elif args.command == "evaluate":
            suite = load_suite(args.suite)
            result = run_suite(
                args.db,
                args.slug,
                args.version,
                suite,
                args.backend,
                args.endpoint,
                repetitions=args.repeat,
            )
            print(json.dumps(result))
            return 0 if result["status"] == "passed" else 1
        elif args.command == "run-show":
            detail = run_detail(args.db, args.run_id)
            if detail is None:
                raise ValueError(f"Unknown run: {args.run_id}")
            print(json.dumps(detail, indent=2))
        elif args.command == "run-summary":
            from .analysis import summarize_run
            print(json.dumps(summarize_run(args.db, args.run_id), indent=2))
        elif args.command == "run-compare":
            from .analysis import compare_runs
            print(json.dumps(compare_runs(args.db, args.baseline_id, args.candidate_id), indent=2))
        elif args.command == "promote":
            promote(
                args.db, args.slug, args.version, args.run,
                args.reviewer, args.note,
            )
            print(json.dumps({"agent": args.slug, "active_version": args.version}))
        elif args.command == "status":
            init_db(args.db)
            print(json.dumps(dashboard_data(args.db), indent=2))
        elif args.command == "serve":
            if not 1 <= args.port <= 65535:
                raise ValueError("Port must be between 1 and 65535.")
            init_db(args.db)
            from .web import serve_dashboard
            serve_dashboard(args.db, args.port)
        elif args.command == "queue-submit":
            from .queue import submit_job
            job_id = submit_job(
                args.db, args.slug, args.version, load_suite(args.suite),
                args.backend, args.endpoint, args.max_attempts,
                repetitions=args.repeat,
            )
            print(json.dumps({"job_id": job_id, "status": "queued"}))
        elif args.command == "jobs":
            from .queue import list_jobs
            print(json.dumps({"jobs": list_jobs(args.db)}, indent=2))
        elif args.command == "job-show":
            from .queue import job_detail
            detail = job_detail(args.db, args.job_id)
            if detail is None:
                raise ValueError(f"Unknown job: {args.job_id}")
            print(json.dumps(detail, indent=2))
        elif args.command == "job-cancel":
            from .queue import cancel_job
            print(json.dumps(cancel_job(args.db, args.job_id)))
        elif args.command == "worker":
            import time
            from .queue import worker_once
            if not 0.1 <= args.poll_seconds <= 60:
                raise ValueError("poll-seconds must be between 0.1 and 60.")
            while True:
                result = worker_once(args.db)
                if result is not None:
                    print(json.dumps(result), flush=True)
                if args.once:
                    break
                if result is None:
                    time.sleep(args.poll_seconds)
        elif args.command == "protocol":
            from .protocol import serve_stdio
            serve_stdio(args.db)
    except (ValueError, FileNotFoundError, json.JSONDecodeError, sqlite3.Error) as exc:
        print(f"optycore: {exc}", file=sys.stderr)
        return 2
    return 0
