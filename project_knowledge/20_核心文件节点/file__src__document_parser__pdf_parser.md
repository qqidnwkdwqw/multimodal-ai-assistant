---
type: file
node_id: file__src__document_parser__pdf_parser
source_path: src/document_parser/pdf_parser.py
graph_level: 3
tags:
  - file
  - document_parser
  - project-map
  - graph-level-3
---
# pdf_parser.py

## 文件路径

`src/document_parser/pdf_parser.py`

## 所属目录

- [[10_目录节点/dir__src__document_parser]]

## 主要用途

使用 PyMuPDF 解析 PDF 文档，提取文档元数据和逐页文本，输出包含 `document` 和 `pages` 的字典结构。

## 函数/方法清单

### `parse_pdf(pdf_path)`

- **作用**：解析 PDF，保留页码与基础文档元数据。
- **参数**：
  - `pdf_path`（str 或 Path）：PDF 文件路径，会先转为绝对路径。
- **返回**：dict，包含两个字段：
  - `document`：filename（文件名）、source_path（绝对路径）、page_count（总页数）、title / author（PDF 元数据，缺失时为空字符串）。
  - `pages`：list[dict]，逐页信息，每项含 page_number（从 1 开始）、text（已去首尾空白的纯文本）、char_count（字符数）、is_empty（是否空页）。
- **异常**：文件不存在抛 FileNotFoundError；后缀不是 .pdf 抛 ValueError；加密 PDF 抛 ValueError。

## 依赖与调用

- 依赖：pymupdf。
- 被 `save_parsed_pdf.py` 的 `save_parsed_pdf()` 调用。
