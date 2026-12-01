---
type: file
node_id: file__src__document_parser__process_document
source_path: src/document_parser/process_document.py
graph_level: 3
tags:
  - file
  - document_parser
  - project-map
  - graph-level-3
---
# process_document.py

## 文件路径

`src/document_parser/process_document.py`

## 所属目录

- [[10_目录节点/dir__src__document_parser]]

## 主要用途

编排文档处理主流程：读取解析 JSON，执行文本清理和分块，并保存中间结果。

## 函数/方法清单

### `load_json(file_path)`

- **作用**：读取 JSON 文件并检查顶层必须是字典。
- **参数**：
  - `file_path`（Path）：JSON 文件路径。
- **返回**：dict。
- **异常**：文件不存在抛 FileNotFoundError；顶层非字典抛 ValueError。

### `save_json(data, file_path)`

- **作用**：将字典保存为格式化 JSON（UTF-8、缩进 2、保留中文），自动创建父目录。
- **参数**：
  - `data`（dict）：待保存数据。
  - `file_path`（Path）：保存路径。
- **返回**：None。

### `process_document()`

- **作用**：主流程——读取 `INPUT_PATH` 的解析结果，按文件名从 `HEADER_CONFIGS` 取页眉配置，执行 `clean_document()` 保存清理结果，再执行 `chunk_document(chunk_size=500, overlap=80)`（值来自统一配置 `DEFAULT_CONFIG.chunking`）保存分块结果。
- **参数**：无（路径由模块常量指定）。
- **返回**：None，控制台输出两个输出文件路径与分块数量。

## 模块常量

- `PROJECT_ROOT`：项目根目录。
- `INPUT_PATH` / `CLEANED_OUTPUT_PATH` / `CHUNK_OUTPUT_PATH`：固定输入输出路径（operating_systems_sample 系列）。
- `HEADER_CONFIGS`：按 PDF 文件名配置页眉集合。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]、[[20_核心文件节点/file__src__document_parser__text_cleaner]]、[[20_核心文件节点/file__src__document_parser__text_chunker]]。
- 当前路径写死为操作系统样本数据，换文档时需修改常量或改造为参数化入口。
