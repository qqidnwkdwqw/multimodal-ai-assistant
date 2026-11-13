---
type: file
node_id: file__experiments__run_faithfulness_negative
source_path: experiments/run_faithfulness_negative.py
graph_level: 2
tags:
  - file
  - experiments
  - evaluation
  - project-map
  - graph-level-2
---
# run_faithfulness_negative.py

## 文件路径

`experiments/run_faithfulness_negative.py`

## 所属目录

- [[10_目录节点/dir__experiments]]

## 主要用途

读取已有 RAG 实验报告，注入无依据陈述，并验证忠实度评估能否识别不被证据支持的内容。

## 函数/方法清单

### `load_experiment_result()`

- **作用**：读取 `outputs/rag_api_report.json`，取出 `result.answer` 与 `result.evidences`。
- **参数**：无（路径固定）。
- **返回**：tuple（answer, evidences）；报告不存在或缺少回答 / 证据时抛异常。

### `main()`

- **作用**：负向测试流程——加载 .env 并校验 OPENAI_API_KEY / OPENAI_EVALUATOR_MODEL → 读取原始回答与证据 → 在回答末尾注入无依据陈述（"每个进程必须恰好包含 8 个线程"）→ 用独立 GPT 客户端重新执行 `evaluate_faithfulness()` → 判断注入陈述是否被标记为不支持且分数低于 1.0 → 保存 `outputs/faithfulness_negative_test.json`。
- **参数**：无。
- **返回**：None；评估状态非 evaluated 时抛 RuntimeError。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__rag__llm_client]]、[[20_核心文件节点/file__src__rag__faithfulness_evaluator]]。
- 使用前提：先运行 `experiments/run_rag_api.py` 并保存 `outputs/rag_api_report.json`。
