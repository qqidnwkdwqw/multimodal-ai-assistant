---
type: file
node_id: file__src__document_parser__text_cleaner
source_path: src/document_parser/text_cleaner.py
graph_level: 3
tags:
  - file
  - document_parser
  - project-map
  - graph-level-3
---
# text_cleaner.py

## 文件路径

`src/document_parser/text_cleaner.py`

## 所属目录

- [[10_目录节点/dir__src__document_parser]]

## 主要用途

清理 PDF 解析结果中的重复页眉、页脚页码和多余空白，同时保持原有文档结构。

## 函数/方法清单

### `clean_page_text(text, header_texts=None)`

- **作用**：逐行清理单页文本：删除与页眉配置完整匹配的行、删除形如 `— 1 —` 的页脚页码、压缩连续空行。
- **参数**：
  - `text`（str）：PDF 解析器提取的页面文本。
  - `header_texts`（set[str] 或 None）：需要删除的完整页眉文本集合；None 时使用模块常量 `DEFAULT_HEADERS`。
- **返回**：str，清理后的文本（保留行首缩进，仅去尾部空白）。

### `clean_document(parsed_result, header_texts=None)`

- **作用**：清理整份 PDF 解析结果，逐页调用 `clean_page_text()`，并同步更新每页的 char_count 与 is_empty。
- **参数**：
  - `parsed_result`（dict）：`parse_pdf()` 返回的完整字典。
  - `header_texts`（set[str] 或 None）：页眉配置，透传给 `clean_page_text()`。
- **返回**：dict，与原输入同结构（深拷贝，不修改原始数据），文本已清理。
- **异常**：输入非字典、缺 document / pages、页面格式错误时抛 ValueError。

## 模块常量

- `DEFAULT_HEADERS`：默认页眉集合（操作系统样本 PDF 的页眉）。
- `FOOTER_PATTERN`：匹配 `— 数字 —` 形式页脚的正则。

## 依赖与调用

- 被 `process_document.py` 的 `process_document()` 调用。
