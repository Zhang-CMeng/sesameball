"""Exercise retry, stale approvals, and scoped Git commits without network or real projects."""

import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory() as d:
    os.environ["SESAME_HOME"] = d
    import engine as e

    e.emit = lambda **kw: None

    import agent_flow
    from retrieval import Corpus

    def setup():
        r = Path(tempfile.mkdtemp(dir=d))
        (r / "quality.py").write_text(
            "def needs_review(score, threshold=0.8):\n    return score > threshold\n"
        )
        (r / "SPEC.md").write_text("boundary included")
        (r / "test_case.py").write_text(
            "import unittest\nfrom quality import needs_review\nclass Test(unittest.TestCase):\n    def test_value(self):self.assertTrue(needs_review(.8))\n"
        )
        e.main(dict(op="new", root=str(r)))
        s = e.load(e.sessions()[0][0])
        s.update(query="Q-17", mode="single")
        root = Path(s["root"])
        old = (root / "quality.py").read_text()

        def mock(s, *args, **kw):
            return dict(
                answer="proposed",
                file="quality.py",
                content=old.replace("> threshold", "> 0.9"),
            )

        with patch.object(
            agent_flow,
            "run",
            lambda api, s, *a: s.update(editable=["quality.py"]) or mock(s),
        ):
            e.plan(s)
        e.save(s)
        return s, root, old

    def approve(s):
        e.main(dict(id=s["id"], op="approve", approval=s["pending"]["id"]))
        return e.load(s["id"])

    s, r, old = setup()

    def proposal(body, file="quality.py"):
        return dict(answer="retry", file=file, content=body)

    with patch.object(
        agent_flow, "run", side_effect=[proposal(old + "# " + str(i)) for i in range(3)]
    ) as fn:
        out = approve(s)
        assert (
            fn.call_count == 3
            and out["round"] == 4
            and out["pending"]["id"] != s["pending"]["id"]
            and (r / "quality.py").read_text() == old
        ), out
        print("PASS 1+3 cap, source unchanged")
    s, r, old = setup()
    with patch.object(agent_flow, "run", return_value=proposal("x=1", "extra.py")):
        out = approve(s)
        assert out["pending"]["file"] == "extra.py" and not (r / "extra.py").exists()
        print("PASS changed scope paused")
    s, r, old = setup()
    (r / "quality.py").write_text("# user edit")
    out = approve(s)
    assert (r / "quality.py").read_text() == "# user edit" and "已改变" in out[
        "messages"
    ][-1][1]
    print("PASS stale proposal")
    s, r, old = setup()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(r), *args], text=True)

    git("init", "-q")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "test@example.invalid")
    git("add", "quality.py")
    git("commit", "-qm", "fixture")
    git("add", "SPEC.md")
    with patch.object(
        agent_flow,
        "run",
        return_value=proposal(old.replace("> threshold", ">= threshold")),
    ):
        out = approve(s)
        assert out["round"] == 2 and out["last"]
    e.main(dict(op="commit", id=s["id"], text="check threshold"))
    out = e.load(s["id"])
    assert (
        out["pending"]["git"] and git("log", "-1", "--format=%s").strip() == "fixture"
    )
    out = approve(out)
    assert (
        git("log", "-1", "--format=%s").strip() == "check threshold"
        and git("diff", "--cached", "--name-only").strip() == "SPEC.md"
    )
    print("PASS successful recovery and separate Git approval")
    (r / "link.py").symlink_to(r / "quality.py")
    for n in (
        "../other.py",
        ".env",
        "link.py",
        "/tmp/out.py",
        "sesameball_config.json",
    ):
        try:
            e.path(r, n)
        except ValueError:
            continue
        raise AssertionError(n)
    print("PASS path constraints")
    i = s["id"]
    e.main(dict(op="rename", id=i, text="B-12"))
    assert e.load(i)["title"] == "B-12"
    e.main(dict(op="delete", id=i))
    assert i not in dict(e.sessions())
    print("PASS rename/delete")
    with tempfile.TemporaryDirectory(
        dir=Path(__file__).parent, prefix="中文 目录"
    ) as win:
        w = Path(win)
        (w / "main.py").write_text('print("demo")\n')
        name = subprocess.check_output(["wslpath", "-w", str(w)], text=True).strip()
        e.main(dict(op="new", root=name))
        s = e.load(e.sessions()[0][0])
        assert (
            Path(s["root"]) == w
            and Corpus(e, w, print).find("demo")[0]["file"] == "main.py"
        )
        print("PASS Windows path and source retrieval")
    e.main(
        dict(
            op="settings",
            model="fixture",
            base_url="http://localhost:8900/v1",
            key="example-only",
        )
    )
    assert e.config()["base_url"] == "http://localhost:8900/v1"
    print("PASS isolated model settings")
