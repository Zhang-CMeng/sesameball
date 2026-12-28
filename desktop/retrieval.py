"""Local BM25 + BGE/pgvector + reciprocal rank fusion + cross encoder."""

import collections
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
HOME = Path.home() / ".local/share/sesameball-desktop"
sys.path.append(str(HOME / "deps"))
CACHE = Path(os.environ.get("SESAME_HOME", HOME))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@lru_cache(maxsize=1)
def pg():
    import psycopg

    pkg = HOME / "pgpkg/usr"
    data = HOME / "pgdata"
    env = dict(
        os.environ,
        LD_LIBRARY_PATH=str(pkg / "lib/x86_64-linux-gnu"),
        LC_ALL="C",
        LANG="C",
    )

    def run(binary, *args):
        p = subprocess.run(
            [pkg / "lib/postgresql/18/bin" / binary, *args],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=45,
            text=True,
        )
        if p.returncode:
            raise RuntimeError(p.stdout[-500:])

    if not (data / "PG_VERSION").exists():
        run(
            "initdb",
            "-D",
            data,
            "-E",
            "UTF8",
            "--locale=C",
            "--auth-local=peer",
            "--auth-host=reject",
            "--no-instructions",
        )
        with (data / "postgresql.conf").open("a") as f:
            f.write(
                f"\nlisten_addresses = ''\nunix_socket_directories = '{data}'\nunix_socket_permissions = 0700\njit = off\n"
            )

    def connect():
        return psycopg.connect(
            host=str(data), dbname="postgres", connect_timeout=3, autocommit=True
        )

    try:
        c = connect()
    except psycopg.OperationalError:
        run("pg_ctl", "-D", data, "-l", HOME / "pg.log", "-w", "start")
        c = connect()
    c.execute("CREATE EXTENSION IF NOT EXISTS vector")
    c.execute(
        "CREATE TABLE IF NOT EXISTS sesame_vectors (scope text, key text, v vector(512), PRIMARY KEY(scope,key))"
    )
    return c


@lru_cache(maxsize=2)
def model(kind):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    p = HOME / "models" / kind
    expected = {
        "embed": (
            24010842,
            "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
        ),
        "rank": (
            279301077,
            "dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244",
        ),
    }
    fn = p / "model_quantized.onnx"
    size, sha = expected[kind]
    if fn.stat().st_size != size:
        raise ValueError("模型下载不完整")
    with fn.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("模型校验失败")
    tok = Tokenizer.from_file(str(p / "tokenizer.json"))
    tok.enable_truncation(max_length=384)
    tok.enable_padding(pad_id=tok.token_to_id("<pad>") or 0)
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    opt.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(p / "model_quantized.onnx"),
        sess_options=opt,
        providers=["CPUExecutionProvider"],
    )
    return tok, session


def infer(kind, inputs):
    import numpy as np

    tok, session = model(kind)
    result = []
    for start in range(0, len(inputs), 8):
        batch = tok.encode_batch(inputs[start : start + 8])
        fields = {
            "input_ids": "ids",
            "attention_mask": "attention_mask",
            "token_type_ids": "type_ids",
        }
        data = {
            x.name: np.array(
                [getattr(b, fields[x.name]) for b in batch], dtype=np.int64
            )
            for x in session.get_inputs()
        }
        a = session.run(None, data)[0]
        if kind == "embed":
            if a.ndim == 3:
                a = a[:, 0, :]
            a = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
            if a.shape[-1] != 512:
                raise ValueError(str(a.shape))
            result.extend(a.tolist())
        else:
            result.extend(a.reshape(len(batch), -1)[:, -1].tolist())
    return result


def words(text):
    text = re.sub("([a-z])([A-Z])", r"\1 \2", text).lower()
    items = re.findall("[a-z0-9]+|[\u4e00-\u9fff]+", text)
    for x in items:
        if x[0].isascii():
            yield x
        else:
            yield from x
            yield from (x[i : i + 2] for i in range(len(x) - 1))


def bm25(query, docs, k1=1.5, b=0.75):
    query = set(words(query))
    counts = [collections.Counter(words(d)) for d in docs]
    n = len(docs)
    lengths = [sum(c.values()) for c in counts]
    avg = sum(lengths) / max(1, n) or 1
    df = collections.Counter(w for c in counts for w in query.intersection(c))
    return [
        sum(
            math.log(1 + (n - df[k] + 0.5) / (df[k] + 0.5))
            * c[k]
            * (k1 + 1)
            / (c[k] + k1 * (1 - b + b * size / avg))
            for k in query.intersection(c)
        )
        for c, size in zip(counts, lengths)
    ]


def dense(scope, query, docs, corpus):
    db = pg()
    keys = [digest(t) for t in docs]
    exists = {
        r[0]
        for r in db.execute("SELECT key FROM sesame_vectors WHERE scope=%s", (scope,))
    }
    missing = {k: t for k, t in zip(keys, docs) if k not in exists}
    if missing:
        with db.transaction():
            with db.cursor() as cur:
                for start in range(0, len(missing), 32):
                    part = list(missing)[start : start + 32]
                    vs = infer("embed", [missing[k] for k in part])
                    cur.executemany(
                        "INSERT INTO sesame_vectors VALUES(%s,%s,%s::vector) ON CONFLICT DO NOTHING",
                        [(scope, k, json.dumps(v)) for k, v in zip(part, vs)],
                    )
    v = infer("embed", ["为这个句子生成表示以用于检索相关文章：" + query])[0]
    with db.transaction():
        db.execute(
            "DELETE FROM sesame_vectors WHERE scope=%s AND NOT (key=ANY(%s))",
            (scope, [digest(t) for t in corpus]),
        )
        rows = db.execute(
            "SELECT key,1-(v <=> %s::vector) AS sim FROM sesame_vectors WHERE scope=%s AND key=ANY(%s) ORDER BY sim DESC LIMIT 24",
            (json.dumps(v), scope, keys),
        ).fetchall()
    scores = dict(rows)
    return [scores.get(k, -1) for k in keys], len(missing)


def rank(scope, query, texts, limit, log):
    if not texts:
        return []
    lexical = bm25(query, texts)
    candidates = sorted(range(len(texts)), key=lambda i: -lexical[i])
    top = candidates[:256]
    fused = collections.Counter()

    def merge(ids):
        for n, i in enumerate(ids, 1):
            fused[i] += 1 / (60 + n)

    merge([i for i in top[:24] if lexical[i] > 0])
    dense_scores = {}
    try:
        ds, added = dense(scope, query, [texts[i] for i in top], texts)
        dense_scores = dict(zip(top, ds))
        merge(sorted(top, key=lambda i: -dense_scores[i])[:24])
        log(f"BM25 {len(texts)} 块 · pgvector {len(top)} 块 · 新编码 {added} · RRF")
    except Exception as ex:
        log("向量不可用，回退 BM25 · " + type(ex).__name__)
    shortlist = sorted(fused, key=lambda i: (-fused[i], i))[:12] or top[:limit]
    score = {}
    try:
        score = dict(
            zip(
                shortlist,
                infer("rank", [(query[:450], texts[i][:1400]) for i in shortlist]),
            )
        )
        shortlist.sort(key=lambda i: -score[i])
        log(f"BGE 重排 {len(shortlist)} 块")
    except Exception as ex:
        log("重排不可用，保留融合顺序 · " + type(ex).__name__)
    return [
        (
            i,
            dict(
                bm25=round(lexical[i], 3),
                cos=round(dense_scores[i], 3) if i in dense_scores else None,
                rrf=round(fused[i], 5),
                rank=round(score[i], 3) if i in score else None,
            ),
        )
        for i in shortlist[:limit]
    ]


class Corpus:
    def __init__(self, api, root, log):
        self.chunks = []
        self.log = log
        self.scope = "repo:" + digest(str(root))
        size = 0
        for name in api.files(root):
            try:
                lines = api.read(api.path(root, name)).splitlines()
            except (OSError, ValueError, AttributeError):
                continue
            for i in range(0, len(lines), 32):
                text = "\n".join(lines[i : i + 40])[:2200]
                self.chunks.append(dict(file=name, line=i + 1, text=text))
                size += len(text)
            if size >= 3000000:
                break

    def find(self, q, limit=6):
        hits = rank(
            self.scope,
            q,
            [d["file"] + "\n" + d["text"] for d in self.chunks],
            limit,
            self.log,
        )
        return [dict(self.chunks[i], scores=sc) for i, sc in hits]
