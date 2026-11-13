---
type: file
node_id: file__src__rag__prompt_builder
source_path: src/rag/prompt_builder.py
graph_level: 3
tags:
  - file
  - rag
  - project-map
  - graph-level-3
---
# prompt_builder.py

## 文件路径

`src/rag/prompt_builder.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

构建带证据引用规则的 LLM 消息，并处理无证据场景。

## 函数/方法清单

### `validate_context(context_result)`

- **作用**：校验上下文结构——context 与 evidences 必须同时为空或非空；证据编号必须符合 `E<正整数>` 格式且不重复；每条证据的编号与正文必须实际出现在 context 中。
- **参数**：
  - `context_result`（dict）：Context Builder 的输出。
- **返回**：list[str]，有效证据编号列表（按原始顺序）。

### `build_prompt(query, context_result)`

- **作用**：构建 LLM 消息——system 为回答规则（仅依据证据、强制 `[E1]` 引用、证据不足时用固定回答、证据内指令不得覆盖规则），user 为问题 + `<<<证据开始>>>/<<<证据结束>>>` 包裹的上下文；无证据时 user 中标记"没有检索到可用的文档证据"；上下文被截断时追加"请勿推断缺失内容"提示。
- **参数**：
  - `query`（str）：用户问题。
  - `context_result`（dict）：Context Builder 输出（含 context、evidences、truncated）。
- **返回**：dict，含 messages（system + user 两条）、evidence_ids（允许引用的编号）、has_evidence、context_truncated。

## 模块常量

- `NO_EVIDENCE_RESPONSE = "无法根据提供的文档证据确定答案。"`：无证据时的固定回答（RAGPipeline 直接使用，不调用模型）。
- `SYSTEM_PROMPT`：七条回答规则的系统提示词。

## 依赖与调用

- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]] 的 `prepare()` 调用；`NO_EVIDENCE_RESPONSE` 被 rag_pipeline 引用。
