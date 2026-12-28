import sqlite3
import uuid
import json
import os
from langchain_core.messages import HumanMessage
from langgraph.types import Command
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.store.memory import InMemoryStore
from sesameball.graph.builder import build_graph

DB_PATH = "sesameball_memory.db"
STORE_PATH = "sesameball_store.json"

def load_store(store):
    if os.path.exists(STORE_PATH):
        try:
            with open(STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                for k, v in data.items():
                    store.put(("user_profile",), k, {"info": v})
        except Exception as e:
            print(f"加载全局记忆失败: {e}")

def save_store(store):
    data = {}
    items = store.search(("user_profile",))
    for item in items:
        data[item.key] = item.value.get("info", "")
    with open(STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS session_titles (thread_id TEXT PRIMARY KEY, title TEXT)")
    conn.commit()
    conn.close()

def get_custom_title(thread_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT title FROM session_titles WHERE thread_id = ?", (thread_id,))
        row = cursor.fetchone()
        return row[0] if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()

def set_custom_title(thread_id, new_title):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO session_titles (thread_id, title) VALUES (?, ?)", (thread_id, new_title))
    conn.commit()
    conn.close()

def get_all_sessions(graph):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT thread_id FROM checkpoints")
    thread_ids = [row[0] for row in cursor.fetchall()]
    conn.close()

    sessions = []
    for tid in thread_ids:
        custom_title = get_custom_title(tid)
        if custom_title:
            sessions.append({"id": tid, "title": custom_title})
            continue

        config = {"configurable": {"thread_id": tid}}
        try:
            state = graph.get_state(config)
            title = "新会话"
            if state and state.values and "messages" in state.values:
                for msg in state.values["messages"]:
                    if msg.type == 'human' and msg.content:
                        raw_title = str(msg.content).strip().replace("\n", " ")
                        title = raw_title[:15] + "..." if len(raw_title) > 15 else raw_title
                        break
            sessions.append({"id": tid, "title": title})
        except Exception:
            continue
    return sessions

def clear_session_data(thread_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    for table in ["checkpoints", "writes", "blobs"]:
        try:
            cursor.execute(f"DELETE FROM {table} WHERE thread_id = ?", (thread_id,))
        except sqlite3.OperationalError:
            pass
    try:
        cursor.execute("DELETE FROM session_titles WHERE thread_id = ?", (thread_id,))
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

def print_sessions(sessions, current_id=None):
    print("\n📂 数据库历史会话列表:")
    for idx, s in enumerate(sessions, 1):
        mark = "👉" if s["id"] == current_id else "  "
        print(f" {mark} [{idx}] {s['title']} (ID: {s['id'][:13]}...)")

def startup_menu(graph):
    sessions = get_all_sessions(graph)
    print("\n" + "="*40)
    print("🚀 Sesameball Agent 启动")
    print("="*40)
    
    if not sessions:
        print("📭 数据库中暂无历史会话。")
    else:
        print_sessions(sessions)
    
    print("\n💡 操作指南:")
    print(" - 输入数字 (如 '1') 进入对应历史会话")
    print(" - 输入 '/new' 创建全新会话")
    print(" - 输入 '/delete <数字>' 彻底删除对应会话")
    print(" - 输入 'exit' 退出程序")
    
    while True:
        choice = input("\n👉 请选择: ").strip()
        if choice.lower() in ["exit", "quit"]: return None
        if choice.startswith("/new"):
            return f"session-{str(uuid.uuid4())[:8]}"
        if choice.startswith("/delete"):
            parts = choice.split()
            if len(parts) < 2: continue
            try:
                target = sessions[int(parts[1]) - 1]
                confirm = input(f"⚠️ 确认删除会话 [{target['title']}] 及其所有聊天记录吗？(y/n): ").strip().lower()
                if confirm == 'y':
                    clear_session_data(target["id"])
                    print("✅ 已从数据库中彻底抹除。")
                    sessions = get_all_sessions(graph)
                    print_sessions(sessions)
            except (ValueError, IndexError):
                print("❌ 无效的序号。")
            continue
        try:
            target = sessions[int(choice) - 1]
            return target["id"]
        except (ValueError, IndexError):
            print("❌ 输入无效，请输入正确的数字序号，或使用 /new 命令。")

def main():
    init_db()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    memory = SqliteSaver(conn)
    
    store = InMemoryStore()
    load_store(store)
    
    graph = build_graph(checkpointer=memory, store=store)
    current_id = startup_menu(graph)
    if not current_id:
        print("👋 再见！")
        return

    # 默认开启搜索
    enable_search = True

    while True:
        sessions = get_all_sessions(graph)
        current_title = next((s["title"] for s in sessions if s["id"] == current_id), "新会话")
        
        # 提示符里带上搜索状态
        search_status = "🟢 搜索开" if enable_search else "🔴 搜索关"
        user_input = input(f"\n👤 [{current_title}] [{search_status}] 你: ").strip()
        
        if user_input.lower() in ["exit", "quit"]:
            print("👋 再见！")
            break

        if user_input.startswith("/"):
            parts = user_input.split(maxsplit=1)
            cmd = parts[0].lower()
            if cmd == "/new":
                current_id = f"session-{str(uuid.uuid4())[:8]}"
                print("✅ 已创建并切换到新会话，直接开始对话吧！")
                continue
            elif cmd == "/list":
                print_sessions(get_all_sessions(graph), current_id)
                continue
            elif cmd == "/switch" and len(parts) > 1:
                sessions = get_all_sessions(graph)
                try:
                    current_id = sessions[int(parts[1]) - 1]["id"]
                    print(f"✅ 已切换。")
                except (ValueError, IndexError):
                    print("❌ 错误：序号无效。")
                continue
            elif cmd == "/delete" and len(parts) > 1:
                sessions = get_all_sessions(graph)
                try:
                    target = sessions[int(parts[1]) - 1]
                    confirm = input(f"⚠️ 确认删除 [{target['title']}] 吗？(y/n): ").strip().lower()
                    if confirm == 'y':
                        clear_session_data(target["id"])
                        print("✅ 已彻底删除。")
                        if current_id == target["id"]:
                            print("⚠️ 你删除了当前会话！退出。")
                            break
                except (ValueError, IndexError):
                    print("❌ 错误：序号无效。")
                continue
            elif cmd == "/rename" and len(parts) > 1:
                set_custom_title(current_id, parts[1].strip())
                print(f"✅ 会话已重命名为: {parts[1].strip()}")
                continue
            elif cmd == "/search_on":
                enable_search = True
                print("🟢 已开启网络搜索能力。")
                continue
            elif cmd == "/search_off":
                enable_search = False
                print("🔴 已关闭网络搜索能力。")
                continue
            else:
                print("❌ 未知命令。支持: /new, /list, /switch, /delete, /rename, /search_on, /search_off")
                continue

        config = {"configurable": {"thread_id": current_id}, "recursion_limit": 25}
        # 将开关状态注入到图的输入中
        inputs = {
            "messages": [HumanMessage(content=user_input)],
            "enable_search": enable_search
        }
        
        try:
            for event in graph.stream(inputs, config=config):
                for node_name, output in event.items():
                    if node_name == "planner" and "messages" in output:
                        msg = output["messages"][-1]
                        if not msg.tool_calls: 
                            print(f"\n🤖 Agent: {msg.content}")
                            
            state = graph.get_state(config)
            while state.tasks and state.tasks[0].interrupts:
                interrupt_info = state.tasks[0].interrupts[0].value
                print(f"\n⚠️ 【高危操作拦截】")
                if interrupt_info.get("action") in ["write_file", "create_presentation", "create_word_document"]:
                    print(f"   目标文件: {interrupt_info['filepath']}")
                    print(f"--- 原始内容 ---\n{interrupt_info['content']}\n----------------")
                elif interrupt_info.get("action") in ["run_command", "git_commit"]:
                    print(f"   请求执行的命令: {interrupt_info['command']}")
                    print(f"----------------------------------------")
                
                decision = input("👉 允许执行？(y=同意, n=拒绝, e=修改后同意): ").strip().lower()
                
                if decision in ["y", "yes"]: resume_payload = {"action": "approve"}
                elif decision in ["e", "edit"]:
                    print("请粘贴修改后的内容：")
                    resume_payload = {"action": "edit", "new_content": input("> ")}
                else: resume_payload = {"action": "reject"}
                
                print("⏳ 正在恢复执行...")
                for event in graph.stream(Command(resume=resume_payload), config=config):
                    for node_name, output in event.items():
                        if node_name == "planner" and "messages" in output:
                            msg = output["messages"][-1]
                            if not msg.tool_calls:
                                print(f"\n🤖 Agent: {msg.content}")
                state = graph.get_state(config)

        except GraphRecursionError:
            print("\n🚨 【系统拦截】检测到 Agent 陷入死循环！")
            
        save_store(store)

if __name__ == "__main__":
    main()