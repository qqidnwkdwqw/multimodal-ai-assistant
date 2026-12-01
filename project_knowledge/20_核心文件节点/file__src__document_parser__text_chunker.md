---
type: file
node_id: file__src__document_parser__text_chunker
source_path: src/document_parser/text_chunker.py
graph_level: 3
tags:
  - file
  - document_parser
  - project-map
  - graph-level-3
---
# text_chunker.py

## 文件路径

`src/document_parser/text_chunker.py`

## 所属目录

- [[10_目录节点/dir__src__document_parser]]

## 主要用途

将清理后的逐页文本切分为带 `chunk_id`、页码和来源文件名的文本块。

## 函数/方法清单

### `chunk_document(parsed_result, chunk_size=DEFAULT_CONFIG.chunking.chunk_size, overlap=DEFAULT_CONFIG.chunking.overlap, document_id=None)`

- **作用**：按页切分文本，使用固定长度字符窗口 + 相邻块重叠，为每块生成全局唯一 `chunk_id`（提供 document_id 时为 `{document_id}:p页码:c块号`，否则为 `文件名:p页码:c块号`）。
- **参数**：
  - `parsed_result`（dict）：PDF 解析（清理后）的完整字典。
  - `chunk_size`（int）：每块最大字符数，默认 500（来自统一配置）。
  - `overlap`（int）：相邻块重叠字符数，默认 80（来自统一配置），必须小于 chunk_size。
  - `document_id`（str 或 None）：文档登记 ID；None 时优先取 document.document_id。
- **返回**：dict，含 document（元信息浅拷贝，提供 document_id 时补充该字段）、chunk_settings（chunk_size / overlap 参数记录）、chunk_count（块总数）、chunks（块列表，每块含 chunk_id、document_filename、page_number、chunk_index、text、char_count，提供 document_id 时块内也含 document_id）。
- **特点**：不跨页合并，保证每个块都能追溯到原始页码；空页跳过。
- **异常**：chunk_size ≤ 0、overlap 越界、输入结构错误时抛 ValueError。

### `main()`

- **作用**：交互式程序入口——读取用户输入的解析 JSON 路径，调用 `chunk_document()`，在同目录保存 `<原名>_chunks.json`。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（默认分块参数）。
- 被 `process_document.py` 的 `process_document()` 与 `document_ingestion.ingest_pdf` 调用；输出被 [[20_核心文件节点/file__src__retrieval__embedding]] 和 [[20_核心文件节点/file__src__retrieval__bm25]] 使用。
