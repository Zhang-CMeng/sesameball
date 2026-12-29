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


class LexicalIndex:
    """One immutable set of term frequencies per corpus, reused across queries."""

    def __init__(self, docs):
        self.postings = collections.defaultdict(list)
        self.lengths = []
        for i, text in enumerate(docs):
            counts = collections.Counter(words(text))
            self.lengths.append(sum(counts.values()))
            for term, freq in counts.items():
                self.postings[term].append((i, freq))
        self.avg = sum(self.lengths) / max(1, len(self.lengths)) or 1

    def score(self, terms, k1=1.5, b=0.75):
        n = len(self.lengths)
        scores = [0.0] * n
        for term in sorted(set(terms)):
            rows = self.postings.get(term, ())
            idf = math.log(1 + (n - len(rows) + 0.5) / (len(rows) + 0.5))
            for i, freq in rows:
                norm = 1 - b + b * self.lengths[i] / self.avg
                scores[i] += idf * freq * (k1 + 1) / (freq + k1 * norm)
        return scores


def bm25(query, docs, k1=1.5, b=0.75):
    return LexicalIndex(docs).score(words(query), k1, b)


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
            {
                "bm25": round(lexical[i], 3),
                "cos": round(dense_scores[i], 3) if i in dense_scores else None,
                "rrf": round(fused[i], 5),
                "rank": round(score[i], 3) if i in score else None,
            },
        )
        for i in shortlist[:limit]
    ]


# General programming vocabulary, not tied to particular paths or line numbers.
_VOCAB = {
    "内存": "memory resource limit",
    "限制": "limit max",
    "超时": "timeout",
    "失败": "fail failed error",
    "重试": "retry attempts",
    "尝试": "attempts retry",
    "测试": "test tests unittest",
    "单元测试": "unittest",
    "修复": "fix patch",
    "审查": "review",
    "修改": "change edit",
    "提交": "git commit",
    "删除": "delete remove",
    "保存": "save write",
    "写入": "write",
    "读取": "read",
    "路径": "path",
    "文件": "file",
    "目录": "directory dir",
    "连接": "connect connection socket",
    "双向": "websocket",
    "请求": "request",
    "响应": "response",
    "发送": "send",
    "消息": "message messages",
    "工具": "tool tools",
    "调用": "call",
    "参数": "args arguments",
    "配置": "config settings",
    "密钥": "key",
    "隐藏": "mask",
    "会话": "session sessions",
    "对话": "chat session",
    "标题": "title",
    "唯一": "uuid unique",
    "编号": "id",
    "历史": "history",
    "裁剪": "trim",
    "模型": "model",
    "用量": "usage tokens",
    "累计": "total",
    "解析": "parse",
    "函数": "function def",
    "语法树": "ast",
    "启动": "start launch",
    "进程": "process",
    "解释器": "python",
    "执行": "run execute",
    "命令": "command",
    "终端": "shell",
    "暂停": "interrupt pause",
    "确认": "confirm approve",
    "审批": "approve approval",
    "向量": "vector",
    "相似": "similarity sim",
    "数据库": "db sql",
    "排序": "sort rank",
    "名次": "rank",
    "分数": "score scores",
    "片段": "chunk chunks",
    "行数": "lines",
    "笔记": "notes",
    "召回": "recall",
    "抓取": "fetch",
    "脚本": "script",
    "样式": "style",
    "段落": "paragraph",
    "缓存": "cache",
    "登录": "login",
    "密码": "password",
    "异常": "exception",
    "上传": "upload",
    "下载": "download",
    "任务": "task",
    "队列": "queue",
}


def query_kind(q):
    if re.search(r"说明书|手册|文档里|文档中|教程|\breadme\b|\.md\b", q, re.IGNORECASE):
        return "docs"
    if len(re.findall(r"[\u4e00-\u9fff]", q)) >= 5:
        return "natural"
    if len(q.split()) >= 5 and not re.search(r"[_()=]", q):
        return "natural"
    return "keyword"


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
                self.chunks.append({"file": name, "line": i + 1, "text": text})
                size += len(text)
            if size >= 3000000:
                break

        self.texts = [d["file"] + "\n" + d["text"] for d in self.chunks]
        self.index = LexicalIndex(self.texts)
        self.notes = {
            i
            for i, d in enumerate(self.chunks)
            if Path(d["file"]).suffix.lower() in {".md", ".txt"}
        }

    def find(self, q, limit=6, *, strategy="fast"):
        if not self.texts or limit <= 0 or not q.strip():
            return []
        if strategy == "legacy":
            hits = rank(self.scope, q, self.texts, limit, self.log)
            return [dict(self.chunks[i], scores=sc) for i, sc in hits]
        if strategy not in {"bm25", "route", "expanded", "fast"}:
            raise ValueError("Unknown retrieval strategy")
        kind = query_kind(q)
        raw = self.index.score(words(q))
        scores = raw
        ids = list(range(len(raw)))
        cos = {}
        fusion = {}
        if strategy != "bm25" and (
            kind == "natural" or (kind == "keyword" and not any(raw))
        ):
            code = [i for i in ids if i not in self.notes]
            if strategy in {"expanded", "fast"}:
                extra = [v for k, v in _VOCAB.items() if k in q]
                terms = [w for w in words(q) if w.isascii() or len(w) > 1]
                scores = self.index.score(terms + " ".join(extra).split())
                if not any(scores[i] for i in code):
                    scores = raw
            candidates = sorted(code, key=lambda i: -scores[i])[:256]
            if candidates and strategy in {"route", "fast"}:
                try:
                    values, added = dense(
                        self.scope, q, [self.texts[i] for i in candidates], self.texts
                    )
                    cos = {i: s for i, s in zip(candidates, values) if s > -1}
                    self.log(f"pgvector {len(candidates)} 块 · 新编码 {added}")
                except Exception as ex:
                    self.log("向量不可用，回退词法检索 · " + type(ex).__name__)
            for n, i in enumerate(candidates[:24], 1):
                if scores[i] > 0:
                    fusion[i] = 1 / (10 + n)
            for n, i in enumerate(sorted(cos, key=cos.get, reverse=True)[:24], 1):
                fusion[i] = fusion.get(i, 0) + 0.25 / (10 + n)
            ids = sorted(fusion, key=lambda i: (-fusion[i], i))
            docs = sorted((i for i in self.notes if raw[i]), key=lambda i: (-raw[i], i))
            ids.extend(docs)
        else:
            ids = sorted((i for i in ids if raw[i]), key=lambda i: -raw[i])
            if strategy != "bm25" and kind == "docs":
                ids.sort(key=lambda i: i not in self.notes)
        self.log(f"检索 {strategy} · {kind} · {len(raw)} 块")
        return [
            dict(
                self.chunks[i],
                scores={
                    "bm25": round(scores[i], 3),
                    "cos": round(cos[i], 3) if i in cos else None,
                    "rrf": round(fusion[i], 5) if i in fusion else None,
                    "rank": None,
                },
            )
            for i in ids[:limit]
        ]
