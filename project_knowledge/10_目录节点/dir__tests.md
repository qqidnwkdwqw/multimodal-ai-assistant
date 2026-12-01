---
type: directory
node_id: dir__tests
source_path: tests
graph_level: 1
tags:
  - directory
  - tests
  - project-map
  - graph-level-1
---
# tests

## 目录职责

存放 pytest 测试文件，覆盖文档处理、检索、RAG、LLM 客户端和实验入口。

## 上级目录

- [[00_项目总览]]

## 核心测试文件节点

- [[20_核心文件节点/file__tests__test_document_parser]]
- [[20_核心文件节点/file__tests__test_document_manager]]
- [[20_核心文件节点/file__tests__test_document_registry]]
- [[20_核心文件节点/file__tests__test_document_store]]
- [[20_核心文件节点/file__tests__test_document_ingestion]]
- [[20_核心文件节点/file__tests__test_batch_ingestion]]
- [[20_核心文件节点/file__tests__test_document_deduplication]]
- [[20_核心文件节点/file__tests__test_config]]
- [[20_核心文件节点/file__tests__test_multi_document_retriever]]
- [[20_核心文件节点/file__tests__test_bm25]]
- [[20_核心文件节点/file__tests__test_retriever]]
- [[20_核心文件节点/file__tests__test_rag_pipeline]]
- [[20_核心文件节点/file__tests__test_llm_client]]
- [[20_核心文件节点/file__tests__test_faithfulness_evaluator]]
- [[20_核心文件节点/file__tests__test_answer_relevance_evaluator]]
- [[20_核心文件节点/file__tests__test_run_evaluation]]
- [[20_核心文件节点/file__tests__test_run_rag_api]]

## 说明

其他测试文件（如 test_hybrid、test_context_builder、test_citation_validator 等）同样具有实际测试作用，但按主干结构只为代表性测试文件建立独立节点；全部 27 个测试文件共 494 项测试。
