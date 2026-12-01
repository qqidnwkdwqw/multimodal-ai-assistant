---
type: directory
node_id: dir__src__document_store
source_path: src/document_store
graph_level: 2
tags:
  - directory
  - document_store
  - project-map
  - graph-level-2
---
# src/document_store

## 目录职责

负责文档的持久化管理：原始 PDF 归档与处理产物存储、SQLite 文档登记与查询、SHA-256 重复检测与原子登记（幂等导入），以及统一文档管理业务接口。

## 上级目录

- [[10_目录节点/dir__src]]

## 核心文件

- [[20_核心文件节点/file__src__document_store__document_registry]]
- [[20_核心文件节点/file__src__document_store__document_store]]
- [[20_核心文件节点/file__src__document_store__document_manager]]

## 备注

`__init__.py` 仅作为包初始化文件（一行 docstring），本次不单独建立核心文件节点。
