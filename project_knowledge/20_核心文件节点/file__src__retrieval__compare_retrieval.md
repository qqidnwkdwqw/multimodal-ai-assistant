---
type: file
node_id: file__src__retrieval__compare_retrieval
source_path: src/retrieval/compare_retrieval.py
graph_level: 3
tags:
  - file
  - retrieval
  - evaluation
  - project-map
  - graph-level-3
---
# compare_retrieval.py

## 文件路径

`src/retrieval/compare_retrieval.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

对比 BGE、BM25 和 Hybrid RRF 三种检索方式，生成统一实验报告。

## 函数/方法清单

### `build_method_report(method_name, retrieval_details, evaluation_queries, categories, top_k)`

- **作用**：为单个检索方法生成完整评估报告——复用 `evaluate_dataset()` 算指标，逐题补充检索详情、相关性等级、漏检信息（Hybrid 额外记录两路原始排名与分数）。
- **参数**：
  - `method_name`（str）：`bge` / `bm25` / `hybrid_rrf`。
  - `retrieval_details`（dict）：{query_id: 检索结果列表}。
  - `evaluation_queries`（list[dict]）：适配后的评估查询。
  - `categories`（dict）：分类映射。
  - `top_k`（int）：截断位置。
- **返回**：dict，含 query_count、overall_metrics、category_metrics、failure_analysis、query_results。

### `compare_hybrid_ndcg(method_reports, top_k)`

- **作用**：逐题比较 Hybrid 与两个基线的 nDCG@K，统计胜 / 平 / 负（容差 1e-9）。
- **参数**：
  - `method_reports`（dict）：三种方法的报告。
  - `top_k`（int）：nDCG 截断位置。
- **返回**：dict，含 `hybrid_vs_bge`、`hybrid_vs_bm25` 的 {wins, ties, losses}。

### `run_comparison(chunk_path, embedding_path, evaluation_path, top_k=5, candidate_k=20, rrf_k=60, output_path=None)`

- **作用**：完整对比实验入口——读三份数据、校验、构建 BM25 索引、加载模型，对每题分别执行 BGE / BM25（各取 candidate_k 候选）与 RRF 融合，生成三方法报告与逐题比较，保存到 `outputs/evaluation/retrieval_comparison_report.json`。
- **参数**：
  - `chunk_path`（str 或 Path）：分块 JSON 路径。
  - `embedding_path`（str 或 Path）：向量 JSON 路径。
  - `evaluation_path`（str 或 Path）：评估集 JSON 路径。
  - `top_k`（int）：最终参与评估的数量。
  - `candidate_k`（int）：每路候选数量。
  - `rrf_k`（int）：RRF 平滑参数。
  - `output_path`（str 或 Path 或 None）：报告保存位置。
- **返回**：dict 报告（experiment_info、methods、pairwise_ndcg_comparison）。

### `main()`

- **作用**：默认运行入口——使用操作系统样本数据执行 `run_comparison()`。

## 模块常量

- `METHOD_NAMES = ("bge", "bm25", "hybrid_rrf")`、`DEFAULT_TOP_K = 5`、`DEFAULT_CANDIDATE_K = 20`、`DEFAULT_RRF_K = 60`。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__retrieval__embedding]]、[[20_核心文件节点/file__src__retrieval__similarity]]、[[20_核心文件节点/file__src__retrieval__bm25]]、[[20_核心文件节点/file__src__retrieval__hybrid]]、[[20_核心文件节点/file__src__retrieval__evaluation]]、[[20_核心文件节点/file__src__retrieval__run_evaluation]]（复用其 load_json / 校验 / 适配 / 分类函数）。
