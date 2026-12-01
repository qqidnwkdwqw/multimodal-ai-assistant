---
type: file
node_id: file__src__document_store__document_manager
source_path: src/document_store/document_manager.py
graph_level: 3
tags:
  - file
  - document_store
  - project-map
  - graph-level-3
---
# document_manager.py

## 文件路径

`src/document_store/document_manager.py`

## 所属目录

- [[10_目录节点/dir__src__document_store]]

## 主要用途

统一文档管理业务接口：组合 DocumentStore 与 DocumentRegistry，对外提供单文档导入（SHA-256 查重 + 幂等登记）、批量目录导入、重复检测查询、文档列表/详情/产物读取、删除与注册表同步，是后续 Web 后端的主要入口。

## 类与方法清单

### 类 `DocumentManager`

#### `__init__(registry_path=None, raw_root=DEFAULT_RAW_ROOT, processed_root=DEFAULT_PROCESSED_ROOT)`

- **作用**：创建文件存储与 SQLite 注册表；registry_path 为 None 时默认落在 processed_root 上一级 `document_registry.sqlite3`。

#### `_resolve_pdf_path(pdf_path)`（静态，私有）

- **作用**：校验并解析 PDF 路径（存在、.pdf 后缀），否则抛 FileNotFoundError / ValueError。

#### `_build_duplicate_result(source_path, sha256, existing_document)`（静态，私有）

- **作用**：构建重复跳过结果：`status="skipped"`、`duplicate=True`、`document_id`/`duplicate_of`（已有文档 ID）、`sha256`、`document`/`existing_document` 等。

#### `check_duplicate_pdf(pdf_path)`

- **作用**：计算 SHA-256 并查重（不解析、不加载模型），返回 `{source_path, sha256, duplicate, existing_document}`。

#### `_cleanup_import_artifacts(result)`（私有）

- **作用**：清理本次导入生成的归档文件与产物目录；清理失败抛 RuntimeError。

#### `import_pdf(pdf_path, model=None, model_name=MODEL_NAME, device=DEVICE, batch_size=BATCH_SIZE, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP, header_texts=None, _precomputed_sha256=None)`

- **作用**：单文档导入（六阶段）：解析校验 → 取/校验 SHA-256 → 查重命中直接返回 skipped（不解析不向量化）→ `ingest_pdf(..., sha256=...)` → Manifest + `register_document_if_new` 原子登记（失败清理重抛）→ 并发重复时清理临时产物并返回 skipped；登记成功返回 completed + `document` 记录。
- **返回**：completed（ingest_pdf 结果）或 skipped（`_build_duplicate_result` 结构）。
- **异常**：路径非法、SHA 格式非法（ValueError）、登记失败（RuntimeError）等。

#### `import_directory(directory_path, model=None, model_name=MODEL_NAME, device=DEVICE, batch_size=BATCH_SIZE, chunk_size=DEFAULT_CHUNK_SIZE, overlap=DEFAULT_OVERLAP, recursive=False, continue_on_error=True, header_texts_by_filename=None)`

- **作用**：批量导入目录中的 PDF，仅将全部参数委托给 `ingest_pdf_directory(document_manager=self, ...)`，自身不含业务逻辑。
- **返回**：批量导入统计及逐文件结果（total/success/skipped/failure/items 等）。

#### `list_documents(limit=20, offset=0, status=None)`

- **作用**：分页查询，返回 `{items, total, limit, offset}`。

#### `get_document(document_id)` / `get_artifact(document_id, artifact_name)`

- **作用**：按 ID 查元数据；读取产物（仅已登记文档，未登记抛 KeyError）。

#### `delete_document(document_id)`

- **作用**：先删磁盘文件再删数据库记录；记录删除失败抛 RuntimeError。

#### `sync_registry()`

- **作用**：扫描 Manifest 将未登记且内容不重复的文档同步入库（register_document_if_new），返回 `{discovered, registered, skipped}`。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__document_store__document_registry]]、[[20_核心文件节点/file__src__document_store__document_store]]、[[20_核心文件节点/file__src__pipelines__document_ingestion]]、[[20_核心文件节点/file__src__pipelines__batch_ingestion]]、[[20_核心文件节点/file__src__retrieval__embedding]]（仅常量）。
- 被 [[20_核心文件节点/file__src__retrieval__multi_document_retriever]] 使用（list_documents / get_artifact）；`import_directory` 是未来 Web 后端的批量导入入口。
