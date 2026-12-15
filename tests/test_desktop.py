"""Desktop boundary and integration checks."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from optycore.control import create_server
from optycore.desktop import add_agent, agents, history, list_folder, make_folder, send_message
from optycore.actions import decide, list_actions, propose
from optycore.cli import default_database
from optycore.voice import transcribe


class DesktopTests(unittest.TestCase):
    def test_existing_desktop_agents_gain_no_capabilities_on_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "old.sqlite3"
            with closing(sqlite3.connect(db)) as connection:
                with connection:
                    connection.execute("""CREATE TABLE desktop_agents (
                        slug TEXT PRIMARY KEY, name TEXT NOT NULL, provider_kind TEXT NOT NULL,
                        endpoint TEXT NOT NULL, model TEXT NOT NULL, prompt TEXT NOT NULL,
                        api_key_env TEXT, created_at TEXT NOT NULL)""")
                    connection.execute("INSERT INTO desktop_agents VALUES(?,?,?,?,?,?,?,?)",
                                       ("oldagent", "Old Agent", "llama_cpp",
                                        "http://127.0.0.1:8080", "test", "Be helpful.", None,
                                        "2026-12-09T00:00:00+00:00"))
            old = next(item for item in agents(db) if item["slug"] == "oldagent")
            self.assertEqual(old["capabilities"], [])
            with self.assertRaises(ValueError):
                propose(db, "oldagent", "home.mkdir", {"path": ".", "folder": "Denied"})

    def test_installed_desktop_uses_its_state_database(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            with patch("optycore.cli.sys.platform", "linux"), \
                 patch("optycore.cli.DESKTOP_MARKER", SimpleNamespace(is_file=lambda: True)), \
                 patch("optycore.cli.Path.home", return_value=home), \
                 patch.dict("optycore.cli.os.environ", {}, clear=True):
                self.assertEqual(default_database(), home / ".local/share/optycore/state.sqlite3")
                with patch.dict("optycore.cli.os.environ", {"OPTYCORE_DB": str(home / "other.db")}):
                    self.assertEqual(default_database(), home / "other.db")

    def test_agent_action_requires_capability_and_one_human_decision(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "state.sqlite3"
            home = Path(temp) / "home"
            home.mkdir()
            config = dict(slug="researcher", name="Researcher", provider_kind="llama_cpp",
                          endpoint="http://127.0.0.1:8080", model="test", prompt="Be helpful.")
            add_agent(db, config)
            with self.assertRaises(ValueError):
                propose(db, "researcher", "home.mkdir", {"path": ".", "folder": "Denied"})
            add_agent(db, {**config, "slug": "builder", "capabilities": ["home.mkdir"]})
            with self.assertRaises(ValueError):
                propose(db, "builder", "home.mkdir", {"path": "../outside", "folder": "No"})
            with self.assertRaises(ValueError):
                propose(db, "builder", "shell.exec", {"path": ".", "folder": "No"})
            answer = json.dumps({"message": "Create a project folder?",
                                 "tool": {"name": "home.mkdir", "path": ".", "folder": "Project"}})
            with patch("optycore.desktop.chat", return_value=answer):
                self.assertIn("pending your approval", send_message(db, "Please create Project", "builder")["reply"])
            action = list_actions(db)[0]
            self.assertEqual(action["agent"], "builder")
            self.assertFalse((home / "Project").exists())
            self.assertEqual(decide(db, action["id"], True, home=home, actor="local-user")["status"], "completed")
            self.assertTrue((home / "Project").is_dir())
            self.assertEqual(list_actions(db)[0]["decided_by"], "local-user")
            with self.assertRaises(ValueError):
                decide(db, action["id"], True, home=home, actor="local-user")
            second = propose(db, "opty", "home.mkdir", {"path": ".", "folder": "Rejected"})
            self.assertEqual(decide(db, second["id"], False, home=home, actor="local-user")["status"], "rejected")
            self.assertFalse((home / "Rejected").exists())

    def test_simultaneous_action_decisions_claim_only_once(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "state.sqlite3"
            home = Path(temp) / "home"
            home.mkdir()
            action = propose(db, "opty", "home.mkdir", {"path": ".", "folder": "One"})
            barrier = threading.Barrier(4)

            def approve(_):
                barrier.wait(timeout=5)
                try:
                    return decide(db, action["id"], True, home=home, actor="local-user")["status"]
                except ValueError:
                    return "denied"

            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(approve, range(4)))
            self.assertCountEqual(results, ["completed", "denied", "denied", "denied"])
            self.assertTrue((home / "One").is_dir())
            self.assertEqual(list_actions(db)[0]["status"], "completed")

    def test_home_navigation_and_folder_boundary(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home"
            home.mkdir()
            outside = Path(temp) / "outside"
            outside.mkdir()
            make_folder(home, ".", "Projects")
            self.assertTrue((home / "Projects").is_dir())
            self.assertEqual(list_folder(home, ".")["items"][0]["name"], "Projects")
            with self.assertRaises(ValueError):
                list_folder(home, "../outside")
            with self.assertRaises(ValueError):
                make_folder(home, ".", "../outside")
            try:
                (home / "shortcut").symlink_to(outside, target_is_directory=True)
            except OSError:
                pass  # Some Windows test users cannot create symlinks.
            else:
                with self.assertRaises(ValueError):
                    list_folder(home, "shortcut")
                self.assertNotIn("shortcut", [item["name"] for item in list_folder(home, ".")["items"]])

    def test_builtin_agent_and_model_agent_registration(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            home = Path(temp) / "home"
            home.mkdir()
            with patch("optycore.desktop.Path.home", return_value=home):
                self.assertIn("/mkdir", send_message(db, "/help")["reply"])
                self.assertIn("Created folder", send_message(db, "/mkdir Work")["reply"])
            self.assertEqual(len(history(db)), 4)
            self.assertEqual(agents(db)[0]["slug"], "opty")
            config = dict(slug="researcher", name="Researcher", provider_kind="llama_cpp",
                          endpoint="http://127.0.0.1:8080", model="test", prompt="Answer carefully.")
            self.assertEqual(add_agent(db, config)["slug"], "researcher")
            self.assertEqual(len(agents(db)), 2)
            with self.assertRaises(ValueError):
                add_agent(db, {**config, "slug": "../bad"})
            with self.assertRaises(ValueError):
                add_agent(db, {**config, "slug": "remote", "provider_kind": "openai_compatible",
                               "endpoint": "http://remote.example"})

    def test_desktop_http_auth_and_cross_origin_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            token = "0123456789abcdef0123456789abcdef"
            server = create_server(db, 0, token, desktop_mode=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            root = f"http://127.0.0.1:{server.server_port}"

            def request(path, method="GET", data=None, headers=None):
                values = {"X-Optycore-Token": token, "Content-Type": "application/json"}
                values.update(headers or {})
                body = json.dumps(data).encode() if data is not None else None
                return urllib.request.urlopen(urllib.request.Request(root + path, data=body,
                                                                      headers=values, method=method), timeout=5)

            try:
                with request("/") as response:
                    page = response.read().decode()
                self.assertIn("OptyCore Workspace", page)
                self.assertIn(token, page)
                with request("/api/agents") as response:
                    self.assertEqual(json.load(response)["agents"][0]["slug"], "opty")
                with request("/api/actions") as response:
                    self.assertEqual(json.load(response)["actions"], [])
                with request("/api/chat", "POST", {"text": "/help"}) as response:
                    self.assertIn("/tasks", json.load(response)["reply"])
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    request("/api/agents", headers={"X-Optycore-Token": "wrong"})
                self.assertEqual(denied.exception.code, 401)
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    request("/api/chat", "POST", {"text": "hi"}, {"Origin": "https://evil.example"})
                self.assertEqual(denied.exception.code, 403)
                action = propose(db, "opty", "home.mkdir", {"path": ".", "folder": "API"})
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    request("/api/actions/" + action["id"] + "/approve", "POST", {"reviewer": "spoof"})
                self.assertEqual(denied.exception.code, 400)
                with request("/api/actions/" + action["id"] + "/reject", "POST", {}) as response:
                    self.assertEqual(json.load(response)["status"], "rejected")
                home = Path(temp) / "home"
                home.mkdir()
                approved = propose(db, "opty", "home.mkdir", {"path": ".", "folder": "FromUI"})
                with patch("optycore.actions.Path.home", return_value=home):
                    with request("/api/actions/" + approved["id"] + "/approve", "POST", {}) as response:
                        self.assertEqual(json.load(response)["status"], "completed")
                self.assertTrue((home / "FromUI").is_dir())
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_voice_is_local_and_rejects_bad_recordings(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runner = root / "whisper-cli"
            model = root / "model.bin"
            runner.write_bytes(b"runner")
            runner.chmod(0o755)
            model.write_bytes(b"model")
            with self.assertRaises(ValueError):
                transcribe(b"x" * 1024, "text/plain", runner=runner, model=model)

            def execute(arguments, **_):
                if "-acodec" in arguments:
                    Path(arguments[-1]).write_bytes(b"WAV" * 1000)
                else:
                    Path(arguments[arguments.index("-of") + 1] + ".txt").write_text("Create a folder", encoding="utf-8")
                return SimpleNamespace(returncode=0)

            with patch("optycore.voice.available", return_value=True), \
                 patch("optycore.voice.subprocess.run", side_effect=execute) as run:
                self.assertEqual(transcribe(b"x" * 1024, "audio/webm;codecs=opus",
                                            runner=runner, model=model), "Create a folder")
                self.assertEqual(run.call_count, 2)
                self.assertIn("LD_LIBRARY_PATH", run.call_args.kwargs["env"])


if __name__ == "__main__":
    unittest.main()
