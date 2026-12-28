# Sesameball | Day 1 运行与学习手册

Sesameball 现阶段是单 Agent 编程助手。一个模型节点既提出工具请求，也根据工具结果组织回答。当前没有独立的 Reviewer 或自动修复预算。

## 先运行无需密钥的验证

在 Ubuntu 终端执行，使用现有环境。脚本从仓库根目录运行。

```bash
cd /home/sesameball/projects/sesameball
.venv/bin/python -V
~/.local/bin/uv pip check
.venv/bin/python scripts/day1_smoke.py
```

全新环境可先用 uv sync --frozen 安装锁定依赖。已有环境实测 Python 3.11.18。验证脚本只用于独立进程，请勿加 -O。它在临时目录写入 shipping.py 和独立数据库，只监听本机随机端口，执行后自动关停。Planner 的模型工厂被临时替换，日志中的“请求模型”指固定响应，无需调用付费服务。

预期最后一行是 PASS: offline model, real API + LangGraph + file tool + SQLite。脚本故意保留 > 100 这个错误，今天只读代码。返回的自然语言是预设答案，不能据此衡量模型理解能力。

## 跟踪一次请求

1. frontend/src/App.tsx 的 handleSend 发送 message、content 与 enable_search。脚本直接模拟客户端，先 POST /api/sessions 获得 ID，再连 /ws/chat/{thread_id}。POST 只生成标识，第一次执行图后才有检查点可列出。
2. server.py 的 lifespan 创建 AsyncSqliteSaver 和 InMemoryStore。websocket_chat 将问题变为 HumanMessage，并把 thread_id 放进 config。这个 ID 关联历史，WebSocket 负责传递事件。
3. graph/builder.py 将 START 接到 intake，nodes/intake.py 初始化任务字段。graph/state.py 的 add_messages 合并新旧消息。此处的 task_queue 只是占位，不能说明已经拆分任务。
4. nodes/planner.py 绑定工具、拼接提示和最近消息，得到带 tool_calls 的 AIMessage。tools_condition 检查是否有工具请求。有则进入 tools，没有则结束。
5. custom_tool_node 调用 tools/file_tools.py 的 read_file，返回带原始 tool_call_id 的 ToolMessage。模型只提出函数名和参数，Python 负责实际执行。第二次 Planner 看见带行号的结果后给出答案。
6. 服务将助手消息发送为 token 事件，最后发送 done。前端据此结束加载。事件名叫 token 不代表每个事件只有一个词元。GET /api/sessions/{id}/messages 用于核对历史，脚本同时检查状态和会话列表。

除 server.py 和 frontend 外，上述模块路径均相对 src/sesameball。CLI 入口是 __init__.py 的 main，共用图，使用同步 SQLite，并另行保存用户偏好。

## 手动启动

仅在可信本机开发。普通运行使用当前目录的会话库。真实对话可能产生费用，并会将提示和工具结果传给配置的模型服务。不要用私有工厂文件做演示。站点未实现完整鉴权和沙箱，避免对外开放。

```bash
# 终端 A，项目根目录
.venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8888
# 终端 B，从项目根目录进入前端
cd frontend
# 当前机器若找不到 npm，先执行下一行
export PATH="$HOME/.nvm/versions/node/v26.13.1/bin:$PATH"
# 仅首次缺少 node_modules 时执行 npm ci
npm run dev -- --host 127.0.0.1
```

浏览器访问 Vite 输出的本机地址。后端文档位于 http://127.0.0.1:8888/docs 。两个终端分别按 Ctrl+C 停止。CLI 可在根目录运行 .venv/bin/sesameball。

模型选择见 services/llm_factory.py。已有 sesameball_config.json 优先于环境变量，无配置时默认使用 DEEPSEEK_API_KEY。services/rag_utils.py 在导入时构造 embedding 客户端，正常运行需要检查 ZHIPU_API_KEY。只在本机配置，禁止将真实值放进示例、截图或提交。

## 今日问题与后续顺序

- 已修复 Planner 裁剪参数，使用 token_counter="approximate"。4000 是历史消息的近似预算，额外系统提示与工具定义另计。前端移除了未使用的解构变量。WebSocket 只转发 AIMessage 的内容，避免把 ToolMessage 当成答案。
- 优先补工具权限测试。现有文件路径采用字符串前缀检查，命令通过 shell 执行，Git 提交会先 git add .。审批机制不能代替沙箱。练习阶段不用真实仓库执行写入或提交。
- 连接断开后新 WebSocket 对 resume 的处理有待补齐。当前 RetryPolicy(max_attempts=3) 针对 Planner 异常，和测试失败后额外修复三轮是两套计数。后者尚未实现。
- Web 版用户偏好来自进程内共享存储，语义检索临时建索引。SQLite 保存图检查点。用户偏好跨重启持久化、按用户隔离和代码库 RAG 仍需验证或开发。
- 不运行根目录 test.py 和 test_loop.py，前者除零，后者死循环。当前没有初始 Git 提交，发布前需要单独审查并选取文件。

## 独立练习

1. 不看聊天记录重跑脚本，指出两次 Planner 之间多了哪条消息。把 read1 从模型请求追到工具结果。
2. 在纸上列出 99、100、101 元的实际和预期运费。不要改真实业务文件。尝试解释为何脚本通过仍然存在业务错误。
3. 用 90 秒说明用户、模型、执行器和数据库各自的职责。再解释工具返回成功能否证明任务完成。
4. 完成 LeetCode 1 两数之和。先写双循环，再用哈希表；用 [3,3] 和目标 6 验证不会重复使用同一索引。说明期望时间和空间复杂度。

