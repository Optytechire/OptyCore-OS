"""Small machine-readable stdio protocol for local agent hosts."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from .core import (
    add_version,
    dashboard_data,
    init_db,
    run_detail,
    run_suite,
    validate_suite,
)


PROTOCOL_VERSION = "optycore.ndjson.v1"
MAX_LINE = 1_000_000
METHODS = {
    "hello": {
        "description": "Describe methods and safety boundaries.",
        "parameters": {"type": "object", "properties": {}},
        "effect": "read",
    },
    "agents.list": {
        "description": "List registered agents and active versions.",
        "parameters": {"type": "object", "properties": {}},
        "effect": "read",
    },
    "runs.list": {
        "description": "List recent evaluation runs.",
        "parameters": {"type": "object", "properties": {}},
        "effect": "read",
    },
    "runs.get": {
        "description": "Read one run and its case results.",
        "parameters": {
            "type": "object",
            "properties": {"run_id": {"type": "integer", "minimum": 1}},
            "required": ["run_id"],
        },
        "effect": "read",
    },
    "versions.propose": {
        "description": "Store a candidate prompt version without activating it.",
        "parameters": {
            "type": "object",
            "properties": {
                "agent": {"type": "string"},
                "model": {"type": "string"},
                "prompt": {"type": "string"},
            },
            "required": ["agent", "model", "prompt"],
        },
        "effect": "candidate_write",
    },
    "evaluate": {
        "description": "Run a suite against a candidate version.",
        "parameters": {
            "type": "object",
            "properties": {
                "agent": {"type": "string"},
                "version": {"type": "integer", "minimum": 1},
                "backend": {"type": "string", "enum": ["fixture", "ollama"]},
                "suite": {"type": "object"},
                "endpoint": {"type": "string"},
                "repetitions": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["agent", "version", "backend", "suite"],
        },
        "effect": "evaluation_write",
    },
    "jobs.submit": {
        "description": "Queue an evaluation for a local worker without activating the version.",
        "parameters": {
            "type": "object",
            "properties": {
                "agent": {"type": "string"},
                "version": {"type": "integer", "minimum": 1},
                "backend": {"type": "string", "enum": ["fixture", "ollama"]},
                "suite": {"type": "object"},
                "endpoint": {"type": "string"},
                "repetitions": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["agent", "version", "backend", "suite"],
        },
        "effect": "evaluation_write",
    },
    "jobs.list": {
        "description": "List recent queued and completed evaluations.",
        "parameters": {"type": "object", "properties": {}},
        "effect": "read",
    },
    "jobs.get": {
        "description": "Read one evaluation job status.",
        "parameters": {
            "type": "object",
            "properties": {"job_id": {"type": "integer", "minimum": 1}},
            "required": ["job_id"],
        },
        "effect": "read",
    },
    "runs.summary": {
        "description": "Read quality and inference speed for one run.",
        "parameters": {
            "type": "object",
            "properties": {"run_id": {"type": "integer", "minimum": 1}},
            "required": ["run_id"],
        },
        "effect": "read",
    },
    "runs.compare": {
        "description": "Compare two runs on the same workload without auto-promotion.",
        "parameters": {
            "type": "object",
            "properties": {
                "baseline_id": {"type": "integer", "minimum": 1},
                "candidate_id": {"type": "integer", "minimum": 1},
            },
            "required": ["baseline_id", "candidate_id"],
        },
        "effect": "read",
    },
}


def dispatch(request: object, db_path: Path) -> dict:
    if not isinstance(request, dict):
        return {"id": None, "ok": False, "error": {"code": "invalid_request", "message": "Request must be an object."}}
    request_id = request.get("id")
    if isinstance(request_id, bool) or not isinstance(request_id, (str, int)) or len(str(request_id)) > 100:
        return {"id": None, "ok": False, "error": {"code": "invalid_request", "message": "Request id must be a short string or integer."}}
    method = request.get("method")
    params = request.get("params", {})
    if not isinstance(params, dict):
        return {"id": request_id, "ok": False, "error": {"code": "invalid_params", "message": "Params must be an object."}}
    try:
        if method in METHODS and method != "hello":
            init_db(db_path)
        if method == "hello":
            result = {
                "protocol": PROTOCOL_VERSION,
                "methods": METHODS,
                "promotion": "human CLI only",
                "model_endpoint": "HTTP loopback only",
                "network_telemetry": False,
            }
        elif method == "agents.list":
            result = {"agents": dashboard_data(db_path)["agents"]}
        elif method == "runs.list":
            result = {"runs": dashboard_data(db_path)["runs"]}
        elif method == "runs.get":
            run_id = params.get("run_id")
            if not isinstance(run_id, int) or run_id < 1:
                raise ValueError("run_id must be a positive integer.")
            result = run_detail(db_path, run_id)
            if result is None:
                raise ValueError("Run not found.")
        elif method == "versions.propose":
            agent = params.get("agent")
            model = params.get("model")
            prompt = params.get("prompt")
            if not all(isinstance(value, str) for value in (agent, model, prompt)):
                raise ValueError("agent, model, and prompt must be strings.")
            number = add_version(db_path, agent, model, prompt)
            result = {"agent": agent, "version": number, "active": False}
        elif method == "evaluate":
            agent = params.get("agent")
            version = params.get("version")
            backend = params.get("backend")
            if not isinstance(agent, str) or not isinstance(version, int):
                raise ValueError("agent must be a string and version an integer.")
            if backend not in {"fixture", "ollama"}:
                raise ValueError("backend must be fixture or ollama.")
            suite = validate_suite(params.get("suite"))
            endpoint = params.get("endpoint", "http://127.0.0.1:11435")
            if not isinstance(endpoint, str):
                raise ValueError("endpoint must be a string.")
            result = run_suite(
                db_path, agent, version, suite, backend, endpoint,
                repetitions=params.get("repetitions", 1),
            )
        elif method == "jobs.submit":
            from .queue import submit_job
            agent = params.get("agent")
            version = params.get("version")
            backend = params.get("backend")
            endpoint = params.get("endpoint", "http://127.0.0.1:11435")
            if not isinstance(agent, str) or isinstance(version, bool) or not isinstance(version, int):
                raise ValueError("agent must be a string and version an integer.")
            if not isinstance(endpoint, str):
                raise ValueError("endpoint must be a string.")
            suite = validate_suite(params.get("suite"))
            job_id = submit_job(
                db_path, agent, version, suite, backend, endpoint,
                repetitions=params.get("repetitions", 1),
            )
            result = {"job_id": job_id, "status": "queued"}
        elif method == "jobs.list":
            from .queue import list_jobs
            result = {"jobs": list_jobs(db_path)}
        elif method == "jobs.get":
            from .queue import job_detail
            job_id = params.get("job_id")
            if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
                raise ValueError("job_id must be a positive integer.")
            result = job_detail(db_path, job_id)
            if result is None:
                raise ValueError("Job not found.")
        elif method == "runs.summary":
            from .analysis import summarize_run
            run_id = params.get("run_id")
            if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1:
                raise ValueError("run_id must be a positive integer.")
            result = summarize_run(db_path, run_id)
        elif method == "runs.compare":
            from .analysis import compare_runs
            baseline_id = params.get("baseline_id")
            candidate_id = params.get("candidate_id")
            if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in (baseline_id, candidate_id)):
                raise ValueError("Both run IDs must be positive integers.")
            result = compare_runs(db_path, baseline_id, candidate_id)
        else:
            return {"id": request_id, "ok": False, "error": {"code": "unknown_method", "message": "Method is unavailable."}}
        return {"id": request_id, "ok": True, "result": result}
    except (ValueError, KeyError) as exc:
        return {"id": request_id, "ok": False, "error": {"code": "invalid_request", "message": str(exc)}}
    except sqlite3.Error:
        return {"id": request_id, "ok": False, "error": {"code": "storage_error", "message": "Local storage is unavailable."}}


def serve_stdio(db_path: Path, input_stream=None, output_stream=None) -> None:
    input_stream = input_stream or sys.stdin
    output_stream = output_stream or sys.stdout
    for line in input_stream:
        if len(line) > MAX_LINE:
            response = {"id": None, "ok": False, "error": {"code": "too_large", "message": "Request exceeds 1 MB."}}
        else:
            try:
                response = dispatch(json.loads(line), db_path)
            except json.JSONDecodeError:
                response = {"id": None, "ok": False, "error": {"code": "invalid_json", "message": "One JSON object is required per line."}}
        output_stream.write(json.dumps(response, separators=(",", ":"), ensure_ascii=False) + "\n")
        output_stream.flush()
