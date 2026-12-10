"""Build a compressed, dependency-free Linux launcher."""

from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(os.environ.get("OPTYCORE_OUTPUT_DIR", ROOT / "dist")) / "optycore-os-0.0.3.pyz"


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("wb") as stream:
        stream.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(OUTPUT, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        files = sorted(
            path for path in (ROOT / "src").rglob("*")
            if path.is_file() and not path.is_symlink()
            and "__pycache__" not in path.parts and path.suffix != ".pyc"
        )
        for path in files:
            _write(archive, path.relative_to(ROOT / "src").as_posix(), path.read_bytes())
        _write(
            archive, "__main__.py",
            b"from optycore.cli import main\nraise SystemExit(main())\n",
        )
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    OUTPUT.with_suffix(".pyz.sha256").write_text(
        f"{digest}  {OUTPUT.name}\n", encoding="utf-8"
    )
    print(f"{OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    print(f"SHA-256: {digest}")


def _write(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


if __name__ == "__main__":
    main()
