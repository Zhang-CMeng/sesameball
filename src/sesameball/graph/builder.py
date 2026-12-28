from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import tools_condition
from langgraph.types import RetryPolicy, interrupt
from langgraph.runtime import Runtime
from langchain_core.messages import ToolMessage
from sesameball.graph.state import SesameballState
from sesameball.nodes.intake import intake_node
from sesameball.nodes.planner import planner_node
from sesameball.tools.file_tools import list_directory, read_file, write_file, run_command
from sesameball.tools.memory_tools import remember_global_fact
from sesameball.tools.office_tools import create_presentation, create_word_document
from sesameball.tools.git_tools import git_status, git_diff, git_commit
from sesameball.tools.search_tools import web_search, web_fetch

def custom_tool_node(state: SesameballState, runtime: Runtime):
    messages = state.get("messages", [])
    last_msg = messages[-1]
    if not last_msg.tool_calls:
        return {}
        
    tool_messages = []
    for tool_call in last_msg.tool_calls:
        name = tool_call["name"]
        args = tool_call["args"]
        
        # ==========================================
        # 高危操作拦截
        # ==========================================
        if name in ["write_file", "run_command", "create_presentation", "create_word_document", "git_commit"]:
            interrupt_payload = {"action": name}
            
            if name == "write_file":
                interrupt_payload.update({"filepath": args.get("filepath"), "content": args.get("content")})
            elif name == "create_presentation":
                interrupt_payload.update({"filepath": args.get("filepath"), "content": f"生成 PPT: {args.get('title')}"})
            elif name == "create_word_document":
                interrupt_payload.update({"filepath": args.get("filepath"), "content": f"生成 Word: {args.get('title')}"})
            elif name == "run_command":
                interrupt_payload.update({"command": args.get("command")})
            elif name == "git_commit":
                interrupt_payload.update({"command": f"Git 提交信息: {args.get('message')}"})
                
            user_decision = interrupt(interrupt_payload)
            action = user_decision.get("action", "reject")
            
            if action == "reject":
                tool_messages.append(ToolMessage(content="错误：用户拒绝了该操作。", tool_call_id=tool_call["id"]))
                continue
            elif action == "edit":
                if name == "write_file":
                    args["content"] = user_decision.get("new_content", "")
                elif name == "run_command":
                    args["command"] = user_decision.get("new_content", args.get("command"))
                elif name == "git_commit":
                    args["message"] = user_decision.get("new_content", args.get("message"))
                print(f"\n  [⚡ 已应用人工修改...]")

        # ==========================================
        # 执行工具
        # ==========================================
        try:
            if name == "list_directory": res = list_directory.invoke(args)
            elif name == "read_file": res = read_file.invoke(args)
            elif name == "write_file": res = write_file.invoke(args)
            elif name == "run_command": res = run_command.invoke(args)
            elif name == "create_presentation": res = create_presentation.invoke(args)
            elif name == "create_word_document": res = create_word_document.invoke(args)
            # Git 工具
            elif name == "git_status": res = git_status.invoke(args)
            elif name == "git_diff": res = git_diff.invoke(args)
            elif name == "git_commit": res = git_commit.invoke(args)
            # 搜索工具
            elif name == "web_search": res = web_search.invoke(args)
            elif name == "web_fetch": res = web_fetch.invoke(args)
            # 记忆工具
            elif name == "remember_global_fact":
                k = args.get("key")
                v = args.get("value")
                if runtime.store:
                    runtime.store.put(("user_profile",), k, {"info": v})
                    res = f"成功！已永久记住：{k} = {v}"
                else:
                    res = "错误：系统未开启全局记忆功能。"
            else: 
                res = f"未找到工具: {name}"
        except Exception as e:
            res = f"工具执行异常: {str(e)}"
            
        tool_messages.append(ToolMessage(content=str(res), tool_call_id=tool_call["id"]))
    return {"messages": tool_messages}

def build_graph(checkpointer, store):
    builder = StateGraph(SesameballState)
    builder.add_node("planner", planner_node, retry_policy=RetryPolicy(max_attempts=3))
    builder.add_node("intake", intake_node)
    builder.add_node("tools", custom_tool_node)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "planner")
    builder.add_conditional_edges("planner", tools_condition)
    builder.add_edge("tools", "planner")

    return builder.compile(checkpointer=checkpointer, store=store)