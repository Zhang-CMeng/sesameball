"""Run from Sesameball root. Real HTTP, WS, graph, tool and SQLite, scripted LLM."""
import asyncio
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch

import httpx
import uvicorn
from langchain_core.messages import AIMessage, ToolMessage
from websockets.asyncio.client import connect

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


class ScriptedModel:
    def bind_tools(self, tools):
        names = {t.name for t in tools}
        assert "read_file" in names and "web_search" not in names
        return self

    def invoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            result = messages[-1]
            assert result.tool_call_id == "read1" and "amount > 100" in result.content
            print("read_file returned:", result.content)
            return AIMessage(content="shipping.py 第 2 行使用 > 100，等于 100 时仍收运费。")
        return AIMessage(content="", tool_calls=[dict(
            name="read_file", args={"filepath": "shipping.py"}, id="read1")])


async def verify(port):
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
        assert (await client.get("/api/sessions")).json()["sessions"] == []
        tid = (await client.post("/api/sessions")).json()["id"]
        print("POST /api/sessions ->", tid)
        async with connect(f"ws://127.0.0.1:{port}/ws/chat/{tid}", proxy=None) as ws:
            tokens = []
            await ws.send(json.dumps(dict(type="message", content="运费规则在哪里？", enable_search=False)))
            while True:
                event = json.loads(await ws.recv())
                print("WS", event["type"], str(event.get("content", ""))[:100])
                assert event["type"] in {"status", "token", "done"}, event
                if event["type"] == "token":
                    tokens.append(event["content"])
                if event["type"] == "done":
                    break
        path = f"/api/sessions/{tid}"
        history = (await client.get(path + "/messages")).json()["messages"]
        assert [m["role"] for m in history] == ["user", "agent"]
        assert "第 2 行" in history[-1]["content"]
        assert "".join(tokens) == history[-1]["content"], "WS differs from history"
        assert not (await client.get(path + "/status")).json()["has_interrupt"]
        assert tid in [s["id"] for s in (await client.get("/api/sessions")).json()["sessions"]]
        print("History:", history)


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            Path("shipping.py").write_text("def fee(amount):\n    return 0 if amount > 100 else 8\n")
            with patch.dict(os.environ, PYTHON_DOTENV_DISABLED="1", ZHIPU_API_KEY="offline"):
                import server
                from sesameball.services.llm_factory import LLMFactory
                try:
                    with patch.object(LLMFactory, "build_llm", return_value=ScriptedModel()), socket.socket() as sock:
                        sock.bind(("127.0.0.1", 0))
                        app = uvicorn.Server(uvicorn.Config(server.app, log_level="warning"))
                        task = asyncio.create_task(app.serve(sockets=[sock]))
                        try:
                            while not app.started:
                                if task.done():
                                    raise RuntimeError("Server startup failed") from task.exception()
                                await asyncio.sleep(0.02)
                            await verify(sock.getsockname()[1])
                        finally:
                            app.should_exit = True
                            await task
                finally:
                    server.sync_conn.close()
        finally:
            os.chdir(ROOT)
    print("PASS: offline model, real API + LangGraph + file tool + SQLite")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    asyncio.run(asyncio.wait_for(main(), 30))
