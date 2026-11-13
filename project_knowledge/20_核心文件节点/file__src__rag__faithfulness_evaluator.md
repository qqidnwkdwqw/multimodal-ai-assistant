---
type: file
node_id: file__src__rag__faithfulness_evaluator
source_path: src/rag/faithfulness_evaluator.py
graph_level: 3
tags:
  - file
  - rag
  - evaluation
  - project-map
  - graph-level-3
---
# faithfulness_evaluator.py

## 文件路径

`src/rag/faithfulness_evaluator.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

使用独立 LLM 判断生成回答中的事实陈述是否被检索证据支持，并计算忠实度得分。

## 函数/方法清单

### `_prepare_evidences(evidences)`（私有）

- **作用**：整理证据——校验编号有效且不重复、正文非空，只保留 evidence_id、document_filename、page_number、text（去空白）。
- **参数**：
  - `evidences`（list[dict]）：Context Builder 输出的证据列表。
- **返回**：list[dict]，整理后的证据。

### `_build_evaluation_messages(answer, evidences)`（私有）

- **作用**：构建忠实度评估 Prompt——system 为评估规则（逐条核验、不得用模型自身知识、只返回 JSON），user 为回答与证据的结构化 JSON。
- **参数**：
  - `answer`（str）：待评估回答。
  - `evidences`（list[dict]）：整理后的证据。
- **返回**：list[dict]，system + user 两条消息。

### `_parse_evaluation_result(response, available_ids)`（私有）

- **作用**：解析评估模型返回的 JSON（兼容 Markdown 代码块与前置文字）——校验 claims 列表结构、claim / supported / evidence_ids / reason 字段、证据编号必须真实存在、supported 与 evidence_ids 的一致性。
- **参数**：
  - `response`（str）：模型返回文本。
  - `available_ids`（set[str]）：实际证据编号集合。
- **返回**：list[dict]，规范化的事实陈述列表。
- **异常**：结构非法时抛 RuntimeError。

### `evaluate_faithfulness(answer, evidences, llm_client, temperature=None, max_tokens=None, max_completion_tokens=None, reasoning_effort=None)`

- **作用**：忠实度评估主入口——整理证据 → 构建 Prompt → 调用评估模型 → 解析 → 统计分数。
- **参数**：
  - `answer`（str）：LLM 生成的回答。
  - `evidences`（list[dict]）：Context Builder 输出的证据列表。
  - `llm_client`：提供 `generate()` 的模型客户端。
  - `temperature`（float 或 None）：生成温度。
  - `max_tokens`（int 或 None）：兼容旧接口的 Token 上限（与 max_completion_tokens 互斥）。
  - `max_completion_tokens`（int 或 None）：OpenAI 模型 Token 上限，默认 2000。
  - `reasoning_effort`（str 或 None）：推理强度。
- **返回**：dict，含 status（evaluated / no_evidence / no_claims / error）、faithfulness_score（支持数 / 总数，保留 4 位；无可评估陈述时为 None）、claim_count、supported_claim_count、unsupported_claim_count、claims、model、usage。
- **异常**：参数非法抛 ValueError；模型返回无效抛 RuntimeError。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__rag__llm_client]] 的 `generate()` 接口（客户端外部注入）。
- 被 `experiments/run_rag_api.py`、`experiments/run_rag_batch.py`、`experiments/run_faithfulness_negative.py` 调用。
