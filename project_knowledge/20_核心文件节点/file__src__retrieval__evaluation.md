---
type: file
node_id: file__src__retrieval__evaluation
source_path: src/retrieval/evaluation.py
graph_level: 3
tags:
  - file
  - retrieval
  - evaluation
  - project-map
  - graph-level-3
---
# evaluation.py

## 文件路径

`src/retrieval/evaluation.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

计算检索评估指标，包括 Recall@K、MRR 和 nDCG@K。

## 函数/方法清单

### `_validate_relevance(relevant_chunks)`

- **作用**：私有函数——检查相关性标注：必须是 {chunk_id: 等级} 字典，等级只能为整数 1 或 2（排除 bool）。
- **参数**：
  - `relevant_chunks`（dict）：相关性标注。
- **返回**：None；不合法抛 TypeError / ValueError。

### `recall_at_k(retrieved_ids, relevant_chunks, k)`

- **作用**：计算前 k 个检索结果找回的相关文本块比例（找回数 / 标注总数）。
- **参数**：
  - `retrieved_ids`（list[str]）：检索返回的 chunk_id 排名列表。
  - `relevant_chunks`（dict）：相关性标注。
  - `k`（int）：截断位置，正整数。
- **返回**：float，0～1。

### `reciprocal_rank(retrieved_ids, relevant_chunks)`

- **作用**：MRR——第一个相关结果排名的倒数；无命中返回 0。
- **参数**：
  - `retrieved_ids`（list[str]）：检索排名列表。
  - `relevant_chunks`（dict）：相关性标注。
- **返回**：float。

### `ndcg_at_k(retrieved_ids, relevant_chunks, k)`

- **作用**：nDCG@K——按等级增益（2^grade-1）与位置折损计算 DCG/IDCG，区分高相关与部分相关。
- **参数**：同 `recall_at_k`。
- **返回**：float；IDCG 为 0 时返回 0。

### `evaluate_query(retrieved_ids, relevant_chunks, k=5)`

- **作用**：聚合单个查询的全部指标。
- **返回**：dict，键为 `recall@{k}`、`mrr`、`ndcg@{k}`。

### `evaluate_dataset(retrieval_results, evaluation_queries, k=5)`

- **作用**：对评估集全部查询计算指标并求平均。
- **参数**：
  - `retrieval_results`（dict）：{query_id: [chunk_id 排名列表]}。
  - `evaluation_queries`（list[dict]）：每题含 query_id、query、relevant_chunks。
  - `k`（int）：截断位置。
- **返回**：dict，含 query_count、k、query_results（每题指标）、average_metrics。

## 依赖与调用

- 纯计算模块，无外部依赖。
- 被 `run_evaluation.py`、`compare_retrieval.py`、`experiments/run_rag_batch.py` 调用。
