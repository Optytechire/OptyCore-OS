"""Run the Linux release gate before publishing artifacts."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(os.environ.get("OPTYCORE_OUTPUT_DIR", ROOT / "dist"))
ARTIFACTS = (
    OUTPUT / "optycore-os-0.0.8.pyz",
    OUTPUT / "optycore-os-0.0.8-source.zip",
    OUTPUT / "optycore-os_0.0.8_all.deb",
)


def run(*arguments: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        [sys.executable, *arguments], cwd=ROOT, env=env,
        text=True, capture_output=True,
    )
    if result.stdout:
        print(result.stdout.strip())
    if result.stderr:
        print(result.stderr.strip(), file=sys.stderr)
    result.check_returncode()
    return result.stdout.strip()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("Release checks must run on Linux.")
    test_env = os.environ.copy()
    test_env["PYTHONPATH"] = str(ROOT / "src")
    test_env["PYTHONDONTWRITEBYTECODE"] = "1"
    run("-W", "error::ResourceWarning", "-m", "unittest", "discover", "-s", "tests", "-q", env=test_env)
    run("scripts/build_pyz.py")
    run("scripts/vm_smoke.py")
    run("scripts/package.py")
    run("scripts/build_deb.py")
    first = {artifact.name: digest(artifact) for artifact in ARTIFACTS}
    for artifact in ARTIFACTS:
        sidecar = artifact.with_suffix(artifact.suffix + ".sha256")
        recorded = sidecar.read_text(encoding="utf-8").split()[0]
        if recorded != first[artifact.name]:
            raise SystemExit(f"Checksum sidecar mismatch: {artifact.name}")
    with zipfile.ZipFile(ARTIFACTS[1]) as archive:
        names = archive.namelist()
        if not names or any(
            "/vm/" in name or "/secrets/" in name or name.endswith((".sqlite3", ".qcow2", ".vdi"))
            for name in names
        ):
            raise SystemExit("Source archive contains forbidden VM or state files.")
        if "optycore-os/LICENSE" not in names:
            raise SystemExit("Source archive is missing the Apache-2.0 licence.")
    version = run(str(ARTIFACTS[0]), "--version")
    if version != "0.0.8":
        raise SystemExit(f"Unexpected launcher version: {version}")
    run("scripts/build_pyz.py")
    run("scripts/package.py")
    run("scripts/build_deb.py")
    if first != {artifact.name: digest(artifact) for artifact in ARTIFACTS}:
        raise SystemExit("Build artifacts are not reproducible.")
    print("Release gate passed: tests, packaged smoke test, checksums, archive contents, version, reproducibility.")


if __name__ == "__main__":
    main()
