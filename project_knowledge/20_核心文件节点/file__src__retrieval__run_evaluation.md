---
type: file
node_id: file__src__retrieval__run_evaluation
source_path: src/retrieval/run_evaluation.py
graph_level: 3
tags:
  - file
  - retrieval
  - evaluation
  - project-map
  - graph-level-3
---
# run_evaluation.py

## 文件路径

`src/retrieval/run_evaluation.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

运行 BGE 单方法检索评估，生成整体指标、分类指标和失败分析报告。

## 函数/方法清单

### `load_json(file_path)`

- **作用**：读取 JSON 文件并检查顶层必须是字典。
- **参数**：
  - `file_path`（str 或 Path）：文件路径。
- **返回**：dict。

### `validate_evaluation_data(embedded_result, evaluation_data)`

- **作用**：校验向量数据与评估集——文本块 ID 有效且不重复、query_id 不重复、分类存在、相关性等级只能是 1/2、标注引用的 chunk_id 必须真实存在。
- **参数**：
  - `embedded_result`（dict）：向量化数据。
  - `evaluation_data`（dict）：评估集（queries、categories）。
- **返回**：set[str]，可用文本块 ID 集合。

### `adapt_evaluation_queries(queries)`

- **作用**：把评估集的 `relevance_judgments` 字段改名为评估模块需要的 `relevant_chunks`。
- **参数**：
  - `queries`（list[dict]）：评估集 queries。
- **返回**：list[dict]，适配后的查询列表。

### `calculate_category_metrics(query_results, categories, k)`

- **作用**：按问题分类计算各类别的平均指标（宏平均）。
- **参数**：
  - `query_results`（list[dict]）：逐题结果（含 category 与指标）。
  - `categories`（dict）：分类代码到名称映射。
  - `k`（int）：截断位置。
- **返回**：dict，{分类代码: {category_name, query_count, average_metrics}}。

### `build_query_details(evaluation_queries, retrieval_details, metric_results, k)`

- **作用**：整理每道题的检索详情——给每条检索结果附人工相关性等级，统计漏检（分高度相关 / 部分相关），标记完全未命中。
- **参数**：
  - `evaluation_queries`（list[dict]）：适配后的评估查询。
  - `retrieval_details`（dict）：{query_id: 检索结果列表}。
  - `metric_results`（list[dict]）：`evaluate_dataset()` 的逐题指标。
  - `k`（int）：截断位置。
- **返回**：list[dict]，逐题详情。

### `analyze_failures(query_details)`

- **作用**：汇总整个评估集的完全未命中、漏检统计。
- **参数**：
  - `query_details`（list[dict]）：`build_query_details()` 输出。
- **返回**：dict，含 complete_miss / incomplete 的问题 ID 与数量、漏检高度相关 / 部分相关块数量。

### `run_evaluation(embedding_path, evaluation_path, top_k=5, output_path=None)`

- **作用**：完整 BGE 评估入口——读数据、校验、加载模型、逐题真实检索、计算指标、生成报告并保存（默认 `outputs/evaluation/operating_systems_bge_retrieval_report.json`）。
- **参数**：
  - `embedding_path`（str 或 Path）：向量 JSON 路径。
  - `evaluation_path`（str 或 Path）：评估集 JSON 路径。
  - `top_k`（int）：截断位置。
  - `output_path`（str 或 Path 或 None）：报告保存位置。
- **返回**：dict 报告（experiment_info、overall_metrics、category_metrics、failure_analysis、query_results）。

### `main()`

- **作用**：默认运行入口——使用操作系统样本数据执行 `run_evaluation(top_k=5)`。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__retrieval__embedding]]、[[20_核心文件节点/file__src__retrieval__similarity]]、[[20_核心文件节点/file__src__retrieval__evaluation]]。
- 其 `load_json`、`validate_evaluation_data`、`adapt_evaluation_queries`、`calculate_category_metrics` 被 [[20_核心文件节点/file__src__retrieval__compare_retrieval]] 复用。
