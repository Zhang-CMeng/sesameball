# Sesameball Desktop | 编程 Agent

在 Windows 双击 dist/Sesameball/Sesameball.exe，保留旁边的 _internal。原生 PySide6 窗口通过 QProcess 启动 WSL Ubuntu 中 /home/sesameball/projects/sesameball 的 .venv/bin/python，使用逐行 JSON 传输状态。此版本依赖本机 WSL、原项目依赖和 bubblewrap，不是独立便携包。

打开自己的项目。先用“检索仓库”检查命中的文件和行号。发送问题时可用 @相对路径 指定文件。远程模型可能接收相关代码、工具输出、历史、记忆和错误日志。只打开获准处理的仓库。请勿把 .env、模型配置、会话数据库或私有代码上传到公共仓库。

## 源码阅读顺序

1. desktop.py 负责按钮、输入、后台进程和状态渲染。engine.py 的 main 根据 op 分发操作，SQLite 保存会话。
2. retrieval.py 的 Corpus 从所选仓库收集允许的文本，跳过隐藏项和符号链接。扫描上限 1500 个文件，单文件 200000 字节，语料约 300 万字符。每块最多 40 行，步长 32 行，每块截到 2200 字符。超长行和大型仓库可能遗漏内容。
3. retrieval.py 在 Corpus 中缓存 BM25 倒排索引。默认 find 对关键词直接检索，对明确的文档请求优先返回说明文件。自然语言问题经中英扩词后，先对非 Markdown、非 TXT 候选取词法前 256，再用本地 BGE 和 pgvector 搜索向量。两路各取 24 项，以 1 和 0.25 的权重做 RRF（常数 10），向量不可用时回退词法检索。默认不做交叉编码重排。find 的 strategy 参数设为 legacy 可使用旧流程，项目笔记仍使用原 rank 流程。详见[检索评测](../.benchmarks/README.md)。
4. agent_flow.py 的 Tools 注册本地函数及 mcp_client.py 的两个 stdio 工具。模型提出调用，程序校验参数并执行，以同一个 tool_call_id 返回结果。单 Agent 直接进入开发子图，多角色模式由 Supervisor 分流，必要时先分析，再开发和审查。SQLite 检查点支持恢复中断的模型任务。
5. context 拼装近期历史、旧消息摘录、会话备注和同仓库项目笔记。项目笔记按行检索，最多召回 4 条。用户维护笔记，数据库不会自动学习整个磁盘。
6. engine.py 的 plan 和 apply 管理单文件提案。修改前核对原文，审批后在临时副本用 bubblewrap 执行 python3 -B -m unittest discover -v。失败最多追加 3 次同范围修复，提交 Git 需单独批准。只在可信仓库执行测试。

## 开发与验证

Ubuntu 26.04 x86_64 可在原项目根目录用 bash desktop/setup_search.sh 准备可选检索依赖，需 uv、curl 和已配置的软件源。模型及 PostgreSQL 数据位于 ~/.local/share/sesameball-desktop。当前机器已配置。Windows 构建环境就绪后在源码目录运行 .\build.ps1。

- .venv/bin/python desktop/regression.py 检查审批边界、重试和 Git。
- .venv/bin/python desktop/verify.py 在临时目录模拟模型中断与恢复。追加 live 会调用已配置的模型并产生费用。
- Windows 程序追加 --self-test 运行临时 Qt 测试，输出 ui-result.txt 和界面截图。
