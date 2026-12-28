# 离线验证记录

验证源码为 [847417f](https://github.com/Zhang-CMeng/sesameball/commit/847417f771f04b3c45d8b4fcf53d44c134f39a8f)。使用本机已有的 WSL Ubuntu、Python 虚拟环境、检索依赖和前端 node_modules。未验证从空环境安装。

| 检查 | 命令 | 本次结果 |
| --- | --- | --- |
| Web 链路 | `.venv/bin/python scripts/day1_smoke.py` | 通过。预设模型响应，真实 HTTP、WebSocket、LangGraph、文件读取及 SQLite |
| 桌面后端 | `.venv/bin/python desktop/verify.py` | 通过。模拟中断、检查点恢复、记忆召回、审批和测试 |
| 桌面回归 | `.venv/bin/python desktop/regression.py` | 在 Windows 盘符目录下通过 8 组检查，涵盖重试上限、修复范围、过期审批、恢复与独立 Git 审批、路径限制、会话管理、Windows 路径检索及配置隔离 |
| 前端构建 | `cd frontend && npm run build` | TypeScript 和 Vite 通过。主 JS 包约 975 kB，触发分包警告 |

## 路径限制

在 WSL 的 /tmp 下运行回归脚本时，前六组通过，随后 Windows 路径用例报“请填写绝对路径”。脚本在自身目录创建中文临时目录并调用 wslpath -w，Linux 文件系统对应 UNC 路径。当前引擎接受 Linux 绝对路径和 Windows 盘符路径。复测时将项目放在 Windows 磁盘，在 WSL 中进入 /mnt/d 下的项目目录并使用原虚拟环境的 Python 绝对路径。

回归日志显示 BM25、pgvector、RRF 及 BGE 重排处理了一个代码块。该用例只验证检索链路。未测试真实模型任务完成率、检索准确率、桌面 GUI 或端到端延迟。
