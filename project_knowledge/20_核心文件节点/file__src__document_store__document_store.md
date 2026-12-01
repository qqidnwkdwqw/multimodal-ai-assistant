---
type: file
node_id: file__src__document_store__document_store
source_path: src/document_store/document_store.py
graph_level: 3
tags:
  - file
  - document_store
  - project-map
  - graph-level-3
---
# document_store.py

## 文件路径

`src/document_store/document_store.py`

## 所属目录

- [[10_目录节点/dir__src__document_store]]

## 主要用途

文件系统存储管理：管理原始 PDF 归档目录与处理产物目录，提供产物定位、Manifest 读取与校验、历史 Manifest 扫描、文档文件删除，并对全部路径操作做文档 ID 校验与路径越界（绝对路径、`..`、符号链接）防护。

## 类与方法清单

### 类 `DocumentStore`

#### `__init__(raw_root, processed_root)`

- **作用**：解析（expanduser + resolve）并保存两个根目录。
- **参数**：`raw_root` / `processed_root`（str 或 Path）。

#### `_validate_document_id(document_id)` / `_safe_child(root, relative_path)` / `_validate_stored_filename(document_id, stored_filename)`（静态，私有）

- **作用**：校验 32 位十六进制 ID；校验子路径位于根目录内（拒绝绝对路径、越界、符号链接）；校验归档名形如 `{document_id}_*.pdf`。

#### `get_document_dir(document_id)`

- **作用**：返回 `processed_root/<document_id>` 产物目录路径（不创建）。

#### `read_manifest(document_id)`

- **作用**：读取并校验 Manifest（存在性、JSON 合法、顶层字典、document_id 匹配）。

#### `load_artifact(document_id, artifact_name)`

- **作用**：读取指定 JSON 产物（名称必须在 ALLOWED_ARTIFACTS 中），顶层必须为字典。

#### `list_manifests()`

- **作用**：扫描产物根目录下全部有效 Manifest（目录名符合 ID 规则且含 manifest.json），按目录名排序。

#### `delete_document(document_id, stored_filename)`

- **作用**：删除归档 PDF（若存在）与整个产物目录（若存在），返回 `{"raw_file_deleted", "processed_dir_deleted"}`。

## 模块常量

- `DOCUMENT_ID_PATTERN`：文档 ID 正则。
- `ALLOWED_ARTIFACTS`：五种允许产物（parsed / cleaned / chunks / embeddings / manifest .json）。

## 依赖与调用

- 依赖：标准库 json / re / shutil / pathlib。
- 被 [[20_核心文件节点/file__src__document_store__document_manager]] 调用；只负责文件层面，数据库记录由 document_registry 管理。
