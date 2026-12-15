"""Small read-only desktop graph for locally recorded agent activity."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def activity_snapshot(path: Path) -> dict:
    result = {"agents": [("opty", "Opty")], "tasks": [], "pending": 0,
              "question": "", "active_agent": "", "recent_question": False}
    if not path.is_file():
        return result
    # Read-only mode neither creates a database nor changes any task state.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "desktop_agents" in tables:
            result["agents"] += [(slug, name) for slug, name in db.execute(
                "SELECT slug,name FROM desktop_agents ORDER BY name LIMIT 3")]
        if "workflow_tasks" in tables:
            result["tasks"] = [(task_id[:6], status) for task_id, status in db.execute(
                "SELECT id,status FROM workflow_tasks ORDER BY updated_at DESC LIMIT 3")]
        if "desktop_actions" in tables:
            result["pending"] = db.execute(
                "SELECT count(*) FROM desktop_actions WHERE status='pending'").fetchone()[0]
        if "desktop_chat" in tables:
            row = db.execute("SELECT content,created_at FROM desktop_chat WHERE role='user' "
                             "ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                result["question"] = row[0][:80]
                try:
                    age = (datetime.now(timezone.utc) - datetime.fromisoformat(row[1])).total_seconds()
                    result["recent_question"] = 0 <= age < 45
                except (TypeError, ValueError):
                    pass
            row = db.execute("SELECT agent,created_at FROM desktop_chat ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                try:
                    age = (datetime.now(timezone.utc) - datetime.fromisoformat(row[1])).total_seconds()
                    if 0 <= age < 45:
                        result["active_agent"] = row[0]
                except (TypeError, ValueError):
                    pass
    return result


def run(path: Path) -> None:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk
    except (ImportError, ValueError) as exc:
        raise ValueError("The desktop graph requires python3-gi and GTK 3.") from exc

    class GraphWindow(Gtk.Window):
        def __init__(self) -> None:
            super().__init__(title="OptyCore activity")
            self.activity = activity_snapshot(path)
            self.phase = 0
            self.set_default_size(420, 280)
            self.set_resizable(False)
            self.set_decorated(False)
            self.set_skip_taskbar_hint(True)
            self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
            self.set_keep_below(True)
            screen = Gdk.Screen.get_default()
            self.move(max(20, screen.get_width() - 440), min(260, max(20, screen.get_height() - 320)))
            area = Gtk.DrawingArea()
            area.connect("draw", self.draw_graph)
            self.add(area)
            self.connect("destroy", Gtk.main_quit)
            GLib.timeout_add(2000, self.refresh)
            GLib.timeout_add(150, self.animate)

        def refresh(self) -> bool:
            try:
                updated = activity_snapshot(path)
            except sqlite3.Error:
                return True
            if updated != self.activity:
                self.activity = updated
                self.queue_draw()
            return True

        def animate(self) -> bool:
            if self.activity["recent_question"] or self.activity["active_agent"] or any(
                    status in ("queued", "running") for _, status in self.activity["tasks"]):
                self.phase = (self.phase + 1) % 40
                self.queue_draw()
            return True

        def draw_graph(self, _area, cr) -> bool:
            cr.set_source_rgb(0.035, 0.11, 0.19)
            cr.paint()
            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(15)
            cr.set_source_rgb(0.88, 0.98, 0.95)
            cr.move_to(18, 30)
            cr.show_text("LIVE AGENT ACTIVITY")
            cr.set_font_size(11)
            cr.set_source_rgb(0.65, 0.79, 0.82)
            cr.move_to(18, 51)
            cr.show_text("Local questions, agents, tasks and approvals")

            def line(x1, y1, x2, y2, active=False, waiting=False):
                color = (0.96, 0.74, 0.35) if waiting else (
                    (0.32, 0.91, 0.69) if active else (0.25, 0.49, 0.56))
                cr.set_source_rgb(*color)
                cr.set_line_width(2)
                cr.set_dash([6, 6], self.phase if active else 0)
                cr.move_to(x1, y1)
                cr.line_to(x2, y2)
                cr.stroke()
                cr.set_dash([])

            def node(x, y, label, active=False, waiting=False):
                cr.set_source_rgb(0.07, 0.25, 0.34)
                cr.arc(x, y, 23, 0, 6.2832)
                cr.fill_preserve()
                color = (0.96, 0.74, 0.35) if waiting else (
                    (0.32, 0.91, 0.69) if active else (0.28, 0.66, 0.63))
                cr.set_source_rgb(*color)
                cr.set_line_width(2)
                cr.stroke()
                cr.set_source_rgb(0.88, 0.98, 0.95)
                cr.set_font_size(10)
                cr.move_to(x - min(len(label), 12) * 3, y + 3)
                cr.show_text(label[:12])

            question_active = self.activity["recent_question"]
            line(73, 140, 159, 140, question_active)
            node(48, 140, "You", question_active)
            node(184, 140, "Core")
            for index, (slug, name) in enumerate(self.activity["agents"][:3]):
                y = 90 + index * 64
                active = slug == self.activity["active_agent"]
                line(209, 140, 276, y, active)
                node(301, y, name, active)
            for index, (task_id, status) in enumerate(self.activity["tasks"][:2]):
                y = 115 + index * 95
                active = status in ("queued", "running")
                waiting = status == "awaiting_approval"
                line(209, 140, 355, y, active, waiting)
                node(380, y, task_id, active, waiting)
            cr.set_source_rgb(0.65, 0.79, 0.82)
            cr.set_font_size(11)
            cr.move_to(18, 247)
            cr.show_text("Question: " + (self.activity["question"][:49] or "None recorded"))
            cr.move_to(18, 265)
            task_summary = ", ".join(f"{task_id} {status}" for task_id, status in self.activity["tasks"][:2])
            cr.show_text(f"{(task_summary or 'No tasks')[:40]}  ·  {self.activity['pending']} approvals pending")
            return False

    window = GraphWindow()
    window.show_all()
    Gtk.main()
