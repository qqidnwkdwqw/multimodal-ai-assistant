---
type: file
node_id: file__src__retrieval__retriever
source_path: src/retrieval/retriever.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# retriever.py

## 文件路径

`src/retrieval/retriever.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

提供 `UnifiedRetriever`，统一封装 `bge`、`bm25` 和 `hybrid_rrf` 三种检索方法。

## 类与方法清单

### 类 `UnifiedRetriever`

- **类常量**：`SUPPORTED_METHODS = ("bge", "bm25", "hybrid_rrf")`。

#### `__init__(chunk_result, embedded_result=None, model=None, k1=DEFAULT_CONFIG.retrieval.bm25_k1, b=DEFAULT_CONFIG.retrieval.bm25_b)`

- **作用**：构建一次 BM25 索引供后续复用；如提供向量数据则校验语料一致性。BM25 可独立使用；BGE / Hybrid 需模型和向量数据。
- **参数**：
  - `chunk_result`（dict）：文本分块数据（必需）。
  - `embedded_result`（dict 或 None）：带向量的文本块数据。
  - `model`（Any 或 None）：已加载的 BGE 模型。
  - `k1` / `b`（float）：BM25 参数，默认 1.5 / 0.75（来自统一配置）。
- **异常**：有模型无向量数据、语料不一致时抛 ValueError。

#### `_require_bge()`

- **作用**：私有方法——检查 BGE / Hybrid 检索条件是否满足，不满足抛 ValueError。

#### `_format_results(results, method)`（静态方法）

- **作用**：统一三种方法的返回字段——rank 重新编号、score 取该方法的原始分数（bge→similarity、bm25→bm25_score、hybrid_rrf→rrf_score）、添加 retrieval_method 与 score_type（cosine_similarity / bm25 / rrf）。
- **参数**：
  - `results`（list[dict]）：底层检索结果。
  - `method`（str）：检索方法名。
- **返回**：list[dict]，统一格式结果。

#### `search(query, method="hybrid_rrf", top_k=5, candidate_k=20, rrf_k=60)`（默认值来自统一配置）

- **作用**：按指定方法执行检索——bge 直接语义检索；bm25 用初始化时缓存的索引；hybrid_rrf 分别取候选后 RRF 融合。
- **参数**：
  - `query`（str）：用户问题。
  - `method`（str）：`bge`、`bm25` 或 `hybrid_rrf`。
  - `top_k`（int）：最终返回数量。
  - `candidate_k`（int）：Hybrid 每路候选数量。
  - `rrf_k`（int）：RRF 平滑参数。
- **返回**：list[dict]，统一格式（rank、chunk_id、document_filename、page_number、text、score、score_type、retrieval_method + 各方法原始分数字段）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]、[[20_核心文件节点/file__src__retrieval__bm25]]、[[20_核心文件节点/file__src__retrieval__similarity]]、[[20_核心文件节点/file__src__retrieval__hybrid]]。
- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]]、两个实验入口（run_rag_api / run_rag_batch）调用——是 RAG 与检索模块之间的统一接口。
