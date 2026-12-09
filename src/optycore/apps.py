"""Small APT front end for Ubuntu/Debian applications."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path


PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]{0,127}\Z")
QUERY = re.compile(r"[A-Za-z0-9 _+.-]{1,64}\Z")


def _apt() -> None:
    info = Path("/etc/os-release").read_text(encoding="utf-8")
    distro = {}
    for line in info.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            distro[key] = value.strip('"')
    family = (distro.get("ID", "") + " " + distro.get("ID_LIKE", "")).split()
    if not any(item in ("ubuntu", "debian") for item in family):
        raise ValueError("Application management currently supports Ubuntu/Debian only.")
    if not shutil.which("apt-cache") or not shutil.which("apt-get"):
        raise ValueError("APT tools are unavailable.")


def search(query: str) -> list[dict]:
    _apt()
    if not isinstance(query, str) or not QUERY.fullmatch(query):
        raise ValueError("Search needs 1–64 letters, digits or simple punctuation.")
    result = subprocess.run(["apt-cache", "search", "--names-only", query],
                            capture_output=True, text=True, timeout=30, check=False)
    if result.returncode:
        raise ValueError("APT search failed.")
    found = []
    for line in result.stdout.splitlines()[:50]:
        name, separator, description = line.partition(" - ")
        if separator and PACKAGE.fullmatch(name):
            found.append({"name": name, "description": description[:300]})
    return found


def plan(package: str) -> str:
    _apt()
    if not isinstance(package, str) or not PACKAGE.fullmatch(package):
        raise ValueError("Invalid APT package name.")
    result = subprocess.run(["apt-get", "-s", "--no-install-recommends", "install", package],
                            capture_output=True, text=True, timeout=60, check=False)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip()[:500] or "APT plan failed.")
    return result.stdout[:32_000]


def install(package: str, *, confirmed: bool = False) -> int:
    # Do not silently elevate: the human starts this command as root after review.
    plan(package)
    if not confirmed:
        raise ValueError("Review app-plan first, then pass --confirm to install.")
    if os.geteuid() != 0:
        raise ValueError("Run app-install as root after reviewing the plan.")
    environment = os.environ.copy()
    environment["DEBIAN_FRONTEND"] = "noninteractive"
    result = subprocess.run(["apt-get", "-y", "--no-install-recommends", "install", package],
                            env=environment, timeout=1800, check=False)
    return result.returncode
