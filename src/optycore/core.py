"""Agent versions, repeatable evaluations, and explicit promotion decisions."""

from __future__ import annotations

import ipaddress
import json
import os
import platform
import re
import sqlite3
import time
import urllib.request
import urllib.error
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


DEFAULT_DB = Path.cwd() / "data" / "optycore.sqlite3"
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS agents (
        id INTEGER PRIMARY KEY,
        slug TEXT NOT NULL UNIQUE,
        active_version INTEGER,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS versions (
        id INTEGER PRIMARY KEY,
        agent_id INTEGER NOT NULL REFERENCES agents(id),
        number INTEGER NOT NULL,
        model TEXT NOT NULL,
        prompt TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(agent_id, number)
    )""",
    """CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY,
        agent_id INTEGER NOT NULL REFERENCES agents(id),
        version_id INTEGER NOT NULL REFERENCES versions(id),
        suite_name TEXT NOT NULL,
        backend TEXT NOT NULL,
        status TEXT NOT NULL,
        passed INTEGER NOT NULL DEFAULT 0,
        total INTEGER NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        host_arch TEXT,
        host_cpu_count INTEGER,
        host_memory_mb INTEGER
    )""",
    """CREATE TABLE IF NOT EXISTS results (
        id INTEGER PRIMARY KEY,
        run_id INTEGER NOT NULL REFERENCES runs(id),
        case_id TEXT NOT NULL,
        input TEXT NOT NULL,
        expected TEXT NOT NULL,
        match_type TEXT NOT NULL,
        output TEXT,
        passed INTEGER NOT NULL,
        latency_ms INTEGER NOT NULL,
        error TEXT,
        prompt_tokens INTEGER,
        cached_prompt_tokens INTEGER,
        output_tokens INTEGER,
        total_duration_ns INTEGER,
        load_duration_ns INTEGER,
        prompt_eval_duration_ns INTEGER,
        eval_duration_ns INTEGER,
        runner_cpu_ms INTEGER,
        runner_peak_rss_kb INTEGER,
        UNIQUE(run_id, case_id)
    )""",
    """CREATE TABLE IF NOT EXISTS decisions (
        id INTEGER PRIMARY KEY,
        agent_id INTEGER NOT NULL REFERENCES agents(id),
        version_id INTEGER NOT NULL REFERENCES versions(id),
        run_id INTEGER NOT NULL REFERENCES runs(id),
        reviewer TEXT NOT NULL,
        note TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
)

RUN_COLUMNS = {
    "host_arch": "TEXT",
    "host_cpu_count": "INTEGER",
    "host_memory_mb": "INTEGER",
}
RESULT_COLUMNS = {
    "prompt_tokens": "INTEGER",
    "cached_prompt_tokens": "INTEGER",
    "output_tokens": "INTEGER",
    "total_duration_ns": "INTEGER",
    "load_duration_ns": "INTEGER",
    "prompt_eval_duration_ns": "INTEGER",
    "eval_duration_ns": "INTEGER",
    "runner_cpu_ms": "INTEGER",
    "runner_peak_rss_kb": "INTEGER",
}
USAGE_FIELDS = {
    "prompt_eval_count": "prompt_tokens",
    "prompt_eval_cached_count": "cached_prompt_tokens",
    "eval_count": "output_tokens",
    "total_duration": "total_duration_ns",
    "load_duration": "load_duration_ns",
    "prompt_eval_duration": "prompt_eval_duration_ns",
    "eval_duration": "eval_duration_ns",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path = DEFAULT_DB) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10, autocommit=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 10000")
    db.autocommit = False
    return db


@contextmanager
def database(path: Path):
    db = connect(path)
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db(path: Path = DEFAULT_DB) -> None:
    with database(path) as db:
        for statement in SCHEMA:
            db.execute(statement)
        for table, additions in (("runs", RUN_COLUMNS), ("results", RESULT_COLUMNS)):
            existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            for name, kind in additions.items():
                if name not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def _validate_slug(slug: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,39}", slug):
        raise ValueError("Agent slug must be 2–40 lowercase letters, digits, or hyphens.")
    return slug


def _validate_version(model: str, prompt: str) -> None:
    if not model.strip() or len(model) > 120:
        raise ValueError("A model name of at most 120 characters is required.")
    if not prompt.strip() or len(prompt) > 100_000:
        raise ValueError("A non-empty prompt of at most 100,000 characters is required.")


def create_agent(path: Path, slug: str, model: str, prompt: str) -> int:
    slug = _validate_slug(slug)
    _validate_version(model, prompt)
    init_db(path)
    with database(path) as db:
        cursor = db.execute(
            "INSERT INTO agents(slug, created_at) VALUES (?, ?)", (slug, now())
        )
        db.execute(
            "INSERT INTO versions(agent_id, number, model, prompt, created_at) "
            "VALUES (?, 1, ?, ?, ?)",
            (cursor.lastrowid, model.strip(), prompt.strip(), now()),
        )
    return 1


def add_version(path: Path, slug: str, model: str, prompt: str) -> int:
    _validate_version(model, prompt)
    with database(path) as db:
        agent = db.execute("SELECT id FROM agents WHERE slug = ?", (slug,)).fetchone()
        if agent is None:
            raise ValueError(f"Unknown agent: {slug}")
        number = db.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM versions WHERE agent_id = ?",
            (agent["id"],),
        ).fetchone()[0]
        db.execute(
            "INSERT INTO versions(agent_id, number, model, prompt, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (agent["id"], number, model.strip(), prompt.strip(), now()),
        )
    return number


def validate_suite(suite: dict) -> dict:
    if not isinstance(suite, dict) or not isinstance(suite.get("name"), str):
        raise ValueError("Suite must be an object with a name.")
    cases = suite.get("cases")
    if not isinstance(cases, list) or not 1 <= len(cases) <= 200:
        raise ValueError("Suite must have between 1 and 200 cases.")
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Each case must be an object.")
        if not all(isinstance(case.get(key), str) for key in ("id", "input", "expected")):
            raise ValueError("Each case needs string id, input, and expected fields.")
        if not case["id"] or case["id"] in seen:
            raise ValueError("Case IDs must be unique and non-empty.")
        seen.add(case["id"])
        if case.get("match") not in {"exact", "contains"}:
            raise ValueError("Case match must be exact or contains.")
        if not case["input"] or not case["expected"]:
            raise ValueError("Case input and expected text must be non-empty.")
        if len(case["input"]) > 20_000 or len(case["expected"]) > 20_000:
            raise ValueError("Case input and expected text must be at most 20,000 characters.")
    return suite


def load_suite(path: Path) -> dict:
    return validate_suite(json.loads(Path(path).read_text(encoding="utf-8")))


def repeat_suite(suite: dict, repetitions: int) -> dict:
    validate_suite(suite)
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or not 1 <= repetitions <= 10:
        raise ValueError("Repetitions must be an integer between 1 and 10.")
    if len(suite["cases"]) * repetitions > 200:
        raise ValueError("Repeated suite exceeds the 200-case limit.")
    if repetitions == 1:
        return suite
    cases = [
        {**case, "id": f"{case['id']}#{index + 1}"}
        for index in range(repetitions)
        for case in suite["cases"]
    ]
    return {**suite, "cases": cases}


def validate_local_endpoint(base_url: str) -> str:
    parsed = urlsplit(base_url)
    if parsed.scheme != "http" or parsed.username or parsed.password:
        raise ValueError("Model endpoint must be plain HTTP on loopback.")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("Model endpoint must be a loopback origin without a path.")
    if parsed.hostname == "localhost":
        pass
    else:
        try:
            if not ipaddress.ip_address(parsed.hostname or "").is_loopback:
                raise ValueError("Model endpoint must be on loopback.")
        except ValueError as exc:
            raise ValueError("Model endpoint must be on loopback.") from exc
    if not parsed.port:
        raise ValueError("Model endpoint needs a port.")
    return f"http://{parsed.netloc}"


def generate(prompt: str, model: str, task: str, backend: str, endpoint: str) -> str:
    return generate_with_metrics(prompt, model, task, backend, endpoint)[0]


def generate_with_metrics(prompt: str, model: str, task: str, backend: str, endpoint: str) -> tuple[str, dict]:
    if backend == "fixture":
        return task, {}
    if backend != "ollama":
        raise ValueError(f"Unsupported backend: {backend}")
    origin = validate_local_endpoint(endpoint)
    request = urllib.request.Request(
        origin + "/api/generate",
        data=json.dumps(
            {"model": model, "system": prompt, "prompt": task, "stream": False}
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect()
    )
    try:
        with opener.open(request, timeout=90) as response:
            raw = response.read(1_000_001)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise
    if len(raw) > 1_000_000:
        raise ValueError("Local model response exceeded 1 MB.")
    body = json.loads(raw)
    if not isinstance(body, dict) or not isinstance(body.get("response"), str):
        raise ValueError("Local model returned no text response.")
    metrics = {}
    for source, target in USAGE_FIELDS.items():
        value = body.get(source)
        if type(value) is int and 0 <= value <= 9_223_372_036_854_775_807:
            metrics[target] = value
    return body["response"], metrics


def host_memory_mb() -> int | None:
    try:
        with open("/proc/meminfo", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def runner_peak_rss_kb() -> int | None:
    try:
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    except (ImportError, OSError, ValueError):
        return None


def matches(output: str, expected: str, match_type: str) -> bool:
    if match_type == "exact":
        return output.strip() == expected.strip()
    if match_type == "contains":
        return expected in output
    raise ValueError(f"Unsupported match type: {match_type}")


def run_suite(
    path: Path,
    slug: str,
    version_number: int,
    suite: dict,
    backend: str,
    endpoint: str = "http://127.0.0.1:11435",
    cancel_check=None,
    repetitions: int = 1,
) -> dict:
    suite = repeat_suite(suite, repetitions)
    if backend not in {"fixture", "ollama"}:
        raise ValueError("Backend must be fixture or ollama.")
    if backend == "ollama":
        validate_local_endpoint(endpoint)
    init_db(path)
    with database(path) as db:
        version = db.execute(
            "SELECT a.id AS agent_id, v.id AS version_id, v.model, v.prompt "
            "FROM agents a JOIN versions v ON v.agent_id = a.id "
            "WHERE a.slug = ? AND v.number = ?",
            (slug, version_number),
        ).fetchone()
        if version is None:
            raise ValueError(f"Unknown agent version: {slug} v{version_number}")
        cursor = db.execute(
            "INSERT INTO runs(agent_id, version_id, suite_name, backend, status, "
            "total, started_at, host_arch, host_cpu_count, host_memory_mb) "
            "VALUES (?, ?, ?, ?, 'running', ?, ?, ?, ?, ?)",
            (
                version["agent_id"],
                version["version_id"],
                suite["name"],
                backend,
                len(suite["cases"]),
                now(),
                platform.machine(),
                os.cpu_count(),
                host_memory_mb(),
            ),
        )
        run_id = cursor.lastrowid
    passed = 0
    cancelled = False
    for case in suite["cases"]:
        if cancel_check is not None and cancel_check():
            cancelled = True
            break
        start = time.monotonic()
        cpu_start = time.process_time_ns()
        output = None
        metrics = {}
        error = None
        ok = False
        try:
            output, metrics = generate_with_metrics(
                version["prompt"], version["model"], case["input"], backend, endpoint
            )
            ok = matches(output, case["expected"], case["match"])
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        latency = round((time.monotonic() - start) * 1000)
        metrics["runner_cpu_ms"] = round((time.process_time_ns() - cpu_start) / 1_000_000)
        metrics["runner_peak_rss_kb"] = runner_peak_rss_kb()
        passed += int(ok)
        with database(path) as db:
            db.execute(
                "INSERT INTO results(run_id, case_id, input, expected, match_type, "
                "output, passed, latency_ms, error, prompt_tokens, cached_prompt_tokens, "
                "output_tokens, total_duration_ns, load_duration_ns, "
                "prompt_eval_duration_ns, eval_duration_ns, runner_cpu_ms, "
                "runner_peak_rss_kb) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    case["id"],
                    case["input"],
                    case["expected"],
                    case["match"],
                    output,
                    int(ok),
                    latency,
                    error,
                    *(metrics.get(name) for name in RESULT_COLUMNS),
                ),
            )
    if cancel_check is not None and cancel_check():
        cancelled = True
    status = "cancelled" if cancelled else ("passed" if passed == len(suite["cases"]) else "failed")
    with database(path) as db:
        db.execute(
            "UPDATE runs SET status = ?, passed = ?, finished_at = ? WHERE id = ?",
            (status, passed, now(), run_id),
        )
    return {"run_id": run_id, "status": status, "passed": passed, "total": len(suite["cases"])}


def promote(path: Path, slug: str, version_number: int, run_id: int, reviewer: str, note: str) -> None:
    if not reviewer.strip():
        raise ValueError("A reviewer name is required.")
    with database(path) as db:
        row = db.execute(
            "SELECT a.id AS agent_id, v.id AS version_id, r.status, r.backend, "
            "r.passed, r.total FROM agents a "
            "JOIN versions v ON v.agent_id = a.id "
            "JOIN runs r ON r.version_id = v.id "
            "WHERE a.slug = ? AND v.number = ? AND r.id = ?",
            (slug, version_number, run_id),
        ).fetchone()
        if row is None:
            raise ValueError("Run does not belong to this agent version.")
        if row["backend"] != "ollama" or row["status"] != "passed" or row["passed"] != row["total"]:
            raise ValueError("Promotion requires a passing run against the local model.")
        db.execute(
            "INSERT INTO decisions(agent_id, version_id, run_id, reviewer, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (row["agent_id"], row["version_id"], run_id, reviewer.strip(), note.strip(), now()),
        )
        db.execute(
            "UPDATE agents SET active_version = ? WHERE id = ?",
            (version_number, row["agent_id"]),
        )


def dashboard_data(path: Path) -> dict:
    with database(path) as db:
        agents = [
            dict(row)
            for row in db.execute(
                "SELECT slug, active_version, created_at FROM agents ORDER BY slug"
            )
        ]
        runs = [
            dict(row)
            for row in db.execute(
                "SELECT r.id, a.slug, v.number AS version, r.suite_name, r.backend, "
                "r.status, r.passed, r.total, r.started_at FROM runs r "
                "JOIN agents a ON a.id = r.agent_id "
                "JOIN versions v ON v.id = r.version_id "
                "ORDER BY r.id DESC LIMIT 50"
            )
        ]
        decisions = [
            dict(row)
            for row in db.execute(
                "SELECT a.slug, v.number AS version, d.run_id, d.reviewer, d.note, "
                "d.created_at FROM decisions d JOIN agents a ON a.id = d.agent_id "
                "JOIN versions v ON v.id = d.version_id "
                "ORDER BY d.id DESC LIMIT 20"
            )
        ]
    return {"agents": agents, "runs": runs, "decisions": decisions}


def run_detail(path: Path, run_id: int) -> dict | None:
    init_db(path)
    with database(path) as db:
        row = db.execute(
            "SELECT r.id, a.slug, v.number AS version, r.suite_name, r.backend, "
            "v.model, r.status, r.passed, r.total, r.started_at, r.finished_at, "
            "r.host_arch, r.host_cpu_count, r.host_memory_mb "
            "FROM runs r JOIN agents a ON a.id = r.agent_id "
            "JOIN versions v ON v.id = r.version_id WHERE r.id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        results = [
            dict(item)
            for item in db.execute(
                "SELECT case_id, input, expected, match_type, output, passed, "
                "latency_ms, error, prompt_tokens, cached_prompt_tokens, "
                "output_tokens, total_duration_ns, load_duration_ns, "
                "prompt_eval_duration_ns, eval_duration_ns, runner_cpu_ms, "
                "runner_peak_rss_kb "
                "FROM results WHERE run_id = ? ORDER BY id",
                (run_id,),
            )
        ]
    return {"run": dict(row), "results": results}
