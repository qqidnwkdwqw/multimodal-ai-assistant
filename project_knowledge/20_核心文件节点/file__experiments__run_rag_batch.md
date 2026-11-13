---
type: file
node_id: file__experiments__run_rag_batch
source_path: experiments/run_rag_batch.py
graph_level: 2
tags:
  - file
  - experiments
  - rag
  - evaluation
  - project-map
  - graph-level-2
---
# run_rag_batch.py

## 文件路径

`experiments/run_rag_batch.py`

## 所属目录

- [[10_目录节点/dir__experiments]]

## 主要用途

批量 RAG 实验入口：对评估集的每道题分别用 bm25 / bge / hybrid_rrf 三种检索方法执行端到端 RAG 问答与双评估，支持断点续跑，并生成多方法对比报告。

## 函数/方法清单

### `load_json(path)`

- **作用**：读取 JSON 并检查顶层必须是字典。
- **参数**：
  - `path`（str 或 Path）：文件路径。
- **返回**：dict。

### `load_evaluation_queries(path)`

- **作用**：读取评估集并统一转换为 evaluation.py 需要的格式，兼容三种标注字段（relevance_judgments / relevant_chunks / relevant_chunk_ids，后者按等级 1 处理）；校验 query_id 不重复、等级只能是 1/2、question_count 与实际一致。
- **参数**：
  - `path`（str 或 Path）：评估集 JSON 路径。
- **返回**：tuple（原始 dataset, 规范化 queries 列表，每题含 relevant_chunks）。

### `create_retriever(args)`

- **作用**：一次性初始化三种方法共用的 UnifiedRetriever——仅当方法含 bge / hybrid_rrf 时才加载向量数据和 Embedding 模型。
- **参数**：
  - `args`（argparse.Namespace）：命令行配置。
- **返回**：UnifiedRetriever。

### `build_parser()`

- **作用**：定义命令行参数——数据（--chunks / --embeddings / --evaluation）、方法（--methods 多选）、检索与上下文参数、LLM 与评估参数（含 --skip-faithfulness / --skip-answer-relevance）、--limit（冒烟测试）、--output / --checkpoint / --resume / --retry-errors / --overwrite-checkpoint。
- **返回**：argparse.ArgumentParser。

### `validate_args(args)`

- **作用**：在加载模型和初始化客户端前检查参数组合（方法非空且不重复、top_k / candidate_k / rrf_k / 上下文 / Token 参数合法、--retry-errors 与 --resume 的搭配、--resume 与 --overwrite-checkpoint 互斥）。
- **参数**：
  - `args`（argparse.Namespace）：命令行配置。
- **返回**：None；非法时抛 ValueError。

### `file_signature(path, include_hash=False)`

- **作用**：记录输入文件特征（路径、大小、修改时间；可选 SHA256），用于防止从过期数据断点续跑。
- **参数**：
  - `path`（str 或 Path）：文件路径。
  - `include_hash`（bool）：是否计算 SHA256。
- **返回**：dict，文件签名。

### `build_experiment_config(args, evaluator_model, queries, dataset)`

- **作用**：生成续跑时用于核对的实验配置快照（数据文件签名、方法、参数、评估开关等）。
- **参数**：
  - `args`：命令行配置。
  - `evaluator_model`（str 或 None）：评估模型名。
  - `queries`（list[dict]）：规范化查询。
  - `dataset`（dict）：原始评估集。
- **返回**：dict，实验配置。

### `save_json_atomic(path, data)`

- **作用**：先写临时文件再替换目标文件，降低中断导致文件损坏的风险。
- **参数**：
  - `path`（Path）：目标路径。
  - `data`（dict）：待保存数据。
- **返回**：None。

### `load_or_create_checkpoint(path, config, resume, overwrite)`

- **作用**：续跑时加载并核对断点（schema_version、experiment_config 必须一致）；否则创建新断点（已存在且未指定覆盖时抛 FileExistsError）。
- **参数**：
  - `path`（Path）：断点文件路径。
  - `config`（dict）：当前实验配置。
  - `resume`（bool）：是否续跑。
  - `overwrite`（bool）：是否允许覆盖。
- **返回**：dict，断点记录（schema_version、created_at、experiment_config、runs）。

### `make_run_key(method, query_id)`

- **作用**：生成"方法::问题"组合的唯一键。
- **参数**：
  - `method`（str）：检索方法。
  - `query_id`（str）：问题 ID。
- **返回**：str，如 `bm25::Q001`。

### `run_faithfulness(result, evaluator_client, args)`

- **作用**：调用 `evaluate_faithfulness()`（temperature=None、max_completion_tokens 与 reasoning_effort 取命令行配置）。
- **参数**：
  - `result`（dict）：RAG 结果。
  - `evaluator_client`（LLMClient）：评估客户端。
  - `args`：命令行配置。
- **返回**：dict，忠实度评估结果。

### `run_answer_relevance(query, result, evaluator_client, args)`

- **作用**：调用 `evaluate_answer_relevance()`（参数同 `run_faithfulness`）。
- **参数**：
  - `query`（str）：用户问题。
  - `result`（dict）：RAG 结果。
  - `evaluator_client`（LLMClient）：评估客户端。
  - `args`：命令行配置。
- **返回**：dict，相关性评估结果。

### `should_retry_stage(stage_result, retry_errors)`

- **作用**：判断评估阶段是否需要执行或重试——结果为 None 时执行；已有结果为 error 且启用 --retry-errors 时重试。
- **参数**：
  - `stage_result`（dict 或 None）：该阶段已有结果。
  - `retry_errors`（bool）：是否重试失败项。
- **返回**：bool。

### `execute_one_run(method, query_item, pipeline, evaluator_client, args, checkpoint, checkpoint_path)`

- **作用**：执行一个"方法 × 问题"组合——RAG 问答 → 双评估（各自独立计时、独立失败处理），每个阶段完成后原子保存断点；已完成的组合默认跳过。
- **参数**：
  - `method`（str）：检索方法。
  - `query_item`（dict）：规范化查询。
  - `pipeline`（RAGPipeline）：RAG 主流程。
  - `evaluator_client`（LLMClient 或 None）：评估客户端。
  - `args`：命令行配置。
  - `checkpoint`（dict）：断点记录（就地更新 runs）。
  - `checkpoint_path`（Path）：断点文件路径。
- **返回**：None。

### `average_or_none(values)`

- **作用**：计算平均值并保留 4 位；空列表返回 None。
- **参数**：
  - `values`（list[float]）：数值列表。
- **返回**：float 或 None。

### `aggregate_usage(records, usage_getter)`

- **作用**：累计各阶段 Token 用量（只累加 *_tokens 数字字段）。
- **参数**：
  - `records`（list[dict]）：运行记录。
  - `usage_getter`：从记录中取 usage 的函数。
- **返回**：dict，{token 字段: 累计值}。

### `summarize_group(records, query_map, k)`

- **作用**：汇总一组运行（一个方法或一个问题类别）的检索指标、忠实度 / 相关性统计、引用状态计数、耗时与 Token 用量。
- **参数**：
  - `records`（list[dict]）：运行记录。
  - `query_map`（dict）：query_id → 规范化查询。
  - `k`（int）：检索指标截断位置。
- **返回**：dict，分组汇总。

### `build_report(checkpoint, queries, methods, top_k)`

- **作用**：由断点生成最终对比报告——每个方法整体 + 按类别汇总，实验状态（completed / partial / completed_with_errors）。
- **参数**：
  - `checkpoint`（dict）：断点记录。
  - `queries`（list[dict]）：规范化查询。
  - `methods`（list[str]）：检索方法列表。
  - `top_k`（int）：截断位置。
- **返回**：dict 报告（experiment_info、method_comparison、runs）。

### `main()`

- **作用**：批量实验主流程——加载 .env → 校验参数与评估配置 → 读取评估集 → 生成实验配置 → 创建 / 加载断点 → 初始化检索器与两个 LLM 客户端（DeepSeek 生成 + GPT 评估）→ 逐方法逐题执行并随时保存断点 → finally 关闭客户端 → 生成并保存最终报告；终端只输出报告与断点路径。
- **参数**：无。
- **返回**：None。

## 模块常量

- `EVALUATOR_REASONING_EFFORT_CHOICES`、`CHECKPOINT_SCHEMA_VERSION = 1`、`DEFAULT_METHODS = ["bm25", "bge", "hybrid_rrf"]`。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__retrieval__embedding]]、[[20_核心文件节点/file__src__retrieval__retriever]]、[[20_核心文件节点/file__src__retrieval__evaluation]]、[[20_核心文件节点/file__src__rag__llm_client]]、[[20_核心文件节点/file__src__rag__rag_pipeline]]、[[20_核心文件节点/file__src__rag__faithfulness_evaluator]]、[[20_核心文件节点/file__src__rag__answer_relevance_evaluator]]。
- 当前无对应单元测试。
