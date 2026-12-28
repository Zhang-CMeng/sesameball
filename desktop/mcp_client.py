"""Local MCP stdio client for a read-only project metrics server."""

import json
import subprocess
import sys
from pathlib import Path


def request(root, name=None, args=None):
    requests = [
        dict(
            id=1,
            method="initialize",
            params={
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "sesame", "version": "1"},
            },
        ),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/list", params={}),
        dict(
            id=3,
            method="tools/call",
            params={"name": name, "arguments": args or {}},
        ),
    ]
    with subprocess.Popen(
        [sys.executable, __file__, "serve", str(root)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as p:
        try:
            for req in requests:
                print(json.dumps(dict(jsonrpc="2.0", **req)), file=p.stdin, flush=True)
                if "id" not in req:
                    continue
                reply = json.loads(p.stdout.readline())
                if reply.get("id") != req["id"] or "result" not in reply:
                    raise RuntimeError("MCP response error")
                if req["id"] == 2:
                    tools = reply["result"]["tools"]
                    if name is None:
                        return tools
                    if not any(t["name"] == name for t in tools):
                        raise ValueError("工具不可用")
            return reply["result"]["content"][0]["text"]
        finally:
            p.stdin.close()


def inspect_repo(root):
    return request(root, "project_metrics")


if __name__ == "__main__":
    import ast
    import collections

    from engine import files, path, read

    root = Path(sys.argv[2])
    for line in sys.stdin:
        r = json.loads(line)
        if "id" not in r:
            continue
        if r["method"] == "initialize":
            v = dict(
                protocolVersion="2025-06-18",
                capabilities={"tools": {}},
                serverInfo={"name": "repo-stats", "version": "1"},
            )
        elif r["method"] == "tools/list":
            v = dict(
                tools=[
                    dict(
                        name="project_metrics",
                        description="Project file and line counts",
                        inputSchema={"type": "object", "properties": {}},
                    ),
                    dict(
                        name="python_symbols",
                        description="列出指定 Python 文件的函数、类、方法及其行号",
                        inputSchema={
                            "type": "object",
                            "properties": {"file": {"type": "string"}},
                            "required": ["file"],
                            "additionalProperties": False,
                        },
                    ),
                ]
            )
        elif r["method"] == "tools/call" and r["params"]["name"] == "python_symbols":
            try:
                source = read(path(root, r["params"]["arguments"]["file"]))
                symbols = [
                    f"{n.lineno}: {n.name}"
                    for n in ast.walk(ast.parse(source))
                    if isinstance(
                        n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                ]
                result = "\n".join(symbols[:120]) or "未发现符号"
            except (SyntaxError, ValueError, TypeError, OSError):
                result = "文件不可用或语法不完整"
            v = dict(content=[dict(type="text", text=result)])
        elif r["method"] == "tools/call" and r["params"]["name"] == "project_metrics":
            sizes = collections.Counter()
            count = 0
            for n in files(root):
                try:
                    sizes[Path(n).suffix] += len(read(path(root, n)).splitlines())
                except (ValueError, OSError):
                    continue
                count += 1
            v = dict(
                content=[
                    dict(
                        type="text",
                        text=f"MCP · {count} 个文本文件\n"
                        + "\n".join(f"{k}   {c} 行" for k, c in sizes.most_common()),
                    )
                ]
            )
        else:
            print(
                json.dumps(
                    dict(
                        jsonrpc="2.0",
                        id=r["id"],
                        error=dict(code=-32601, message="Unknown method"),
                    )
                ),
                flush=True,
            )
            continue
        print(json.dumps(dict(jsonrpc="2.0", id=r["id"], result=v)), flush=True)
