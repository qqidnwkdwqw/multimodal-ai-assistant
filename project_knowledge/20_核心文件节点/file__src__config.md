---
type: file
node_id: file__src__config
source_path: src/config.py
graph_level: 3
tags:
  - file
  - config
  - project-map
  - graph-level-3
---
# config.py

## 文件路径

`src/config.py`

## 所属目录

- [[10_目录节点/dir__src]]

## 主要用途

项目统一配置模块（A4）。用标准库 dataclass 定义四组冻结配置并导出全局单例 `DEFAULT_CONFIG`，集中管理此前分散在各模块中的默认参数；各业务模块在 import 时读取配置作为函数签名默认值，同时保留历史公开常量以兼容旧导入方式。

## 类与字段清单

### 类 `EmbeddingConfig`（冻结）

- `model_name`（str）：默认 `"BAAI/bge-small-zh-v1.5"`。
- `device`（str）：默认 `"cpu"`。
- `batch_size`（int）：默认 `8`。
- `normalize_embeddings`（bool）：默认 `True`。

### 类 `ChunkingConfig`（冻结）

- `chunk_size`（int）：默认 `500`。
- `overlap`（int）：默认 `80`。

### 类 `RetrievalConfig`（冻结）

- `method`（str）：默认 `"hybrid_rrf"`。
- `top_k`（int）：默认 `5`。
- `candidate_k`（int）：默认 `20`。
- `rrf_k`（int）：默认 `60`。
- `bm25_k1`（float）：默认 `1.5`。
- `bm25_b`（float）：默认 `0.75`。
- `query_instruction`（str）：默认 `"为这个句子生成表示以用于检索相关文章："`。

### 类 `ContextConfig`（冻结）

- `max_chars`（int）：默认 `4000`。
- `max_chunks`（int）：默认 `5`。
- `min_overlap`（int）：默认 `30`。

### 类 `AppConfig`（冻结）

- `embedding` / `chunking` / `retrieval` / `context`：四个分组字段（`field(default_factory=...)`）。

### 模块常量

- `DEFAULT_CONFIG = AppConfig()`：全局默认配置单例。

## 依赖与调用

- 依赖：仅 Python 标准库（dataclasses），无项目内部依赖、无循环导入。
- 被 embedding、text_chunker、process_document、similarity、bm25、hybrid、retriever、multi_document_retriever、context_builder、rag_pipeline、document_ingestion 等模块 import 作为默认参数来源；配置对象冻结，赋值抛 `FrozenInstanceError`，显式传参优先于默认配置。
