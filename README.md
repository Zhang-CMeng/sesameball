# Sesameball

面向本地代码仓库的编程助手。两个版本共用 Python 环境，各自实现 LangGraph 工作流。

| 版本 | 源码 | 使用说明 |
| --- | --- | --- |
| Web / CLI | [FastAPI](server.py) · [React](frontend/src) · [单 Agent 工作流](src/sesameball) | [安装、启动与离线测试](docs/WEB-CLI.md) |
| Windows Desktop | [PySide6](desktop/desktop.py) · [多角色工作流](desktop/agent_flow.py) · [代码检索](desktop/retrieval.py) · [审批与测试](desktop/engine.py) | [环境与构建](desktop/README.md) · [验收清单](desktop/DEMO.md) |

Web 版通过 WebSocket 传递消息，CLI 复用同一张状态图。桌面版通过 WSL 子进程运行，支持单 Agent 和多角色模式。仓库检索对标识符使用 BM25，对中文问题采用中英扩词和加权 RRF，优先返回实现代码。

## 代码定位评测

对同一仓库快照做五组对照。在 32 条新增验证题上，原版和新版的 Recall@5 分别为 **65.6% 和 84.4%**，MRR@10 从 0.540 升至 0.722。中文问题从 5/16 提高到 11/16，关键词均为 16/16。新增题来自本仓库，未做跨仓库验证。

[实验结果与失败样例](.benchmarks/results.md) · [数据集与复现命令](.benchmarks/README.md) · [逐题对照](.benchmarks/comparison.csv)

桌面版每次提议修改一个文件。审批 Python 修改后，程序在临时副本中用 bubblewrap 执行 unittest，根据失败日志最多追加三轮修复。提交 Git 需单独批准。

## 离线验证

在 Ubuntu 项目根目录准备 Python 3.11 或 3.12、uv、Git 和 bubblewrap，然后执行以下命令。

```bash
uv sync --frozen
.venv/bin/python scripts/day1_smoke.py
.venv/bin/python desktop/regression.py
.venv/bin/python desktop/verify.py
```

完整运行桌面回归需要将源码放在 Windows 盘符目录，并在 WSL 中执行。详见[离线验证记录与已知限制](docs/VALIDATION.md)。这些脚本使用预设模型响应或本地测试数据，只验证程序流程。真实模型的修复成功率和检索准确率需要独立评测。

## 使用限制

仅在可信本机和授权仓库中运行。Web 版命令工具具有本机权限。远程模型可能收到代码、历史消息和工具输出。请在本地配置密钥，勿提交会话或模型配置。

桌面版目前依赖 Windows 和 WSL Ubuntu，启动路径见 [desktop.py](desktop/desktop.py)。仓库只提供源码，构建前需准备 Windows 端 PySide6 和 PyInstaller 环境。

[项目学习手册](docs/SESAMEBALL-STUDY.md)

