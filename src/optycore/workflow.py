"""Persisted, bounded agent workflow with a human release gate."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path

from .core import database, now
from .providers import chat, validate_endpoint


STEPS = ("planner", "writer", "reviewer", "reviser")
STEP_TOKEN_BUDGETS = (256, 512, 256, 512)
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS workflow_tasks (
        id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
        instruction TEXT NOT NULL, provider_kind TEXT NOT NULL,
        endpoint TEXT NOT NULL, model TEXT NOT NULL, api_key_env TEXT,
        status TEXT NOT NULL, step INTEGER NOT NULL DEFAULT 0,
        lease_until REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, error TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS workflow_messages (
        task_id TEXT NOT NULL REFERENCES workflow_tasks(id), step INTEGER NOT NULL,
        role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(task_id, step)
    )""",
    """CREATE TABLE IF NOT EXISTS workflow_events (
        id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES workflow_tasks(id),
        event TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS workflow_artifacts (
        task_id TEXT PRIMARY KEY REFERENCES workflow_tasks(id), content TEXT NOT NULL,
        approved_by TEXT, approved_at TEXT
    )""",
)


def init_workflow(path: Path) -> None:
    with database(path) as db:
        for statement in SCHEMA:
            db.execute(statement)


def _event(db: sqlite3.Connection, task_id: str, event: str, detail: str = "") -> None:
    db.execute("INSERT INTO workflow_events(task_id,event,detail,created_at) VALUES(?,?,?,?)",
               (task_id, event, detail, now()))


def submit(path: Path, instruction: str, *, provider_kind: str, endpoint: str, model: str,
           idempotency_key: str, api_key_env: str | None = None) -> str:
    if not isinstance(instruction, str) or not 1 <= len(instruction) <= 16_000:
        raise ValueError("Instruction must be 1–16,000 characters.")
    if not isinstance(idempotency_key, str) or not 8 <= len(idempotency_key) <= 128:
        raise ValueError("Idempotency key must be 8–128 characters.")
    if not isinstance(model, str) or not 1 <= len(model) <= 256:
        raise ValueError("Model identifier must be 1–256 characters.")
    if provider_kind == "fixture":
        if endpoint or api_key_env:
            raise ValueError("Fixture tasks cannot use an endpoint or key.")
    else:
        endpoint = validate_endpoint(endpoint, provider_kind)
        if provider_kind == "openai_compatible" and (not api_key_env or not api_key_env.startswith("OPTYCORE_")):
            raise ValueError("Remote tasks require an OPTYCORE_ API-key variable name.")
    init_workflow(path)
    task_id = str(uuid.uuid4())
    with database(path) as db:
        existing = db.execute("SELECT id,instruction,provider_kind,endpoint,model,api_key_env FROM workflow_tasks WHERE idempotency_key=?",
                              (idempotency_key,)).fetchone()
        if existing:
            if (existing["instruction"], existing["provider_kind"], existing["endpoint"], existing["model"], existing["api_key_env"]) != (instruction, provider_kind, endpoint, model, api_key_env):
                raise ValueError("Idempotency key was already used for a different task.")
            return existing["id"]
        db.execute("INSERT INTO workflow_tasks(id,idempotency_key,instruction,provider_kind,endpoint,model,api_key_env,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'queued',?,?)",
                   (task_id, idempotency_key, instruction, provider_kind, endpoint, model, api_key_env, now(), now()))
        _event(db, task_id, "queued")
    return task_id


def detail(path: Path, task_id: str, *, include_draft: bool = False) -> dict | None:
    init_workflow(path)
    with database(path) as db:
        row = db.execute("SELECT id,instruction,provider_kind,model,status,step,created_at,updated_at,error FROM workflow_tasks WHERE id=?",
                         (task_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["events"] = [dict(item) for item in db.execute(
            "SELECT id,event,detail,created_at FROM workflow_events WHERE task_id=? ORDER BY id", (task_id,))]
        data["messages"] = [dict(item) for item in db.execute(
            "SELECT step,role,content,created_at FROM workflow_messages WHERE task_id=? ORDER BY step", (task_id,))]
        artifact = db.execute("SELECT content,approved_by,approved_at FROM workflow_artifacts WHERE task_id=?", (task_id,)).fetchone()
        if artifact and (include_draft or artifact["approved_by"]):
            data["artifact"] = dict(artifact)
        return data


def list_tasks(path: Path) -> list[dict]:
    init_workflow(path)
    with database(path) as db:
        return [dict(row) for row in db.execute(
            "SELECT id,provider_kind,model,status,step,created_at,updated_at FROM workflow_tasks ORDER BY created_at DESC LIMIT 100")]


def _excerpt(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n[truncated to fit the agent context budget]"


def _messages(instruction: str, step: int, previous: list[str]) -> list[dict]:
    if step == 0:
        system = "You are a planner. Return a concise, actionable plan. Do not execute tools."
        user = instruction
    elif step == 1:
        system = "You are a writer. Produce the requested draft using the plan. Do not execute tools."
        user = f"Request:\n{instruction}\n\nPlan:\n{_excerpt(previous[0], 8000)}"
    elif step == 2:
        system = "You are a reviewer. Check the draft against the request and plan. Identify concrete errors, omissions, and corrections. Do not execute tools."
        user = (f"Request:\n{instruction}\n\nPlan:\n{_excerpt(previous[0], 4000)}"
                f"\n\nDraft:\n{_excerpt(previous[1], 10000)}")
    elif step == 3:
        system = "You are a reviser. Produce the final draft by applying the review to the draft while preserving the request. Do not execute tools."
        user = (f"Request:\n{instruction}\n\nPlan:\n{_excerpt(previous[0], 3000)}"
                f"\n\nDraft:\n{_excerpt(previous[1], 8000)}"
                f"\n\nReview:\n{_excerpt(previous[2], 3000)}")
    else:
        raise ValueError("Invalid workflow step.")
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def worker_once(path: Path) -> dict | None:
    init_workflow(path)
    with database(path) as db:
        row = db.execute("SELECT * FROM workflow_tasks WHERE status='queued' OR (status='running' AND lease_until<?) ORDER BY created_at LIMIT 1",
                         (time.time(),)).fetchone()
        if row is None:
            return None
        task = dict(row)
        # A step can be replayed after a crash. Results have a unique step key;
        # providers may nevertheless be billed twice, so no external tools run here.
        changed = db.execute("UPDATE workflow_tasks SET status='running',lease_until=?,updated_at=? WHERE id=? AND (status='queued' OR (status='running' AND lease_until<?))",
                             (time.time() + 150, now(), task["id"], time.time())).rowcount
        if changed != 1:
            return None
        previous = [item["content"] for item in db.execute(
            "SELECT content FROM workflow_messages WHERE task_id=? ORDER BY step", (task["id"],))]
    step = task["step"]
    if step not in range(len(STEPS)):
        raise ValueError("Invalid persisted workflow step.")
    try:
        if task["provider_kind"] == "fixture":
            result = (f"Fixture plan for: {task['instruction']}" if step == 0 else
                      f"Fixture draft based on: {previous[0]}" if step == 1 else
                      f"Fixture review of: {previous[1]}" if step == 2 else
                      f"Fixture revision of: {_excerpt(previous[1], 8000)} following {_excerpt(previous[2], 3000)}")
        else:
            result = chat(task["provider_kind"], task["endpoint"], task["model"],
                          _messages(task["instruction"], step, previous),
                          api_key_env=task["api_key_env"],
                          max_tokens=STEP_TOKEN_BUDGETS[step])
        if not result or len(result) > 32_000:
            raise ValueError("Agent answer is empty or too large.")
    except Exception as exc:
        with database(path) as db:
            if db.execute("UPDATE workflow_tasks SET status='failed',error=?,lease_until=0,updated_at=? WHERE id=? AND status='running' AND step=?",
                          (str(exc)[:500], now(), task["id"], step)).rowcount:
                _event(db, task["id"], "failed", type(exc).__name__)
        return {"task_id": task["id"], "status": "failed", "step": step}
    with database(path) as db:
        current = db.execute("SELECT status,step FROM workflow_tasks WHERE id=?", (task["id"],)).fetchone()
        if current["status"] != "running" or current["step"] != step:
            return {"task_id": task["id"], "status": current["status"], "step": current["step"]}
        db.execute("INSERT OR IGNORE INTO workflow_messages(task_id,step,role,content,created_at) VALUES(?,?,?,?,?)",
                   (task["id"], step, STEPS[step], result, now()))
        if step == len(STEPS) - 1:
            draft = result
            db.execute("INSERT OR IGNORE INTO workflow_artifacts(task_id,content) VALUES(?,?)", (task["id"], draft))
            status = "awaiting_approval"
            _event(db, task["id"], status)
        else:
            status = "queued"
            _event(db, task["id"], f"{STEPS[step]}_completed")
        db.execute("UPDATE workflow_tasks SET status=?,step=?,lease_until=0,updated_at=? WHERE id=?",
                   (status, step + 1, now(), task["id"]))
    return {"task_id": task["id"], "status": status, "step": step + 1}


def approve(path: Path, task_id: str, reviewer: str) -> dict:
    if not isinstance(reviewer, str) or not 1 <= len(reviewer) <= 128:
        raise ValueError("Reviewer must be 1–128 characters.")
    init_workflow(path)
    with database(path) as db:
        changed = db.execute("UPDATE workflow_tasks SET status='approved',updated_at=? WHERE id=? AND status='awaiting_approval'",
                             (now(), task_id)).rowcount
        if changed != 1:
            raise ValueError("Task is not awaiting approval.")
        db.execute("UPDATE workflow_artifacts SET approved_by=?,approved_at=? WHERE task_id=?", (reviewer, now(), task_id))
        _event(db, task_id, "approved", reviewer)
    return {"task_id": task_id, "status": "approved"}


def cancel(path: Path, task_id: str) -> dict:
    init_workflow(path)
    with database(path) as db:
        changed = db.execute("UPDATE workflow_tasks SET status='canceled',lease_until=0,updated_at=? WHERE id=? AND status IN ('queued','running','awaiting_approval')",
                             (now(), task_id)).rowcount
        if changed != 1:
            raise ValueError("Task cannot be canceled in its current state.")
        _event(db, task_id, "canceled")
    return {"task_id": task_id, "status": "canceled"}
