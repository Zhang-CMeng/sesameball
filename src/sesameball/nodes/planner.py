from langchain_core.messages import SystemMessage, ToolMessage, AIMessage, HumanMessage
from langchain_core.messages import trim_messages
from langgraph.runtime import Runtime
from sesameball.graph.state import SesameballState
from sesameball.services.llm_factory import LLMFactory
from sesameball.tools.file_tools import list_directory, read_file, write_file, run_command
from sesameball.tools.memory_tools import remember_global_fact
from sesameball.tools.office_tools import create_presentation, create_word_document
from sesameball.tools.git_tools import git_status, git_diff, git_commit
from sesameball.tools.search_tools import web_search, web_fetch
# 引入刚才写好的智谱向量模型
from sesameball.services.rag_utils import embeddings_model
from langchain_core.vectorstores import InMemoryVectorStore
import os
from dotenv import load_dotenv

load_dotenv(override=True)

def planner_node(state: SesameballState, runtime: Runtime) -> dict:
    print("--- [节点] planner 正在请求模型 ---")
    
    llm = LLMFactory.build_llm()
    
    base_tools = [
        list_directory, read_file, write_file, run_command, 
        remember_global_fact, create_presentation, create_word_document,
        git_status, git_diff, git_commit
    ]
    if state.get("enable_search", True):
        base_tools.extend([web_search, web_fetch])
        
    llm_with_tools = llm.bind_tools(base_tools)
    
    messages = list(state.get("messages", []))
    
    # ==========================================
    # 1. 【RAG 核心】按需检索长期记忆 (智谱语义版)
    # ==========================================
    memory_prompt = ""
    if runtime.store:
        try:
            items = runtime.store.search(("user_profile",))
            if items:
                user_query = ""
                for msg in reversed(messages):
                    if isinstance(msg, HumanMessage):
                        user_query = msg.content
                        break
                
                if user_query:
                    # 把记忆转成文档格式
                    texts = [f"{item.key}: {item.value['info']}" for item in items]
                    
                    # 临时建索引并搜索
                    vectorstore = InMemoryVectorStore(embeddings_model)
                    vectorstore.add_texts(texts)
                    
                    # 智谱会在这里进行语义相似度计算，找出 Top 3
                    retrieved_docs = vectorstore.similarity_search(user_query, k=3)
                    global_facts = [doc.page_content for doc in retrieved_docs]
                    
                    if global_facts:
                        memory_prompt = "\n【当前问题相关的用户偏好】:\n" + "\n".join(global_facts) + "\n请务必在上述回答中遵守。\n"
                        print(f"🧠 智谱 RAG 命中了 {len(global_facts)} 条相关记忆")
        except Exception as e:
            print(f"读取全局记忆出错: {e}")

    system_prompt = (
        "你是一个顶级的编程 Agent。你可以使用工具来探索环境、编写代码和执行命令。\n"
        "如果用户告诉你他的个人偏好或重要信息，请调用 `remember_global_fact` 工具将其永久记录。\n"
        f"{memory_prompt}"
    )
    
    # ==========================================
    # 2. 防弹衣：强制修复残缺的 tool_calls
    # ==========================================
    fixed_messages = []
    for i, msg in enumerate(messages):
        fixed_messages.append(msg)
        if isinstance(msg, AIMessage) and msg.tool_calls:
            next_msg = messages[i+1] if i+1 < len(messages) else None
            if not isinstance(next_msg, ToolMessage):
                print("🛡️ 防弹衣拦截：发现残缺的 tool_calls，正在自动补齐")
                for tc in msg.tool_calls:
                    fixed_messages.append(ToolMessage(
                        content="系统提示：由于网络波动或用户中断，此工具未执行。",
                        tool_call_id=tc["id"]
                    ))

    # ==========================================
    # 3. 上下文裁剪
    # ==========================================
    trimmed_messages = trim_messages(
        fixed_messages,
        max_tokens=4000,
        strategy="last",
        token_counter="approximate",
        include_system=False,
        allow_partial=False,
        start_on="human"
    )
    
    final_messages = [SystemMessage(content=system_prompt)] + trimmed_messages
                    
    response = llm_with_tools.invoke(final_messages)
    
    return {
        "messages": [response],
        "current_step": "planner_done"
    }