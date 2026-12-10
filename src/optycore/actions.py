"""Small, human-approved action queue. Model text never invokes a tool directly."""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path

if os.name == "posix":
    import pwd
else:
    import getpass

from .core import database, now


CAPABILITY = "home.mkdir"
SCHEMA = """CREATE TABLE IF NOT EXISTS desktop_actions (
    id TEXT PRIMARY KEY, agent TEXT NOT NULL, capability TEXT NOT NULL,
    arguments TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
    decided_at TEXT, decided_by TEXT, result TEXT
)"""
FOLDER = re.compile(r"[^/\\\x00-\x1f]{1,100}\Z")


def init_actions(path: Path) -> None:
    with database(path) as db:
        db.execute(SCHEMA)


def _actor() -> str:
    # This identifies the local OS account running the workspace, not a remote reviewer.
    return pwd.getpwuid(os.getuid()).pw_name if os.name == "posix" else getpass.getuser()


def _validate(arguments: dict) -> dict:
    if not isinstance(arguments, dict) or set(arguments) != {"path", "folder"}:
        raise ValueError("Folder proposals require path and folder only.")
    relative, name = arguments["path"], arguments["folder"]
    if not isinstance(relative, str) or not 1 <= len(relative) <= 500:
        raise ValueError("Invalid home-relative path.")
    if relative != "." and (relative.startswith(("/", "\\")) or
                            any(part in ("", ".", "..") for part in relative.split("/")) or
                            "\\" in relative):
        raise ValueError("Path must name a folder inside home.")
    if not isinstance(name, str) or not FOLDER.fullmatch(name) or name in (".", ".."):
        raise ValueError("Invalid folder name.")
    return {"path": relative, "folder": name}


def propose(path: Path, agent: str, capability: str, arguments: dict) -> dict:
    if capability != CAPABILITY:
        raise ValueError("Unknown action capability.")
    arguments = _validate(arguments)
    from .desktop import init_desktop

    init_desktop(path)
    init_actions(path)
    with database(path) as db:
        if agent == "opty":
            allowed = True
        else:
            row = db.execute("SELECT capabilities FROM desktop_agents WHERE slug=?", (agent,)).fetchone()
            allowed = row is not None and capability in json.loads(row["capabilities"])
        if not allowed:
            raise ValueError("This agent is not allowed to propose home-folder actions.")
        action_id = str(uuid.uuid4())
        db.execute("INSERT INTO desktop_actions(id,agent,capability,arguments,status,created_at) "
                   "VALUES(?,?,?,?,'pending',?)",
                   (action_id, agent, capability, json.dumps(arguments, sort_keys=True), now()))
    return {"id": action_id, "agent": agent, "capability": capability,
            "arguments": arguments, "status": "pending"}


def list_actions(path: Path) -> list[dict]:
    init_actions(path)
    with database(path) as db:
        rows = db.execute("SELECT id,agent,capability,arguments,status,created_at,decided_at,decided_by,result "
                          "FROM desktop_actions ORDER BY created_at DESC,id DESC LIMIT 100").fetchall()
    return [{**dict(row), "arguments": json.loads(row["arguments"])} for row in rows]


def decide(path: Path, action_id: str, approve: bool, *, home: Path | None = None,
           actor: str | None = None) -> dict:
    if not isinstance(action_id, str) or not re.fullmatch(r"[a-f0-9-]{36}", action_id):
        raise ValueError("Invalid action ID.")
    actor = _actor() if actor is None else actor
    if not isinstance(actor, str) or not 1 <= len(actor) <= 128:
        raise ValueError("Invalid local account.")
    init_actions(path)
    with database(path) as db:
        status = "executing" if approve else "rejected"
        claim = db.execute("UPDATE desktop_actions SET status=?,decided_at=?,decided_by=? "
                           "WHERE id=? AND status='pending'", (status, now(), actor, action_id))
        if claim.rowcount != 1:
            raise ValueError("Action is not pending.")
        row = db.execute("SELECT capability,arguments FROM desktop_actions WHERE id=?",
                         (action_id,)).fetchone()
    if not approve:
        return {"id": action_id, "status": "rejected", "decided_by": actor}
    try:
        if row["capability"] != CAPABILITY:
            raise ValueError("Unknown action capability.")
        arguments = _validate(json.loads(row["arguments"]))
        from .desktop import make_folder

        result = make_folder(Path.home() if home is None else home,
                             arguments["path"], arguments["folder"])
        status = "completed"
    except (OSError, ValueError) as exc:
        status = "failed"
        result = {"error": str(exc)[:300]}
    with database(path) as db:
        db.execute("UPDATE desktop_actions SET status=?,result=? WHERE id=? AND status='executing'",
                   (status, json.dumps(result), action_id))
    return {"id": action_id, "status": status, "result": result, "decided_by": actor}
