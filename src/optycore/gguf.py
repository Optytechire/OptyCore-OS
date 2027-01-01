"""Bounded GGUF metadata reader. Parsing does not prove a model can load."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import BinaryIO


TYPE_FORMATS = {
    0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i",
    6: "f", 7: "B", 10: "Q", 11: "q", 12: "d",
}
MAX_METADATA_BYTES = 64 * 1024 * 1024
MAX_ITEMS = 1_000_000
MAX_STRING = 4 * 1024 * 1024


def _read(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Truncated GGUF metadata.")
    if stream.tell() > MAX_METADATA_BYTES:
        raise ValueError("GGUF metadata exceeds the 64 MiB parser limit.")
    return data


def _number(stream: BinaryIO, format_code: str) -> int | float:
    size = struct.calcsize("<" + format_code)
    return struct.unpack("<" + format_code, _read(stream, size))[0]


def _string(stream: BinaryIO) -> str:
    size = _number(stream, "Q")
    if size > MAX_STRING:
        raise ValueError("GGUF metadata string exceeds the parser limit.")
    return _read(stream, size).decode("utf-8", errors="strict")


def _value(stream: BinaryIO, kind: int):
    if kind in TYPE_FORMATS:
        return _number(stream, TYPE_FORMATS[kind])
    if kind == 8:
        return _string(stream)
    if kind == 9:
        element_kind = _number(stream, "I")
        count = _number(stream, "Q")
        if count > MAX_ITEMS or element_kind == 9:
            raise ValueError("Unsupported or oversized GGUF metadata array.")
        if element_kind in TYPE_FORMATS:
            size = struct.calcsize("<" + TYPE_FORMATS[element_kind]) * count
            _read(stream, size)
        elif element_kind == 8:
            for _ in range(count):
                _string(stream)
        else:
            raise ValueError(f"Unsupported GGUF metadata type: {element_kind}.")
        return {"array_length": count}
    raise ValueError(f"Unsupported GGUF metadata type: {kind}.")


def read_gguf(path: Path, *, require_architecture: bool = True) -> dict:
    """Return selected identity and sizing metadata from a GGUF v3 file."""
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError("GGUF import needs a regular, non-symlink file.")
    with path.open("rb") as stream:
        if _read(stream, 4) != b"GGUF":
            raise ValueError("File is not GGUF (missing GGUF signature).")
        version = _number(stream, "I")
        if version != 3:
            raise ValueError(f"Unsupported GGUF version: {version}; this adapter supports v3.")
        tensor_count = _number(stream, "Q")
        metadata_count = _number(stream, "Q")
        if tensor_count > MAX_ITEMS or metadata_count > MAX_ITEMS:
            raise ValueError("GGUF header counts exceed the parser limit.")
        selected: dict[str, object] = {}
        for _ in range(metadata_count):
            key = _string(stream)
            kind = _number(stream, "I")
            value = _value(stream, kind)
            if key in ("split.no", "split.count", "split.tensors.count") or key == "general.architecture" or key == "general.name" or key == "general.parameter_count" or key == "general.file_type" or key.endswith((
                ".context_length", ".block_count", ".embedding_length",
                ".attention.head_count", ".attention.head_count_kv",
                ".attention.key_length", ".attention.value_length",
            )):
                if isinstance(value, (str, int, float)):
                    selected[key] = value
    architecture = selected.get("general.architecture")
    if require_architecture and (not isinstance(architecture, str) or not architecture):
        raise ValueError("GGUF file has no general.architecture metadata.")
    return {
        "format": "GGUF",
        "format_version": version,
        "tensor_count": tensor_count,
        "file_bytes": path.stat().st_size,
        "architecture": architecture,
        "name": selected.get("general.name"),
        "parameter_count": selected.get("general.parameter_count"),
        "metadata": selected,
        "load_verified": False,
    }


