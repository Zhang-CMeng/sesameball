"""Exercise the actual Qt event loop and WSL IPC against an isolated session."""

import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton


def run(win, app):
    result = Path.cwd() / "ui-result.txt"
    started = time.monotonic()

    def click(title):
        matches = [b for b in win.findChildren(QPushButton) if b.text() == title]
        assert matches and matches[0].isEnabled(), title
        matches[0].click()

    def tasks():
        assert win.settings.get("model") and not win.ids, win.state.text()
        with_temp = tempfile.TemporaryDirectory()
        root = Path(with_temp.name)
        for name in ["retrieval.py", "agent_flow.py", "engine.py"]:
            (root / name).write_bytes(Path(__file__).with_name(name).read_bytes())
        win.send("new", root=str(root))
        yield "created"
        assert win.s and win.tree.count() >= 3, win.state.text()
        win.send("index", text="pgvector dense")
        yield "index"
        assert "retrieval.py" in win.refs.toPlainText(), win.refs.toPlainText()
        win.grab().save(str(Path.cwd() / "review.png"))
        win.send("notes", text="本项目使用 pgvector", session_note="中文回答")
        yield "notes"
        assert win.notes == "本项目使用 pgvector"
        click("MCP · 统计")
        yield "mcp"
        assert "MCP" in win.chat.toPlainText(), win.chat.toPlainText()
        win.grab().save(str(Path.cwd() / "result.png"))
        win.send("rename", text="代码检索验收")
        yield "rename"
        assert win.s["title"] == "代码检索验收"
        win.send("delete")
        yield "delete"
        assert not win.ids and not win.s

    steps = tasks()

    def tick():
        try:
            if time.monotonic() - started > 120:
                raise TimeoutError(win.state.text())
            if not win.busy:
                result.write_text(next(steps), encoding="utf8")
            QTimer.singleShot(200, tick)
        except StopIteration:
            result.write_text(
                "PASS Qt + WSL + index + notes + MCP + rename/delete", encoding="utf8"
            )
            app.exit(0)
        except Exception:
            result.write_text(traceback.format_exc(), encoding="utf8")
            app.exit(1)

    QTimer.singleShot(100, tick)
