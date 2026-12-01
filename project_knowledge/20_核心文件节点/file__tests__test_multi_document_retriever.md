---
type: file
node_id: file__tests__test_multi_document_retriever
source_path: tests/test_multi_document_retriever.py
graph_level: 2
tags:
  - file
  - tests
  - retrieval
  - project-map
  - graph-level-2
---
# 多文档检索测试

## 文件路径

`tests/test_multi_document_retriever.py`

## 所属目录

- [[10_目录节点/dir__tests]]

## 主要用途

测试 MultiDocumentRetriever：初始化不加载模型、BM25 跨文档检索与文档范围筛选、缓存刷新、BGE 模型加载一次、Hybrid 保留 document_id、Embedding 配置不兼容拦截 BGE 但不拦 BM25、缺 Embedding 仍可 BM25、跨文档重复 chunk_id 拒绝、同名文档证据不去重、RAGPipeline 传递 document_ids。共 18 项。
