"""Regression tests for the native APT update entry point."""

import contextlib
import io
import unittest
from unittest.mock import call, patch

from optycore import updates


class UpdateTests(unittest.TestCase):
    def setUp(self):
        for target, result in (
            ("live_session", False),
            ("os.geteuid", 0),
            ("sys.stdin.isatty", True),
        ):
            mock = patch(f"optycore.updates.{target}", return_value=result)
            self.addCleanup(mock.stop)
            mock.start()
        self.process = patch("optycore.updates.subprocess.run")
        self.addCleanup(self.process.stop)
        self.run = self.process.start()
        self.run.return_value.returncode = 0

    def test_check_refreshes_then_simulates(self):
        self.assertEqual(updates.update("check"), 0)
        self.assertEqual(self.run.call_args_list, [
            call([updates.APT_GET, "-o", "APT::Update::Error-Mode=any", "update"], check=False),
            call([updates.APT_GET, "--simulate", "--no-remove", "--with-new-pkgs", "upgrade"], check=False),
        ])

    def test_refresh_failure_stops_the_upgrade(self):
        self.run.return_value.returncode = 100
        self.assertEqual(updates.update("apply"), 100)
        self.run.assert_called_once()

    def test_apply_requires_admin_and_terminal(self):
        with patch("optycore.updates.os.geteuid", return_value=1000):
            with self.assertRaisesRegex(ValueError, "sudo optycore update apply"):
                updates.update("apply")
        with patch("optycore.updates.sys.stdin.isatty", return_value=False):
            with self.assertRaisesRegex(ValueError, "from a terminal"):
                updates.update("apply")
        self.run.assert_not_called()

    def test_live_session_blocks_mutation(self):
        with patch("optycore.updates.live_session", return_value=True):
            for action in ("apply", "check"):
                with self.assertRaisesRegex(ValueError, "Install OptyCore OS"):
                    updates.update(action)
        self.run.assert_not_called()

    def test_apply_leaves_confirmation_with_apt(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(updates.update("apply"), 0)
        self.run.assert_called_with(
            [updates.APT_GET, "--no-remove", "--with-new-pkgs", "upgrade"],
            check=False,
        )
