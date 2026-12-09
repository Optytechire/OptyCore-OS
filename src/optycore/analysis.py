"""Evidence-first summaries of local model evaluations."""

from __future__ import annotations

import math
import statistics
from pathlib import Path

from .core import run_detail


def _round(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None


def _percentile(values: list[int], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return float(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)])


def summarize_detail(detail: dict) -> dict:
    run = detail["run"]
    cases = detail["results"]
    completed = [case for case in cases if case.get("error") is None and case.get("output") is not None]
    latencies = [case["latency_ms"] for case in completed]
    token_cases = [
        case for case in completed
        if case.get("output_tokens") is not None
        and case.get("eval_duration_ns") is not None
        and case["eval_duration_ns"] > 0
    ]
    output_tokens = sum(case["output_tokens"] for case in token_cases)
    eval_seconds = sum(case["eval_duration_ns"] for case in token_cases) / 1_000_000_000
    return {
        "run_id": run["id"],
        "agent": run["slug"],
        "version": run["version"],
        "model": run.get("model"),
        "suite": run["suite_name"],
        "backend": run["backend"],
        "status": run["status"],
        "passed": run["passed"],
        "total": run["total"],
        "pass_rate": _round(run["passed"] / run["total"] if run["total"] else None, 4),
        "completed_cases": len(completed),
        "p50_latency_ms": _round(statistics.median(latencies) if latencies else None),
        "p95_latency_ms": _percentile(latencies, 0.95),
        "token_metric_cases": len(token_cases),
        "output_tokens": output_tokens if token_cases else None,
        "generation_tokens_per_second": _round(output_tokens / eval_seconds if eval_seconds else None),
        "runner_cpu_ms_total": sum(case.get("runner_cpu_ms") or 0 for case in completed),
        "runner_peak_rss_kb": max(
            (case.get("runner_peak_rss_kb") or 0 for case in completed), default=0
        ) or None,
        "host_arch": run.get("host_arch"),
        "host_cpu_count": run.get("host_cpu_count"),
        "host_memory_mb": run.get("host_memory_mb"),
    }


def summarize_run(path: Path, run_id: int) -> dict:
    detail = run_detail(path, run_id)
    if detail is None:
        raise ValueError(f"Unknown run: {run_id}")
    return summarize_detail(detail)


def _delta(before: float | None, after: float | None) -> dict:
    if before is None or after is None:
        return {"absolute": None, "percent": None}
    difference = after - before
    return {
        "absolute": _round(difference),
        "percent": _round(100 * difference / before) if before else None,
    }


def compare_runs(path: Path, baseline_id: int, candidate_id: int) -> dict:
    if baseline_id == candidate_id:
        raise ValueError("Compare two different runs.")
    baseline = run_detail(path, baseline_id)
    candidate = run_detail(path, candidate_id)
    if baseline is None or candidate is None:
        raise ValueError("Both runs must exist.")
    first = summarize_detail(baseline)
    second = summarize_detail(candidate)
    case_key = lambda case: (
        case["case_id"], case["input"], case["expected"], case["match_type"]
    )
    same_workload = [case_key(case) for case in baseline["results"]] == [
        case_key(case) for case in candidate["results"]
    ]
    same_arch = bool(first["host_arch"] and first["host_arch"] == second["host_arch"])
    same_backend = first["backend"] == second["backend"] == "ollama"
    complete = first["status"] in {"passed", "failed"} and second["status"] in {"passed", "failed"}
    limitations = []
    if not same_workload:
        limitations.append("Runs used different cases or an incomplete case set.")
    if not same_arch:
        limitations.append("CPU architectures differ or were not recorded.")
    if not same_backend:
        limitations.append("Only two local-model runs can show AI inference performance.")
    if not complete:
        limitations.append("A run is incomplete or cancelled.")
    if first["model"] != second["model"]:
        limitations.append("Model names differ; this is a model comparison as well as a version comparison.")
    if min(first["completed_cases"], second["completed_cases"]) < 20:
        limitations.append("Fewer than 20 completed cases per run; latency percentiles are unstable.")
    if not first["token_metric_cases"] or not second["token_metric_cases"]:
        limitations.append("One or both runs lack model-reported token timing metrics.")
    limitations.append("Exact and contains checks do not measure general model quality or safety.")
    return {
        "comparable": same_workload and same_arch and same_backend and complete,
        "baseline": first,
        "candidate": second,
        "change": {
            "pass_rate": _delta(first["pass_rate"], second["pass_rate"]),
            "p50_latency_ms": _delta(first["p50_latency_ms"], second["p50_latency_ms"]),
            "p95_latency_ms": _delta(first["p95_latency_ms"], second["p95_latency_ms"]),
            "generation_tokens_per_second": _delta(
                first["generation_tokens_per_second"], second["generation_tokens_per_second"]
            ),
        },
        "limitations": limitations,
    }
