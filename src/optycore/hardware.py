"""Conservative Linux host inventory and model placement estimates."""

from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path


def inventory(model_directory: Path | None = None) -> dict:
    if platform.system() != "Linux":
        raise ValueError("Hardware inventory requires Linux.")
    memory: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].rstrip(":") in ("MemTotal", "MemAvailable"):
            memory[parts[0].rstrip(":")] = int(parts[1]) * 1024
    target = Path(model_directory or Path.cwd())
    disk = shutil.disk_usage(target)
    # GPU presence is only an inventory hint; it never promises backend support.
    render_nodes = sorted(str(path) for path in Path("/dev/dri").glob("renderD*"))
    return {
        "architecture": platform.machine(),
        "cpu_count": os.cpu_count() or 1,
        "memory_total_bytes": memory.get("MemTotal", 0),
        "memory_available_bytes": memory.get("MemAvailable", 0),
        "disk_free_bytes": disk.free,
        "gpu_render_nodes": render_nodes,
        "gpu_backend_verified": False,
    }


def placement(manifest: dict, host: dict, *, context_tokens: int = 2048,
              concurrent_sessions: int = 1, reserve_bytes: int = 512 * 1024 * 1024) -> dict:
    if not 128 <= context_tokens <= 131072 or not 1 <= concurrent_sessions <= 64:
        raise ValueError("Context or session count is outside supported planning bounds.")
    file_bytes = manifest.get("file_bytes")
    if not isinstance(file_bytes, int) or file_bytes <= 0:
        raise ValueError("A positive GGUF file size is required.")
    meta = manifest.get("metadata", {})
    arch = manifest.get("architecture")
    embedding = meta.get(f"{arch}.embedding_length")
    blocks = meta.get(f"{arch}.block_count")
    head_count = meta.get(f"{arch}.attention.head_count")
    kv_heads = meta.get(f"{arch}.attention.head_count_kv", head_count)
    key_length = meta.get(f"{arch}.attention.key_length")
    value_length = meta.get(f"{arch}.attention.value_length")
    if not all(isinstance(item, int) and item > 0 for item in (embedding, blocks, head_count, kv_heads)):
        return {"verdict": "unknown", "reason": "GGUF lacks sufficient architecture metadata for a memory estimate.",
                "estimated_bytes": None, "measured": False}
    if key_length is None:
        key_length = embedding // head_count
    if value_length is None:
        value_length = embedding // head_count
    # FP16 K and V cache, plus a deliberately visible 30% runtime overhead.
    kv_bytes = context_tokens * concurrent_sessions * blocks * kv_heads * (key_length + value_length) * 2
    estimated = int((file_bytes + kv_bytes) * 1.30) + reserve_bytes
    available = int(host.get("memory_available_bytes", 0))
    return {"verdict": "fits_estimate" if available >= estimated else "insufficient_estimate",
            "estimated_bytes": estimated, "available_bytes": available, "weight_bytes": file_bytes,
            "kv_cache_bytes": kv_bytes, "reserve_bytes": reserve_bytes, "context_tokens": context_tokens,
            "concurrent_sessions": concurrent_sessions, "measured": False,
            "reason": "Planning estimate only; actual llama.cpp load and runtime measurements are required."}
