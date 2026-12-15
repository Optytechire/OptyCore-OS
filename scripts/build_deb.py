"""Build a small, reproducible Debian package for Ubuntu/Debian hosts."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(os.environ.get("OPTYCORE_OUTPUT_DIR", ROOT / "dist")) / "optycore-os_0.0.8_all.deb"
EPOCH = 1765238400  # Fixed archive timestamp for repeatable builds.


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("The Debian package must be built on Linux.")
    if shutil.which("dpkg-deb") is None:
        raise SystemExit("dpkg-deb is required to build the package.")
    launcher = ROOT / "dist" / "optycore-os-0.0.8.pyz"
    if not launcher.is_file():
        raise SystemExit("Build the launcher before the Debian package.")
    staging = ROOT / "build" / "deb-root"
    if staging.resolve().is_relative_to((ROOT / "build").resolve()) is False:
        raise SystemExit("Invalid package staging path.")
    if staging.exists():
        shutil.rmtree(staging)
    control = staging / "DEBIAN"
    control.mkdir(parents=True)
    (control / "control").write_text(
        "Package: optycore-os\nVersion: 0.0.8\nSection: utils\nPriority: optional\n"
        "Architecture: all\nMaintainer: Optytech <geral@opitytech.com>\n"
        "Depends: apt, python3 (>= 3.12)\n"
        "Description: Local Linux foundation for AI agents with human oversight\n"
        " OptyCore supplies model metadata, bounded agent workflows and an operator panel.\n",
        encoding="utf-8",
    )
    library = staging / "usr" / "lib" / "optycore"
    library.mkdir(parents=True)
    shutil.copyfile(launcher, library / "optycore.pyz")
    binary = staging / "usr" / "bin"
    binary.mkdir(parents=True)
    wrapper = binary / "optycore"
    wrapper.write_text('#!/bin/sh\nexec /usr/bin/python3 -I /usr/lib/optycore/optycore.pyz "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    documentation = staging / "usr" / "share" / "doc" / "optycore-os"
    documentation.mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE", documentation / "copyright")
    package_files = {
        "optycore-release.sources": "etc/apt/sources.list.d/optycore-release.sources",
        "optycore-release.pref": "etc/apt/preferences.d/optycore-release",
        "optycore-archive.asc": "usr/share/keyrings/optycore-archive.asc",
        "optycore-updates.desktop": "usr/share/applications/optycore-updates.desktop",
    }
    for source, target in package_files.items():
        destination = staging / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "packaging" / "debian" / source, destination)
    (control / "conffiles").write_text(
        "/etc/apt/sources.list.d/optycore-release.sources\n"
        "/etc/apt/preferences.d/optycore-release\n",
        encoding="utf-8",
    )
    for path in sorted(staging.rglob("*")):
        os.utime(path, (EPOCH, EPOCH), follow_symlinks=False)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = str(EPOCH)
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(staging), str(OUTPUT)],
                   env=environment, check=True, capture_output=True, text=True)
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    OUTPUT.with_suffix(".deb.sha256").write_text(f"{digest}  {OUTPUT.name}\n", encoding="utf-8")
    print(f"{OUTPUT} ({OUTPUT.stat().st_size} bytes)\nSHA-256: {digest}")


if __name__ == "__main__":
    main()
