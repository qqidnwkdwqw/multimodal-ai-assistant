---
type: file
node_id: file__src__retrieval__similarity
source_path: src/retrieval/similarity.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# similarity.py

## 文件路径

`src/retrieval/similarity.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

执行 BGE 语义检索：将查询编码为向量，计算余弦相似度，并返回 Top-K 文本块。

## 函数/方法清单

### `encode_query(query, model)`

- **作用**：将查询编码为归一化向量；按 BGE 用法在查询前加 `QUERY_INSTRUCTION`（"为这个句子生成表示以用于检索相关文章："）。
- **参数**：
  - `query`（str）：用户问题。
  - `model`（SentenceTransformer）：已加载模型（须与文档向量同一模型）。
- **返回**：np.ndarray，一维 float32 向量。

### `cosine_similarity(query_vector, document_vectors)`

- **作用**：计算查询向量与文档向量矩阵逐行的余弦相似度。
- **参数**：
  - `query_vector`（np.ndarray）：一维查询向量。
  - `document_vectors`（np.ndarray）：二维文档向量矩阵。
- **返回**：np.ndarray，一维分数数组，裁剪到 [-1, 1]；零向量按 0 分处理。

### `search_chunks(query, embedded_result, model, top_k=5)`

- **作用**：完整 BGE 检索——编码查询、计算与所有文本块的余弦相似度、稳定降序排序、返回 Top-K。
- **参数**：
  - `query`（str）：检索问题。
  - `embedded_result`（dict）：`embed_chunks()` 输出（chunks 带 embedding 字段）。
  - `model`（SentenceTransformer）：已加载模型。
  - `top_k`（int）：返回数量，默认 5。
- **返回**：list[dict]，每项含 rank、chunk_id、document_filename、page_number、text、similarity。

### `main()`

- **作用**：交互式入口——读取 Embedding JSON，按 embedding_info 加载同款模型，输入问题执行检索并打印。

## 模块常量

- `QUERY_INSTRUCTION`：BGE 短查询指令前缀，取自统一配置 `DEFAULT_CONFIG.retrieval.query_instruction`；`search_chunks` 的 top_k 默认值来自统一配置（5）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]、[[20_核心文件节点/file__src__retrieval__embedding]]。
- 被 `hybrid.py`（dense_search_chunks）、`run_evaluation.py`、`compare_retrieval.py` 调用；经 `retriever.py` 供 RAGPipeline 使用。
