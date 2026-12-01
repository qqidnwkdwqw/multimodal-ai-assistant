---
type: file
node_id: file__src__document_store__document_registry
source_path: src/document_store/document_registry.py
graph_level: 3
tags:
  - file
  - document_store
  - project-map
  - graph-level-3
---
# document_registry.py

## 文件路径

`src/document_store/document_registry.py`

## 所属目录

- [[10_目录节点/dir__src__document_store]]

## 主要用途

SQLite 文档注册表：管理已导入文档元数据的登记、查询、分页与删除，并提供 SHA-256 重复查询与 `BEGIN IMMEDIATE` 原子登记（幂等导入的数据库层实现）。

## 类与方法清单

### 类 `DocumentRegistry`

#### `__init__(db_path)`

- **作用**：解析数据库路径、创建父目录并初始化表结构（WAL 模式、documents 表、imported_at/sha256 索引）。
- **参数**：`db_path`（str 或 Path）：SQLite 数据库文件路径。

#### `_connection()`（私有，上下文管理器）

- **作用**：统一管理连接（timeout=30、row_factory=Row），正常退出 commit、异常 rollback、最终 close。

#### `_validate_document_id(document_id)` / `_validate_sha256(sha256)`（静态，私有）

- **作用**：校验文档 ID（32 位小写十六进制）与 SHA-256（64 位小写十六进制），非法抛 ValueError。

#### `_validate_manifest(manifest)`（静态，私有）

- **作用**：校验 Manifest 全部字段（ID、文件名、存储名、SHA、时间、status=completed、页数/块数、settings）。

#### `register_document(manifest)`

- **作用**：按 Manifest 登记（INSERT OR IGNORE）。返回 True 新登记、False 已存在。**保持历史兼容，不做 SHA-256 去重**。

#### `register_document_if_new(manifest)`

- **作用**：原子「查 SHA-256 + 插入」——`BEGIN IMMEDIATE` 取写锁，同事务内查重后插入。返回 `{"registered": bool, "existing_document": dict | None}`；插入行数不为 1 抛 RuntimeError。并发场景下保证同一内容最多登记一份。

#### `get_document(document_id)` / `find_document_by_sha256(sha256)`

- **作用**：按 ID / 按 SHA-256 查询文档；未找到返回 None。按 SHA 查询在存在历史重复时固定返回最早登记（imported_at ASC, document_id ASC）。

#### `list_documents(limit=20, offset=0, status=None)` / `count_documents(status=None)`

- **作用**：分页列表（imported_at DESC, document_id DESC）与计数；status 仅支持 None 或 "completed"。

#### `delete_document(document_id)`

- **作用**：删除登记记录（不删磁盘文件），返回是否删除成功。

## 模块常量

- `DOCUMENT_ID_PATTERN`、`SHA256_PATTERN`：文档 ID 与 SHA-256 的正则。

## 依赖与调用

- 依赖：标准库 json / re / sqlite3 / contextlib / pathlib。
- 被 [[20_核心文件节点/file__src__document_store__document_manager]] 调用（含 `SHA256_PATTERN` 导入）；刻意不建 sha256 UNIQUE 索引以兼容历史重复数据与旧登记接口。
