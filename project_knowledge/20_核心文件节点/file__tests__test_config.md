---
type: file
node_id: file__tests__test_config
source_path: tests/test_config.py
graph_level: 2
tags:
  - file
  - tests
  - config
  - project-map
  - graph-level-2
---
# 统一配置模块测试（A4）

## 文件路径

`tests/test_config.py`

## 所属目录

- [[10_目录节点/dir__tests]]

## 主要用途

测试 src/config.py：配置分组可访问、默认值与迁移前一致、冻结不可修改（FrozenInstanceError）、embedding/ingestion/retrieval/rag 各模块公开常量与统一配置一致、chunk_document 与 UnifiedRetriever.search 签名默认值来自配置、显式传参优先于默认值。共 13 项。
