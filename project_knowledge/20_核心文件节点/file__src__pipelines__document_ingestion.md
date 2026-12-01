---
type: file
node_id: file__src__pipelines__document_ingestion
source_path: src/pipelines/document_ingestion.py
graph_level: 3
tags:
  - file
  - pipelines
  - project-map
  - graph-level-3
---
# document_ingestion.py

## 文件路径

`src/pipelines/document_ingestion.py`

## 所属目录

- [[10_目录节点/dir__src__pipelines]]

## 主要用途

统一 PDF 文档导入流水线：编排「解析 → 清洗 → 分块 → 向量化 → 归档 → 五种 JSON 产物落盘 → Manifest」，每次导入生成独立 32 位十六进制 document_id（UUID4），支持复用已加载模型与预计算 SHA-256。

## 函数/方法清单

### `calculate_sha256(file_path)`

- **作用**：分块（1MB）读取计算文件 SHA-256，返回 64 位小写十六进制字符串。
- **参数**：`file_path`（str 或 Path）。

### `_calculate_sha256(file_path)`（私有）

- **作用**：兼容旧内部调用，等价于 `calculate_sha256`。

### `_save_json(path, data)`（私有）

- **作用**：以 UTF-8、ensure_ascii=False、indent=2 写 JSON 文件。

### `ingest_pdf(pdf_path, model=None, model_name=MODEL_NAME, device=DEVICE, batch_size=BATCH_SIZE, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP, header_texts=None, raw_root=DEFAULT_RAW_ROOT, processed_root=DEFAULT_PROCESSED_ROOT, sha256=None)`

- **作用**：单 PDF 完整导入。
- **参数**：
  - `pdf_path`（str 或 Path）：待导入 PDF（存在、.pdf 后缀）。
  - `model`（Any 或 None）：已加载 Embedding 模型；None 时按 model_name/device 自动加载（支持批量复用）。
  - `model_name` / `device` / `batch_size`：模型名、设备、批大小。
  - `chunk_size` / `overlap`：分块参数（默认来自统一配置 500/80）。
  - `header_texts`（set 或 None）：页眉集合，None 时按空集合处理。
  - `raw_root` / `processed_root`：归档与产物目录。
  - `sha256`（str 或 None）：预计算摘要，None 时自动计算；提供时校验 `[0-9a-f]{64}`。
- **返回**：dict，含 status="completed"、document_id、original_filename、stored_filename、raw_file_path、processed_dir、artifact_paths、sha256、imported_at、chunk_count、embedding_info。
- **异常**：路径非法、空 PDF（无可提取文本）、清洗分块后无文本、SHA 格式非法抛 ValueError；文件不存在抛 FileNotFoundError。

## 模块常量

- `PROJECT_ROOT`、`DEFAULT_RAW_ROOT`（data/raw）、`DEFAULT_PROCESSED_ROOT`（data/processed/documents）。
- `DEFAULT_CHUNK_SIZE` / `DEFAULT_OVERLAP`：取自统一配置（500 / 80）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]、[[20_核心文件节点/file__src__document_parser__pdf_parser]]、[[20_核心文件节点/file__src__document_parser__text_cleaner]]、[[20_核心文件节点/file__src__document_parser__text_chunker]]、[[20_核心文件节点/file__src__retrieval__embedding]]。
- 被 [[20_核心文件节点/file__src__document_store__document_manager]] 调用（import_pdf → ingest_pdf）；`DEFAULT_CHUNK_SIZE`/`DEFAULT_OVERLAP` 同时被 batch_ingestion 与 document_manager import。
- 五种产物：parsed.json、cleaned.json、chunks.json、embeddings.json、manifest.json（Manifest 最后写入，作为完成标记）。
