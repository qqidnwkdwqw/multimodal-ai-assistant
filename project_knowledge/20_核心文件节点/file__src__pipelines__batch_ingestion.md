---
type: file
node_id: file__src__pipelines__batch_ingestion
source_path: src/pipelines/batch_ingestion.py
graph_level: 3
tags:
  - file
  - pipelines
  - project-map
  - graph-level-3
---
# batch_ingestion.py

## 文件路径

`src/pipelines/batch_ingestion.py`

## 所属目录

- [[10_目录节点/dir__src__pipelines]]

## 主要用途

批量导入模块：扫描目录中的 PDF（支持递归、按路径排序、跳过符号链接），逐份复用 `DocumentManager.import_pdf()`；导入前经 `check_duplicate_pdf` 查重（命中直接跳过并返回已有 document_id）；Embedding 模型按需加载一次（全部文件均重复时完全不加载）；单份失败按 continue_on_error 决定继续或停止。

## 函数/方法清单

### `_validate_positive_integer(name, value)`（私有）

- **作用**：校验正整数（bool 视为非法），否则抛 ValueError（消息含参数名）。

### `_discover_pdf_files(directory_path, recursive)`（私有）

- **作用**：扫描目录（非递归 iterdir / 递归 rglob），跳过符号链接，仅收 .pdf（大小写不敏感）并 resolve，按 `str(path).casefold()` 排序。
- **返回**：list[Path]。

### `ingest_pdf_directory(directory_path, document_manager, model=None, model_name=MODEL_NAME, device=DEVICE, batch_size=BATCH_SIZE, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP, recursive=False, continue_on_error=True, header_texts_by_filename=None)`

- **作用**：批量导入主入口（五阶段：参数校验 → 目录校验 → 扫描（空目录早退不加载模型）→ 逐文件处理 → 统计）。
- **参数**：
  - `directory_path`（str 或 Path）：待扫描文件夹。
  - `document_manager`（Any）：提供 `import_pdf` 的对象（可选的 `check_duplicate_pdf` 用于查重，缺失时降级为无去重模式）。
  - `model` / `model_name` / `device` / `batch_size`：模型相关（model 为 None 时按需加载一次）。
  - `chunk_size` / `overlap`：分块参数。
  - `recursive`（bool）：是否递归扫描。
  - `continue_on_error`（bool）：失败后是否继续。
  - `header_texts_by_filename`（Mapping 或 None）：按 PDF 文件名配置页眉集合。
- **返回**：dict，含 status（completed / partial / failed）、source_dir、recursive、total_files、processed_count、success_count、skipped_count、failure_count、stopped_early、model_info（模型未加载时为 None）、items（成功/跳过/失败逐项详情）。
- **异常**：目录不存在抛 FileNotFoundError、非目录抛 NotADirectoryError；参数非法、重复检测结果不一致、import_pdf 返回未知状态抛 ValueError；模型加载失败抛 RuntimeError。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__pipelines__document_ingestion]]（默认常量）、[[20_核心文件节点/file__src__retrieval__embedding]]（常量与 load_embedding_model）。
- 被 [[20_核心文件节点/file__src__document_store__document_manager]] 的 `import_directory()` 委托调用；导入时复用查重阶段计算的 SHA-256（`_precomputed_sha256`）。
