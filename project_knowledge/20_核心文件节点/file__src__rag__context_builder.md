---
type: file
node_id: file__src__rag__context_builder
source_path: src/rag/context_builder.py
graph_level: 3
tags:
  - file
  - rag
  - project-map
  - graph-level-3
---
# context_builder.py

## 文件路径

`src/rag/context_builder.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

将检索结果整理为带证据编号和来源信息的 RAG 上下文，并控制上下文长度。

## 函数/方法清单

### `find_text_overlap(left, right, min_overlap=30)`

- **作用**：查找左侧文本结尾与右侧文本开头的最长重叠字符数（从最长到最短试探）。
- **参数**：
  - `left`（str）：前一段文本。
  - `right`（str）：后一段文本。
  - `min_overlap`（int）：最小有效重叠长度，默认 30。
- **返回**：int，重叠字符数；无有效重叠返回 0。

### `remove_redundant_text(text, previous_texts, min_overlap=30)`

- **作用**：去除当前文本与同文档同页已有证据的重复部分（完全包含、前缀重叠、后缀重叠三种情况，优先裁较长重叠）。
- **参数**：
  - `text`（str）：当前候选文本。
  - `previous_texts`（list[str]）：已采用证据的正文列表。
  - `min_overlap`（int）：最小重叠长度。
- **返回**：str，去重后的文本；完全重复时返回空字符串。

### `format_evidence(evidence_id, document_filename, page_number, chunk_id, text, document_id=None)`

- **作用**：把一条证据格式化为 LLM 可读文本（证据编号、来源文档、页码、文本块、正文）；page_number 为 None 时显示"未提供"；提供 document_id 时增加一行文档 ID（旧数据无该字段时保持原格式）。
- **参数**：
  - `evidence_id`（str）：证据编号（E1、E2…）。
  - `document_filename`（str）：来源文件名。
  - `page_number`（int 或 None）：原始页码。
  - `chunk_id`（str）：文本块 ID。
  - `text`（str）：证据正文。
  - `document_id`（str 或 None）：文档登记 ID，默认 None。
- **返回**：str，格式化文本。

### `build_context(retrieval_results, max_chars=4000, max_chunks=5, min_overlap=30)`

- **作用**：按检索排名处理结果——同一 (document_id, chunk_id) 只取一次（不同文档允许同 chunk_id）、同文档同页去重、按剩余字符预算截断正文，生成上下文与结构化证据列表。
- **参数**：
  - `retrieval_results`（list[dict]）：统一检索器的结果列表。
  - `max_chars`（int）：上下文最大字符数（含来源信息），默认 4000。
  - `max_chunks`（int）：最多采用证据数，默认 5。
  - `min_overlap`（int）：重叠判断最小字符数，默认 30。
- **返回**：dict，含 context（LLM 上下文文本）、evidences（结构化证据列表）、used_chars、truncated。
- **evidences 元素结构**：evidence_id、chunk_id、document_filename、page_number、retrieval_rank、retrieval_method、score、text（实际提供给 LLM 的正文）、is_truncated；document_id 仅当检索结果提供该字段时存在。
- **异常**：参数非法、检索结果结构错误时抛 ValueError。

## 模块常量

- `DEFAULT_MAX_CHARS` / `DEFAULT_MAX_CHUNKS` / `DEFAULT_MIN_OVERLAP`：取自统一配置 `DEFAULT_CONFIG.context`（4000 / 5 / 30）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（默认常量）。
- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]] 的 `prepare()` 调用；其 evidences 输出同时被 `citation_validator.py` 与两个评估器使用。
