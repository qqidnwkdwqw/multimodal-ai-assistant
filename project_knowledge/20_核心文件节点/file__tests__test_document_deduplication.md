---
type: file
node_id: file__tests__test_document_deduplication
source_path: tests/test_document_deduplication.py
graph_level: 2
tags:
  - file
  - tests
  - document_store
  - project-map
  - graph-level-2
---
# 重复检测与幂等导入测试

## 文件路径

`tests/test_document_deduplication.py`

## 所属目录

- [[10_目录节点/dir__tests]]

## 主要用途

测试 SHA-256 去重：find_document_by_sha256 查询与非法值拒绝、register_document_if_new 幂等登记、重复 PDF 跳过且不重复 Embedding/不重复落盘、check_duplicate_pdf、批量去重（库内重复、批内重复、全部重复时不加载模型）、ingest_pdf 预计算 SHA-256 复用。共 10 项。
