---
type: file
node_id: file__experiments__run_rag_api
source_path: experiments/run_rag_api.py
graph_level: 2
tags:
  - file
  - experiments
  - rag
  - project-map
  - graph-level-2
---
# run_rag_api.py

## 文件路径

`experiments/run_rag_api.py`

## 所属目录

- [[10_目录节点/dir__experiments]]

## 主要用途

真实 API RAG 问答实验入口，负责加载数据、创建检索器、调用 LLM、执行可选忠实度与回答相关性评估并保存报告。

## 函数/方法清单

### `load_json(path)`

- **作用**：读取 JSON 文件并检查顶层必须是字典。
- **参数**：
  - `path`（str）：JSON 文件路径。
- **返回**：dict。

### `create_retriever(args)`

- **作用**：根据 `--method` 初始化 UnifiedRetriever——bm25 只加载分块数据；bge / hybrid_rrf 额外加载向量数据并按 embedding_info 加载同款模型。
- **参数**：
  - `args`（argparse.Namespace）：命令行配置。
- **返回**：UnifiedRetriever。

### `build_parser()`

- **作用**：定义命令行参数——数据路径（--chunks / --embeddings）、检索（--method / --top-k / --candidate-k / --max-context-chars / --max-context-chunks）、LLM（--llm-model / --base-url / --api-key-env / --max-tokens）、评估（--evaluator-model / --evaluator-api-key-env / --evaluator-reasoning-effort / --evaluator-max-completion-tokens / --skip-faithfulness / --skip-answer-relevance）、--query / --output。
- **返回**：argparse.ArgumentParser。

### `main()`

- **作用**：完整实验流程——加载 .env → 解析参数 → 读取 DeepSeek 与评估配置（任一评估启用即校验 OpenAI 配置与推理强度）→ 创建检索器 → 初始化 DeepSeek 客户端与共用的 GPT 评估客户端 → 执行 `RAGPipeline.ask()` → 依次执行 Faithfulness 与 Answer Relevance 评估（各自独立 try/except/finally，失败不丢失 RAG 回答，分别计时）→ 控制台输出 → 可选保存实验报告（含两个评估结果、各自耗时与启用标记，不保存 API Key）→ finally 关闭两个客户端。
- **参数**：无（命令行驱动）。
- **返回**：None。

## 模块常量

- `EVALUATOR_REASONING_EFFORT_CHOICES`：评估模型支持的推理强度（low / medium / high / xhigh / max）。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__retrieval__embedding]]、[[20_核心文件节点/file__src__retrieval__retriever]]、[[20_核心文件节点/file__src__rag__llm_client]]、[[20_核心文件节点/file__src__rag__rag_pipeline]]、[[20_核心文件节点/file__src__rag__faithfulness_evaluator]]、[[20_核心文件节点/file__src__rag__answer_relevance_evaluator]]。
- 对应测试：[[20_核心文件节点/file__tests__test_run_rag_api]]。
