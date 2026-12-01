---
type: directory
node_id: dir__src__pipelines
source_path: src/pipelines
graph_level: 2
tags:
  - directory
  - pipelines
  - project-map
  - graph-level-2
---
# src/pipelines

## 目录职责

负责文档导入流水线：单 PDF 完整导入（解析→清洗→分块→向量化→归档→产物落盘→Manifest）与目录批量导入（扫描、查重跳过、模型按需加载一次、逐文档统计）。

## 上级目录

- [[10_目录节点/dir__src]]

## 核心文件

- [[20_核心文件节点/file__src__pipelines__document_ingestion]]
- [[20_核心文件节点/file__src__pipelines__batch_ingestion]]

## 备注

`__init__.py` 仅作为包初始化文件（一行 docstring），本次不单独建立核心文件节点。
