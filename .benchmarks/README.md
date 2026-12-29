# 仓库检索评测

[实验结果](results.md) · [每条查询的排名和耗时](comparison.csv)

## 数据与指标

评测语料固定在 Git 提交 `72251a12191fd771d2eda25819d3e7c5c91fe15d`，包含 48 个可检索文件和 227 个片段。全部方案读取相同快照，保留 Markdown。评测目录以点开头，不会被桌面端默认索引。

[开发集](dev.tsv) 使用第一轮 24 处实现，指导了分流规则、扩词词表和融合权重的选择。[新增验证集](check.tsv) 在改动检索器前从同一仓库另选 16 处实现。每行包含路径、目标行、关键词和中文问题。这些问题由助手根据源码编写，关键词常含原始标识符。两组存在同文件以及重叠片段，新增题也由同一作者设计，不能代表跨仓库盲测或真实使用分布。两种问法共享目标，不能当作 80 个独立样本。

每题标注一个位置，命中要求返回片段完整包含该代码行。重叠窗口只计一次。Recall@5 等于前五命中率。MRR@10 用首次命中的倒数排名，十名外记零。为统一计算，所有方案请求 12 条，Agent 调用默认取 5 条，界面搜索默认取 6 条。仅验证代码定位，不评价生成回答或补丁质量。

## 对照方法

- baseline 加载旧提交的原版模块，BM25 初筛、BGE 向量、等权 RRF、前 12 交叉编码重排。
- bm25 使用缓存词频的 BM25，返回正分项。
- route 让明确关键词走 BM25，中文长问题优先搜索非 Markdown、非 TXT 片段，组合关键词和向量排名。显式手册查询优先返回文档。
- expanded 在分流基础上加入通用中英编程词表，去除中文单字噪声，关闭向量检索。
- fast 使用扩词和分流，并按 1 与 0.25 的权重融合词法和向量排名，RRF 常数为 10。两路各取 24 项，不做交叉编码重排。开发阶段还试过 0.6 的向量权重。

比较 route 和 fast 可观察扩词影响，比较 expanded 和 fast 可观察增加语义召回的影响。原版和新版同时改变了多个环节。语料小于 256 块，无法评估大仓库初筛损失。

## 运行

在 WSL 项目根目录执行，依赖现有 Python 环境、桌面端本地 BGE 模型和 pgvector。把 py 指向项目虚拟环境。先在新的工作副本执行以保留原始记录。首次加载可能建立本地向量缓存。

```bash
set -eo pipefail
export PYTHONHASHSEED=0
py=.venv/bin/python
corpus=$(mktemp -d)
git archive 72251a12191fd771d2eda25819d3e7c5c91fe15d | tar -xf - -C "$corpus"
"$py" .benchmarks/test_search.py
for variant in baseline bm25 route expanded fast; do
  "$py" .benchmarks/run.py "$corpus" "$variant"
done
"$py" .benchmarks/report.py
for variant in baseline fast; do
  "$py" .benchmarks/index_cost.py "$corpus" "$variant"
done
```

只复算表格可直接用 Python 3.11+ 执行 `python .benchmarks/report.py`。程序会从 JSONL 返回路径和起始行校验每题名次。pos 为 0 表示前 12 未命中。

计时覆盖复用 Corpus 的 find 调用，每个方案独立进程预热后按相同顺序运行，每题一次。WSL CPU，量化 ONNX，三线程，本地向量缓存。P95 取最近秩。不含建库、进程启动、模型首次加载和界面绘制。桌面单次搜索会重新构建 Corpus，线上体感耗时不能用这里的预热数据替代。

## 结果解读

新增验证题上，分流与扩词在关闭向量时命中 26/32，加上向量后命中 27/32。主要收益来自分流和扩词。向量融合在本次仅多命中一道题，需用更多项目确认增益。开发阶段用过 0.6 的向量权重，最后按开发集选择 0.25。词表来自开发时的编程术语归纳，未调用外部翻译服务。

另在 WSL 读取 Windows D 盘上的同一快照，每个版本预热一次再重复十次，构建 Corpus 的中位耗时为原版 1619.93 ms、新版 1610.74 ms。这个环节没有明显加速。复测时请将快照放在相同类型的文件系统，特别是默认 mktemp 路径通常位于 Linux 文件系统。计时原始值见 index-baseline.json 和 index-fast.json。
