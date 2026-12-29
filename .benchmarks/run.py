"""Compare retrieval on the same exported repository. Run from the project root."""

import argparse
import csv
import importlib
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("corpus", type=Path)
parser.add_argument(
    "variant", choices=["baseline", "fast", "bm25", "route", "expanded"]
)
parser.add_argument("--dev-only", action="store_true")
args = parser.parse_args()
root = args.corpus.resolve()
here = Path(__file__).resolve().parent
sys.path.insert(
    0, str((root if args.variant == "baseline" else here.parent) / "desktop")
)
tmp = tempfile.TemporaryDirectory()
os.environ["SESAME_HOME"] = tmp.name
engine = importlib.import_module("engine")
r = importlib.import_module("retrieval")

logs = []
corpus = r.Corpus(engine, root, logs.append)
assert len(corpus.chunks) == 227
corpus.scope = "eval:" + r.digest(
    "\n".join(x["file"] + "\n" + x["text"] for x in corpus.chunks)
)
jobs = []
seen = set()
for split in ("dev", "check"):
    with (here / (split + ".tsv")).open(encoding="utf-8") as f:
        for file, line, kw, nl in csv.reader(f, delimiter="\t"):
            line = int(line)
            assert (file, line) not in seen
            seen.add((file, line))
            target = (root / file).read_text().splitlines()[line - 1]
            assert target.strip()
            gold = []
            for x in corpus.chunks:
                lines = x["text"].splitlines()
                j = line - x["line"]
                if x["file"] == file and 0 <= j < len(lines) and lines[j] == target:
                    gold.append(x["line"])
            assert gold
            for kind, query in (("kw", kw), ("nl", nl)):
                jobs.append((split, kind, query, file, line, gold))
assert len(jobs) == 80
random.Random(42).shuffle(jobs)
options = {} if args.variant == "baseline" else {"strategy": args.variant}
corpus.find("数据库连接 warmup", **options)
if args.dev_only:
    jobs = [j for j in jobs if j[0] == "dev"]
folder = Path(tmp.name) if args.dev_only else here
stats = {"kw": [], "nl": []}
with (folder / (args.variant + ".jsonl")).open("w", encoding="utf-8") as out:
    for i, (split, kind, q, file, line, gold) in enumerate(jobs, 1):
        logs.clear()
        start = time.perf_counter()
        hits = corpus.find(q, 12, **options)
        ms = (time.perf_counter() - start) * 1000
        assert not any("不可用" in s for s in logs), logs
        if args.variant == "baseline":
            assert all(x["scores"]["rank"] is not None for x in hits)
        pos = next(
            (
                j
                for j, x in enumerate(hits, 1)
                if x["file"] == file and x["line"] in gold
            ),
            0,
        )
        row = {
            "split": split,
            "kind": kind,
            "query": q,
            "file": file,
            "line": line,
            "gold": gold,
            "pos": pos,
            "ms": round(ms, 3),
            "top": [[x["file"], x["line"]] for x in hits],
        }
        print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
        stats[kind].append(int(0 < pos <= 5))
        if args.dev_only and kind == "nl":
            print(line, pos, hits[0]["file"] if hits else "-")
print(args.variant, {k: sum(v) for k, v in stats.items()})
