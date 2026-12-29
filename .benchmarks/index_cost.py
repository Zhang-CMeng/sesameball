"""Time fresh Corpus construction on the same snapshot with warm filesystem caches."""

import importlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
here = Path(__file__).resolve().parent
assert mode in {"baseline", "fast"}
sys.path.insert(0, str((root if mode == "baseline" else here.parent) / "desktop"))
tmp = tempfile.TemporaryDirectory()
os.environ["SESAME_HOME"] = tmp.name
engine = importlib.import_module("engine")
retrieval = importlib.import_module("retrieval")
times = []
for _ in range(11):
    start = time.perf_counter()
    corpus = retrieval.Corpus(engine, root, print)
    times.append(round((time.perf_counter() - start) * 1000, 3))
    assert len(corpus.chunks) == 227
    del corpus
(here / f"index-{mode}.json").write_text(json.dumps(times[1:]) + "\n", encoding="utf-8")
print(mode, "build ms", median(times[1:]))
