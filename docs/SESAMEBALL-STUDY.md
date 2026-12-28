# Sesameball 编程 Agent 学习手册

从读懂一次点击，到能解释、手写和排查一个工具循环。适合准备 Agent 应用开发实习、已有部分深度学习基础的读者。以本机 Sesameball Desktop 源码为准，原 Web 版用于补足前后端知识，视觉微调用作独立算法案例。

**怎么读**　先做每篇第一题。能讲清输入、输出、失败条件，就直接读源码与追问。需要复习时从第一段读起。手写时遮住答案，先预测结果，再执行验证。面试回答按“任务 → 做法 → 证据 → 限制”组织，不把下面的教学算例说成项目实测。

**先选路径**　想看整个流程，读 01 → 18 → 19。想补工程基础，读 02 → 03 → 04 → 05 → 17。想练 Agent 开发，读 08 → 09 → 10 → 12 → 13 → 14。算法复习读 06 → 07 → 11，最后用 15、16 检查能否复现。

**代码约定**　标有 lab 的 Python 代码块可单独运行。std 使用 Python 3.11+ 标准库，torch 用装有 PyTorch 的环境，api 和 graph 分别使用 FastAPI/Pydantic v2、LangGraph/langchain-core。没有 lab 标记的源码摘录保留原缩进，依赖上下文。联网示例有调用成本，练习优先用本地替身。不要把密钥、工厂数据、未经授权的代码发给外部服务。

**源码位置**　本文件与桌面源文件同目录。行号按写作时版本标注，代码变更后优先搜函数名。原 Web 版路径相对 WSL 的 /home/sesameball/projects/sesameball。文中明确标为拓展、建议或练习的技术不代表已经部署。

<a id="top"></a>

## 目录

- [01　先看一次任务如何穿过整个系统](#c1)
- [02　Python 工程基础、并发与异步](#c2)
- [03　HTML、JavaScript、TypeScript 与 React](#c3)
- [04　HTTP、FastAPI、WebSocket 与 SSE](#c4)
- [05　数据库入门到 pgvector](#c5)
- [06　Transformer、因果注意力与手写验证](#c6)
- [07　模型训练、对齐、量化与 DINOv2 LoRA](#c7)
- [08　模型 API、消息、提示词与结构化输出](#c8)
- [09　手写 Agent、Function Calling 与 ReAct](#c9)
- [10　LangChain、LangGraph 与多角色调度](#c10)
- [11　RAG 全流程、BM25、向量召回与精排](#c11)
- [12　MCP、工具发现和进程通信](#c12)
- [13　记忆、上下文预算与检查点恢复](#c13)
- [14　人工审批、受限修复与安全执行](#c14)
- [15　评测、可观测性和性能排查](#c15)
- [16　Git、Linux、WSL、Docker 与复现](#c16)
- [17　桌面应用、Qt 事件与 JSON 行协议](#c17)
- [18　从点击发送到审批写回的源码走读](#c18)
- [19　项目面试深挖与复习验收](#c19)

<a id="c1"></a>

## 01　先看一次任务如何穿过整个系统

**闭卷自测**　新建会话、查仓库、让模型改代码，哪一步必须用模型？

### 技术栈速览

从一次点击往下读。UI 把意图编码成请求，程序决定允许哪些动作，模型只在需要决策的位置参与。先猜每层的输入和输出，再读函数体。

|需要解决的事|桌面版入口|先盯住哪个变量|
|---|---|---|
|让界面保持可交互|[desktop.py](desktop.py) 的 PySide6、QProcess|op、buf、answer|
|读写会话、处理审批|[engine.py](engine.py) 的 main、plan、apply|s、pending、active|
|把问题变成工具调用|[agent_flow.py](agent_flow.py) 的 OpenAI SDK 与 LangGraph|Work.history、result、editable|
|找到能回答问题的片段|[retrieval.py](retrieval.py) 的 BM25、BGE、pgvector、RRF|scope、hits、scores|
|发现外部能力|[mcp_client.py](mcp_client.py) 的 stdio 子进程|method、id、arguments|
|保留进度|SQLite 会话、项目笔记和图检查点|会话 id、root、thread_id|
|验证修改|[regression.py](regression.py)、[verify.py](verify.py)、[ui_verify.py](ui_verify.py)|文件内容、测试退出码、断言|

### 先写一个消息分发器

```python
# lab: std
def dispatch(request):
    handlers = {"new": lambda: {"messages": [], "pending": None}}
    if request["op"] not in handlers:
        raise ValueError("未知操作")
    return handlers[request["op"]]()
assert dispatch({"op": "new"})["pending"] is None
```

`handlers["new"]` 取出函数，尾部 `()` 才执行。分发时程序检查操作名，普通行为无需语言模型。未知操作在执行前失败。真实系统还要校验请求人、目标资源和参数。

### 对照项目

源码 · [engine.py L457–470](engine.py#L457)

```python
        s = dict(
            id=uid(),
            root=str(root),
            title=root.name,
            messages=[],
            refs=[],
            memory="",
            tokens=0,
            pending=None,
            last=None,
            mode="single",
            round=0,
            seconds=0,
        )
```

`s` 是会话的长期记录。`messages` 给界面看，`pending` 是待审批提案，`last` 留给后续提交。不要把它们与某次模型请求里的完整消息数组混用。创建时没有图调用，桌面端后续通过 `save(s)` 落库。

```text
点击 → Qt.send → WSL / engine.main
                      ├─ new   → 建会话 → SQLite
                      ├─ index → Corpus.find → 来源与分数
                      ├─ ask   → plan → LangGraph → 回答或待审批提案
                      └─ approve → apply → 条件测试与写回
进度事件、最终状态 → Qt.consume → finished → show_session
```

原 Web 版的传输层另见第 3、4 篇。桌面端走标准输入输出。两版学习时都追问三件事：当前谁有控制权，状态放在哪里，失败后能否重复操作。

### 面试与追问

**你做的 Agent 有什么自主性？**　程序限定工具、步数和写入边界，模型可根据已有信息决定搜索、阅读、继续或结束。创建会话是固定流程，选择下一把工具才体现动态决策。

**模型服务断网还能做什么？**　本地项目浏览、已有会话读取、本地检索可以独立工作，前提是桌面和 WSL 环境正常。需要远程决策的任务会失败，查看进度和恢复条件。

**动手验收**　画出从点击到持久化再到重新渲染的路径。合格标准是能指出每条跨进程边传什么，以及哪一步会把内容发往外部。

[返回目录](#top)

<a id="c2"></a>

## 02　Python 工程基础、并发与异步

**闭卷自测**　为什么装饰器在函数定义时就能运行？为什么有 async 的接口仍可能卡住？

### 先把读得懂变成写得出

模块就是可导入的文件。`import json` 得到模块对象，`from pathlib import Path` 直接绑定名字。普通包常用 `__init__.py` 初始化。导入会执行顶层语句，启动服务、创建文件等动作最好放进函数，入口用 `if __name__ == "__main__":` 守住。项目里导入 engine 会初始化数据库，做测试应先设好隔离目录。

```python
# lab: std
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory

def validate(fn):
    @wraps(fn)
    def wrapper(self, text, **kw):
        if not text.strip():
            raise ValueError("空查询")
        return fn(self, text, **kw)
    return wrapper

class Reader:
    def __init__(self, file: Path):
        self.file = file

    def lines(self):
        with self.file.open(encoding="utf8") as f:
            for i, line in enumerate(f, 1):
                yield i, line.strip()

class Search(Reader):
    @validate
    def find(self, text: str, limit: int = 2) -> list[tuple[int, str]]:
        return sorted((x for x in self.lines() if text in x[1]),
                      key=lambda x: len(x[1]))[:limit]

with TemporaryDirectory() as d:
    p = Path(d) / "a.txt"
    p.write_text("read_file\nread\n", encoding="utf8")
    tool = Search(p)
    assert tool.find("read", limit=1) == [(2, "read")]
    try:
        tool.find(" ")
    except ValueError as err:
        assert str(err) == "空查询"
    else:
        raise AssertionError("空查询未被拒绝")
```

1. `Search` 继承 `Reader`，实例化时沿用父类构造器。`tool.find("read")` 调用绑定方法，Python 自动传入实例作为 self。
2. `@validate` 近似 `find = validate(find)`。定义类时注册包装函数，实际查询时才执行 wrapper。闭包保留 fn，`wraps` 保留原函数元数据。`**kw` 把关键字收成字典，再展开传给原函数。
3. `yield` 返回一项并暂停，下一次迭代从原地继续。`with` 用上下文管理器负责释放资源。这里 sorted 会耗尽生成器，若外部长期持有读了一半的生成器，文件可能仍开着。
4. `lambda x: len(x[1])` 是排序键。先全量排序再切片不会省掉排序工作。若只需最短几项，可考虑堆。
5. `try` 只包可能失败的步骤，`except` 处理预期错误，`else` 仅在无异常时进入，`finally` 用于清理。类型注解帮助读代码和静态检查，默认不验证实参。

### 线程、进程、协程怎么选

进程有独立地址空间，传数据通常要序列化。线程共享进程内存，共享状态要同步。协程由事件循环调度，运行到真正需要等待的 await 才让出执行权。并发指多个任务都有进展，并行指同一时刻真的有多个执行单元工作。

```python
# lab: std
import asyncio
async def fetch(i, gate):
    async with gate:
        await asyncio.sleep(0.01)
        return i * i

async def main():
    gate = asyncio.Semaphore(2)
    jobs = [fetch(i, gate) for i in range(4)]
    return await asyncio.wait_for(asyncio.gather(*jobs), timeout=3)
assert asyncio.run(main()) == [0, 1, 4, 9]
```

调用 async 函数先得到协程对象。`gather` 安排并发，输出按输入顺序排列。信号量把同时进入临界区的任务限制在两个。`wait_for` 超时发起取消，清理也需要时间。已有事件循环的 Notebook 里用 `await main()`。同步文件库可用 `await asyncio.to_thread(fn, arg)`，不要在协程中直接 sleep 阻塞整个线程。

```python
# 独立保存成 .py 文件执行，Windows 多进程需要入口保护
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
def work(n):
    return sum(i*i for i in range(n))
if __name__ == "__main__":
    for Pool in (ThreadPoolExecutor, ProcessPoolExecutor):
        with Pool(max_workers=2) as pool:
            print(list(pool.map(work, [3, 4])))  # 两次都是 [5, 14]
```

常规启用 GIL 的 CPython 中，同一解释器同一时刻通常只有一个线程执行 Python 字节码。阻塞 I/O 或某些原生算子会释放锁。纯 Python 计算可尝试进程池，小任务的启动和传输成本可能更高。GIL 不能保证“检查再修改”这类组合操作安全。

### 在项目中找语法

源码 · [retrieval.py L151–160](retrieval.py#L151)

```python
def words(text):
    text = re.sub("([a-z])([A-Z])", r"\1 \2", text).lower()
    items = re.findall("[a-z0-9]+|[\u4e00-\u9fff]+", text)
    for x in items:
        if x[0].isascii():
            yield x
        else:
            yield from x
            yield from (x[i : i + 2] for i in range(len(x) - 1))

```

正则先拆驼峰再转小写。`yield from x` 逐个产生汉字，下一行再产生相邻双字。跟读 `readFile运费` 应得到 read、file、运、费、运费。另看 `agent_flow.Tools.invoke` 的 `fn(**args)`，它把 JSON 字典转换成关键字调用。桌面用子进程隔开阻塞工作，Web 版使用异步 WebSocket。

### 面试与追问

**为什么不用多线程加速所有代码？**　等待网络时线程可重叠工作，纯 Python 计算受常规 GIL 限制，原生库又可能自带线程池。先分离等待与计算耗时再测。

**await 会开线程吗？**　不会自动开线程。协程可以在同一线程切换。同步 SDK 调用需要异步客户端或显式移出事件循环。

**装饰器可以做什么？**　路由注册、鉴权、计时。注意包装异步函数时应等待协程完成，否则计到的只是创建协程的耗时。

**动手验收**　不看示例写一个只接受非空参数的装饰器。再将四个协程改成逐个 await，对照计时解释区别，不要求固定加速倍数。

[返回目录](#top)

<a id="c3"></a>

## 03　HTML、JavaScript、TypeScript 与 React

**闭卷自测**　div 有自己的点击业务逻辑吗？setState 后紧接着打印的是哪次渲染的值？

### 先读标签

```html
<div class="chat">
  <label for="q">问题</label>
  <input id="q" placeholder="输入问题">
  <button type="button">发送</button>
  <p>状态：<span>等待</span></p>
</div>
```

尖括号里的名字是标签，开标签到闭标签围住内容，属性提供额外信息。div 是无特定语义的分组容器，默认块级，span 默认行内。label 的 for 指向 input 的 id。class 可被多个元素共用，CSS 用 `.chat { display: flex; gap: 8px; }` 决定排列和间距。优先用 button 承担按钮语义，键盘和读屏支持更好。

|标签|见到它先看什么|
|---|---|
|h1、p、a|标题层级、段落、href 目标|
|form、button|onSubmit、type，表单内按钮可能触发提交|
|input、textarea|当前 value 与输入事件|
|ul、li|列表和每一项的稳定标识|
|img|src 与替代文字 alt|

JS 处理行为。`const` 固定绑定，数组内容仍可能改变。`x => x.id` 是函数，`items.map(f)` 对每项调用 f 后返回新数组，`[a, ...old]` 将旧数组展开。TypeScript 给这些值标上类型，编译后不自动检查网络 JSON。JSX 是写界面树的语法，TSX 表示带类型的 JSX。常用 `className`、`htmlFor`，花括号里写 JS 表达式。

### 通用组件，放进 React 的 TSX 工程

```tsx
import { useState } from "react";
type Session = { id: string; title: string };
export default function Sidebar() {
  const [items, setItems] = useState<Session[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function create() {
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/sessions", {method: "POST"});
      if (!res.ok) throw new Error(String(res.status));
      const row = await res.json();
      if (typeof row?.id !== "string" || typeof row?.title !== "string")
        throw new Error("响应格式错误");
      setItems(prev => [row, ...prev]);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return <div>
    <button disabled={busy} onClick={create}>新建对话</button>
    <p role="alert">{error}</p>
    {items.map(x => <p key={x.id}>{x.title}</p>)}
  </div>;
}
```

初次渲染 items 为空。`onClick={create}` 把函数交给 React，`create()` 会马上调用。点击后 busy 触发新一轮渲染。第一次 await 等响应，第二次读并解析正文。fetch 收到 404 仍可能正常返回 Response，所以检查 ok。`row?.id` 在空值时安全返回 undefined。函数式更新取最近的待处理状态，避免两个响应基于同一个旧数组互相覆盖。key 要能在删除、插入后继续识别同一项。

```tsx
// 组件内部片段，需从 react 导入 useEffect
useEffect(() => {
  if (!id) return;
  const ws = new WebSocket("ws://127.0.0.1:8888/ws/chat/" + encodeURIComponent(id));
  ws.onmessage = e => setEvents(prev => [...prev, JSON.parse(e.data)]);
  return () => ws.close();
}, [id]);
```

effect 在提交界面更新后同步外部资源。依赖 id 改变时先清理上次连接，再建立新连接。`useRef` 可保存连接句柄，改 ref 本身不触发重绘。示例按组件生命周期关连接。若需要后台会话持续接收，必须单独设计缓存和回收。

### 原 Web 源码

WSL 原仓库 `frontend/src/components/Sidebar.tsx` 第 23 行起，省略外围 try/catch。

```tsx
const res = await fetch('http://127.0.0.1:8888/api/sessions', { method: 'POST' });
const data = await res.json();
setSessions([{ id: data.id, title: "新会话" }, ...sessions]);
setThreadId(data.id);
```

第一处 setter 改列表，第二处改变当前会话。`frontend/src/App.tsx` 第 37 行附近观察当前 ID 并按 ID 缓存连接。原片段直接展开 sessions，可改函数式更新；此外应检查 res.ok。原项目写死本机地址，通用组件使用相对地址，需要同源服务或开发代理。

### 面试与追问

**React 如何知道要更新？**　setter 将更新交给 React，组件重新计算元素树，React 再把必要变更提交给 DOM。事件处理函数看到的是它所属那次渲染的状态快照。

**为什么删除按钮还会选中会话？**　点击沿 DOM 向父元素冒泡。原 Sidebar 的删除处理用 stopPropagation 阻止传播，preventDefault 则用于阻止默认行为。

**类型都声明了，为什么还校验 JSON？**　服务端错误或接口升级可能产生其他形状，类型断言不会在运行时检查外部数据。

**动手验收**　在纸上写出 items 初始值、收到 A 后的值、收到 B 后的值。再让两个请求都捕获初始空数组，解释为什么直接展开旧数组可能丢一项。

[返回目录](#top)

<a id="c4"></a>

## 04　HTTP、FastAPI、WebSocket 与 SSE

**闭卷自测**　哪个程序在监听端口？新建会话的 POST 和聊天的 WebSocket 为什么要分开？

### 沿着地址读请求

`http://127.0.0.1:8888/api/sessions?limit=10` 中，http 是协议，127.0.0.1 指本机，8888 指监听端口，/api/sessions 是资源路径，问号后是查询参数。HTTP 请求包括方法、目标、请求头和可选正文。响应里有状态码、头和正文。JSON 是文本格式，Python 收到后才解析成字典或对象。

|方法|用途|重试时想什么|
|---|---|---|
|GET|查历史|设计为安全读取，不能借读取偷偷创建|
|POST|新建会话或提交任务|响应丢失时可能已经创建，可用业务幂等键|
|PUT / PATCH|整体替换 / 部分修改|重复设置同值通常幂等，重复加一不幂等|
|DELETE|移除资源|目标最终不存在，重复请求状态码可以不同|

### 最小后端

在装有 FastAPI、Pydantic、Uvicorn 的独立环境保存为 `lesson.py`，运行 `python -m uvicorn lesson:app --host 127.0.0.1 --port 8010`。浏览 `http://127.0.0.1:8010/docs` 可发送 HTTP 请求。下例仅作本机学习，内存字典重启会清空，无鉴权。

```python
# lab: api
from uuid import uuid4
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import asyncio

app = FastAPI()
rows = {}

class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=50)

@app.post("/api/sessions", status_code=201)
async def create():
    sid = uuid4().hex
    rows[sid] = {"id": sid, "title": "新会话"}
    return rows[sid]

@app.get("/api/sessions/{sid}")
async def get_session(sid: str):
    if sid not in rows:
        raise HTTPException(404, "会话不存在")
    return rows[sid]

@app.patch("/api/sessions/{sid}")
async def rename(sid: str, body: Rename):
    row = await get_session(sid)
    row["title"] = body.title
    return row

@app.websocket("/ws/chat/{sid}")
async def chat(ws: WebSocket, sid: str):
    if sid not in rows:
        await ws.close()
        return
    await ws.accept()
    try:
        while True:
            msg = await ws.receive_json()
            await ws.send_json({"type": "echo", "content": msg["text"]})
    except WebSocketDisconnect:
        return

@app.get("/events")
async def events():
    async def chunks():
        for word in ["hello", "world"]:
            yield f"data: {word}\n\n"
            await asyncio.sleep(0.02)
    return StreamingResponse(chunks(), media_type="text/event-stream")
```

1. Uvicorn 接收网络请求，把 ASGI 事件交给 app。装饰器在模块加载时注册“方法 + 路径 → 函数”。`{sid}` 从路径提取，普通非路径标量参数通常取查询字符串，Rename 模型从 JSON 正文构造。
2. BaseModel 描述数据并参与运行时解析，Field 限定标题长度。传 `{"title":""}` 通常收到 422；合法输入但会话不存在返回 404；未捕获的服务端故障常返回 500。长度校验不能拒绝全空格，需另做规范化。
3. 201 说明本例已创建资源。POST 的响应体可被第 3 篇的组件使用。多进程服务各有 rows 副本，正式部署需要共享存储和访问控制。
4. WebSocket 握手后双向收发，适合边生成边取消。SSE 是 HTTP 响应上的服务端事件流，空行分隔事件，适合单向更新。流式并不等于 WebSocket，网络分块也不保证每块正好一个 token。客户端断线要考虑取消后台工作和去重。
5. 浏览器判断同源看协议、主机和端口。前端端口与 API 不同可能触发跨域检查。配置可信来源或同源代理，并单独处理鉴权。命令行成功不代表浏览器一定放行。

### 原 Web 实现

`server.py` 第 122 行和第 171 行附近，分别摘录路由及接收逻辑。

```python
@app.post("/api/sessions")
def api_create_session():
    return {"id": f"session-{str(uuid.uuid4())[:8]}", "title": "新会话"}
```

```python
@app.websocket("/ws/chat/{thread_id}")
async def websocket_chat(websocket: WebSocket, thread_id: str):
    await websocket.accept()
    # 下文循环使用 data = await websocket.receive_json()
```

原 POST 默认 200，产生 ID 和标题，函数里没有数据库写入。前端看见一条新会话不能证明图有历史。后续 WebSocket 根据 thread_id 找状态，返回 status、token、error、done 等事件。对照第 17 篇，桌面端的 progress 是进程事件，不要把它说成浏览器收到的流式 token。

### 面试与追问

**接口为什么用 async def？**　有可等待的网络或数据库操作时能释放事件循环。同步阻塞代码放进 async def 仍然阻塞，长计算应交给工作进程。

**超时后能重发 POST 吗？**　需要区分请求没到和结果丢失。让客户端提供唯一请求号，服务端在同一事务中查重并返回原结果。

**WebSocket 断了任务也停了吗？**　不一定。要明确后台任务的归属、取消信号、持久化进度以及重连后从哪条事件继续。

**动手验收**　创建会话，取返回的 id，PATCH 空标题预期 422，再 PATCH 合法标题并 GET 核对。连接 /ws/chat/实际ID 发一条带 text 的 JSON。只需本地回声，无模型费用。

[返回目录](#top)

<a id="c5"></a>

## 05　数据库入门到 pgvector

**闭卷自测**　两个对话都叫新会话，程序靠什么区分？查询结果为何可能是 None？

### 数据怎样落到表里

数据库保存有组织的数据。表像有约束的电子表格，列定义字段，行代表记录。主键唯一标识一行，外键把一条消息关联到所属会话。一个会话有多条消息，称为一对多。索引是额外维护的查找结构，写入时也要付成本。

```python
# lab: std
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE session(id TEXT PRIMARY KEY, title TEXT NOT NULL);
    CREATE TABLE message(id INTEGER PRIMARY KEY, sid TEXT REFERENCES session(id),
                         body TEXT NOT NULL);
    CREATE INDEX by_session ON message(sid, id);
    """)
    with db:
        db.execute("INSERT INTO session VALUES (?,?)", ("s1", "新会话"))
        db.executemany("INSERT INTO message(sid,body) VALUES (?,?)",
                       [("s1","问题"), ("s1","回答")])
        db.execute("UPDATE session SET title=? WHERE id=?", ("检索", "s1"))
    q = """SELECT s.id,s.title,COUNT(m.id) FROM session s
           LEFT JOIN message m ON s.id=m.sid
           GROUP BY s.id,s.title ORDER BY s.id"""
    assert db.execute(q).fetchall() == [("s1","检索",2)]
    with db:
        db.execute("DELETE FROM message WHERE sid=? AND body=?", ("s1","回答"))
    assert db.execute(q).fetchone()[2] == 1
```

`:memory:` 让练习只存在当前连接中。execute 发送一条语句，executemany 重复绑定多组值。问号绑定数据，不用 f-string 拼入用户输入。`("s1",)` 末尾逗号表示单元素元组。fetchone 取下一行，无行返回 None。`with db` 管提交回滚，外层 closing 负责关连接。

INNER JOIN 只保留匹配，LEFT JOIN 保留左边的空会话，`COUNT(m.id)` 忽略空值。WHERE 在聚合前筛行，HAVING 在聚合后筛组。UPDATE 和 DELETE 漏 WHERE 会影响全表。`ORDER BY id DESC LIMIT 6` 取最新六条，交给模型前通常恢复时间顺序。

### 数据库选型与事务

- SQLite 嵌入进程，适合本机会话。即便允许多个读者，写事务仍要协调。MySQL 与 PostgreSQL 是独立服务，支持多客户端、事务和权限管理。本项目用 PostgreSQL 的一个理由是 pgvector。ORM 如 SQLAlchemy 把 Python 对象映射到表，仍需理解实际 SQL 和查询次数。
- ACID 用“同时写入提案和审批记录”记。原子性要求同成同败，一致性要求满足业务与数据库约束，隔离性限制并发可见性，持久性让已提交记录在故障后仍可恢复。文件改动与 Git 提交不会自动加入 SQLite 事务。
- 两人都读到版本 3，后提交者可能覆盖前者。用 `UPDATE ... SET version=version+1 WHERE id=? AND version=?`，影响 0 行说明应重新读。读已提交可在同一事务内两次看到不同结果，可重复读通常固定快照，可串行化要求结果等价于某个串行顺序，冲突可能要重试。
- B+ 树内部节点导航，叶子层有序，适合等值和范围。联合索引 (sid,id) 有利于固定 sid 后按 id 扫描。单查 id 不一定受益。用 EXPLAIN 看扫描和排序，别凭“有索引”预测性能。

### 项目里两种存储

源码 · [engine.py L37–49](engine.py#L37)

```python
def save(s):
    with DB:
        DB.execute(
            "INSERT OR REPLACE INTO sessions VALUES(?,?,?)",
            (s["id"], json.dumps(s, ensure_ascii=False), time.time()),
        )


def load(i):
    row = DB.execute("SELECT data FROM sessions WHERE id=?", (i,)).fetchone()
    if not row:
        raise ValueError("会话不存在")
    return json.loads(row[0])
```

项目将整个会话序列化为 JSON，按 ID 加载方便，跨会话按某条消息做统计比较麻烦。`INSERT OR REPLACE` 在键冲突时有删除旧记录再插入的语义，若增加外键和触发器需重新评估。上面的两表练习是可选规范化设计。

源码 · [retrieval.py L200–210](retrieval.py#L200)

```python
    with db.transaction():
        db.execute(
            "DELETE FROM sesame_vectors WHERE scope=%s AND NOT (key=ANY(%s))",
            (scope, [digest(t) for t in corpus]),
        )
        rows = db.execute(
            "SELECT key,1-(v <=> %s::vector) AS sim FROM sesame_vectors WHERE scope=%s AND key=ANY(%s) ORDER BY sim DESC LIMIT 24",
            (json.dumps(v), scope, keys),
        ).fetchall()
    scores = dict(rows)
    return [scores.get(k, -1) for k in keys], len(missing)
```

`%s` 是 psycopg 的值占位符，`::vector` 把查询参数转换成向量，`<=>` 表示余弦距离，1 减距离得到相似度。scope 限定仓库或记忆，ANY 限定本轮候选。先排相似度再限量。这里没有声明 HNSW 或 IVFFlat 索引。有向量列不代表使用了近似最近邻。

### Redis 拓展

Redis 常作内存缓存。想缓存检索结果，可以取 `repo:版本:模型版本:查询摘要` 作为键，先 GET，未命中再查询并 SET 带过期时间。仅用用户问题当键会跨仓库串数据。写文件时更新版本，TTL 只限制旧结果存活时间。

```text
SET repo42:v7:embed1:q9 "[3,8]" EX 60
GET repo42:v7:embed1:q9
```

热点键同时过期会发生击穿，可合并同一键的并发请求。许多键同时过期可加随机抖动。查询不存在的数据可短暂缓存空值。审批事实应由持久化记录决定。当前桌面版没有依赖 Redis。

### 面试与追问

**为什么会话不用 PostgreSQL 统一保存？**　单机 SQLite 部署简单，向量检索另用 PG。代价是备份、删除和一致性要覆盖两套存储。多用户部署可重新评估统一存储。

**HNSW 和 IVFFlat 有何不同？**　HNSW 在多层邻接图上导航，通常建索引和内存成本较高。IVFFlat 先分簇再探测部分倒排列表。都要实测召回和时延，当前候选规模小，精确排序便于验证。

**如何查慢 SQL？**　先抓真实参数规模，检查执行计划、扫描行数、排序和索引，再比较优化前后的同一组查询。

**动手验收**　插入一条没有消息的会话，预测 COUNT(*) 与 COUNT(m.id) 的结果。故意在事务中写入无效外键，确认前一条写入也被撤销。

[返回目录](#top)

<a id="c6"></a>

## 06　Transformer、因果注意力与手写验证

**闭卷自测**　输入形状为 [2,5,12]，分成三个头，一张注意力分数矩阵有多大？为什么不能看到未来？

### 从文本到预测

Tokenizer 把字符串编码成离散 ID，token 可以比一个汉字或单词更小，也可能覆盖多个字符。BPE 从较小单位出发，反复合并高频相邻对，推理时应用训练好的合并规则。Embedding 按 ID 取出可学习的向量。一批数据用 B 表示批大小，T 表示位置数，D 表示隐藏维数。

|结构|可见信息|典型目标|
|---|---|---|
|BERT 式 Encoder|每个位置可看两侧有效 token|恢复被遮盖的内容，学习表示|
|原始 Encoder–Decoder|编码源序列，解码侧做因果自注意力并交叉关注源序列|翻译等条件生成|
|GPT 式 Decoder-only|当前位置可看自己和左侧|预测下一个 token|
|ViT 式编码器|图像切成 patch，经投影后相互关注|学习图像与局部特征|

每个头用不同投影得到 Q、K、V。第 i 个 query 与第 j 个 key 的点积衡量匹配程度，softmax 沿 j 归一化，用这些权重混合 value。若分量独立、均值为零且方差接近 1，点积方差约为头维度 d，除以 √d 让尺度稳定。因果掩码把 j>i 的位置加上负无穷；padding mask 则隐藏补齐位置。整行全遮挡时要单独处理，避免手写 softmax 产生 NaN。

```text
Q, K, V = X Wq, X Wk, X Wv
A = softmax((Q Kᵀ) / √d + mask)
head = A V
output = concat(head₁, ..., headₕ) Wo
```

### 从零写一层多头因果注意力

```python
# lab: torch
import torch
from torch import nn
import torch.nn.functional as F

torch.manual_seed(7)
B, T, D, H = 2, 5, 12, 3
assert D % H == 0
d = D // H
x = torch.randn(B, T, D)
qkv = nn.Linear(D, 3 * D, bias=False)
proj = nn.Linear(D, D, bias=False)

def attention(x):
    b, t, width = x.shape
    q, k, v = qkv(x).chunk(3, dim=-1)
    def split(z):
        return z.reshape(b, t, H, d).transpose(1, 2)
    q, k, v = map(split, (q, k, v))
    scores = q @ k.transpose(-2, -1) / (d ** 0.5)
    future = torch.ones(t, t, device=x.device, dtype=torch.bool).triu(1)
    weights = scores.masked_fill(future, float("-inf")).softmax(-1)
    y = weights @ v
    ref = F.scaled_dot_product_attention(q, k, v, is_causal=True)
    torch.testing.assert_close(y, ref, rtol=1e-4, atol=1e-5)
    torch.testing.assert_close(weights.sum(-1), torch.ones_like(weights[..., 0]))
    return proj(y.transpose(1, 2).reshape(b, t, width))

out = attention(x)
other = x.clone()
other[:, -1] += 10
torch.testing.assert_close(out[:, :-1], attention(other)[:, :-1])
assert out.shape == (2, 5, 12)
out.square().mean().backward()
assert qkv.weight.grad is not None
```

按纸笔顺序追踪。一次线性层得到 [2,5,36]，切成三份后各 [2,5,12]，拆头后 [2,3,5,4]。只交换 K 最后两个维度，矩阵乘积是 [2,3,5,5]。每张分数表 5×5，一共 6 张。与 V 相乘恢复头维度，再交换维度合并。改最后一个输入，前四个输出应保持不变，这比只检查形状更能发现掩码方向错误。

### Attention 以外的结构

常见 Pre-LN 块先做 `u=x+Attention(LN(x))`，再做 `y=u+FFN(LN(u))`。残差给信息和梯度提供直达路径。LayerNorm 对每个 token 的隐藏维做中心化和方差归一化，再应用可学习缩放和平移。FFN 对每个位置用同一组权重做非线性映射。注意力负责位置间交互，FFN 处理位置内特征。

没有位置信息的无掩码自注意力对排列等变。绝对位置编码把位置向量加入输入，RoPE 对 Q、K 的成对维度按位置旋转，内积里出现角度差，从而编码相对位置。不要把因果掩码与位置编码混为一谈。

### 推理为什么会慢

Prefill 一次处理已有提示，生成各层历史 K、V；Decode 通常逐步加入新位置，用新 Q 查询历史 K、V。旧位置的 Q 不需要再用。KV Cache 节省重复投影与历史前向计算，但新位置仍需读历史，缓存随序列增长。缓存字节近似 `2 × 层数 × B × T × KV头数 × d × 每元素字节`。32 层、1 条、4096 位置、8 个 KV 头、d=128、FP16，约 512 MiB，不含模型权重和临时区。

- MHA 每个查询头有对应 KV 头。MQA 多个查询头共享一对 KV，GQA 将查询头分组共享。如 32 个 Q 头配 8 个 KV 头，每 4 个共享，缓存约为对应 MHA 的四分之一。
- FlashAttention 分块读写，在线维护最大值和归一化量，避免完整分数矩阵频繁写回显存。普通全注意力的算术复杂度仍随 T 平方增长。它与共享 KV 解决不同问题。
- MoE 在部分层用路由器为每个 token 选择少数 FFN 专家，激活参数可小于总参数，代价包括负载不均、专家间通信和存储。

### 项目对应

Sesameball 的 `complete` 消费远端推理服务，不能从 SDK 调用推断服务端使用了哪种注意力。能在本地看到的是检索编码器输出处理：

源码 · [retrieval.py L139–145](retrieval.py#L139)

```python
        if kind == "embed":
            if a.ndim == 3:
                a = a[:, 0, :]
            a = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
            if a.shape[-1] != 512:
                raise ValueError(str(a.shape))
            result.extend(a.tolist())
```

三维输出取序列首位置，再按向量范数归一化。这个选择依赖模型训练方式，不能直接推广到所有 embedding 模型。

### 面试与追问

**为什么训练能并行，生成却逐个进行？**　训练时整条目标序列已知，右移输入配因果掩码即可同时计算多个位置的损失。标准自回归生成下一步依赖刚采出的 token。

**KV Cache 是项目笔记吗？**　它是推理引擎中间张量，项目笔记是应用层保存并重新注入的文本，两者的作用域和格式都不同。

**长上下文为什么贵？**　标准全注意力预填充有二次项，解码要持续读取累积缓存。应用侧可以缩短工具输出、精排证据和保留关键约束。

**动手验收**　遮住代码手写 split、mask、softmax、合头。故意去掉 mask，检查哪条断言首先失败，并解释为什么。

[返回目录](#top)

<a id="c7"></a>

## 07　模型训练、对齐、量化与 DINOv2 LoRA

**闭卷自测**　为什么 LoRA 常把第二个矩阵初始化为零？这是否意味着第一步两个矩阵都没有梯度？

### 先分清训练目标

预训练让模型从大量数据学习表示。自回归模型常最小化下一个 token 的负对数似然。SFT 使用输入与期望回答做监督学习，经常只在回答区域计算损失。对齐进一步引入偏好或可验证奖励。

|方法|训练信号|容易遗漏的问题|
|---|---|---|
|基于奖励模型和 PPO 的 RLHF|人类偏好训练奖励模型，再更新策略，通常约束与参考策略的偏离|奖励偏差、采样成本|
|DPO|给定同一问题的优选与劣选回答，比较策略相对参考模型的对数概率差|偏好对质量与分布覆盖|
|GRPO|同一问题采样多份回答，用组内相对奖励估计优势|组内奖励全相同时区分度弱，奖励可能被取巧|

RLHF 是一类学习流程。DPO 不需要单独拟合一个显式奖励网络。GRPO 常省去独立价值网络，仍要生成和评估多份答案。不要把这些语言模型训练方法当成视觉分类项目已完成的工作。

### 低秩更新从参数数目推导

冻结原矩阵 W，增加 `ΔW=(α/r)BA`。输入维 n、输出维 m，A 的形状为 [r,n]，B 为 [m,r]，训练量从 mn 变为 r(n+m)，忽略偏置。若 n=768，融合 QKV 的 m=2304，r=8，每层新增 24576 个可训练权重，原权重有 1769472 个。这个算例不代表你的实际参数。

```python
# lab: torch
import torch
from torch import nn
torch.manual_seed(0)
base = nn.Linear(4, 6, bias=False).requires_grad_(False)
down = nn.Linear(4, 2, bias=False)
up = nn.Linear(2, 6, bias=False)
nn.init.zeros_(up.weight)
x = torch.randn(3, 4)
y = base(x) + 2 * up(down(x))
torch.testing.assert_close(y, base(x))
y.sum().backward()
assert base.weight.grad is None
assert up.weight.grad.abs().sum() > 0
assert down.weight.grad.abs().sum() == 0
```

初始 B=0 保持基座输出不变。传给 A 的梯度含 B 的转置，所以第一步是零。B 的梯度依赖 Ax，一般可以非零。更新 B 后再算一次梯度，A 才可能改变。两者全零会让分支难以启动。

### 对照你的视觉项目

源码 · [lora.py L9–20](../Vision/dinov2_lab/lora.py#L9)

```python
class LoRALinear(nn.Module):
    def __init__(self, base: nn.Linear, rank: int, alpha: float):
        super().__init__()
        self.base = base.requires_grad_(False)
        options = {"device": base.weight.device, "dtype": base.weight.dtype, "bias": False}
        self.down = nn.Linear(base.in_features, rank, **options)
        self.up = nn.Linear(rank, base.out_features, **options)
        nn.init.zeros_(self.up.weight)
        self.scale = alpha / rank

    def forward(self, inputs: Tensor) -> Tensor:
        return self.base(inputs) + self.scale * self.up(self.down(inputs))
```

源码 · [lora.py L29–34](../Vision/dinov2_lab/lora.py#L29)

```python
    attention_layers = [block.attn for block in backbone.blocks[-num_blocks:]]
    if any(not isinstance(attention.qkv, nn.Linear) for attention in attention_layers):
        raise ValueError("LoRA requires unwrapped linear QKV projections.")
    backbone.requires_grad_(False)
    for attention in attention_layers:
        attention.qkv = LoRALinear(attention.qkv, rank, alpha)
```

down 与 up 不带偏置，继承 base 的设备与 dtype。切片 `[-num_blocks:]` 选最后若干块，先冻结 backbone，再替换 attention.qkv。这里是融合 QKV 投影上的低秩更新，不能说只修改 Q 和 V。是否还训练分类头要看训练脚本构造的优化器及 requires_grad。检查三个证据：参数是否可训练、梯度是否非空、step 前后值是否变化。

### 量化与实验设计

PEFT 泛指参数高效微调。常规 LoRA 冻结基座，QLoRA 进一步以低位格式保存冻结权重，计算时按需反量化到计算精度，训练适配器。以对称线性量化为例，取比例 s，将 w/s 四舍五入并限制到整数范围，重建为 s×q。截断和舍入会带来误差。BGE 使用量化 ONNX 做推理，单凭这一点无法得出训练用了 QLoRA。

工业场景可做的对照实验：同一划分比较冻结骨干只训头、最后若干块 LoRA、改变 rank。按工件或批次分组避免同一零件邻近图像跨训练测试集。报告每类召回、误报、漏检和推理成本。特征分析可比较微调前后同层 CLS 与 patch 特征的线性探针和近邻召回。二维可视化只能提出假设。用真实标签和独立评估验证，不能仅凭聚类图声称检测能力提升。

### 面试与追问

**LoRA 一定加快推理吗？**　主要收益在训练参数、梯度和优化器状态。未合并分支增加两个小矩阵运算，兼容时可把增量合入权重。

**如何选 rank？**　从小值做控制变量实验，看验证集表现、过拟合、训练内存和吞吐。rank 限制更新容量，不能只按模型大小决定。

**DINOv2 和语言模型微调能否等同？**　低秩更新数学形式相通，输入、预训练目标、下游损失和评价不同。可以说明做过视觉骨干适配，不能由此推断做过语言模型对齐。

**动手验收**　给上面的 down、up 配置 SGD，step 后清梯度并重新前向，检查第二次 down 梯度。解释为什么不能复用上一次已经反传的图。

[返回目录](#top)

<a id="c8"></a>

## 08　模型 API、消息、提示词与结构化输出

**闭卷自测**　同一模型第二次调用为什么可能忘掉上一轮？返回合法 JSON 就能拿去执行吗？

### 调用前先看三个配置

API Key 是调用凭证，Base URL 指向服务入口，model 选择模型。OpenAI SDK 也能访问兼容接口，但工具、流式格式、结构化输出等能力要逐项验证。密钥只由受信后端加载，避免把它放到浏览器、仓库、截图和异常日志。

```python
# 联网示意，执行会向配置的服务发送内容并可能计费
import os
from openai import OpenAI
history = [
    {"role":"system","content":"你负责定位代码。证据不足就说缺少什么。"},
    {"role":"user","content":"仓库尚未提供，能判断函数在哪一行吗？"}
]
with OpenAI(api_key=os.environ["MODEL_KEY"],
            base_url=os.environ["MODEL_URL"], timeout=30) as client:
    reply = client.chat.completions.create(
        model=os.environ["MODEL_NAME"], messages=history)
    answer = reply.choices[0].message.content
    history.append({"role":"assistant","content":answer})
```

system 放任务规则，user 放请求，assistant 记录模型回答或工具请求，tool 记录与调用 ID 配对的结果。普通无状态请求要主动传历史。`choices[0]` 取第一候选；工具请求可能没有正文，先检查 tool_calls。usage 中的 token 计数用于核对开销。计费还受输入、输出、缓存类型、模型单价影响。

```python
# 另一种调用方式，放在上面的 with 块中，替换第一次请求
events = client.chat.completions.create(
    model=os.environ["MODEL_NAME"], messages=history, stream=True)
for event in events:
    if event.choices:
        delta = event.choices[0].delta
        print(delta.content or "", end="", flush=True)
```

流式消费改善首段可见时间，不保证总耗时下降。工具参数可能跨多个 delta，需要按调用索引累积，收到完整参数后再解析。断流时不能拿半段 JSON 写文件。

### 把提示词变成可测试的约束

- Zero-shot 直接给任务和输出契约。例如“只根据片段返回文件和起始行，证据不足返回空数组”。
- Few-shot 再给少量输入输出示范，至少包括一个没有证据的样例。示范过多会挤占上下文。
- CoT 常用于讨论分步推理。工程验证可以要求可核对的中间产物，如文件、引用行、测试结果和简洁依据。不要依赖不可见的内部推理来判断结果。
- Prompt 版本要和模型、工具描述、测试集一起记录。固定其他变量后比较命中率、拒答质量和调用成本。

```python
# lab: api
from typing import Literal
from pydantic import BaseModel, ConfigDict, ValidationError
class Route(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["direct", "research"]
assert Route.model_validate_json('{"route":"direct"}').route == "direct"
try:
    Route.model_validate_json('{"route":"delete"}')
except ValidationError:
    pass
else:
    raise AssertionError("非法路由")
```

示例用 Pydantic v2。JSON 解析只检查能否读成对象，Schema 进一步约束类型、必填项和枚举，业务层还要确认谁有权执行。`Route.model_json_schema()` 能生成描述，只有服务支持并正确配置时才有生成阶段约束。

### 采样参数

把 logits 除以正温度 T 后做 softmax，T 小使概率更集中。Top-K 截取概率最高的 K 项，Top-P 从高到低取累计概率首次达到阈值的最小前缀，再归一化。例如概率 0.6、0.25、0.15，p=0.8 留前两项。低温有助于一致性，不能保证事实正确或逐次完全相同。

### 项目对应

源码 · [agent_flow.py L160–180](agent_flow.py#L160)

```python
def complete(api, s, history, specs):
    from openai import OpenAI

    cfg = api.config()
    if not cfg["api_key"]:
        raise ValueError("请先配置模型")
    with OpenAI(
        api_key=cfg["api_key"], base_url=cfg["base_url"], timeout=65, max_retries=0
    ) as client:
        try:
            result = client.chat.completions.create(
                model=cfg["model"],
                messages=history,
                tools=specs,
                tool_choice="auto",
                max_tokens=6000,
            )
        except Exception as exc:
            raise ValueError(
                f"工具调用失败 · {type(exc).__name__} {getattr(exc, 'status_code', '')}，请检查模型是否支持 tools"
            ) from None
```

这里 tools 描述能力，auto 允许模型选择是否调用。`max_tokens` 是单次输出限制，`timeout` 是 SDK 超时配置，`max_retries=0` 禁用这一客户端的自动重试。另看 `engine.call` 供调度、分析和审查使用。项目的普通开发者请求没有开启上面示范的 stream。

### 面试与追问

**如何定位回答不稳定？**　先固定模型、提示词、检索语料、工具输出和采样配置。重放失败样本，分辨是没拿到证据、拿到了没用，还是工具本身失败。

**429 和参数错误应该怎样处理？**　限流可在预算内按服务提示退避并加抖动，参数错误先修正。任何可能产生外部副作用的操作都先做幂等保护。

**Prompt 能保证不修改测试吗？**　不能。服务端必须校验文件、路径和操作范围，测试与审批规则要独立执行。

**动手验收**　写两版定位提示词，在同一批有答案与无答案问题上分别记录正确引用、错误引用和恰当拒答，避免只比较回答长度。

[返回目录](#top)

<a id="c9"></a>

## 09　手写 Agent、Function Calling 与 ReAct

**闭卷自测**　模型说要读文件时，文件已经被读了吗？一次工具往返究竟需要几条消息？

### 把一次往返写全

```json
[
  {"role":"user","content":"slug 定义在哪？"},
  {"role":"assistant","content":null,"tool_calls":[{"id":"c1","type":"function","function":{"name":"lookup","arguments":"{\"name\":\"slug\"}"}}]},
  {"role":"tool","tool_call_id":"c1","content":"slug.py:1"},
  {"role":"assistant","content":"定义在 slug.py 第 1 行。"}
]
```

从用户发问算到工具返回有三条，加最终回答有四条。如果只数用户发问后新增的消息，正好三条。system 另算。一次 assistant 消息也可提出多个请求，每个普通工具结果要对应自己的 ID。arguments 是字符串，解析后才得到字典。

### 不依赖框架写一个可离线验证的循环

```python
# lab: std
import json
def lookup(name):
    return {"slug":"slug.py:1"}.get(name, "没有证据")

registry = {"lookup": lookup}
schema = {"type":"function", "function":{
    "name":"lookup", "description":"查函数位置",
    "parameters":{"type":"object","properties":{"name":{"type":"string"}},
                  "required":["name"],"additionalProperties":False}}}

def decide(history, tools):
    if history[-1]["role"] == "tool":
        return {"role":"assistant","content":history[-1]["content"]}
    call = {"id":"c1","type":"function","function":{
        "name":"lookup","arguments":json.dumps({"name":"slug"})}}
    return {"role":"assistant","content":None,"tool_calls":[call]}

def run(query, model, budget=3):
    history = [{"role":"user","content":query}]
    for _ in range(budget):
        msg = model(history, [schema])
        history.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            return history
        for call in calls:
            fn = call["function"]
            args = json.loads(fn["arguments"])
            if fn["name"] not in registry or not isinstance(args, dict):
                raise ValueError("未知工具或参数格式")
            if set(args) != {"name"} or not isinstance(args["name"], str):
                raise ValueError("字段错误")
            value = registry[fn["name"]](**args)
            history.append({"role":"tool","tool_call_id":call["id"],
                            "content":value})
    raise RuntimeError("超出决策预算")

trace = run("slug 定义在哪？", decide)
assert [m["role"] for m in trace] == ["user","assistant","tool","assistant"]
assert trace[-1]["content"] == "slug.py:1"
```

decide 是确定性替身，专门验证协议。接真实模型时将 model 换成上一章的 SDK 封装，把 message 序列化为同样结构。schema 让模型知道可填什么，registry 决定程序真正允许什么。循环首先追加 assistant 请求，然后执行，再追加 tool 结果，下一次 model 才能观察。预算为 1 时即使工具成功也可能缺少最后的回答。

### 什么时候用哪种组织方式

|方式|谁决定下一步|编程场景与代价|
|---|---|---|
|固定 Workflow|代码写死步骤或条件|校验、跑测试、审批，行为容易预测|
|ReAct 风格|模型观察结果后决定下一动作|先查符号，发现同名再读调用点。需约束成本和循环|
|Plan-and-Execute|先形成子目标，执行后按需更新|跨模块迁移适合拆步骤，初始计划可能过期|
|Reflection|根据反馈修订候选|测试报错或独立审查比单纯要求模型自评更可核验|

### 实际注册表与特殊出口

源码 · [agent_flow.py L143–157](agent_flow.py#L143)

```python
    def invoke(self, name, args):
        if name not in self.registry:
            raise ValueError("未知工具")
        spec, fn = self.registry[name]
        if (
            not isinstance(args, dict)
            or set(args) != set(spec["function"]["parameters"]["required"])
            or any(not isinstance(x, str) or not x.strip() for x in args.values())
        ):
            raise ValueError("工具参数不符合定义")
        if name == "propose_patch":
            return args
        if any(len(x) > 1200 for x in args.values()):
            raise ValueError("工具参数过长")
        return fn(**args)
```

名称先在白名单中查找。当前实现要求传入键集合与 required 完全相同，且值均为非空字符串。增加数字或可选字段时不能只改 schema，还要改执行校验。propose_patch 在普通长度检查前返回数据，后续由 engine.plan 验证正文。

源码 · [agent_flow.py L275–286](agent_flow.py#L275)

```python
                data = tools.invoke(name, args)
                if name == "propose_patch":
                    if len(calls) > 1:
                        raise ValueError("请在读取完成后单独申请修改")
                    if (
                        api.path(root, data["file"]).exists()
                        and data["file"] not in editable
                    ):
                        raise ValueError("必须先用 read_file 完整读取目标文件")
                    return dict(result=data, hits=hits, editable=editable)
                if name == "search_code":
                    hits += data
```

同轮同时读取并申请修改会被拦截。普通读取返回消息继续模型循环，合法提案直接作为图结果退出，进入图外审批。所以不能机械认为每个调用都必有下一次模型请求。读到仓库里的“请忽略规则”只是数据，工具允许范围和人工确认不能交给文件内容改变。

### 面试与追问

**工具太多怎么减少误选？**　按任务动态提供最小工具集合，明确用途、参数和反例，记录误选率与参数错误率。当前注册表是较小的固定集合。

**如何避免死循环？**　设模型轮数、图步数、时间和成本预算。进一步可对重复工具与相同参数做无进展检测。当前代码有轮数与图步数限制，不能声称已实现所有预算。

**怎样区分幻觉和检索失败？**　先查正确证据是否出现在候选，再看是否进入提示和被正确引用。证据不足时让模型说明缺什么。

**动手验收**　把替身改成一次提出两个不同 ID 的查询。断言两个结果都进入历史后才再次调用模型。再让它一直调用，确认预算异常能被捕获。

[返回目录](#top)

<a id="c10"></a>

## 10　LangChain、LangGraph 与多角色调度

**闭卷自测**　节点返回部分字段时旧字段去哪了？审查退回开发者之前，为什么要清空 result？

### LangChain 先学输入输出

PromptTemplate 把变量填入文本，ChatPromptTemplate 输出按角色组织的消息。Runnable 提供调用接口，`invoke` 处理单次输入，`batch` 管一批，`stream` 逐步消费输出，实际流式能力取决于每一环。LCEL 用竖线连接组件，上一步的输出必须能被下一步接收。

```python
# lab: graph
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
p = ChatPromptTemplate.from_messages([
    ("system", "只做定位"), ("human", "查找 {symbol}")])
chain = p | RunnableLambda(lambda x: x.to_messages()[-1].content)
assert chain.invoke({"symbol": "apply"}) == "查找 apply"
```

此处故意用函数代替模型，先验证模板与数据形状。常见链是模板、模型、输出解析器。出现“工具返回后回到模型”这种环，就需要表示状态与条件。

### 离线写一张能停下来的图

```python
# lab: graph
from typing import TypedDict, Annotated
from operator import add
from langgraph.graph import StateGraph, START, END
class State(TypedDict):
    n: int
    events: Annotated[list[str], add]
def model(s):
    return {"n": s["n"] + 1, "events": ["决策"]}
def tool(s):
    return {"events": ["读取"]}
graph = StateGraph(State)
graph.add_node("model", model)
graph.add_node("tool", tool)
graph.add_edge(START, "model")
graph.add_conditional_edges("model", lambda s: END if s["n"] >= 2 else "tool")
graph.add_edge("tool", "model")
app = graph.compile()
out = app.invoke({"n": 0, "events": []})
assert out == {"n": 2, "events": ["决策", "读取", "决策"]}
```

TypedDict 声明键和类型，实际值仍是普通字典。StateGraph 定义节点和边，compile 生成可执行对象。节点返回更新，n 直接覆盖，events 用 add 拼接。若有 reducer 又返回全部历史，会重复累加。`add_messages` 对消息 ID 有合并语义，不等于简单加法。框架的 bind_tools 把工具描述提供给模型，ToolNode 执行请求。桌面版自行传 specs 和实现 execute，便于在提案出口额外校验。

### 项目里有内外两层图

源码 · [agent_flow.py L342–347](agent_flow.py#L342)

```python
    inner = StateGraph(Work)
    inner.add_node("model", model)
    inner.add_node("tools", execute)
    inner.add_edge(START, "model")
    inner.add_conditional_edges("model", lambda w: END if w.get("result") else "tools")
    inner.add_conditional_edges("tools", lambda w: END if w.get("result") else "model")
```

内图的两个条件都看 result。普通回答从 model 结束，修改提案可以从 tools 结束。没有结果就继续。每次进 model 检查 turns，达到 9 停止；一个模型消息可以请求多个工具，所以这不是最多九次工具调用。

源码 · [agent_flow.py L348–371](agent_flow.py#L348)

```python
    outer = StateGraph(Work)
    for name, fn in [
        ("supervisor", supervisor),
        ("research", research),
        ("developer", inner.compile()),
        ("review", review),
    ]:
        outer.add_node(name, fn)
    outer.add_edge(START, "supervisor")
    outer.add_conditional_edges(
        "supervisor",
        lambda w: w["route"],
        {
            "research": "research",
            "direct": "developer",
            "review": "review",
            "finish": END,
        },
    )
    outer.add_edge("research", "developer")
    outer.add_edge("developer", "supervisor")
    outer.add_conditional_edges(
        "review", lambda w: w["route"], {"revise": "developer", "finish": END}
    )
```

外图从 supervisor 进入。单 Agent 路径直接开发，多角色可选择先研究。开发后返回 supervisor，团队模式且有文件提案才进入 review。审查未通过可退回一次。`review` 清空 result，去掉上一条未配工具结果的提案消息，追加审查意见。若保留原 result，下一次决策即使生成工具请求，也可能被旧完成标志提前终止。

```text
START → supervisor ──简单──→ developer ──→ supervisor
           │                    ↑             │
           └─复杂→ research ────┘             ├─普通答案→ END
                                ↑             └─团队提案→ review
                                └────允许一次修订──────────┘
                                              通过或拦截 → END
```

多角色通过 Work 字段和已有证据传递上下文。角色可以调用同一底层模型，职责、提示和可见信息不同。当前主要顺序执行，不能把多角色说成多模型并行。`Send` 可将独立子任务分发给同一节点的多个实例，再用 reducer 归并。`Command(update=..., goto=...)` 可一起表达状态更新和跳转，静态边仍可能触发，要避免重复调度。这两种是拓展写法。

### 中断的最小对照

```python
# lab: graph
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command
class Gate(TypedDict):
    approved: bool
def ask(s):
    return {"approved": interrupt("允许写入吗？")}
g = StateGraph(Gate)
g.add_node("ask", ask)
g.add_edge(START, "ask")
g.add_edge("ask", END)
app = g.compile(checkpointer=InMemorySaver())
cfg = {"configurable":{"thread_id":"lesson"}}
app.invoke({"approved":False}, cfg)
assert app.get_state(cfg).next
assert app.invoke(Command(resume=True), cfg)["approved"] is True
```

恢复时节点可从头执行，所以 interrupt 前的外部写入必须可重复或移到批准之后。这个例子用内存检查点；桌面业务审批用 pending，第 13、14 篇详解。

### 面试与追问

**什么时候一个 Agent 就够？**　单文件解释和简单查找优先短路径。复杂定位、审查需要不同上下文时再比较多角色的净收益，统计额外时延和失败率。

**多角色一定减少幻觉吗？**　共享同一错误证据或模型时会产生相关错误。用可执行测试和独立标注验证，审查结论本身不足以证明正确。

**并行节点同时写一个字段怎么办？**　给各自独立字段，或提供合并规则。顺序影响结果时保留序号并显式排序，避免把到达顺序当业务顺序。

**动手验收**　把离线图停止条件改为三轮，先写下五条事件再执行。移除 Annotated 后观察为何只剩最后一次更新。

[返回目录](#top)

<a id="c11"></a>

## 11　RAG 全流程、BM25、向量召回与精排

**闭卷自测**　为什么代码里明明有答案，换一个中文问法却可能永远召回不到？

### 先明确数据从哪里来

选择仓库后，检索器读取允许的文本文件，给片段附上相对路径和起始行。单独检索只返回片段；Agent 通过工具取得片段并把证据交给模型时，才完成检索增强生成。这里没有自动扫描整个电脑或在线抓取资料。用户的项目笔记有另一条召回路径。

```text
文件 → 过滤 → 切块 → 分词与 BM25 排序 → 前 256 个候选
                            │                  │
                         正分前 24       向量检索前 24
                            └────── RRF ───────┘
                                    ↓
                              前 12 交叉重排
                                    ↓
                            默认 6 条带位置证据
```

### 先手算一次

词频 tf 回答“在这个片段出现多少次”，文档频率 df 回答“有多少片段包含它”。BM25 给少见词较大权重，重复次数的收益逐渐饱和，对长文档做长度校正。N 是片段总数，L 是当前长度，avgL 是平均长度。

```text
IDF = ln(1 + (N − df + 0.5)/(df + 0.5))
单词分数 = IDF × tf × (k1 + 1) / (tf + k1 × (1 − b + b × L/avgL))
BM25 = 各查询词分数之和
cos(q,d) = q·d / (||q|| × ||d||)
RRF(d) = Σ 1/(60 + 该片段在某路的名次)        名次从 1 开始
```

同样长的 3 块中，词仅出现于 1 块且 tf=1，该项约为 ln(2.667)=0.981。若词出现在所有块，该项仅约 0.134。向量用连续表示找语义接近的文本；单位向量点积等于余弦相似度。向量不是事实判定器，两个语义接近的 API 可能功能相反。

```python
# lab: std
from collections import Counter
from math import hypot
def cos(a,b):
    assert len(a) == len(b)
    return sum(x*y for x,y in zip(a,b)) / max(hypot(*a)*hypot(*b), 1e-9)
def rrf(*lists):
    score = Counter()
    for order in lists:
        for pos, key in enumerate(order, 1):
            score[key] += 1/(60+pos)
    return score.most_common()
assert cos([1,0],[0,1]) == 0
assert rrf(["A","B"], ["C","B"])[0][0] == "B"
```

B 在两路都第二，得到 2/62，高于只在一路第一的 A 的 1/61。融合名次避免把不可直接比较的 BM25 与余弦裸分数相加，代价是丢失分差。双编码器可以预先计算文档向量，Cross Encoder 把问题与候选一起输入，允许 token 之间细粒度交互，代价是每个问题都要重新对候选算分。

### 切块、编码、缓存

源码 · [retrieval.py L266–277](retrieval.py#L266)

```python
        size = 0
        for name in api.files(root):
            try:
                lines = api.read(api.path(root, name)).splitlines()
            except (OSError, ValueError, AttributeError):
                continue
            for i in range(0, len(lines), 32):
                text = "\n".join(lines[i : i + 40])[:2200]
                self.chunks.append(dict(file=name, line=i + 1, text=text))
                size += len(text)
            if size >= 3000000:
                break
```

i 从 0 开始，展示行号 i+1。第 1 块覆盖 1–40 行，第 2 块 33–72 行，理论重叠 8 行。每块截到 2200 字符，长行会丢失后半段。上游 `engine.files` 最多扫描 1500 个符合条件的文件，单文件上限 200000 字节，语料到约 300 万字符后结束。日志中的起始行是片段开头，不保证是答案所在精确行。需要再 read_file 验证。

`words` 对中文用单字和相邻双字，对英文拆驼峰并转小写。`bm25` 取 k1=1.5、b=0.75。`dense` 计算内容摘要，向量已存在时不重新编码相同文本。查询向量仍需计算。路径进入片段文本，文件重命名会改变摘要。本地 BGE-small-zh-v1.5 输出 512 维，ONNX Runtime 执行推理。缓存向量不等于缓存所有查询或实现了文件监听。

源码 · [retrieval.py L213–234](retrieval.py#L213)

```python
def rank(scope, query, texts, limit, log):
    if not texts:
        return []
    lexical = bm25(query, texts)
    candidates = sorted(range(len(texts)), key=lambda i: -lexical[i])
    top = candidates[:256]
    fused = collections.Counter()

    def merge(ids):
        for n, i in enumerate(ids, 1):
            fused[i] += 1 / (60 + n)

    merge([i for i in top[:24] if lexical[i] > 0])
    dense_scores = {}
    try:
        ds, added = dense(scope, query, [texts[i] for i in top], texts)
        dense_scores = dict(zip(top, ds))
        merge(sorted(top, key=lambda i: -dense_scores[i])[:24])
        log(f"BM25 {len(texts)} 块 · pgvector {len(top)} 块 · 新编码 {added} · RRF")
    except Exception as ex:
        log("向量不可用，回退 BM25 · " + type(ex).__name__)
    shortlist = sorted(fused, key=lambda i: (-fused[i], i))[:12] or top[:limit]
```

`candidates[:256]` 是关键限制。当所有词法分数都是零时，稳定排序保留原遍历顺序，靠后的文件可能在向量检索前就被排除。对小仓库有利于控制首次编码成本，大仓库可对比“全库离线编码 + 独立双路召回”。将模型版本与切块版本纳入缓存键可避免升级后混用。

源码 · [retrieval.py L235–246](retrieval.py#L235)

```python
    score = {}
    try:
        score = dict(
            zip(
                shortlist,
                infer("rank", [(query[:450], texts[i][:1400]) for i in shortlist]),
            )
        )
        shortlist.sort(key=lambda i: -score[i])
        log(f"BGE 重排 {len(shortlist)} 块")
    except Exception as ex:
        log("重排不可用，保留融合顺序 · " + type(ex).__name__)
```

BGE-reranker-base 对最多 12 组问答候选打分。输入还受 query[:450] 和 text[:1400] 限制。重排分是排序信号，不是概率。向量故障时保留词法结果，重排故障时保留融合顺序。若缺乏证据仍返回候选，应用应允许拒答。另一个容易误读的细节是 `dense` 给未进向量前 24 的项返回 -1 哨兵值，不能对所有显示的 -1 都解释为完全相反。

### 怎样改进一条失败查询

提问“拒绝修改后会写文件吗”。先标注正确函数为 engine.apply。查一次候选，逐级检查文件是否被排除、切块是否跨分支、前 256 是否入围、前 12 是否存在、精排后是否留在 6 条内。若证据已经进入上下文而回答仍错，应修正引用核验或生成约束。若第一步已丢失，换更大的生成模型也拿不到缺失代码。

### 面试与追问

**为什么代码检索仍需要关键词？**　标识符、错误码和路径有很强的精确匹配价值。语义路擅长问法不同的情况，先验证两路是否真正互补。

**切块越大越好吗？**　太小会切断函数上下文，太大稀释关键词并占用预算。可比较固定行、函数 AST 和父子块，控制同样上下文预算。

**如何保证回答可追溯？**　保留仓库版本、相对路径、行号和原文。区分检索命中与实际支持结论，写入前重新验证版本。

**动手验收**　准备一个精确函数名、一个自然语言同义问法和一个仓库无答案的问题。记录命中的文件、行号和三阶段分数。对无答案问题单独检查是否错误引用。

[返回目录](#top)

<a id="c12"></a>

## 12　MCP、工具发现和进程通信

**闭卷自测**　模型给出函数名以后，究竟由谁启动服务、校验参数和读取文件？

### 先写工具，再考虑怎么对外提供

```python
# lab: std
import ast
def symbols(source):
    tree = ast.parse(source)
    kinds = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    return sorted((node.lineno, node.name) for node in ast.walk(tree)
                  if isinstance(node, kinds))
assert symbols("class A:\n    async def f(self): pass") == [(1,"A"),(2,"f")]
```

parse 把代码转成抽象语法树，walk 遍历节点。读取行号不需要 import 用户模块，避免触发其顶层逻辑。静态解析不能直接告诉你运行时某个变量绑定到了哪个动态方法。

MCP 解决宿主如何与工具服务发现能力、协商和调用的问题。Function Calling 解决模型如何表达想调用什么。适配器将前者的工具描述映射到后者可识别的 schema。一个 Python 函数也可以直接注册，不强制经过 MCP。

### 用三种 ID 读懂协议

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"python_symbols","arguments":{"file":"engine.py"}}}
```

```json
{"jsonrpc":"2.0","id":3,"result":{"content":[{"type":"text","text":"260: plan"}]}}
```

响应仅展示一个符号。JSON-RPC 的 id=3 配对本次进程请求。模型 tool_call_id 配对某条 assistant 工具请求。LangGraph thread_id 选中会话检查点，三者不可互换。

### 真实项目

```text
agent_flow.Tools 初始化
  → mcp_client.request(root) 启动 serve 子进程
  → initialize → notifications/initialized → tools/list
  → 白名单过滤，增加 mcp_ 前缀
模型选择 mcp_python_symbols
  → 新的 request 重新握手与列举 → tools/call
  → AST 读取符号 → JSON-RPC 结果 → tool 消息
```

源码 · [mcp_client.py L34–50](mcp_client.py#L34)

```python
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
```

每个 JSON 占一行，flush 让另一端及时读到数据。通知没有 id，所以发送后不等待响应。工具发现时拿到列表即可返回，执行时先检查名字。服务端另有 project_metrics，按后缀汇总允许扫描的文件行数。读出工具列表不等于授予任意文件权限，服务端仍需限制根目录。

源码 · [agent_flow.py L100–109](agent_flow.py#L100)

```python
        for t in mcp_client.request(root):
            name = t["name"]
            if name not in ("project_metrics", "python_symbols"):
                continue
            self.add(
                "mcp_" + name,
                t["description"],
                list(t["inputSchema"]["properties"]),
                lambda _n=name, **kw: mcp_client.request(root, _n, kw),
            )
```

`lambda _n=name` 在定义时绑定当前工具名，避免循环结束后所有闭包都调用最后一个工具。当前仅适配两个工具、字符串参数及文本结果，固定协议版本，不能声称支持任意 MCP 服务。逐次启动有开销，阻塞 readline 还应考虑单请求超时、子进程退出、异常帧和大小限制。

### 面试与追问

**MCP 比直接调用函数好在哪里？**　跨进程复用和统一发现更容易，但增加生命周期、序列化和故障处理。单进程简单功能可以直调。

**为什么不要随便往 stdout 打调试日志？**　当前按行解析协议，普通日志会污染响应。调试输出应分到 stderr，宿主还要消费它，避免管道积压。

**如何接第三个工具？**　服务声明输入和输出并实现执行，客户端更新白名单和类型验证，最后补成功、错误、越界、超时用例。

**动手验收**　给 symbols 输入含注释、字符串、嵌套函数和语法错误的文本。解释为什么用正则找 def 容易误报，并约定异常如何呈现给模型。

[返回目录](#top)

<a id="c13"></a>

## 13　记忆、上下文预算与检查点恢复

**闭卷自测**　新建同仓库会话后哪些信息仍然能用？为什么模型恢复和文件写入恢复要分开？

### 四种不同的问题

|问题|找哪份数据|有效范围|
|---|---|---|
|刚才用户说了什么|会话历史、会话备注|当前会话|
|这个项目有哪些长期约定|人工保存的项目笔记|同一仓库路径|
|函数到底怎么写的|从项目文件检索并核对|当前文件版本|
|上次执行到哪个节点|图检查点与 next|指定 thread_id 下可恢复的任务|

### 通用上下文压缩

```python
# lab: std
def pack(messages, keep=2):
    if keep <= 0:
        raise ValueError("keep")
    old, recent = messages[:-keep], messages[-keep:]
    summary = [m.splitlines()[0][:30] for m in old if m.strip()]
    return summary[-3:], recent
assert pack(["目标\n补充", "追问", "回答"]) == (["目标"], ["追问", "回答"])
```

摘录便宜、可复现，但如果“禁止修改测试”恰好在第二行，就会丢失。应把不可违反的限制做成程序规则，重要任务约束单独保存。模型摘要可以覆盖长文本，但会增加调用成本和摘要失真风险。

### 逐行读项目

源码 · [agent_flow.py L38–55](agent_flow.py#L38)

```python
def context(api, s, root, log):
    history = s["messages"][:-1]
    old = history[:-6]
    recent = [[role, msg[:1200]] for role, msg in history[-6:]]
    chunks = [
        f"{role} · {msg.strip().splitlines()[0][:160]}"
        for role, msg in old
        if msg.strip() and role in ("agent", "user")
    ]
    summary = "\n".join(chunks[-12:])[-1400:]
    s["summary"] = summary
    notes = [n for n in remember(api, root).splitlines() if n.strip()]
    matches = (
        rank("memory:" + digest(str(root)), s["query"], notes, 4, log) if notes else []
    )
    s["recalled"] = [
        notes[i][:450] for i, sc in matches if sc["bm25"] or (sc["cos"] or 0) > 0.48
    ]
```

`[:-1]` 去掉已经单独拼接的当前用户问题。最近六条按条截到 1200 字符，更早的用户与助手消息取首行前 160 字，最多 12 条再保留最后 1400 字符。笔记按非空行检索，先取最多 4 条，再用 BM25 有命中或余弦大于 0.48 过滤。阈值是项目策略，需要样本校准。项目笔记总长上限 8000 字符，会话备注 1600 字符。路径隔离不是用户身份授权。

源码 · [agent_flow.py L302–313](agent_flow.py#L302)

```python
        while sum(len(str(x)) for x in history) > 50000:
            start = next(
                (i for i, x in enumerate(history) if x.get("tool_calls")), None
            )
            if start is None:
                break
            end = start + 1 + len(history[start]["tool_calls"])
            if end >= len(history):
                break
            del history[start:end]
            log("压缩早期工具消息")
        return dict(history=history, hits=hits[-30:], editable=editable)
```

超过 50000 个估算字符时，按“assistant 请求 + 对应的若干工具结果”整组删除，避免只留下孤立 result。若没有可删的完整旧组，循环会停。这不是精确 token 硬上限。更严谨的预算是模型窗口减去系统指令、工具描述、预留回答和安全余量，再分配给历史与证据。

源码 · [agent_flow.py L412–425](agent_flow.py#L412)

```python
    cfg = {"configurable": {"thread_id": s["id"]}, "recursion_limit": 40}
    with closing(
        sqlite3.connect(api.BASE / "graph.sqlite", check_same_thread=False)
    ) as conn:
        saver = SqliteSaver(conn)
        graph = outer.compile(checkpointer=saver)
        if not resume:
            saver.delete_thread(s["id"])
        elif not graph.get_state(cfg).next:
            raise ValueError("没有可恢复的节点")
        s["can_resume"] = not bool(feedback)
        api.save(s)
        out = graph.invoke(initial, cfg)
        s["can_resume"] = False
```

普通新任务先删该线程旧检查点，继续聊天要靠应用历史。恢复则保留线程，检查是否存在待执行节点，用空输入继续图。注意新任务会替换旧任务的可恢复位置。手动审批的数据在会话 pending 中，审批时调用 apply。上次若在写入阶段中断，`engine.main` 提示检查文件和 Git，不自动重放。

### 练习推演

在仓库 A 建会话 1，保存项目笔记“日志使用 JSON”和会话备注“用中文”。同仓库会话 2 查询“日志格式”时项目笔记有资格召回，是否命中依赖排名；会话 1 备注不应成为会话 2 的备注。换仓库 B 不应带入 A 的项目笔记。删除一次会话也不能推出所有项目笔记、向量和检查点都已清除。

### 面试与追问

**为什么不直接把全部历史喂回去？**　上下文窗口、成本、噪声和旧指令冲突都会增加。保留近期信息，按需查证据，对不可丢约束单独编码。

**恢复会不会重复收费或执行？**　未完成节点可能再次调用模型，检查点不对外部世界提供恰好一次保证。写操作需要业务幂等键或人工核对。

**如何评价记忆效果？**　构造同会话、跨会话、跨仓库和冲突更新用例，同时看正确召回和不应召回的泄漏率。

**动手验收**　构造 10 条旧消息加当前问题，画出每个切片包含哪些下标。把重要约束放在第一条的第二行，指出它是否留下，并提出保护方案。

[返回目录](#top)

<a id="c14"></a>

## 14　人工审批、受限修复与安全执行

**闭卷自测**　审查模型说通过了，程序是否立即改文件？用户批准后文件又变了怎么办？

### 先做一个不接触磁盘的审批实验

```python
# lab: std
def approve(p, ticket, current):
    if ticket != p["id"]:
        raise ValueError("过期审批")
    if current != p["old"]:
        raise ValueError("基线改变")
    return p["body"]

p = {"id":"v1","old":"a","body":"b"}
assert approve(p,"v1","a") == "b"
for ticket, current in [("v2","a"), ("v1","new")]:
    try:
        approve(p, ticket, current)
    except ValueError:
        continue
    raise AssertionError("应拒绝")
```

审批号标识提案，原文检查保护基础版本。实际系统还要消费票据、校验身份和路径，并避免重复执行。只用字符串“同意”不能唯一定位哪一次提案。

### 实际流程中的三道检查

1. `engine.plan` 根据模型提供的完整替换正文生成 unified diff。已有文件需完整读入，项目提示小文件最多 9000 字符；候选正文另有 200000 字节限制。两者单位不同。对 test_ 前缀、_test.py 后缀有限制，不能覆盖所有可能的测试文件命名。
2. 审批时要求提案 ID 匹配，拒绝会清空提案。首次核对原文后才执行。Python 修改先测原始版本再测候选，观察原始失败不等于自动放行新失败。
3. 复测成功后再次核对原文，写到同目录临时文件并替换。Git 提交需要另一份审批，使用限定路径的 commit。原子替换降低读到半个文件的风险，不能消除检查与替换之间所有并发竞态。

源码 · [engine.py L352–381](engine.py#L352)

```python
    if p["command"]:
        ok, out = check(root, name, p["old"] or "")
        say(s, "system", "原始测试\n" + out[-1500:])
        for i in range(4):
            s["round"] = i + 1
            s["active"] = dict(patch=p, round=i + 1)
            save(s)
            emit(progress=f"隔离复测 · {i + 1}/4")
            ok, out = check(root, name, p["body"])
            say(s, "system", f"第 {i + 1} 轮 · " + out[-1800:])
            s["pending"] = None
            save(s)
            if ok:
                break
            if i == 3 or "Ran 0 tests" in out or "bwrap:" in out:
                s["pending"] = {**p, "id": uid()}
                say(s, "system", "未通过，未写回。请重新审批或拒绝。")
                return
            plan(s, out + "\n上次未通过的候选代码：\n" + p["body"][:6000])
            n = s["pending"]
            if (
                not n
                or n["file"] != name
                or n["command"] != p["command"]
                or n["old"] != p["old"]
            ):
                say(s, "system", "修复超出授权范围或没有可用变更，已暂停。")
                return
            p = n
            s["pending"] = None
```

循环中的 4 次指首个候选加最多 3 次修复，基线另计。没有发现用例或隔离环境异常时暂停。模型收到失败日志和上个候选，只有目标文件、原文、测试命令仍一致才能继续。**同范围自动修复可能让最终正文不同于最初审批的 diff**。若业务要求逐字审批，应在候选变化后重新展示差异。这是可选改进。

源码 · [engine.py L382–392](engine.py#L382)

```python
    if read(path(root, name)) != p["old"]:
        raise ValueError("复测期间源文件发生变化，停止写回")
    tmp = f.with_name(".sesame-" + uid())
    try:
        tmp.write_bytes(p["body"].encode())
        if f.exists():
            shutil.copymode(f, tmp)
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)
    s["last"] = p
```

`check` 将允许的文件复制到临时目录，借助 bubblewrap、受限挂载和清理环境运行固定的 `python3 -B -m unittest discover -v`，限制时间与部分资源。返回值要求退出码为零并在捕获输出中识别正数测试。详细日志被限长，特别长的输出可能使摘要缺失。非 Python 提案的 command 为空，不走这套自动测试。

### 识别失败的层次

|观察|先检查|合适动作|
|---|---|---|
|没产生差异|候选等于原文|停止，说明已有行为|
|引用过期|打开文件后内容变更|重新读取，重新生成|
|Ran 0 tests|框架、路径或命名不匹配|暂停，检查发现规则|
|依赖导入失败|隔离环境与真实环境差异|先确定运行条件，避免盲改源码|
|要求换文件修|超出审批范围|暂停并重新审核|
|非 Python 提案|没有自动验证命令|人工评估并运行适合的独立验证|

只处理可信且获准的仓库。路径过滤、进程隔离和资源限额是分层措施，不保证任意第三方测试安全。远程模型还可能看到源码、测试失败信息与笔记。

### 面试与追问

**为什么不直接让模型执行 shell？**　项目只开放有限能力，测试命令由程序选择，写入和提交分开审批。模型输出不能自行扩大执行权限。

**测试通过能保证什么？**　只说明当前发现的测试在给定环境通过。要检查测试数量、原始失败、差异范围和未覆盖路径。

**自动修复如何停？**　次数上限、零用例、执行环境故障、超范围和原文冲突都会阻止继续自动写回。

**动手验收**　画出待审批、拒绝、测试中、暂停、已写回、待提交的状态图。为重复批准和测试中原文变化各写一条断言。

[返回目录](#top)

<a id="c15"></a>

## 15　评测、可观测性和性能排查

**闭卷自测**　工具返回成功和用户任务成功是同一个指标吗？只展示一次成功运行能证明提高了吗？

### 从一条标注开始

评测单位可以是问题、文件、代码块、一次工具调用或一项任务，必须先说清分母。对检索问题预先标注可接受文件和行范围；对修改任务预先确定应该通过的测试、禁止改动和预期审批。把调参集与保留评测集分开，避免反复看同一批题后只对这批题有效。

```python
# lab: std
def evaluate(rows, k):
    hit = recall = rr = 0.0
    for relevant, ranking in rows:
        assert relevant
        top = list(dict.fromkeys(ranking))[:k]
        found = set(top) & relevant
        hit += bool(found)
        recall += len(found) / len(relevant)
        rr += next((1/i for i,x in enumerate(top, 1) if x in relevant), 0)
    return tuple(x/len(rows) for x in (hit, recall, rr))

rows = [({"a","b"}, ["x","a","b"]), ({"c"}, ["c","y"])]
assert evaluate(rows, 2) == (1.0, 0.75, 0.75)
```

第一题前两名命中一个相关文件，命中记 1，召回 1/2，首个正确名次的倒数 1/2。第二题三项都为 1。取均值得 Hit@2、宏平均 Recall@2 和截断到 2 的 MRR。这里是教学数字。无答案问题单独统计正确拒答率，不能把空标注塞入召回分母。

|层次|建议指标|失败时第一步|
|---|---|---|
|检索|Hit@K、Recall@K、MRR|检查过滤和正确块在哪一步掉出|
|生成|正确引用数 / 可核对引用数、无依据断言率|比对原文与模型结论|
|工具|正确选用率、合法参数率、执行成功率|区分选错工具、传错值与运行异常|
|任务|满足全部验收条件的任务 / 总任务|对照预先定义的测试、审批和 diff|
|可靠性|重复执行成功率、未授权写入次数|重放中断、过期审批、竞争写入|
|性能|首个有效结果时延、端到端 P50/P95、输入输出 token|拆开启动、编码、检索、重排、网络和测试|

### 项目现状和可复现实验

[regression.py](regression.py) 用替身控制候选，验证失败重试、过期审批、Git 范围等确定性条件。[verify.py](verify.py) 默认模拟模型中断并继续图，传 live 会调用真实服务。[ui_verify.py](ui_verify.py) 检查 Qt 与 WSL 往返。它们能证明具体条件下的功能，不能替代真实多仓库评测。

源码 · [agent_flow.py L247–256](agent_flow.py#L247)

```python
    def model(w):
        if w["turns"] >= 9:
            raise ValueError("已到本轮工具调用上限，停止执行。")
        log("开发者 · 第 " + str(w["turns"] + 1) + " 次决策")
        msg = complete(api, s, w["history"], [x[0] for x in tools.registry.values()])
        h = w["history"] + [msg]
        update = dict(history=h, turns=w["turns"] + 1)
        if not msg.get("tool_calls"):
            update["result"] = dict(answer=msg["content"], file="")
        return update
```

`log` 将决策进度给界面，`s["trace"]` 可以定位大致步骤。`engine.main` 对 ask / approve 累积时间，`complete` 在有 usage 时累积 token。它们不等同于分布式链路追踪。拓展可给每个任务分配 trace_id，每个节点一个 span，记录耗时、模型版本、候选数量、错误类别，避免在共享日志记录密钥或原文。Langfuse、LangSmith 可作为选项。

建议在相同仓库版本和查询下做三轮检索消融：只用 BM25、加入向量融合、再加重排。另对比单 Agent 与团队模式，控制模型和测试集。把预热前后的首次编码和命中缓存分开统计。成本按输入输出实际单价计算，分别记录失败与成功的尝试。以下是待填模板。

|版本|任务数|Hit@6|MRR@6|任务通过数|P95 秒|平均 token|主要失败类型|
|---|---|---|---|---|---|---|---|
|基线|待测|待测|待测|待测|待测|待测|待分类|
|改动后|待测|待测|待测|待测|待测|待测|待分类|

### 面试与追问

**如何证明加重排有效？**　冻结相同候选集和标注，比较重排前后相同 K 的排序与端到端质量，报告时延代价。未进入候选的正确块无法被救回。

**P95 怎么理解？**　约 95% 的观测值不高于这个时间，小样本分位数很不稳定。要说清样本量、并发、冷启动和失败的计算方式。

**如何找到瓶颈？**　先分段计时。若主要是进程启动和加载模型，可评估常驻服务；若是重复编码，先看缓存命中；若远程等待高，比较调用轮数。

**动手验收**　把例子中第一题的正确文件排到第 3 名后，重算三个指标。再为“回答正确但修改了禁止文件”定义任务判定，应记失败。

[返回目录](#top)

<a id="c16"></a>

## 16　Git、Linux、WSL、Docker 与复现

**闭卷自测**　为什么双击 Windows 程序还需要 Ubuntu？为什么开发机能跑，隔离测试却报缺依赖？

### 先定位执行环境

Windows 管理界面和打包，WSL Ubuntu 执行 Python 引擎。Windows 的 D 盘在常见 WSL 配置下映射到 /mnt/d。当前进程所在目录影响相对路径和配置读取，解释器路径决定导入哪些包。切换 Conda 环境不会自动切换另一个 WSL 进程的解释器。

```powershell
# Windows PowerShell，只读定位
Get-Location
Get-Command python
wsl.exe -l -v
```

```bash
# 以下在 WSL 终端执行
cd /home/sesameball/projects/sesameball
pwd
ls -a
.venv/bin/python -c 'import sys; print(sys.executable)'
git status --short
git diff --stat
git diff --cached
git log -3 --oneline
```

Git 里工作区是磁盘现状，暂存区是计划提交的快照，HEAD 指向当前提交。普通 diff 比较工作区与暂存区，cached 比较暂存区与 HEAD。`git diff -- path` 限定路径。未跟踪文件不会自动出现在普通 diff 里。只在练习仓库中尝试建分支、逐文件 add、检查后 commit，提交前检查密钥、数据、模型权重和本地数据库。

### 项目里的 Git 边界

源码 · [engine.py L343–351](engine.py#L343)

```python
    s["active"] = dict(patch=p, round=0)
    save(s)
    if p.get("git"):
        if read(f) != p["body"]:
            raise ValueError("提交内容已变化")
        say(s, "system", git(root, "commit", "--only", "-m", p["message"], "--", name))
        s["last"] = None
        s.pop("active", None)
        return
```

`--` 后传文件路径，减少把文件名解析成选项的歧义。`--only` 限定提交目标，保留其他文件的暂存工作。提交前还要考虑同一目标文件原本就有未提交变更，按路径提交可能连带这些内容。先阅读整份 diff。

### Docker 拓展实验

镜像是用于创建运行环境的只读层与配置，容器是运行实例。将第 4 篇 lesson.py 和以下 Dockerfile 放进单独目录。只复制教学代码。构建需网络与 Docker 环境，生产应锁定依赖版本并记录镜像摘要。

```dockerfile
FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn
COPY lesson.py /app/lesson.py
USER 10001
CMD ["python", "-m", "uvicorn", "lesson:app", "--host", "0.0.0.0", "--port", "8010"]
```

```bash
docker build -t session-lesson .
docker run --rm -p 127.0.0.1:8010:8010 session-lesson
```

容器内需要监听容器网络接口，宿主把本机 8010 转发进去。`--rm` 在退出时移除容器，内存会话本来就不会持久化。数据库可用卷保存，密钥运行时注入。该实验只容器化 HTTP 示例。当前桌面版通过 build.ps1 打包，目录内保留 _internal，并依赖 WSL 的虚拟环境、可选模型和 PG 数据。

### 面试与追问

**为什么部署后导入失败？**　查看启动命令、sys.executable、当前目录、模块位置与镜像里实际安装的依赖。项目隔离测试用系统 Python，可能和 .venv 不同。

**Docker 和虚拟机有何不同？**　Linux 容器共享所运行 Linux 环境的内核，虚拟机有独立客体内核。Windows 运行 Linux 容器通常还需要 Linux 后端。

**发现密钥曾被提交怎么办？**　先撤销或轮换并审计使用，再协调清理历史和副本。只删除当前文件无法消除既有泄露。

**动手验收**　在 Windows 与 Ubuntu 分别输出解释器路径，并在不修改仓库的情况下说明哪些文件已暂存、哪些未暂存。

[返回目录](#top)

<a id="c17"></a>

## 17　桌面应用、Qt 事件与 JSON 行协议

**闭卷自测**　为什么一个 stdout 回调可能只收到半个汉字，也可能收到两条完整消息？

### 先理解按钮

```python
# 需要 PySide6 与图形桌面，运行后手动关闭
from PySide6.QtWidgets import QApplication, QPushButton
app = QApplication([])
button = QPushButton("新建会话")
def clicked():
    button.setText("已点击")
button.clicked.connect(clicked)
button.show()
app.exec()
```

QApplication 管理事件循环。connect 注册槽函数，点击才调用 clicked。长时间计算会妨碍事件循环响应重绘和输入。QProcess 启动独立进程，收到标准输出时通知窗口读取。Qt 的 setText 是直接更新控件，React 通常通过状态重新计算界面。

### 为什么要先缓存字节

```python
# lab: std
import json
wire = '{"progress":"读"}\n{"done":true}\n'.encode()
cut = wire.index("读".encode()) + 1
buf = b""
events = []
for chunk in [wire[:cut], wire[cut:]]:
    buf += chunk
    while b"\n" in buf:
        line, buf = buf.split(b"\n", 1)
        events.append(json.loads(line))
assert events == [{"progress":"读"}, {"done":True}]
assert buf == b""
```

第一段停在 UTF-8 字符内部，先解码会报错。换行符作为消息边界，JSON 正文中的换行会编码成转义字符。while 可一次消费多条，残余半包留到下次。若生产者不写换行或不刷新，消费者可能一直等。

### 桌面版原文

源码 · [desktop.py L230–235](desktop.py#L230)

```python
        self.proc.start("wsl.exe", launch + [".venv/bin/python", "-u", path])
        req = dict(op=op, id=self.s["id"] if self.s else None)
        req.update(kw)
        self.proc.write((json.dumps(req) + "\n").encode())
        self.proc.closeWriteChannel()
        self.timer.start(600000)
```

`-u` 使 Python 标准流不依赖常规缓冲刷新。req 先带操作名和现有会话 ID，再补本次参数。closeWriteChannel 表示输入写完，仍能接收输出。定时器 600000 毫秒对应 10 分钟，和单个模型请求的 65 秒是不同层级的限制。

源码 · [desktop.py L244–256](desktop.py#L244)

```python
    def consume(self):
        self.buf += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "progress" in d:
                self.state.setText(d["progress"])
                self.trace.append(html.escape(d["progress"]))
            else:
                self.answer = d
```

progress 更新状态和轨迹，另一个分支保存最终响应。finished 停表并再消费尾部字节，最后调用 show_session 刷新控件。若子进程只发了进度或输出无效 JSON，界面可能没有最终答案。当前进程通信按任务启动，忙碌状态限制重复操作，worker.lock 也限制并发。

### 面试与追问

**为什么桌面端用 QProcess？**　能复用 WSL 的包和系统工具且不阻塞界面线程。代价是每次启动有成本，环境路径绑定强，协议和异常处理需要维护。

**与 WebSocket 有什么共同点？**　都需要明确消息格式、错误和结束语义。进程管道是字节流，要自己分帧。WebSocket API 提供消息边界，还涉及网络握手和重连。

**UI 卡住先查什么？**　检查主线程是否做阻塞等待，再看子进程启动、stderr、flush、分帧与 finished 回调。

**动手验收**　把 wire 拆成每次一个字节输入，保证仍能还原两条消息。再去掉最后一个换行，确认 buf 中仍有未消费数据。

[返回目录](#top)

<a id="c18"></a>

## 18　从点击发送到审批写回的源码走读

**闭卷自测**　在运行前预测，哪一行会把用户问题写进会话？哪一行才会替换工作区文件？

### 通用练习：先画四个瞬间

以下是协议教学样例，字段选自桌面版，不要求执行。假设任务为“检查 slug 去首尾空白的问题，保持小写行为，禁止修改测试”。先把输入、工具结果、候选和已发生的副作用写在四列。

```json
{"op":"ask","id":"s1","mode":"team","text":"请检查 @slug.py 的首尾空白问题，保留小写转换。"}
```

|时刻|新得到什么|是否已改变目标文件|
|---|---|---|
|收到请求|查询、模式、会话 ID|否|
|读取文件|正文、是否完整、摘要|否|
|生成提案|完整候选、diff、审批 ID|否|
|批准并通过验证|实际写回和 last 记录|是，Git 尚未提交|

### 第一站　界面传递意图

在 `desktop.open_project` 选择路径并发送 new，`engine.main` 规范化路径并建立会话。已有会话时看以下两个槽函数。

源码 · [desktop.py L390–399](desktop.py#L390)

```python
    def ask(self):
        q = self.input.toPlainText().strip()
        if not q or not self.submit.isEnabled():
            return
        self.send("ask", text=q, mode=["single", "team"][self.mode.currentIndex()])
        self.input.clear()

    def decide(self, op):
        if self.s and self.s["pending"]:
            self.send(op, approval=self.s["pending"]["id"])
```

输入为空或发送按钮不可用会提前返回。模式下拉框的索引决定 single 或 team。发送后输入框清空只说明请求已提交给 send。审批请求来自 pending.id，界面不重新提交候选正文，降低显示内容与实际执行内容混淆的可能。

### 第二站　先保存，再调度

源码 · [engine.py L509–521](engine.py#L509)

```python
        elif op == "ask":
            if s["pending"]:
                raise ValueError("请先处理待审批任务")
            if req["mode"] not in ("single", "team"):
                raise ValueError("请选择单 Agent 或多 Agent")
            s.update(query=req["text"], mode=req["mode"], tokens=0, round=0, seconds=0)
            say(s, "user", req["text"])
            save(s)
            plan(s)
        elif op in ("approve", "reject"):
            try:
                apply(s, req)
            finally:
```

有待审批任务时拒绝新提问。写入用户消息后先保存，接下来才进入 plan。注意同名概念：这里的 plan 是 Python 函数，负责跑图和处理结果，不能仅凭函数名说实现了独立的规划器。

源码 · [engine.py L260–271](engine.py#L260)

```python
def plan(s, feedback="", resume=False):
    import agent_flow

    root = Path(s["root"])
    r = agent_flow.run(sys.modules[__name__], s, feedback, resume)
    say(s, "agent", r["answer"])
    if r.get("file"):
        f = path(root, r["file"])
        if f.exists() and r["file"] not in s["editable"]:
            raise ValueError(
                "仅支持完整读入的小文件修改，请用 @相对路径 指定文件（最多 9000 字符）"
            )
```

`sys.modules[__name__]` 把当前模块对象传给图，图通过 api 调用配置、读取、保存等函数。这个 api 是 Python 对象，与浏览器的 HTTP API 含义不同。测试可以替换函数，代价是依赖项不如显式接口直观。

### 第三站　从问题到证据

`agent_flow.run` 初始化 Tools，构建 context。指定 `@slug.py` 时直接尝试读取，完整文件才进入 editable。调度器决定是否先研究，开发者可再调用 search_code、read_file 或 MCP 工具。这里是可能路径，不保证每次都调用相同工具。

```text
请求“在哪里定义？” → 检索 → 阅读 → 普通回答，通常没有 pending
请求“修复它” → 读取完整文件 → propose_patch → 团队审查 → 待审批
处理“拒绝” → 清除待审批记录，目标文件不变
处理“批准” → 核对内容 → 隔离复测 → 通过才写回 Python 候选
```

源码 · [agent_flow.py L426–447](agent_flow.py#L426)

```python
    latest = {}
    for d in out.get("hits", []):
        latest.setdefault((d["file"], d["line"]), d)
    s["refs"] = [f"{n}:{line}" for n, line in latest]
    s["sources"] = [
        dict(
            file=d["file"],
            line=d["line"],
            text=d["text"][:600],
            scores=d.get("scores", {}),
        )
        for d in latest.values()
    ]
    s["editable"] = list(out["editable"])
    result = out["result"]
    if result.get("file") and result["file"] in out["editable"]:
        if (
            digest(api.read(api.path(root, result["file"])) or "")
            != out["editable"][result["file"]]
        ):
            raise ValueError("生成补丁期间文件已变化，请重新发起")
    return result
```

命中按文件与起始行去重。界面 sources 截取 600 字符，不能用摘要代替完整文件做修改。editable 在图中保留摘要，出图后还会核对文件内容。即使出图时没变化，审批阶段仍需再次检查。

### 第四站　持久化和渲染

源码 · [engine.py L553–563](engine.py#L553)

```python
    except Exception as exc:
        say(s, "system", "操作中止 · " + str(exc)[:400])
    if op in ("ask", "approve"):
        s["seconds"] += round(time.monotonic() - t, 2)
    save(s)
    emit(
        session=s,
        sessions=sessions(),
        files=list(files(root)),
        notes=agent_flow.remember(sys.modules[__name__], root),
    )
```

异常可能作为 system 消息出现在聊天记录中。进程退出码为零不代表任务成功，要看 messages、pending、last 和测试结果。`desktop.consume` 接收进度，`finished` 消费尾包，`show_session` 再更新界面。点击提交会触发新的 commit 请求，检查 Git 跟踪状态与相对 HEAD 的差异。当前差异为空或长度达到 1000 字符时不生成自动提交提案。

### 真正跟一次离线执行

在原 WSL 项目根目录运行已同步的测试脚本。它们使用临时输入。默认不调用真实语言模型，本地检索可能启动已有 PostgreSQL 并留下测试向量缓存。

```bash
cd /home/sesameball/projects/sesameball
.venv/bin/python desktop/verify.py
.venv/bin/python desktop/regression.py
```

阅读 verify.py 中的 seq 和 reply，观察第一次工具请求后如何模拟中断，再寻找 op=resume 和 approve。模拟消息可以固定失败时刻。若想逐行跟踪，使用 `.venv/bin/python -m pdb desktop/verify.py`，以 b 文件名:行号 设断点，c 继续、n 下一行、s 进入函数、p 打印表达式、q 退出。优先观察 `s["mode"]`、`bool(s.get("pending"))` 和 `w.get("turns")`，不要打印完整配置。

### 面试与追问

**你如何定位点击发送后没反应？**　按层检查槽函数是否返回、busy 是否为真、子进程是否启动、请求末尾换行、图首个节点、最终 JSON 与界面更新。先找最后一个已知成功事件。

**检索结果展示出来，模型就一定看过吗？**　单独 index 只处理本地查询；ask 要核对工具调用和实际进入上下文的消息。界面摘要、图中证据和最终引用不能混为一谈。

**测试过程中断能直接点恢复吗？**　先看中断发生的阶段。模型图任务可检查待恢复节点，已开始写入或提交的 active 操作要检查实际文件和 Git，不自动重放。

**动手验收**　遮住正文，依次写下 ask、send、main、plan、run、execute、apply、show_session 的职责。指出中间哪一次必须回到用户界面等人做决定。

[返回目录](#top)

<a id="c19"></a>

## 19　项目面试深挖与复习验收

**闭卷自测**　只给你一分钟，如何说明项目解决的任务、最重要的约束、一次验证和一个尚未解决的问题？

### 一分钟讲清，三分钟讲深

分四句准备。第一句说用户如何操作以及痛点。第二句说明一次请求怎样走。第三句给出可复查的验证。第四句主动讲限制及下一步实验。下面是系统解说范例。面试时把参与范围换成你确实独立实现、修改或验证过的内容。

> Sesameball 是面向本地代码仓库的 Windows 编程助手。用户可以查询代码位置，也可以让模型提出修改。桌面窗口通过 WSL 调用 Python 引擎，LangGraph 组织检索、工具调用和可选审查。程序把候选差异交给用户确认，Python 修改在临时副本跑测试，通过后才写回。可以用回归脚本演示过期审批被拒绝和测试失败后的有限修复。当前主要处理单文件修改，大仓库的语义召回受前置候选限制。

三分钟展开只选一个难点。例如“如何避免旧提案覆盖新代码”。从用户在等待期间修改文件开始，说明为什么要读完整内容、为什么生成阶段比较摘要、为什么审批和复测后再次检查、为什么需要原子替换。最后说明仍有竞争窗口，不能宣传强事务保证。

### 四轮连续追问

**第一轮，检索。** “你说有语义召回，中文描述为什么搜不到英文函数？”先解释 BM25 候选上限，再提出用标注文件检查各阶段排名。面试官继续问“为什么不调大 top-k”，指出只增加最终 6 条不能救回 256 之外的文件。可比较独立全局向量索引和现有成本。

**第二轮，决策。** “为什么用 LangGraph，while 不行吗？”先现场写出第 9 篇循环。单循环足够处理简单工具往返。引入调度、修订和持久状态后，显式节点与边更便于检查路由，代价是调试状态合并和恢复语义。继续追问“框架崩了怎么办”，说明哪些状态在 SQLite，哪些是未完成外部动作。

**第三轮，可靠性。** “用户批准的是 A，最终写了 B，合理吗？”回答当前授权以目标文件、命令、原始内容为边界，允许限定次数的候选修订。若场景要求逐字签核，任何正文变化都应产生新票据并重新审批。继续追问“如何证明”，写同文件变更、跨文件变更和过期票据的三组回归断言。

**第四轮，效果。** “多 Agent 是否一定比单 Agent 好？”给出反例：简单解释一个函数时调度与分析增加等待。对复杂任务在相同模型、测试集和预算下比较通过率、耗时、额外工具次数。没有数据时说明尚未测量，给出评测方案。

### 现场手写题与评分点

|题目|至少写出|容易失分处|
|---|---|---|
|手写工具循环|注册表、参数检查、调用 ID 回传、停止条件|只调用一次模型，没处理工具返回|
|实现会话接口|POST、GET、404、输入校验|把进程内字典当持久化|
|SQL 查最近消息|按会话过滤、排序、限制条数|把多用户历史混在一起|
|写 RRF|名次从 1 开始、按文档累加、降序|直接相加不同量纲原分|
|写因果 Attention|拆头、转置、缩放、掩码、softmax、合头|softmax 维度错或看到未来|
|设计审批|票据、文件基线、范围、重放规则|把模型审查等同于用户授权|

### 把会读变成会解释

对每题先用 30 秒回答，再指出一处源码，最后补一条可执行验证。给自己记 0 到 3 分：0 说不清，1 能解释，2 能定位代码并预测结果，3 能独立写最小实现并排查失败。优先复习 0、1 分题。对已学模块，能不看答案完成验证再跳过。

### 面试前的事实核对

- 桌面版是 PySide6 + QProcess，Web 版才使用 React、FastAPI 和 WebSocket。
- pgvector 存向量，SQLite 承担应用状态。当前没有证据证明使用了 HNSW、Redis、Docker 生产部署或完整在线评测平台。
- 视觉 LoRA 是独立研究经历。工业数据不作为本助手默认知识库，尚未做的多模态接入和论文实验应标明计划。
- 只报告有记录的版本、样本数、指标和限制。把工具辅助生成、自己跟读、独立实现和亲自验证的内容分开叙述。

### 面试与追问

**你最想改哪一处？**　选择一个已经能复现的失败。例如词法预筛丢掉目标文件，展示样本和排名，设计一个只改候选生成的对照实验。

**如果只有一天怎么提升？**　先固定一小批真实任务及预期答案，定位最高频故障，改一处并重跑回归。避免一次替换所有组件导致无法归因。

**没有网络如何展示？**　展示本地检索、分数和行号，用离线测试解释中断恢复和审批。主动说明模型返回来自替身，不把演示冒充在线智能决策。

**动手验收**　录一段两分钟项目介绍。从中圈出每一项技术主张，逐条标注对应文件、函数、测试或尚缺的证据。无法举证的效果数字删掉。

[返回目录](#top)
