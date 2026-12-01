---
type: file
node_id: file__src__rag__rag_pipeline
source_path: src/rag/rag_pipeline.py
graph_level: 3
tags:
  - file
  - rag
  - project-map
  - graph-level-3
---
# rag_pipeline.py

## 文件路径

`src/rag/rag_pipeline.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

串联统一检索器、上下文构建、Prompt 构建、LLM 生成和引用校验，是 RAG 主流程入口。

## 类与方法清单

### 类 `RAGPipeline`

#### `__init__(retriever, llm_client=None)`

- **作用**：初始化主流程——校验 retriever 提供 `search()`、llm_client 提供 `generate()`（可不传，不传时只能用 `prepare()`）。
- **参数**：
  - `retriever`（RetrieverProtocol）：实现统一 `search` 接口的检索器（UnifiedRetriever、MultiDocumentRetriever 均可）。
  - `llm_client`（LLMClient 或 None）：可选的 LLM 客户端。
- **说明**：模块定义 `RetrieverProtocol`（typing.Protocol）用于类型检查，运行时以 callable 校验。

#### `prepare(query, method="hybrid_rrf", top_k=5, candidate_k=20, rrf_k=60, max_context_chars=4000, max_context_chunks=5, min_overlap=30, document_ids=None)`

- **作用**：执行检索 → 证据组织 → Prompt 构建三步，不调用 LLM，便于单独调试检索环节。
- **参数**：
  - `query`（str）：用户问题。
  - `method`（str）：检索方法（bge / bm25 / hybrid_rrf）。
  - `top_k`（int）：检索结果数量。
  - `candidate_k`（int）：混合检索候选数量。
  - `rrf_k`（int）：RRF 融合参数。
  - `max_context_chars`（int）：上下文最大字符数。
  - `max_context_chunks`（int）：最多证据数量。
  - `min_overlap`（int）：文本重叠判断阈值。
  - `document_ids`（list[str] 或 None）：限定检索的文档 ID 列表；要求检索器声明 `supports_document_filter = True`，否则抛 ValueError。
- **返回**：dict，含 query、retrieval_method、retrieval_results、context_result、prompt_result。

#### `ask(query, ...（同 prepare 全部参数含 document_ids）, temperature=None, max_tokens=None, document_ids=None)`

- **作用**：完整 RAG 问答——先 `prepare()`（document_ids 原样转发），无可用证据时直接返回固定回答（status 为 no_evidence 或 no_usable_context，不调用模型）；有证据时调用 LLM 生成，并执行引用校验。
- **参数**：`prepare()` 的全部参数（含 document_ids）+ `temperature`（生成温度）、`max_tokens`（最大生成 Token 数）。
- **返回**：dict，含 query、retrieval_method、retrieval_results、context、evidences、available_evidence_ids、context_used_chars、context_truncated、citation_check（引用校验结果）、answer、status（generated / no_evidence / no_usable_context）、model、finish_reason、usage。
- **异常**：有证据但未配置 LLM 客户端时抛 RuntimeError；LLM 返回无效抛 RuntimeError。

## 模块常量

- `DEFAULT_RETRIEVAL_METHOD` / `DEFAULT_TOP_K`：取自统一配置 `DEFAULT_CONFIG.retrieval`（"hybrid_rrf" / 5）；`prepare/ask` 的 candidate_k/rrf_k/上下文默认值经 hybrid 与 context_builder 的常量同样指向统一配置。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__config]]（默认值）、[[20_核心文件节点/file__src__retrieval__hybrid]]（DEFAULT_CANDIDATE_K/DEFAULT_RRF_K）、[[20_核心文件节点/file__src__rag__context_builder]]、[[20_核心文件节点/file__src__rag__prompt_builder]]、[[20_核心文件节点/file__src__rag__llm_client]]、[[20_核心文件节点/file__src__rag__citation_validator]]；retriever 以协议注入（UnifiedRetriever 或 MultiDocumentRetriever）。
- 被 `experiments/run_rag_api.py`、`experiments/run_rag_batch.py` 调用。
