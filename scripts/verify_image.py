"""Run inside a disposable OptyCore Desktop VM after the workspace starts."""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


BASE = "http://127.0.0.1:8767"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(route: str, token: str = "", data: dict | None = None):
    raw = None if data is None else json.dumps(data).encode()
    headers = {"X-Optycore-Token": token}
    if raw is not None:
        headers["Content-Type"] = "application/json"
    with OPENER.open(urllib.request.Request(BASE + route, raw, headers), timeout=12) as result:
        body = result.read()
    return body.decode() if route == "/" else json.loads(body)


def denied(route: str, token: str, data: dict, expected: int) -> None:
    try:
        request(route, token, data)
    except urllib.error.HTTPError as error:
        if error.code == expected:
            return
        raise AssertionError(f"Expected HTTP {expected}, received {error.code}") from error
    raise AssertionError(f"Expected HTTP {expected}")


def main() -> None:
    assert subprocess.run(["optycore", "--version"], capture_output=True, text=True,
                          check=True).stdout.strip() == "0.0.8"
    assert Path("/usr/share/optycore/models/qwen2.5-0.5b-instruct-q4_k_m.gguf").is_file()
    assert Path("/usr/share/optycore/models/ggml-tiny.bin").is_file()
    assert Path("/usr/lib/optycore/inference/vulkan/llama-server").is_file()
    import gi
    gi.require_foreign("cairo")
    profile = json.loads(subprocess.run(["optycore", "inference-serve", "--plan"],
                                       capture_output=True, text=True, check=True).stdout)
    assert 1 <= profile["threads"] <= profile["cpu_budget"]
    for attempt in range(30):
        try:
            page = request("/")
            break
        except urllib.error.URLError:
            if attempt == 29:
                raise
            time.sleep(2)
    match = re.search(r'const TOKEN="([A-Za-z0-9_-]+)"', page)
    assert match, "Workspace session token is missing"
    token = match[1]
    assert request("/api/agents", token)["agents"][0]["slug"] == "opty"
    assert request("/api/voice", token)["available"] is True
    name = "OptyCoreCheck" + uuid.uuid4().hex[:8]
    folder = Path.home() / name
    assert not folder.exists()
    response = request("/api/chat", token, {"text": "/suggest mkdir " + name})
    assert "pending your approval" in response["reply"]
    actions = request("/api/actions", token)["actions"]
    action = next(item for item in actions if item["arguments"]["folder"] == name)
    assert action["status"] == "pending" and not folder.exists()
    route = "/api/actions/" + action["id"]
    denied(route + "/approve", "invalid", {}, 401)
    denied(route + "/approve", token, {"reviewer": "spoof"}, 400)
    result = request(route + "/approve", token, {})
    assert result["status"] == "completed" and folder.is_dir()
    denied(route + "/approve", token, {}, 400)
    folder.rmdir()
    task = request("/api/tasks", token, {
        "instruction": "Draft a short status update", "provider_kind": "llama_cpp",
        "endpoint": "http://127.0.0.1:8080", "model": "opty-core-default",
        "idempotency_key": uuid.uuid4().hex,
    })
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        state = request("/api/tasks/" + task["task_id"], token)
        if state["status"] in ("awaiting_approval", "failed"):
            break
        time.sleep(2)
    assert state["status"] == "awaiting_approval", state["status"]
    assert [item["role"] for item in state["messages"]] == ["planner", "writer", "reviewer", "reviser"]
    cli_tasks = json.loads(subprocess.run(["optycore", "tasks"], capture_output=True,
                                          text=True, check=True).stdout)["tasks"]
    assert task["task_id"] in {item["id"] for item in cli_tasks}
    print("Image check passed: offline assets, workspace, approved folder action, replay denial, real workflow, shared CLI state.")


if __name__ == "__main__":
    main()
