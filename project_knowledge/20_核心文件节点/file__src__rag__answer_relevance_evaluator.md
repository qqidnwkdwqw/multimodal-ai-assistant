---
type: file
node_id: file__src__rag__answer_relevance_evaluator
source_path: src/rag/answer_relevance_evaluator.py
graph_level: 3
tags:
  - file
  - rag
  - evaluation
  - project-map
  - graph-level-3
---
# answer_relevance_evaluator.py

## 文件路径

`src/rag/answer_relevance_evaluator.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

使用独立 LLM 判断生成回答是否真正解决了用户问题，计算回答相关性得分。

## 函数/方法清单

### `_build_evaluation_messages(query, answer)`（私有）

- **作用**：构建回答相关性评估 Prompt——system 为评估规则（围绕问题展开、不因关键词出现给高分、不与忠实度评估混为一谈、只返回 JSON、0～4 分制），user 为问题与回答的结构化 JSON。
- **参数**：
  - `query`（str）：用户问题。
  - `answer`（str）：RAG 生成的回答。
- **返回**：list[dict]，system + user 两条消息。

### `_parse_evaluation_result(response)`（私有）

- **作用**：解析评估模型返回的 JSON（兼容 Markdown 代码块）——校验 score 必须是 0～4 整数（排除 bool）、reason 非空、covered_aspects / missing_aspects / off_topic_content 必须是字符串列表。
- **参数**：
  - `response`（str）：模型返回文本。
- **返回**：dict，含 score、reason、covered_aspects、missing_aspects、off_topic_content。
- **异常**：结构非法时抛 RuntimeError。

### `evaluate_answer_relevance(query, answer, llm_client, temperature=None, max_tokens=None, max_completion_tokens=None, reasoning_effort=None)`

- **作用**：回答相关性评估主入口——构建 Prompt → 调用评估模型 → 解析 → 归一化得分（原始分 / 4）。
- **参数**：
  - `query`（str）：用户问题。
  - `answer`（str）：RAG 生成的回答。
  - `llm_client`：提供 `generate()` 的模型客户端。
  - `temperature`（float 或 None）：生成温度。
  - `max_tokens`（int 或 None）：兼容旧接口的 Token 上限（与 max_completion_tokens 互斥）。
  - `max_completion_tokens`（int 或 None）：OpenAI 模型 Token 上限，默认 1200。
  - `reasoning_effort`（str 或 None）：推理强度。
- **返回**：dict，含 status（evaluated）、answer_relevance_score（0～1 归一化，保留 4 位）、raw_score、max_score（=4）、reason、covered_aspects、missing_aspects、off_topic_content、model、usage。
- **异常**：参数非法抛 ValueError；模型返回无效抛 RuntimeError。

## 模块常量

- `MAX_RELEVANCE_SCORE = 4`：相关性评分上限。

## 依赖与调用

- 依赖：[[20_核心文件节点/file__src__rag__llm_client]] 的 `generate()` 接口（客户端外部注入）。
- 被 `experiments/run_rag_api.py`、`experiments/run_rag_batch.py` 调用（与忠实度评估共用同一个 GPT 客户端）。
