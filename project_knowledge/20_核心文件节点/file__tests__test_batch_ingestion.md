---
type: file
node_id: file__tests__test_batch_ingestion
source_path: tests/test_batch_ingestion.py
graph_level: 2
tags:
  - file
  - tests
  - pipelines
  - project-map
  - graph-level-2
---
# 批量导入测试

## 文件路径

`tests/test_batch_ingestion.py`

## 所属目录

- [[10_目录节点/dir__tests]]

## 主要用途

测试 ingest_pdf_directory 与 DocumentManager.import_directory：模型只加载一次并复用、按文件名页眉配置、失败继续/停止（continue_on_error）、递归扫描、空目录不加载模型、非法目录与参数校验、import_directory 委托、真实文档管理流程集成（SQLite 登记两份文档）。共 13 项。
