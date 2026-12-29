"""Offline tests; no model downloads or database needed."""

import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import retrieval as r


class Files:
    @staticmethod
    def files(root):
        return sorted(p.name for p in root.iterdir())

    path = staticmethod(lambda root, name: root / name)
    read = staticmethod(lambda f: f.read_text(encoding="utf-8"))


class Search(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name, text in [
            ("guide.md", "手册 如何设置请求超时"),
            ("a.py", "request(timeout=3)"),
            ("b.py", "def parse_item(): pass"),
        ]:
            (root / name).write_text(text, encoding="utf-8")
        self.logs = []
        self.c = r.Corpus(Files, root, self.logs.append)

    def test_index(self):
        index = r.LexicalIndex(["a a", "b c"])
        self.assertAlmostEqual(index.score(["a"])[0], math.log(2) * 2 * 2.5 / 3.5)
        self.assertEqual(index.score(["b"]), [0, math.log(2)])
        self.assertEqual(r.bm25("a", []), [])

    def test_keyword_and_docs(self):
        with patch.object(r, "dense") as dense:
            self.assertEqual(self.c.find("parse_item")[0]["file"], "b.py")
            self.assertEqual(self.c.find("手册 超时")[0]["file"], "guide.md")
            self.assertEqual(self.c.find("  "), [])
            self.assertEqual(self.c.find("parse_item", 0), [])
            dense.assert_not_called()

    def test_fallback(self):
        with patch.object(r, "dense", side_effect=RuntimeError):
            hits = self.c.find("如何设置请求超时")
            self.assertEqual(hits[0]["file"], "a.py")
            self.assertTrue(any("回退" in s for s in self.logs))
            self.assertIsNone(hits[0]["scores"]["cos"])

    def test_fusion(self):
        with patch.object(r, "dense", return_value=([0.3, 0.8], 0)) as dense:
            hits = self.c.find("如何设置请求超时")
            self.assertEqual(len(dense.call_args.args[2]), 2)
            self.assertEqual(len(dense.call_args.args[3]), 3)
            self.assertEqual([x["file"] for x in hits], ["a.py", "b.py", "guide.md"])
            self.assertEqual(self.c.find("如何设置请求超时", 1), hits[:1])

    def test_no_literal_match(self):
        with patch.object(r, "dense", return_value=([0.2, 0.8], 0)):
            self.assertEqual(self.c.find("unseen")[0]["file"], "b.py")


if __name__ == "__main__":
    unittest.main()
