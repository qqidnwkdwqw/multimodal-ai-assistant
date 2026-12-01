---
type: file
node_id: file__src__retrieval__hybrid
source_path: src/retrieval/hybrid.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# hybrid.py

## 文件路径

`src/retrieval/hybrid.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

结合 BGE 语义检索和 BM25 关键词检索，使用 RRF 进行排名融合。

## 函数/方法清单

### `validate_corpus_compatibility(embedded_result, bm25_index)`

- **作用**：检查 BGE 数据与 BM25 索引使用同一组文本块——chunk_id 集合一致、相同 ID 的正文一致。
- **参数**：
  - `embedded_result`（dict）：BGE 向量化数据。
  - `bm25_index`（dict）：BM25 索引。
- **返回**：None；不一致时抛 ValueError。

### `reciprocal_rank_fusion(dense_results, bm25_results, top_k=5, rrf_k=60)`

- **作用**：对两组排名计算 RRF 分数（`1/(rrf_k+rank)` 累加），按 RRF 分数降序输出 Top-K；同分时 BGE 排名优先。
- **参数**：
  - `dense_results`（list[dict]）：BGE 检索结果（按相似度降序）。
  - `bm25_results`（list[dict]）：BM25 检索结果（按分数降序）。
  - `top_k`（int）：最终返回数量。
  - `rrf_k`（int）：RRF 平滑参数，默认 60。
- **返回**：list[dict]，每项含 rank、chunk_id、document_filename、page_number、text、rrf_score、dense_rank、bm25_rank、dense_similarity、bm25_score、score、retrieval_method（"hybrid_rrf"）。

### `search_chunks(query, embedded_result, bm25_index, model, top_k=5, candidate_k=20, rrf_k=60)`

- **作用**：完整混合检索——先校验语料一致，分别取两路 `candidate_k` 个候选，再 RRF 融合出 Top-K。
- **参数**：
  - `query`（str）：检索问题。
  - `embedded_result`（dict）：BGE 向量化数据。
  - `bm25_index`（dict）：BM25 索引。
  - `model`：Embedding 模型。
  - `top_k`（int）：最终返回数量。
  - `candidate_k`（int）：每路候选数量，必须 ≥ top_k。
  - `rrf_k`（int）：RRF 平滑参数。
- **返回**：同 `reciprocal_rank_fusion()` 的结果结构。

### `main()`

- **作用**：交互式入口——默认读取操作系统样本的分块与向量 JSON，构建索引、加载模型并执行混合检索。

## 模块常量

- `DEFAULT_RRF_K` / `DEFAULT_CANDIDATE_K`：取自统一配置 `DEFAULT_CONFIG.retrieval`（60 / 20）；`top_k` 默认值同样来自统一配置（5）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]、[[20_核心文件节点/file__src__retrieval__similarity]]、[[20_核心文件节点/file__src__retrieval__bm25]]、[[20_核心文件节点/file__src__retrieval__embedding]]。
- 被 `retriever.py`、`compare_retrieval.py` 调用；`rag_pipeline.py` 导入其 DEFAULT_CANDIDATE_K / DEFAULT_RRF_K 常量。
