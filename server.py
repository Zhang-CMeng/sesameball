import sqlite3
import aiosqlite
import uuid
import json
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command
from langgraph.errors import GraphInterrupt
from sesameball.graph.builder import build_graph
from sesameball.services.llm_factory import CONFIG_FILE

DB_PATH = "sesameball_memory.db"
graph = None
memory = None
store = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global graph, memory, store
    conn = await aiosqlite.connect(DB_PATH)
    memory = AsyncSqliteSaver(conn)
    await memory.setup()
    store = InMemoryStore()
    graph = build_graph(checkpointer=memory, store=store)
    yield
    await conn.close()

app = FastAPI(title="Sesameball API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

sync_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
def init_db():
    sync_conn.cursor().execute("CREATE TABLE IF NOT EXISTS session_titles (thread_id TEXT PRIMARY KEY, title TEXT)")
    sync_conn.commit()
init_db()

def get_custom_title(thread_id):
    cursor = sync_conn.cursor()
    try:
        cursor.execute("SELECT title FROM session_titles WHERE thread_id = ?", (thread_id,))
        row = cursor.fetchone()
        return row[0] if row else None
    except sqlite3.OperationalError:
        return None

def set_custom_title(thread_id, new_title):
    sync_conn.cursor().execute("INSERT OR REPLACE INTO session_titles (thread_id, title) VALUES (?, ?)", (thread_id, new_title))
    sync_conn.commit()

async def get_all_sessions_async():
    cursor = sync_conn.cursor()
    cursor.execute("SELECT DISTINCT thread_id FROM checkpoints")
    thread_ids = [row[0] for row in cursor.fetchall()]
    sessions = []
    for tid in thread_ids:
        custom_title = get_custom_title(tid)
        if custom_title:
            sessions.append({"id": tid, "title": custom_title})
            continue
        config = {"configurable": {"thread_id": tid}}
        try:
            state = await graph.aget_state(config)
            title = "新会话"
            if state and state.values and "messages" in state.values:
                for msg in state.values["messages"]:
                    if msg.type == 'human' and msg.content:
                        raw_title = str(msg.content).strip().replace("\n", " ")
                        title = raw_title[:15] + "..." if len(raw_title) > 15 else raw_title
                        break
            sessions.append({"id": tid, "title": title})
        except Exception: continue
    return sessions

def clear_session_data(thread_id):
    cursor = sync_conn.cursor()
    for table in ["checkpoints", "writes", "blobs"]:
        try: cursor.execute(f"DELETE FROM {table} WHERE thread_id = ?", (thread_id,))
        except sqlite3.OperationalError: pass
    try: cursor.execute("DELETE FROM session_titles WHERE thread_id = ?", (thread_id,))
    except sqlite3.OperationalError: pass
    sync_conn.commit()

class RenameRequest(BaseModel):
    title: str

class ConfigRequest(BaseModel):
    provider: str
    model: str
    api_key: str

@app.get("/api/sessions")
async def api_get_sessions():
    return {"sessions": await get_all_sessions_async()}

@app.get("/api/sessions/{thread_id}/messages")
async def api_get_history(thread_id: str):
    config = {"configurable": {"thread_id": thread_id}}
    state = await graph.aget_state(config)
    messages = []
    if state and state.values and "messages" in state.values:
        for msg in state.values["messages"]:
            if msg.type == 'human':
                messages.append({"role": "user", "content": msg.content})
            elif msg.type == 'ai' and msg.content:
                messages.append({"role": "agent", "content": msg.content})
    return {"messages": messages}

@app.get("/api/sessions/{thread_id}/status")
async def api_get_status(thread_id: str):
    config = {"configurable": {"thread_id": thread_id}}
    state = await graph.aget_state(config)
    if state and state.tasks and state.tasks[0].interrupts:
        return {"has_interrupt": True, "data": state.tasks[0].interrupts[0].value}
    return {"has_interrupt": False, "data": None}

@app.post("/api/sessions")
def api_create_session():
    return {"id": f"session-{str(uuid.uuid4())[:8]}", "title": "新会话"}

@app.delete("/api/sessions/{thread_id}")
def api_delete_session(thread_id: str):
    clear_session_data(thread_id)
    return {"status": "success"}

@app.patch("/api/sessions/{thread_id}")
def api_rename_session(thread_id: str, req: RenameRequest):
    set_custom_title(thread_id, req.title)
    return {"status": "success"}

# 【新增】获取配置接口（脱敏处理）
@app.get("/api/config")
def api_get_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            # 对 Key 做脱敏处理，只显示前4后4
            key = cfg.get("api_key", "")
            if key and len(key) > 8:
                cfg["api_key"] = key[:4] + "********" + key[-4:]
            return cfg
    return {"provider": "deepseek", "model": "deepseek-chat", "api_key": ""}

# 【新增】保存配置接口
@app.post("/api/config")
def api_save_config(req: ConfigRequest):
    old_config = {}
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            old_config = json.load(f)
            
    # 如果传过来的 key 包含星号，说明用户没改 Key，保留旧 Key
    new_key = req.api_key
    if "********" in new_key:
        new_key = old_config.get("api_key", "")

    cfg = {
        "provider": req.provider,
        "model": req.model,
        "api_key": new_key
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return {"status": "success"}

@app.websocket("/ws/chat/{thread_id}")
async def websocket_chat(websocket: WebSocket, thread_id: str):
    await websocket.accept()
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "message":
                user_text = data.get("content")
                enable_search = data.get("enable_search", True) # 【新增】接收搜索开关状态
                
                inputs = {"messages": [HumanMessage(content=user_text)], "enable_search": enable_search}
                await websocket.send_json({"type": "status", "content": "正在思考中..."})

                try:
                    async for msg_chunk, metadata in graph.astream(inputs, config=config, stream_mode="messages"):
                        if isinstance(msg_chunk, AIMessage) and msg_chunk.content:
                            await websocket.send_json({"type": "token", "content": msg_chunk.content})
                except GraphInterrupt:
                    pass
                except Exception as e:
                    await websocket.send_json({"type": "error", "content": str(e)})
                    await websocket.send_json({"type": "done"})
                    continue

                state = await graph.aget_state(config)
                if not (state.tasks and state.tasks[0].interrupts):
                    await websocket.send_json({"type": "done"})

                while state.tasks and state.tasks[0].interrupts:
                    interrupt_info = state.tasks[0].interrupts[0].value
                    await websocket.send_json({"type": "interrupt", "data": interrupt_info})
                    
                    resume_data = await websocket.receive_json()
                    if resume_data.get("type") == "resume":
                        payload = {"action": resume_data.get("decision")}
                        if payload["action"] == "edit":
                            payload["new_content"] = resume_data.get("edited_content", "")
                            
                        await websocket.send_json({"type": "status", "content": "正在恢复执行..."})
                        
                        try:
                            async for msg_chunk, metadata in graph.astream(Command(resume=payload), config=config, stream_mode="messages"):
                                if isinstance(msg_chunk, AIMessage) and msg_chunk.content:
                                    await websocket.send_json({"type": "token", "content": msg_chunk.content})
                        except GraphInterrupt:
                            pass
                        except Exception as e:
                            await websocket.send_json({"type": "error", "content": str(e)})
                            await websocket.send_json({"type": "done"})
                            break
                        
                        state = await graph.aget_state(config)
                        if not (state.tasks and state.tasks[0].interrupts):
                            await websocket.send_json({"type": "done"})

    except WebSocketDisconnect:
        print(f"客户端断开连接: {thread_id}")