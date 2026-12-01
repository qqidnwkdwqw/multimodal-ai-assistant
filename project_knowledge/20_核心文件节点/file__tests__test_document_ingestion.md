---
type: file
node_id: file__tests__test_document_ingestion
source_path: tests/test_document_ingestion.py
graph_level: 2
tags:
  - file
  - tests
  - pipelines
  - project-map
  - graph-level-2
---
# 单文档导入流水线测试

## 文件路径

`tests/test_document_ingestion.py`

## 所属目录

- [[10_目录节点/dir__tests]]

## 主要用途

测试 ingest_pdf：完整导入流程（独立 document_id、五种产物、chunk_id 使用文档 ID、归档与 Manifest SHA-256）、缺失文件与空 PDF 拒绝、复用外部模型不重复加载、分块文本传给向量化、默认页眉为空集合，以及预计算 SHA-256 复用与非法值拒绝。共 6 项（含 A3 的 SHA 测试）。
