"""Checks for image inputs that fail before the live system can boot."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ImageSourceTests(unittest.TestCase):
    def test_live_boot_parameters_are_preserved(self):
        build_script = (ROOT / "image" / "build.sh").read_text(encoding="utf-8")
        self.assertIn('--bootappend-live "boot=live components quiet splash"', build_script)

    def test_panel_entries_keep_settings_inside_blocks(self):
        panel = (ROOT / "image" / "lxpanel-panel").read_text(encoding="utf-8")
        self.assertIn("item {\n            command=run\n        }", panel)
        self.assertIn("Button {\n            id=optycore-workspace.desktop\n        }", panel)
        self.assertNotIn("Button { id=", panel)

    def test_plymouth_hook_has_unix_shebang(self):
        hook = (ROOT / "image" / "plymouth.hook.chroot").read_bytes()
        self.assertTrue(hook.startswith(b"#!/bin/sh\n"))
        self.assertNotIn(b"\r", hook)

    def test_company_link_is_packaged_for_desktop_and_workspace(self):
        build_script = (ROOT / "image" / "build.sh").read_text(encoding="utf-8")
        launcher = (ROOT / "image" / "by-optytech.desktop").read_text(encoding="utf-8")
        workspace = (ROOT / "src" / "optycore" / "desktop.html").read_text(encoding="utf-8")
        self.assertIn('by-optytech.desktop" config/includes.chroot/etc/skel/Desktop/By-Optytech.desktop', build_script)
        self.assertIn("Name=By Optytech", launcher)
        self.assertIn("Exec=firefox-esr --new-tab https://optytech.com/", launcher)
        self.assertIn('href="https://optytech.com/"', workspace)


if __name__ == "__main__":
    unittest.main()
