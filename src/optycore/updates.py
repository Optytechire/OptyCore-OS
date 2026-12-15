"""Intentional, interactive system maintenance through Debian APT."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


APT_GET = "/usr/bin/apt-get"
APT_CACHE = "/usr/bin/apt-cache"
REBOOT_REQUIRED = Path("/run/reboot-required")


def live_session() -> bool:
    return "boot=live" in Path("/proc/cmdline").read_text(encoding="utf-8").split()


def update(action: str) -> int:
    if action == "menu":
        return menu()
    if action == "status":
        status = subprocess.run([APT_CACHE, "policy", "optycore-os"], check=False).returncode
        if live_session():
            print("Install OptyCore OS to use system updates.")
        elif REBOOT_REQUIRED.is_file():
            print("A restart is required.")
        return status
    if live_session():
        raise ValueError("Install OptyCore OS before running system updates.")
    if os.geteuid() != 0:
        raise ValueError(f"Run sudo optycore update {action} in a terminal.")
    if action == "apply" and not sys.stdin.isatty():
        raise ValueError("Apply updates from a terminal so you can review APT's prompts.")
    refresh = subprocess.run(
        [APT_GET, "-o", "APT::Update::Error-Mode=any", "update"], check=False
    )
    if refresh.returncode:
        return refresh.returncode
    upgrade = [APT_GET, "--no-remove", "--with-new-pkgs", "upgrade"]
    if action == "check":
        upgrade.insert(1, "--simulate")
    status = subprocess.run(upgrade, check=False).returncode
    if not status and action == "apply":
        if REBOOT_REQUIRED.is_file():
            print("Restart to finish applying updates.")
        else:
            print("Sign out and back in to reload the OptyCore desktop processes.")
    return status


def menu() -> int:
    if not sys.stdin.isatty():
        raise ValueError("Open System Updates from the desktop or run it in a terminal.")
    actions = {"1": "status", "2": "check", "3": "apply"}
    print("OptyCore System Updates")
    if live_session():
        print("Install OptyCore OS to use system updates.")
        input("Press Enter to close. ")
        return 0
    while True:
        print("\n1  Installed and available OptyCore version")
        print("2  Check for updates and preview changes")
        print("3  Apply updates")
        print("Enter  Close")
        choice = input("Choose an option: ").strip()
        if not choice:
            return 0
        if choice not in actions:
            print("Choose 1, 2, or 3.")
            continue
        action = actions[choice]
        if action == "status":
            update(action)
        else:
            subprocess.run(
                ["/usr/bin/sudo", "--", "/usr/bin/optycore", "update", action],
                check=False,
            )
