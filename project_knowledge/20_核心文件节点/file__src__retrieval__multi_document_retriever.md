---
type: file
node_id: file__src__retrieval__multi_document_retriever
source_path: src/retrieval/multi_document_retriever.py
graph_level: 3
tags:
  - file
  - retrieval
  - project-map
  - graph-level-3
---
# multi_document_retriever.py

## 文件路径

`src/retrieval/multi_document_retriever.py`

## 所属目录

- [[10_目录节点/dir__src__retrieval]]

## 主要用途

多文档检索适配层：汇总 `DocumentManager` 中已登记的多份文档，按需组合语料并复用 `UnifiedRetriever` 执行检索；支持 `document_ids` 限定检索范围（`supports_document_filter = True`）、按文档组合缓存检索索引、BGE/Hybrid 前校验 Embedding 配置兼容并按需加载模型、校验外部模型身份与向量维度。

## 类与方法清单

### 类 `MultiDocumentRetriever`

- **类属性**：`supports_document_filter = True`（RAGPipeline 据此放行 document_ids）。

#### `__init__(document_manager, model=None, device=DEVICE, k1=DEFAULT_K1, b=DEFAULT_B, model_name=None, page_size=DEFAULT_PAGE_SIZE)`

- **作用**：校验 document_manager 提供 `list_documents`/`get_artifact`；外部传入模型必须能识别身份（对象自带 `model_name` 或显式传 `model_name`，两者冲突抛 ValueError）；初始化只读取文档数据（refresh），不加载模型。
- **参数**：`page_size`（int，默认 100）注册表分页大小；`k1`/`b` BM25 参数。

#### `refresh()`

- **作用**：重新分页读取注册表刷新缓存（元数据未变的文档复用缓存），文档集合变化后旧检索索引全部失效；返回文档/加载/复用/移除/块数统计。

#### `_load_document(metadata)` / `_combine_documents(document_ids)` / `_get_retriever(document_ids)`（私有）

- **作用**：读取并校验单份文档（chunks/embeddings 结构、向量与文本一一对应）；合并选中文档语料（chunk_id 冲突抛 ValueError）；按 `tuple(document_ids)` 缓存 UnifiedRetriever。

#### `_resolve_document_ids(document_ids)`（私有）

- **作用**：确定检索范围（None=全部；否则校验非空去重且存在，缺失抛 KeyError）。

#### `_validate_embedding_compatibility(document_ids)`（私有）

- **作用**：BGE/Hybrid 前校验选中文档均有 Embedding 数据且 model_name / embedding_dimension / normalize_embeddings 一致，返回基准 embedding_info。

#### `_get_model(embedding_info)`（私有）

- **作用**：按需加载模型并验证身份与维度——已有模型名称与文档要求不一致抛 ValueError；加载后核对模型对象自带 `model_name` 与 `get_sentence_embedding_dimension()`（若可调用）。

#### `search(query, method="hybrid_rrf", top_k=5, candidate_k=20, rrf_k=60, document_ids=None)`

- **作用**：在指定文档范围内执行统一检索（默认值来自统一配置）。BM25 不加载模型；BGE/Hybrid 校验配置兼容后按需取模型并注入缓存检索器。
- **参数**：
  - `query`（str）：检索问题（非空）。
  - `method`（str）：bge / bm25 / hybrid_rrf。
  - `top_k` / `candidate_k` / `rrf_k`（int）：检索参数。
  - `document_ids`（list[str] 或 None）：限定文档范围。
- **返回**：list[dict]，统一检索结果（含 document_id 来源信息）。
- **异常**：查询空、方法不支持、参数非法、文档缺失（KeyError）、Embedding 配置不兼容、模型身份/维度不一致时抛 ValueError。

## 模块常量

- `DEFAULT_PAGE_SIZE = 100`：注册表分页大小。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（search 默认值）、[[20_核心文件节点/file__src__retrieval__bm25]]（DEFAULT_K1/DEFAULT_B）、[[20_核心文件节点/file__src__retrieval__embedding]]（DEVICE、load_embedding_model）、[[20_核心文件节点/file__src__retrieval__retriever]]（底层 UnifiedRetriever，未修改其算法）。
- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]] 使用（作为支持 document_ids 的检索器）。
