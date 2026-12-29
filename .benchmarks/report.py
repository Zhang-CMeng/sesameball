"""Rebuild tables and verify per-query rankings. Standard library only."""

import csv
import json
import math
from pathlib import Path
from statistics import median

here = Path(__file__).resolve().parent
methods = {
    "baseline": "原版含重排",
    "bm25": "BM25",
    "route": "分流 + 融合",
    "expanded": "分流 + 扩词",
    "fast": "分流 + 扩词 + 融合",
}
runs = {}
targets = {}
for split in ("dev", "check"):
    for file, line, kw, nl in csv.reader(
        (here / (split + ".tsv")).read_text("utf-8").splitlines(), delimiter="\t"
    ):
        for kind, q in [("kw", kw), ("nl", nl)]:
            targets[q] = split, kind, file, int(line)
assert len(targets) == 80
for key in methods:
    rows = [
        json.loads(s) for s in (here / (key + ".jsonl")).read_text("utf-8").splitlines()
    ]
    assert len(rows) == 80
    runs[key] = {r["query"]: r for r in rows}
    assert runs[key].keys() == targets.keys()
    for q, r in runs[key].items():
        assert targets[q] == (r["split"], r["kind"], r["file"], r["line"])
        assert r["gold"] == runs["baseline"][q]["gold"]
        assert r["pos"] == next(
            (
                j
                for j, (file, line) in enumerate(r["top"], 1)
                if file == r["file"] and line in r["gold"]
            ),
            0,
        )

with (here / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
    out = csv.writer(f, lineterminator="\n")
    out.writerow(
        ["split", "kind", "query", "target", *methods, *[k + "_ms" for k in methods]]
    )
    for q, (split, kind, file, line) in targets.items():
        out.writerow(
            [
                split,
                kind,
                q,
                f"{file}:{line}",
                *[runs[k][q]["pos"] or "-" for k in methods],
                *[runs[k][q]["ms"] for k in methods],
            ]
        )


def hit(r, k=5):
    return 0 < r["pos"] <= k


lines = [
    "# 代码定位检索评测\n",
    "[方法与复现](README.md) · [逐题名次和用时](comparison.csv)\n",
]
for split, title in [
    ("check", "新增验证题"),
    ("dev", "开发题"),
    ("all", "合并结果（含开发题）"),
]:
    qs = [q for q, x in targets.items() if split == "all" or x[0] == split]
    lines.extend(
        [
            f"## {title} · {len(qs)} 条\n",
            "|方法|关键词前五|中文前五|Recall@5|Top 6|MRR@10|中位 ms|P95 ms|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for k, name in methods.items():
        rows = [runs[k][q] for q in qs]
        n = len(rows)
        kw, nl = [sum(hit(r) for r in rows if r["kind"] == g) for g in ["kw", "nl"]]
        mrr = sum(1 / r["pos"] for r in rows if hit(r, 10)) / n
        ms = sorted(r["ms"] for r in rows)
        p95 = ms[math.ceil(n * 0.95) - 1]
        lines.append(
            f"|{name}|{kw}/{n // 2}|{nl}/{n // 2}|{(kw + nl) / n:.1%}|{sum(hit(r, 6) for r in rows)}/{n}|{mrr:.3f}|{median(ms):.2f}|{p95:.2f}|"
        )
    diff = [int(hit(runs["fast"][q])) - int(hit(runs["baseline"][q])) for q in qs]
    lines.append(
        f"\n新版相对原版新增 {diff.count(1)} 条前五命中，丢失 {diff.count(-1)} 条。\n"
    )
lines.extend(
    [
        "## 新增验证题中新版的未命中项\n",
        "— 表示前 12 未命中。\n",
        "|查询|原版名次|新版名次|新版首个片段|",
        "|---|---:|---:|---|",
    ]
)
for q, r in runs["fast"].items():
    if r["split"] == "check" and not hit(r):
        first = ":".join(map(str, r["top"][0])) if r["top"] else "—"
        lines.append(
            f"|{q}|{runs['baseline'][q]['pos'] or '—'}|{r['pos'] or '—'}|{first}|"
        )
(here / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
