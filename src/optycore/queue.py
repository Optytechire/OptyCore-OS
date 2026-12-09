"""Durable, local evaluation jobs with lease-based worker recovery."""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path

from .core import database, init_db, now, repeat_suite, run_suite, validate_local_endpoint


JOB_SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    version_id INTEGER NOT NULL REFERENCES versions(id),
    suite_json TEXT NOT NULL,
    backend TEXT NOT NULL CHECK (backend IN ('fixture', 'ollama')),
    endpoint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'passed', 'failed', 'cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL,
    lease_owner TEXT,
    lease_token TEXT,
    lease_until REAL,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER REFERENCES runs(id),
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)"""


def init_queue(path: Path) -> None:
    init_db(path)
    with database(path) as db:
        db.execute(JOB_SCHEMA)
        db.execute("CREATE INDEX IF NOT EXISTS jobs_claim_idx ON jobs(status, lease_until, id)")


def submit_job(
    path: Path,
    slug: str,
    version_number: int,
    suite: dict,
    backend: str,
    endpoint: str = "http://127.0.0.1:11435",
    max_attempts: int = 3,
    repetitions: int = 1,
) -> int:
    suite = repeat_suite(suite, repetitions)
    if backend not in {"fixture", "ollama"}:
        raise ValueError("Backend must be fixture or ollama.")
    if backend == "ollama":
        validate_local_endpoint(endpoint)
    if isinstance(max_attempts, bool) or not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts must be between 1 and 5.")
    init_queue(path)
    with database(path) as db:
        version = db.execute(
            "SELECT a.id AS agent_id, v.id AS version_id FROM agents a "
            "JOIN versions v ON v.agent_id = a.id "
            "WHERE a.slug = ? AND v.number = ?",
            (slug, version_number),
        ).fetchone()
        if version is None:
            raise ValueError(f"Unknown agent version: {slug} v{version_number}")
        cursor = db.execute(
            "INSERT INTO jobs(agent_id, version_id, suite_json, backend, endpoint, "
            "max_attempts, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                version["agent_id"], version["version_id"],
                json.dumps(suite, separators=(",", ":"), ensure_ascii=False),
                backend, endpoint, max_attempts, now(), now(),
            ),
        )
        return cursor.lastrowid


def job_detail(path: Path, job_id: int) -> dict | None:
    init_queue(path)
    with database(path) as db:
        row = db.execute(
            "SELECT j.id, a.slug AS agent, v.number AS version, j.backend, "
            "j.status, j.attempts, j.max_attempts, j.lease_owner, "
            "j.lease_until, j.cancel_requested, j.run_id, j.last_error, "
            "j.created_at, j.updated_at FROM jobs j "
            "JOIN agents a ON a.id = j.agent_id "
            "JOIN versions v ON v.id = j.version_id WHERE j.id = ?",
            (job_id,),
        ).fetchone()
        return dict(row) if row is not None else None


def list_jobs(path: Path, limit: int = 50) -> list[dict]:
    init_queue(path)
    with database(path) as db:
        return [dict(row) for row in db.execute(
            "SELECT j.id, a.slug AS agent, v.number AS version, j.status, "
            "j.attempts, j.max_attempts, j.run_id, j.created_at "
            "FROM jobs j JOIN agents a ON a.id = j.agent_id "
            "JOIN versions v ON v.id = j.version_id ORDER BY j.id DESC LIMIT ?",
            (min(max(limit, 1), 200),),
        )]


def cancel_job(path: Path, job_id: int) -> dict:
    init_queue(path)
    with database(path) as db:
        row = db.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown job: {job_id}")
        if row["status"] == "queued":
            db.execute(
                "UPDATE jobs SET status = 'cancelled', cancel_requested = 1, "
                "updated_at = ? WHERE id = ?", (now(), job_id),
            )
            status = "cancelled"
        elif row["status"] == "running":
            db.execute(
                "UPDATE jobs SET cancel_requested = 1, updated_at = ? "
                "WHERE id = ?", (now(), job_id),
            )
            status = "cancellation_requested"
        else:
            status = row["status"]
    return {"job_id": job_id, "status": status}


def claim_job(path: Path, owner: str, lease_seconds: int = 120) -> dict | None:
    if not owner.strip() or len(owner) > 160:
        raise ValueError("A short worker identity is required.")
    if not 30 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds must be between 30 and 3600.")
    init_queue(path)
    current = time.time()
    token = uuid.uuid4().hex
    with database(path) as db:
        db.execute(
            "UPDATE jobs SET status = 'cancelled', lease_owner = NULL, "
            "lease_token = NULL, lease_until = NULL, updated_at = ? "
            "WHERE status = 'running' AND lease_until <= ? AND cancel_requested = 1",
            (now(), current),
        )
        db.execute(
            "UPDATE jobs SET status = 'failed', lease_owner = NULL, "
            "lease_token = NULL, lease_until = NULL, "
            "last_error = 'Worker lease expired after maximum attempts.', updated_at = ? "
            "WHERE status = 'running' AND lease_until <= ? "
            "AND attempts >= max_attempts", (now(), current),
        )
        row = db.execute(
            "UPDATE jobs SET status = 'running', attempts = attempts + 1, "
            "lease_owner = ?, lease_token = ?, lease_until = ?, updated_at = ? "
            "WHERE id = (SELECT id FROM jobs WHERE "
            "(status = 'queued' OR (status = 'running' AND lease_until <= ?)) "
            "AND attempts < max_attempts AND cancel_requested = 0 "
            "ORDER BY id LIMIT 1) RETURNING *",
            (owner, token, current + lease_seconds, now(), current),
        ).fetchone()
        return dict(row) if row is not None else None


def _renew(path: Path, job_id: int, token: str, lease_seconds: int) -> bool:
    with database(path) as db:
        cursor = db.execute(
            "UPDATE jobs SET lease_until = ? WHERE id = ? AND lease_token = ? "
            "AND status = 'running'",
            (time.time() + lease_seconds, job_id, token),
        )
        return cursor.rowcount == 1


def _cancel_requested(path: Path, job_id: int, token: str) -> bool:
    with database(path) as db:
        row = db.execute(
            "SELECT cancel_requested, lease_token FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return row is None or row["lease_token"] != token or bool(row["cancel_requested"])


def _finish(path: Path, job: dict, status: str, run_id: int | None, error: str | None) -> bool:
    with database(path) as db:
        cursor = db.execute(
            "UPDATE jobs SET status = CASE WHEN cancel_requested = 1 "
            "THEN 'cancelled' ELSE ? END, run_id = ?, last_error = ?, "
            "lease_owner = NULL, lease_token = NULL, lease_until = NULL, "
            "updated_at = ? WHERE id = ? AND lease_token = ? AND status = 'running'",
            (status, run_id, error, now(), job["id"], job["lease_token"]),
        )
        return cursor.rowcount == 1


def worker_once(path: Path, owner: str | None = None, lease_seconds: int = 120) -> dict | None:
    owner = owner or f"{socket.gethostname()}:{os.getpid()}"
    job = claim_job(path, owner, lease_seconds)
    if job is None:
        return None
    stop = threading.Event()
    lease_lost = threading.Event()

    def heartbeat() -> None:
        while not stop.wait(lease_seconds / 3):
            try:
                if not _renew(path, job["id"], job["lease_token"], lease_seconds):
                    lease_lost.set()
                    return
            except Exception:
                lease_lost.set()
                return

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        with database(path) as db:
            version = db.execute(
                "SELECT a.slug, v.number FROM versions v "
                "JOIN agents a ON a.id = v.agent_id WHERE v.id = ?",
                (job["version_id"],),
            ).fetchone()
        result = run_suite(
            path, version["slug"], version["number"],
            json.loads(job["suite_json"]), job["backend"], job["endpoint"],
            cancel_check=lambda: lease_lost.is_set() or _cancel_requested(
                path, job["id"], job["lease_token"]
            ),
        )
        if not _finish(path, job, result["status"], result["run_id"], None):
            raise RuntimeError("Worker lease was lost before recording completion.")
        return {"job_id": job["id"], **result, "status": job_detail(path, job["id"])["status"]}
    except Exception as exc:
        with database(path) as db:
            db.execute(
                "UPDATE jobs SET status = CASE WHEN attempts >= max_attempts "
                "THEN 'failed' ELSE 'queued' END, "
                "last_error = ?, lease_owner = NULL, lease_token = NULL, "
                "lease_until = NULL, updated_at = ? "
                "WHERE id = ? AND lease_token = ? AND status = 'running'",
                (f"{type(exc).__name__}: {exc}"[:1000], now(), job["id"], job["lease_token"]),
            )
        raise
    finally:
        stop.set()
        thread.join(timeout=2)
