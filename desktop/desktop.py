import html
import json
import os
import re
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
STYLE = """
QWidget{background:#f4f6fa;color:#182f42;font:10pt "Microsoft YaHei UI"}
QLabel{background:transparent} QLabel#brand{font:bold 15pt "Segoe UI";color:#f0fbfd}
QLabel#title{font:bold 14pt "Microsoft YaHei UI"} QLabel#meta{color:#5d7487;font-size:9pt}
QWidget#nav,QWidget#nav QLabel,QWidget#nav QListWidget{background:#142b3d;color:#c8dce9}
QWidget#nav QPushButton{background:#223f54;color:white;border:0}
QPushButton,QLineEdit,QComboBox{background:white;border:1px solid #d4dfe8;border-radius:7px;padding:8px 12px}
QPushButton:hover,QWidget#nav QPushButton:hover{background:#dff3ef;color:#0d685e}
QPushButton#go,QWidget#nav QPushButton#go{color:white;background:#08796c;border:none;font-weight:bold}
QPushButton#go:hover{background:#09594e} QPushButton:disabled,QPushButton#go:disabled{color:#889da6;background:#dae3e8}
QTextBrowser,QPlainTextEdit,QListWidget{background:white;border:1px solid #dee6ed;border-radius:9px;padding:8px;selection-background-color:#26796e}
QWidget#nav QListWidget{border:none;padding:0}
QListWidget::item{padding:9px 4px;border-radius:6px}
QListWidget::item:selected{background:#d5ece8;color:#08685c}
QWidget#nav QListWidget::item:selected{background:#305366;color:white}
QTabWidget::pane{border:0}QTabBar::tab{padding:9px;background:transparent;color:#647986}
QTabBar::tab:selected{color:#08796c;border-bottom:2px solid #08796c}
QSplitter::handle{background:#e7edf2}
"""


def pane(name=""):
    w = QWidget()
    w.setObjectName(name)
    v = QVBoxLayout(w)
    v.setContentsMargins(15, 18, 15, 16)
    v.setSpacing(10)
    return w, v


def label(text, tag=""):
    item = QLabel(text)
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(tag)
    item.setWordWrap(True)
    return item


def btn(text, fn, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName("go")
    b.clicked.connect(lambda: fn())
    return b


def row(v, *items):
    h = QHBoxLayout()
    for x in items:
        h.addWidget(x)
    v.addLayout(h)


def browser():
    w = QTextBrowser()
    w.setOpenLinks(False)
    return w


class Desktop(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sesameball   ·   研发工作台")
        self.setWindowIcon(QIcon(str(ROOT / "icon.ico")))
        self.resize(1260, 805)
        self.s = None
        self.busy = False
        self.settings = {}
        self.ids = []
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.consume)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.failed)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.proc.kill)
        split = QSplitter()
        self.setCentralWidget(split)
        nav, n = pane("nav")
        nav.setMinimumWidth(205)
        nav.setMaximumWidth(310)
        n.addWidget(label("◈  Sesameball", "brand"))
        n.addWidget(label("本地研发工作台   /   WSL"))
        n.addSpacing(16)
        n.addWidget(btn("＋  打开项目并新建会话", self.open_project, True))
        n.addWidget(
            btn(
                "同项目新对话", lambda: self.s and self.send("new", root=self.s["root"])
            )
        )
        n.addWidget(btn("检索仓库", self.search))
        n.addSpacing(16)
        n.addWidget(label("最近会话"))
        self.hist = QListWidget()
        self.hist.itemClicked.connect(
            lambda item: self.send("load", id=self.ids[self.hist.row(item)])
        )
        n.addWidget(self.hist, 1)
        row(n, btn("重命名", self.rename), btn("移除", self.remove))
        self.model = label("正在连接 Ubuntu…")
        n.addWidget(self.model)
        n.addWidget(btn("模型设置", self.configure))
        n.addWidget(btn("测试模型连接", lambda: self.send("ping")))
        center, c = pane()
        center.setMinimumWidth(475)
        self.title = label("选择一个项目开始", "title")
        self.mode = QComboBox()
        self.mode.addItems(["单 Agent", "多 Agent"])
        row(c, self.title, self.mode)
        self.location = label("选择 Windows 目录或输入 WSL 绝对路径", "meta")
        c.addWidget(self.location)
        self.chat = browser()
        self.chat.setHtml(
            "<h2>打开代码仓库</h2><p>选择一个 Windows 或 Ubuntu 项目。可以追踪函数调用、解释模块或生成待审批的修改。</p><p>“检索仓库”只在本机运行。发送任务会把相关项目片段、记忆和对话传给你配置的模型。</p>"
        )
        c.addWidget(self.chat, 1)
        self.state = label("正在启动…", "meta")
        c.addWidget(self.state)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText(
            "描述任务，可用 @相对路径 指定文件    Ctrl + Enter 发送"
        )
        self.input.setFixedHeight(92)
        c.addWidget(self.input)
        self.submit = btn("发送任务  ↗", self.ask, True)
        row(
            c,
            btn("项目记忆", self.memory),
            btn("MCP · 统计", lambda: self.send("mcp")),
            btn("提交变更", self.commit),
            self.submit,
        )
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.ask)
        tools, v = pane()
        tools.setMinimumWidth(285)
        self.stats = label("等待任务", "meta")
        v.addWidget(label("项目与执行", "title"))
        v.addWidget(self.stats)
        v.addWidget(btn("导出会话记录", self.export))
        self.tabs = QTabWidget()
        self.tree = QListWidget()
        self.tree.itemDoubleClicked.connect(
            lambda it: self.send("read", file=it.text())
        )
        self.review = browser()
        self.refs = browser()
        self.trace = browser()
        self.resume = btn("恢复中断的模型任务", lambda: self.send("resume"))
        self.resume.hide()
        v.addWidget(self.resume)
        for w, t in [
            (self.tree, "文件"),
            (self.review, "审批"),
            (self.refs, "来源"),
            (self.trace, "执行轨迹"),
        ]:
            self.tabs.addTab(w, t)
        v.addWidget(self.tabs, 1)
        self.approve = btn("批准执行", lambda: self.decide("approve"), True)
        self.reject = btn("拒绝", lambda: self.decide("reject"))
        row(v, self.reject, self.approve)
        v.addWidget(
            label(
                "双击文件预览 · Python 修改会在隔离副本中复测。其他文件批准后直接写入。",
                "meta",
            )
        )
        for w in (nav, center, tools):
            split.addWidget(w)
        split.setSizes([230, 650, 380])
        self.send("start")

    def send(self, op, **kw):
        if self.busy:
            return
        if op not in ("start", "load", "new", "ping", "settings") and not self.s:
            return
        self.op = op
        self.busy = True
        self.buf = b""
        self.answer = None
        self.state.setText("正在处理 · " + op)
        self.buttons()
        path = str(ROOT / "engine.py").replace("\\", "/")
        path = "/mnt/" + path[0].lower() + path[2:]
        launch = [
            "-d",
            "Ubuntu",
            "--cd",
            "/home/sesameball/projects/sesameball",
            "--exec",
        ]
        if os.getenv("SESAMEBELT_UI_TEST"):
            launch += [
                "env",
                "SESAME_HOME=/tmp/sesame-ui-" + os.environ["SESAMEBELT_UI_TEST"],
            ]
        self.proc.start("wsl.exe", launch + [".venv/bin/python", "-u", path])
        req = dict(op=op, id=self.s["id"] if self.s else None)
        req.update(kw)
        self.proc.write((json.dumps(req) + "\n").encode())
        self.proc.closeWriteChannel()
        self.timer.start(600000)

    def buttons(self):
        p = bool(self.s and self.s["pending"])
        self.submit.setEnabled(bool(self.s) and not self.busy and not p)
        self.reject.setEnabled(p and not self.busy)
        self.approve.setEnabled(p and not self.busy)
        self.hist.setEnabled(not self.busy)

    def consume(self):
        self.buf += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "progress" in d:
                self.state.setText(d["progress"])
                self.trace.append(html.escape(d["progress"]))
            else:
                self.answer = d

    def failed(self, error):
        if error == QProcess.FailedToStart:
            self.busy = False
            self.timer.stop()
            self.state.setText("启动失败，请确认已安装 WSL Ubuntu。")
            self.buttons()

    def finished(self, *_):
        self.timer.stop()
        self.consume()
        self.busy = False
        d = self.answer or {
            "error": "后台未响应。请检查 Ubuntu、项目目录和 Python 环境后重试。"
        }
        self.state.setText("就绪")
        if "error" in d:
            self.state.setText(d["error"])
        elif self.op == "settings":
            self.state.setText("设置已保存 · 点击测试模型连接检查可用性")
        if "settings" in d:
            if self.op == "delete":
                self.s = None
                self.title.setText("会话已移除")
                self.location.clear()
                self.input.clear()
                self.stats.clear()
                self.chat.clear()
                self.tree.clear()
                self.review.clear()
                self.refs.clear()
                self.trace.clear()
                self.resume.hide()
            self.settings = d["settings"]
            self.model.setText(
                self.settings["model"]
                + ("  ·  已配置" if d["configured"] else "  ·  未配置")
            )
        if "sessions" in d:
            self.hist.clear()
            self.ids = [i for i, t in d["sessions"]]
            for i, t in d["sessions"]:
                self.hist.addItem(t + "   · " + i[:4])
        if "session" in d:
            self.notes = d.get("notes", "")
            self.s = d["session"]
            self.show_session(d["files"])
        if "info" in d:
            self.popup(d["info"])
        self.buttons()
        if self.op in ("start", "delete") and self.ids:
            self.send("load", id=self.ids[0])

    def show_session(self, files):
        s = self.s
        self.hist.setCurrentRow(self.ids.index(s["id"]))
        self.title.setText(s["title"][:30])
        self.location.setText(s["root"])
        self.tree.clear()
        self.tree.addItems(files)
        self.stats.setText(
            f"{s['seconds']} 秒   ·   {s['tokens']} tokens   ·   复测 {s['round']} 轮"
        )
        self.refs.setPlainText(
            "\n\n".join(
                f"{d['file']}:{d['line']}\n"
                + "   ".join(
                    f"{k} {v}" for k, v in d.get("scores", {}).items() if v is not None
                )
                + "\n"
                + d["text"]
                for d in s.get("sources", [])
            )
            or "尚无检索结果"
        )
        self.trace.setPlainText("\n".join(s.get("trace", [])) or "尚未执行")
        self.resume.setVisible(bool(s.get("can_resume") and not s.get("pending")))
        if self.op in ("new", "load"):
            self.mode.setCurrentIndex(["single", "team"].index(s["mode"]))
            self.input.clear()
        transcript = []
        for role, t in s["messages"]:
            color, name = {
                "user": ("#355ca0", "你"),
                "agent": ("#08796c", "Sesameball"),
                "system": ("#87652a", "执行记录"),
            }[role]
            transcript.append(
                f'<p style="color:{color}"><b>{name}</b></p><div style="white-space:pre-wrap">{html.escape(t)}</div><br>'
            )
        self.chat.setHtml(
            "".join(transcript)
            or "<h3>工作区已连接</h3>输入编程任务或用 @文件路径 指定上下文。模型可以按需搜索和读取代码。"
        )
        bar = self.chat.verticalScrollBar()
        bar.setValue(bar.maximum())
        p = s["pending"]
        if p:
            self.state.setText("等待审批 · 请核对右侧差异")
            self.tabs.setCurrentIndex(1)
            note = (
                "提交信息：" + p["message"]
                if p.get("git")
                else "仅此文件，首次失败后最多再试 3 次。"
                if p["command"]
                else "不运行测试，直接写入。"
            )
            title = (
                "<b>"
                + html.escape(p["file"])
                + "</b><p>"
                + html.escape(p["command"])
                + "</p><p>"
                + html.escape(note)
                + "</p>"
            )
            lines = []
            for raw in p["diff"].splitlines():
                color, bg = {
                    "+": ("#00674d", "#dcf8ea"),
                    "-": ("#992e3a", "#ffe8e8"),
                    "@": ("#355c8c", "#edf4ff"),
                }.get(raw[:1], ("#34495e", "#ffffff"))
                lines.append(
                    f'<div style="color:{color};background-color:{bg};white-space:pre-wrap;font-family:Consolas">{html.escape(raw)}</div>'
                )
            self.review.setHtml(title + "".join(lines))
        else:
            self.review.setPlainText("当前没有待审批操作")
            self.tabs.setCurrentIndex(
                2 if self.op == "index" else 3 if self.op == "ask" else 0
            )

    def ask(self):
        q = self.input.toPlainText().strip()
        if not q or not self.submit.isEnabled():
            return
        self.send("ask", text=q, mode=["single", "team"][self.mode.currentIndex()])
        self.input.clear()

    def decide(self, op):
        if self.s and self.s["pending"]:
            self.send(op, approval=self.s["pending"]["id"])

    def popup(self, t):
        dlg = QDialog(self)
        dlg.resize(710, 500)
        dlg.setWindowTitle("Sesameball · 详情")
        v = QVBoxLayout(dlg)
        w = browser()
        w.setPlainText(t)
        v.addWidget(w)
        dlg.exec()

    def open_project(self):
        if self.busy:
            return
        win = QDialog(self)
        win.setWindowTitle("打开项目")
        v = QVBoxLayout(win)
        v.addWidget(label("输入 WSL 绝对路径，或选择 Windows 项目目录"))
        loc = QLineEdit()
        loc.setMinimumWidth(440)
        loc.setPlaceholderText("/home/sesameball/projects/example")
        v.addWidget(loc)

        def browse():
            p = QFileDialog.getExistingDirectory(win, "选择本地项目目录")
            if p:
                loc.setText(p)

        v.addWidget(
            label(
                "真实模型会收到检索到的代码和最近对话。请勿选择含机密信息的目录。",
                "meta",
            )
        )
        row(v, btn("选择文件夹", browse), btn("打开项目", win.accept, True))
        if not win.exec():
            return
        p = loc.text().strip()
        if p:
            p = re.sub(
                r"^//(?:wsl.localhost|wsl\$)/Ubuntu/",
                "/",
                p.replace(chr(92), "/"),
                flags=re.I,
            )
            self.send("new", root=p)

    def rename(self):
        if self.s and not self.busy:
            t, ok = QInputDialog.getText(
                self, "重命名", "会话标题", text=self.s["title"]
            )
            if ok and t.strip():
                self.send("rename", text=t.strip())

    def remove(self):
        if (
            self.s
            and not self.busy
            and QMessageBox.question(
                self, "确认移除", "移除当前会话及其记忆？工作区文件会保留。"
            )
            == QMessageBox.Yes
        ):
            self.send("delete")

    def export(self):
        s = self.s
        if not s or self.busy:
            return
        name, _ = QFileDialog.getSaveFileName(
            self,
            "记录含代码与测试输出，分享前请脱敏",
            "Sesameball-" + s["id"][:6] + ".md",
            "Markdown (*.md)",
        )
        if not name:
            return
        try:
            lines = [
                "# " + s["title"],
                "最近一次任务 · " + s["mode"] + " · " + self.stats.text(),
                "检索来源 · " + ", ".join(s["refs"]),
            ]
            for role, content in s["messages"]:
                lines.extend(["## " + role, content])
            Path(name).write_text("\n\n".join(lines), encoding="utf8")
            self.state.setText("已导出 " + name)
        except OSError as e:
            self.state.setText(str(e))

    def configure(self):
        win = QDialog(self)
        win.setWindowTitle("模型设置 · OpenAI 兼容协议")
        v = QFormLayout(win)
        fields = {}
        for k, t in [
            ("base_url", "服务地址"),
            ("model", "模型名称"),
            ("key", "API Key"),
        ]:
            w = QLineEdit(self.settings.get(k, ""))
            w.setMinimumWidth(350)
            fields[k] = w
            v.addRow(t, w)
        fields["key"].setEchoMode(QLineEdit.Password)
        fields["key"].setPlaceholderText("原地址可留空沿用，密钥仅保存在本机")
        v.addRow(btn("保存", win.accept, True))
        if win.exec():
            self.send("settings", **{k: w.text().strip() for k, w in fields.items()})

    def search(self):
        if self.s and not self.busy:
            text, ok = QInputDialog.getText(
                self, "检索仓库", "本地检索，不调用外部模型"
            )
            if ok and text.strip():
                self.send("index", text=text.strip())
        elif not self.s:
            self.state.setText("请先打开项目")

    def memory(self):
        if not self.s or self.busy:
            return
        win = QDialog(self)
        win.setWindowTitle("上下文与记忆")
        win.resize(610, 535)
        v = QVBoxLayout(win)
        v.addWidget(label("长期 · 同一项目跨会话共享，每行一条，按相关性召回"))
        notes = QPlainTextEdit(self.notes)
        v.addWidget(notes)
        v.addWidget(label("当前会话 · 每次发送时附加"))
        local = QPlainTextEdit(self.s["memory"])
        v.addWidget(local)
        view = browser()
        view.setPlainText(
            "最近召回\n"
            + "\n".join(self.s.get("recalled", []))
            + "\n\n历史摘要\n"
            + self.s.get("summary", "")
        )
        v.addWidget(view)
        v.addWidget(btn("保存记忆", win.accept, True))
        if win.exec():
            self.send(
                "notes", text=notes.toPlainText(), session_note=local.toPlainText()
            )

    def commit(self):
        if self.s:
            t, ok = QInputDialog.getText(
                self, "申请 Git 提交", "仅提交最近修改的已跟踪文件。填写提交信息"
            )
            if ok and t.strip():
                self.send("commit", text=t.strip())

    def closeEvent(self, event):
        if self.busy and self.op in ("approve", "ask", "settings", "resume"):
            event.ignore()
            self.state.setText("请等待当前任务完成再关闭，避免操作中断。")
            return
        if self.busy:
            self.proc.kill()
            self.proc.waitForFinished(2500)
        event.accept()


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        import uuid

        os.environ["SESAMEBELT_UI_TEST"] = uuid.uuid4().hex
    else:
        os.environ.pop("SESAMEBELT_UI_TEST", None)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = Desktop()
    win.show()
    if "--self-test" in sys.argv:
        from ui_verify import run

        run(win, app)
    sys.exit(app.exec())
