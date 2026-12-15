"""The desktop graph reads actual local state without changing it."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from optycore.desktop_graph import activity_snapshot


class DesktopGraphTests(unittest.TestCase):
    def test_missing_database_does_not_get_created(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "absent.sqlite3"
            result = activity_snapshot(path)
            self.assertFalse(path.exists())
            self.assertEqual(result["tasks"], [])
            self.assertEqual(result["agents"], [("opty", "Opty")])

    def test_snapshot_uses_real_questions_tasks_and_pending_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.sqlite3"
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE desktop_agents(slug TEXT,name TEXT);
                    CREATE TABLE workflow_tasks(id TEXT,status TEXT,updated_at TEXT);
                    CREATE TABLE desktop_actions(status TEXT);
                    CREATE TABLE desktop_chat(id INTEGER,agent TEXT,role TEXT,content TEXT,created_at TEXT);
                """)
                db.execute("INSERT INTO desktop_agents VALUES('researcher','Researcher')")
                db.execute("INSERT INTO workflow_tasks VALUES('task123','running',?)", (stamp,))
                db.execute("INSERT INTO desktop_actions VALUES('pending')")
                db.execute("INSERT INTO desktop_chat VALUES(1,'researcher','user','Find sources',?)", (stamp,))
                db.execute("INSERT INTO desktop_chat VALUES(2,'researcher','assistant','Working',?)", (stamp,))
                db.commit()
            before = path.read_bytes()
            result = activity_snapshot(path)
            self.assertEqual(result["agents"], [("opty", "Opty"), ("researcher", "Researcher")])
            self.assertEqual(result["tasks"], [("task12", "running")])
            self.assertEqual(result["pending"], 1)
            self.assertEqual(result["question"], "Find sources")
            self.assertTrue(result["recent_question"])
            self.assertEqual(result["active_agent"], "researcher")
            self.assertEqual(path.read_bytes(), before)
