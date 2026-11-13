---
type: file
node_id: file__src__rag__citation_validator
source_path: src/rag/citation_validator.py
graph_level: 3
tags:
  - file
  - rag
  - project-map
  - graph-level-3
---
# citation_validator.py

## 文件路径

`src/rag/citation_validator.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

检查回答中的 `[E1]` 形式引用编号是否对应实际提供的证据。

## 函数/方法清单

### `validate_citations(answer, evidences)`

- **作用**：用正则 `\[(E\d+)\]` 提取回答中的所有引用，与证据列表的 evidence_id 对比，区分合法 / 非法 / 未引用。
- **参数**：
  - `answer`（str）：LLM 生成的回答文本。
  - `evidences`（list[dict]）：Context Builder 输出的证据列表（每项需 evidence_id）。
- **返回**：dict，含 status（valid / invalid / missing）、has_citations、all_citations_valid、citation_count（含重复计数）、cited_ids（按出现顺序去重）、valid_ids、invalid_ids、available_evidence_ids、uncited_evidence_ids。
- **注意**：只检查编号合法性，不判断引用内容是否真正支持结论（该任务由忠实度评估完成）。
- **异常**：空回答、证据非列表、缺 evidence_id、证据编号重复时抛 ValueError。

## 模块常量

- `CITATION_PATTERN`：匹配 `[E1]`、`[E2]` 形式引用的正则。

## 依赖与调用

- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]] 的 `ask()` 在生成回答后自动调用，结果写入返回结果的 `citation_check` 字段。
