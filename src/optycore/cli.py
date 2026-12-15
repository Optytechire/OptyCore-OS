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

DESKTOP_MARKER = Path("/usr/share/optycore/README.md")


def default_database() -> Path:
    configured = os.environ.get("OPTYCORE_DB")
    if configured:
        return Path(configured)
    if sys.platform == "linux" and DESKTOP_MARKER.is_file():
        return Path.home() / ".local" / "share" / "optycore" / "state.sqlite3"
    return DEFAULT_DB


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="optycore",
        description="Local Linux foundation for improving AI agents with human review.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=default_database(),
        help="SQLite database path (default: installed Desktop state or project data).",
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
    commands.add_parser("hardware", help="Show Linux host resources without claiming GPU support.")
    model_register = commands.add_parser("model-register", help="Register an existing local GGUF file.")
    model_register.add_argument("name")
    model_register.add_argument("file", type=Path)
    commands.add_parser("models", help="List registered GGUF model metadata.")
    model_plan = commands.add_parser("model-plan", help="Estimate CPU memory placement for a model.")
    model_plan.add_argument("name")
    model_plan.add_argument("--context", type=int, default=2048)
    model_plan.add_argument("--sessions", type=int, default=1)
    task = commands.add_parser("task-submit", help="Submit a persisted three-agent workflow.")
    task.add_argument("instruction")
    task.add_argument("--provider", choices=("fixture", "llama_cpp", "openai_compatible"), required=True)
    task.add_argument("--model", required=True)
    task.add_argument("--endpoint", default="")
    task.add_argument("--api-key-env")
    task.add_argument("--idempotency-key", required=True)
    commands.add_parser("tasks", help="List recent workflow tasks.")
    task_show = commands.add_parser("task-show", help="Show task messages, events, and draft.")
    task_show.add_argument("task_id")
    task_worker = commands.add_parser("task-worker", help="Run a workflow worker.")
    task_worker.add_argument("--once", action="store_true")
    task_worker.add_argument("--poll-seconds", type=float, default=2.0)
    task_approve = commands.add_parser("task-approve", help="Approve a completed workflow draft locally.")
    task_approve.add_argument("task_id")
    task_approve.add_argument("--reviewer", required=True)
    task_cancel = commands.add_parser("task-cancel", help="Cancel a workflow task.")
    task_cancel.add_argument("task_id")
    control = commands.add_parser("control-serve", help="Serve authenticated control API on loopback.")
    control.add_argument("--port", type=int, default=8766)
    control.add_argument("--token-env", default="OPTYCORE_OPERATOR_TOKEN")
    desktop = commands.add_parser("desktop-serve", help="Serve the local Desktop workspace.")
    desktop.add_argument("--port", type=int, default=8767)
    from .inference import DEFAULT_MODEL, LIBRARY

    inference = commands.add_parser("inference-serve", help="Start a local model with automatic acceleration or CPU fallback.")
    inference.add_argument("--backend", choices=("auto", "cpu"), default="auto")
    inference.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    inference.add_argument("--port", type=int, default=8080)
    inference.add_argument("--cpu-dir", type=Path, default=LIBRARY)
    inference.add_argument("--accelerator-dir", type=Path, help="Directory containing a compatible local llama-server build.")
    inference.add_argument("--device", help="Select a local device ID reported by llama-server --list-devices.")
    inference.add_argument("--threads", type=int, help="Override the CPU generation thread count.")
    inference.add_argument("--batch-threads", type=int, help="Override the prompt processing thread count.")
    inference.add_argument("--context", type=int, default=2048, help="Local model context length in tokens.")
    inference.add_argument("--gpu-layers", type=int, help="Offload a fixed number of layers to a device selected with --device.")
    inference.add_argument("--device-probe-timeout", type=int, default=10)
    inference.add_argument("--gpu-startup-timeout", type=int, default=15)
    inference_action = inference.add_mutually_exclusive_group()
    inference_action.add_argument("--plan", action="store_true", help="Show the selected hardware profile without loading the model.")
    inference_action.add_argument("--tune-cpu", action="store_true", help="Benchmark generation threads and save a local CPU profile.")
    inference_action.add_argument("--tune-accelerator", action="store_true",
                                  help="Benchmark the selected GPU and save settings for this model and device.")
    commands.add_parser("desktop-graph", help="Show read-only local agent activity on the desktop.")
    app_search = commands.add_parser("app-search", help="Search Ubuntu/Debian application packages.")
    app_search.add_argument("query")
    app_plan = commands.add_parser("app-plan", help="Preview an APT package installation.")
    app_plan.add_argument("package")
    app_install = commands.add_parser("app-install", help="Install a reviewed APT package as root.")
    app_install.add_argument("package")
    app_install.add_argument("--confirm", action="store_true")
    updater = commands.add_parser("update", help="Check and apply authenticated system updates.")
    updater.add_argument("action", choices=("status", "check", "apply", "menu"), nargs="?", default="status")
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
        elif args.command == "hardware":
            from .hardware import inventory
            print(json.dumps(inventory(), indent=2))
        elif args.command == "model-register":
            from .models import register
            print(json.dumps(register(args.db, args.name, args.file), indent=2))
        elif args.command == "models":
            from .models import list_models
            print(json.dumps({"models": list_models(args.db)}, indent=2))
        elif args.command == "model-plan":
            from .models import recommendation
            print(json.dumps(recommendation(args.db, args.name, context_tokens=args.context,
                                            concurrent_sessions=args.sessions), indent=2))
        elif args.command == "task-submit":
            from .workflow import submit
            task_id = submit(args.db, args.instruction, provider_kind=args.provider,
                             endpoint=args.endpoint, model=args.model,
                             api_key_env=args.api_key_env, idempotency_key=args.idempotency_key)
            print(json.dumps({"task_id": task_id, "status": "queued"}))
        elif args.command == "tasks":
            from .workflow import list_tasks
            print(json.dumps({"tasks": list_tasks(args.db)}, indent=2))
        elif args.command == "task-show":
            from .workflow import detail
            item = detail(args.db, args.task_id, include_draft=True)
            if item is None:
                raise ValueError(f"Unknown task: {args.task_id}")
            print(json.dumps(item, indent=2))
        elif args.command == "task-worker":
            import time
            from .workflow import worker_once
            if not 0.1 <= args.poll_seconds <= 60:
                raise ValueError("poll-seconds must be between 0.1 and 60.")
            while True:
                result = worker_once(args.db)
                if result:
                    print(json.dumps(result), flush=True)
                if args.once:
                    break
                if result is None:
                    time.sleep(args.poll_seconds)
        elif args.command == "task-approve":
            from .workflow import approve
            print(json.dumps(approve(args.db, args.task_id, args.reviewer)))
        elif args.command == "task-cancel":
            from .workflow import cancel
            print(json.dumps(cancel(args.db, args.task_id)))
        elif args.command == "control-serve":
            from .control import serve
            serve(args.db, args.port, args.token_env)
        elif args.command == "desktop-serve":
            from .control import serve_desktop
            serve_desktop(args.db, args.port)
        elif args.command == "inference-serve":
            from .inference import serve as serve_inference
            return serve_inference(args)
        elif args.command == "desktop-graph":
            from .desktop_graph import run
            run(args.db)
        elif args.command == "app-search":
            from .apps import search
            print(json.dumps({"applications": search(args.query)}, indent=2))
        elif args.command == "app-plan":
            from .apps import plan
            print(plan(args.package))
        elif args.command == "app-install":
            from .apps import install
            status = install(args.package, confirmed=args.confirm)
            print(json.dumps({"package": args.package, "status": "installed" if status == 0 else "failed", "exit_code": status}))
            return status
        elif args.command == "update":
            from .updates import update
            return update(args.action)
    except (KeyboardInterrupt, EOFError):
        return 130
    except (ValueError, FileNotFoundError, json.JSONDecodeError, sqlite3.Error) as exc:
        print(f"optycore: {exc}", file=sys.stderr)
        return 2
    return 0
