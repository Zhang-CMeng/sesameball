"""Run in WSL. Only 'live' uses a remote model with temporary test code."""

import json
import os
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as d:
    os.environ["SESAME_HOME"] = d
    import engine as e
    import agent_flow as flow

    e.emit = lambda **kw: None
    root = Path(d) / "src"
    root.mkdir()
    f = root / "slug.py"
    old = "def slug(text):\n    return text.lower()\n"
    f.write_text(old)
    (root / "test_slug.py").write_text(
        "import unittest\nfrom slug import slug\nclass Test(unittest.TestCase):\n    def test_slug(self):self.assertEqual(slug(' A '),'a')\n"
    )

    def new():
        e.main(dict(op="new", root=str(root)))
        return e.sessions()[0][0]

    first = new()
    e.main(
        dict(
            op="notes", id=first, text="slug 函数要保留小写转换", session_note="private"
        )
    )
    i = new()
    assert i != first and not e.load(i)["memory"]
    live = "live" in sys.argv
    if not live:

        def respond(s, user, system, *args):
            if "调度" in system:
                return {"route": "research"}
            return {"pass": True} if "审查" in system else "check slug"

        e.call = respond
        seq = iter(
            [
                ("search_code", dict(query="slug")),
                None,
                ("mcp_project_metrics", {}),
                ("read_file", dict(file="slug.py")),
                (
                    "propose_patch",
                    dict(
                        file="slug.py",
                        content=old.replace("text.lower", "text.strip().lower"),
                        answer="done",
                    ),
                ),
            ]
        )

        def reply(api, s, history, specs):
            item = next(seq)
            if item is None:
                raise RuntimeError("interrupted")
            name, args = item
            return dict(
                role="assistant",
                content="",
                tool_calls=[
                    dict(
                        id=name,
                        type="function",
                        function=dict(name=name, arguments=json.dumps(args)),
                    )
                ],
            )

        flow.complete = reply
    e.main(
        dict(
            op="ask",
            id=i,
            mode="team",
            text="请用 search_code 检索 slug，调用 mcp_python_symbols 查看 slug.py 的函数，再 read_file 读取 slug.py。用 propose_patch 修复 slug 忽略首尾空白的问题，保留小写转换，不改测试。",
        )
    )
    s = e.load(i)
    if not live:
        assert s.get("can_resume") and "interrupted" in str(s["messages"]), s[
            "messages"
        ][-1]
        e.main(dict(op="resume", id=i))
        s = e.load(i)
    print(s["trace"])
    assert s["recalled"] and s["pending"] and f.read_text() == old, s["messages"][-1]
    e.main(dict(op="approve", id=i, approval=s["pending"]["id"]))
    assert not e.load(i)["pending"] and "strip" in f.read_text(), e.load(i)["messages"][
        -1
    ]
    print("PASS team, memory, approval, tests", "live" if live else "checkpoint")
