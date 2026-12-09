"""Local GGUF registry and conservative CPU placement recommendations."""

from __future__ import annotations

import json
from pathlib import Path

from .core import database, now
from .gguf import read_gguf
from .hardware import inventory, placement


def init_models(db_path: Path) -> None:
    with database(db_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS local_models (
            name TEXT PRIMARY KEY, path TEXT NOT NULL, manifest_json TEXT NOT NULL,
            registered_at TEXT NOT NULL
        )""")


def register(db_path: Path, name: str, file_path: Path) -> dict:
    if not isinstance(name, str) or not 1 <= len(name) <= 128 or not all(
        ch.isalnum() or ch in "._-" for ch in name
    ):
        raise ValueError("Model name needs 1–128 letters, digits, dots, underscores or dashes.")
    manifest = read_gguf(file_path)
    resolved = str(Path(file_path).resolve(strict=True))
    init_models(db_path)
    with database(db_path) as db:
        db.execute("INSERT INTO local_models(name,path,manifest_json,registered_at) VALUES(?,?,?,?)",
                   (name, resolved, json.dumps(manifest), now()))
    return {"name": name, "path": resolved, "manifest": manifest}


def list_models(db_path: Path) -> list[dict]:
    init_models(db_path)
    with database(db_path) as db:
        return [{"name": row["name"], "path": row["path"],
                 "manifest": json.loads(row["manifest_json"]), "registered_at": row["registered_at"]}
                for row in db.execute("SELECT * FROM local_models ORDER BY name")]


def recommendation(db_path: Path, name: str, *, context_tokens: int = 2048,
                   concurrent_sessions: int = 1) -> dict:
    init_models(db_path)
    with database(db_path) as db:
        row = db.execute("SELECT path,manifest_json FROM local_models WHERE name=?", (name,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown model: {name}")
    path = Path(row["path"])
    current = read_gguf(path)
    registered = json.loads(row["manifest_json"])
    if current["file_bytes"] != registered["file_bytes"] or current["architecture"] != registered["architecture"]:
        raise ValueError("Model file changed since registration; register it under a new name.")
    host = inventory(path.parent)
    plan = placement(current, host, context_tokens=context_tokens, concurrent_sessions=concurrent_sessions)
    return {"name": name, "host": host, "placement": plan, "manifest": current,
            "backend": "cpu", "backend_verified": False}
