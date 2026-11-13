---
type: file
node_id: file__src__document_parser__save_parsed_pdf
source_path: src/document_parser/save_parsed_pdf.py
graph_level: 3
tags:
  - file
  - document_parser
  - project-map
  - graph-level-3
---
# save_parsed_pdf.py

## 文件路径

`src/document_parser/save_parsed_pdf.py`

## 所属目录

- [[10_目录节点/dir__src__document_parser]]

## 主要用途

调用 `parse_pdf()` 解析 PDF，并将解析结果保存为 `data/processed/` 下的 JSON 文件。

## 函数/方法清单

### `save_parsed_pdf(pdf_path)`

- **作用**：调用 `parse_pdf()` 解析 PDF，将结果以 UTF-8、缩进 2 的 JSON 保存到 `data/processed/<原名>.json`。
- **参数**：
  - `pdf_path`（str 或 Path）：PDF 文件路径。
- **返回**：Path，保存后的 JSON 文件路径。
- **异常**：解析失败时透传 FileNotFoundError / ValueError。

### `main()`

- **作用**：交互式程序入口——读取用户输入的 PDF 路径并执行保存，失败时打印错误而不是抛出。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__document_parser__pdf_parser]] 的 `parse_pdf()`。
- 输出文件是 `process_document.py` 的输入（`data/processed/*.json`）。
