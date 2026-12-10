"""Build a source-only ZIP deliverable on the E: workspace."""

from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(os.environ.get("OPTYCORE_OUTPUT_DIR", ROOT / "dist")) / "optycore-os-0.0.3-source.zip"
INCLUDE = ("README.md", "CHANGELOG.md", "LICENSE", "pyproject.toml", ".gitignore", ".gitattributes")
DIRECTORIES = ("assets", "benchmarks", "docs", "examples", "image", "packaging", "scripts", "src", "tests")


def main() -> None:
    files = [ROOT / name for name in INCLUDE]
    for dirname in DIRECTORIES:
        files.extend(
            path
            for path in (ROOT / dirname).rglob("*")
            if path.is_file()
            and not path.is_symlink()
            and "__pycache__" not in path.parts
            and path.suffix != ".pyc"
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files, key=lambda item: str(item.relative_to(ROOT))):
            relative = path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(f"optycore-os/{relative}", (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    checksum = OUTPUT.with_suffix(".zip.sha256")
    checksum.write_text(f"{digest}  {OUTPUT.name}\n", encoding="utf-8")
    print(f"{OUTPUT} ({len(files)} source files)")
    print(f"SHA-256: {digest}")


if __name__ == "__main__":
    main()
