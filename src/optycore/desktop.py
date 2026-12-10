"""Per-user Desktop actions. Nothing here executes arbitrary agent tools."""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path

from .core import database, now
from .providers import chat, validate_endpoint
from .workflow import list_tasks, submit


SLUG = re.compile(r"[a-z][a-z0-9-]{1,39}\Z")
FOLDER = re.compile(r"[^/\\\x00-\x1f]{1,100}\Z")
BUILTIN = {
    "slug": "opty",
    "name": "Opty",
    "provider_kind": "built_in",
    "model": "Qwen2.5 0.5B Q4_K_M",
    "description": "Built-in offline chat and guided actions. Privileged actions still need human approval.",
    "capabilities": ["home.mkdir"],
}


def init_desktop(path: Path) -> None:
    with database(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS desktop_agents (
            slug TEXT PRIMARY KEY, name TEXT NOT NULL, provider_kind TEXT NOT NULL,
            endpoint TEXT NOT NULL, model TEXT NOT NULL, prompt TEXT NOT NULL,
            api_key_env TEXT, created_at TEXT NOT NULL,
            capabilities TEXT NOT NULL DEFAULT '[]')""")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(desktop_agents)")}
        if "capabilities" not in columns:
            db.execute("ALTER TABLE desktop_agents ADD COLUMN capabilities TEXT NOT NULL DEFAULT '[]'")
        db.execute("""CREATE TABLE IF NOT EXISTS desktop_chat (
            id INTEGER PRIMARY KEY, agent TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL, created_at TEXT NOT NULL)""")


def agents(path: Path) -> list[dict]:
    init_desktop(path)
    with database(path) as db:
        custom = [dict(row) for row in db.execute(
            "SELECT slug,name,provider_kind,model,created_at,capabilities FROM desktop_agents ORDER BY name")]
    for item in custom:
        item["capabilities"] = json.loads(item["capabilities"])
    return [BUILTIN, *custom]


def add_agent(path: Path, data: dict) -> dict:
    slug, name, model, prompt = (data.get(key) for key in ("slug", "name", "model", "prompt"))
    kind, endpoint, key_env = data.get("provider_kind"), data.get("endpoint", ""), data.get("api_key_env")
    capabilities = data.get("capabilities", [])
    if not isinstance(capabilities, list) or any(item != "home.mkdir" for item in capabilities) or len(capabilities) > 1:
        raise ValueError("Only the home.mkdir proposal capability is available.")
    if not isinstance(slug, str) or not SLUG.fullmatch(slug) or slug == "opty":
        raise ValueError("Agent ID must be 2–40 lowercase letters, digits or hyphens.")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Agent name must be 1–80 characters.")
    if not isinstance(model, str) or not 1 <= len(model.strip()) <= 256:
        raise ValueError("A model identifier is required.")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 8_000:
        raise ValueError("Agent instructions must be 1–8,000 characters.")
    if kind not in ("llama_cpp", "openai_compatible"):
        raise ValueError("Choose a local llama.cpp or HTTPS OpenAI-compatible provider.")
    endpoint = validate_endpoint(endpoint, kind)
    if kind == "openai_compatible" and (not isinstance(key_env, str) or
                                         not re.fullmatch(r"OPTYCORE_[A-Z0-9_]{1,100}", key_env)):
        raise ValueError("Remote keys must be referenced by an OPTYCORE_ environment variable.")
    if kind == "llama_cpp" and key_env:
        raise ValueError("Local agents cannot use a remote key variable.")
    init_desktop(path)
    with database(path) as db:
        db.execute("INSERT INTO desktop_agents(slug,name,provider_kind,endpoint,model,prompt,api_key_env,created_at,capabilities) VALUES(?,?,?,?,?,?,?,?,?)",
                   (slug, name.strip(), kind, endpoint, model.strip(), prompt.strip(), key_env,
                    now(), json.dumps(capabilities)))
    return {"slug": slug, "name": name.strip(), "provider_kind": kind,
            "model": model.strip(), "capabilities": capabilities}


def history(path: Path) -> list[dict]:
    init_desktop(path)
    with database(path) as db:
        return [dict(row) for row in db.execute(
            "SELECT id,agent,role,content,created_at FROM desktop_chat ORDER BY id DESC LIMIT 100")][::-1]


def _reply(path: Path, text: str, agent: str) -> str:
    command = text.strip()
    low = command.lower()
    if agent == "opty":
        if low in ("help", "/help"):
            return ("I can list tasks, show files, create a folder, search apps and prepare an install plan. "
                    "Try: /tasks, /files, /mkdir Projects, /suggest mkdir Projects, /app search editor, /app plan gimp, "
                    "or /task Draft a project update. The Desktop image also includes an offline chat model.")
        if low in ("/tasks", "tasks"):
            tasks = list_tasks(path)
            return "No tasks yet." if not tasks else "Recent tasks: " + "; ".join(
                f"{item['id'][:8]} {item['status']}" for item in tasks[:8])
        if low in ("/files", "files", "dir", "ls"):
            items = list_folder(Path.home(), "")
            return "Home folders: " + (", ".join(item["name"] for item in items["items"][:20]) or "empty")
        if low.startswith("/suggest mkdir "):
            return json.dumps({"message": "I propose creating a home folder for your review.",
                               "tool": {"name": "home.mkdir", "path": ".",
                                        "folder": command[len("/suggest mkdir "):].strip()}})
        folder_name = next((command[len(prefix):].strip() for prefix in
                            ("/mkdir ", "mkdir ", "md ", "create folder ", "criar pasta ")
                            if low.startswith(prefix)), None)
        if folder_name:
            item = make_folder(Path.home(), "", folder_name)
            return f"Created folder {item['name']} in your home directory."
        if low.startswith(("/app search ", "winget search ")):
            from .apps import search
            items = search(command.split(" ", 2)[2].strip())
            return "No matching packages." if not items else "Packages: " + "; ".join(
                f"{item['name']} — {item['description']}" for item in items[:8])
        if low.startswith(("/app plan ", "winget show ")):
            from .apps import plan
            return plan(command.split(" ", 2)[2].strip())[:6_000]
        if low.startswith("/task "):
            task_id = submit(path, command[6:].strip(), provider_kind="llama_cpp",
                             endpoint="http://127.0.0.1:8080", model="opty-core-default",
                             idempotency_key=str(uuid.uuid4()))
            return f"Started supervised task {task_id[:8]}. Follow it in Live tasks; review the draft before approval."
        try:
            return chat("llama_cpp", "http://127.0.0.1:8080", "opty-core-default",
                        [{"role": "system", "content":
                          "You are Opty, a concise offline assistant. You cannot run tools or make system changes. "
                          "To propose a home folder, reply with only JSON: "
                          "{\"message\":\"explanation\",\"tool\":{\"name\":\"home.mkdir\",\"path\":\".\",\"folder\":\"Name\"}}. "
                          "It will require human approval. For other actions tell the user to use /help. "
                          "Never claim to have changed files or installed software."},
                         {"role": "user", "content": command}])
        except ValueError:
            return "The local model is starting or unavailable. Type /help for actions that work without it."
    init_desktop(path)
    with database(path) as db:
        row = db.execute("SELECT * FROM desktop_agents WHERE slug=?", (agent,)).fetchone()
    if row is None:
        raise ValueError("Unknown agent.")
    tool_instruction = (" You may propose a home folder by replying with only JSON: "
                        "{\"message\":\"explanation\",\"tool\":{\"name\":\"home.mkdir\",\"path\":\".\",\"folder\":\"Name\"}}. "
                        "The action requires human approval; do not claim it happened.") if "home.mkdir" in json.loads(row["capabilities"]) else " You have no tools."
    return chat(row["provider_kind"], row["endpoint"], row["model"],
                [{"role": "system", "content": row["prompt"] + tool_instruction},
                 {"role": "user", "content": command}], api_key_env=row["api_key_env"])


def send_message(path: Path, text: str, agent: str = "opty") -> dict:
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 8_000:
        raise ValueError("Message must be 1–8,000 characters.")
    if not isinstance(agent, str) or not SLUG.fullmatch(agent):
        raise ValueError("Invalid agent ID.")
    answer = _reply(path, text, agent)
    try:
        proposal = json.loads(answer)
    except (ValueError, TypeError):
        proposal = None
    if isinstance(proposal, dict) and set(proposal) == {"message", "tool"} and isinstance(proposal["tool"], dict):
        tool = proposal["tool"]
        if set(tool) == {"name", "path", "folder"} and tool["name"] == "home.mkdir" and isinstance(proposal["message"], str) and len(proposal["message"]) <= 1000:
            from .actions import propose

            try:
                action = propose(path, agent, tool["name"],
                                 {"path": tool["path"], "folder": tool["folder"]})
                answer = f"{proposal['message']} Proposal {action['id'][:8]} is pending your approval in Live tasks. No folder has been created."
            except ValueError as exc:
                answer = f"Action proposal denied: {exc} No folder has been created."
    init_desktop(path)
    with database(path) as db:
        db.execute("INSERT INTO desktop_chat(agent,role,content,created_at) VALUES(?,?,?,?)",
                   (agent, "user", text.strip(), now()))
        db.execute("INSERT INTO desktop_chat(agent,role,content,created_at) VALUES(?,?,?,?)",
                   (agent, "assistant", answer, now()))
    return {"agent": agent, "reply": answer}


def _folder(home: Path, relative: str) -> Path:
    if not isinstance(relative, str) or len(relative) > 500 or relative.startswith(("/", "\\")):
        raise ValueError("Choose a folder inside your home directory.")
    root = home.resolve(strict=True)
    target = (root / relative).resolve(strict=True)
    if target != root and root not in target.parents:
        raise ValueError("Folder is outside your home directory.")
    if not target.is_dir():
        raise ValueError("Folder does not exist.")
    return target


def list_folder(home: Path, relative: str) -> dict:
    target = _folder(home, relative)
    root = home.resolve(strict=True)
    items = []
    for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:200]:
        if item.is_symlink():
            continue
        items.append({"name": item.name, "directory": item.is_dir()})
    return {"path": "." if target == root else target.relative_to(root).as_posix(), "items": items}


def make_folder(home: Path, relative: str, name: str) -> dict:
    target = _folder(home, relative)
    if not isinstance(name, str) or not FOLDER.fullmatch(name) or name in (".", ".."):
        raise ValueError("Enter a folder name without a slash or control characters.")
    root = home.resolve(strict=True)
    if os.name == "posix":
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(root, flags)
        try:
            for part in target.relative_to(root).parts:
                child = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = child
            os.mkdir(name, mode=0o700, dir_fd=fd)
        finally:
            os.close(fd)
    else:
        (target / name).mkdir(mode=0o700, exist_ok=False)
    return {"name": name, "path": (target / name).relative_to(root).as_posix()}
