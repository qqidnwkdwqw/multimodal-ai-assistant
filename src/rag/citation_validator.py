
# RAG 证据引用验证模块：
# 检查回答中的引用编号是否合法
# 

import re
from typing import Any


# 匹配标准证据引用，例如 [E1]、[E2]
CITATION_PATTERN = re.compile(r"\[(E\d+)\]")


def validate_citations(
    answer: str,
    evidences: list[dict[str, Any]]
) -> dict[str, Any]:
    """检查回答中的引用编号是否存在于证据列表中。

    参数：
        answer：LLM 生成的回答文本。
        evidences：Context Builder 输出的证据列表。

    返回：
        status：引用检查状态。
        has_citations：是否包含引用。
        all_citations_valid：所有引用是否有效。
        citation_count：引用出现的总次数。
        cited_ids：回答中出现的引用编号（去重）。
        valid_ids：合法的引用编号。
        invalid_ids：不存在的引用编号。
        available_evidence_ids：实际可用的证据编号。
        uncited_evidence_ids：没有被回答引用的证据编号。

    注意：
        本函数只检查引用编号，不判断引用内容
        是否真正支持回答中的结论。
    """

    # 检查回答参数
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("answer 必须是非空字符串。")

    # 检查证据列表
    if not isinstance(evidences, list):
        raise ValueError("evidences 必须是列表。")

    available_ids = []

    # 提取所有可用证据编号
    for index, evidence in enumerate(evidences):

        # 每条证据必须是字典
        if not isinstance(evidence, dict):
            raise ValueError(
                f"第 {index + 1} 条证据必须是字典。"
            )

        evidence_id = evidence.get("evidence_id")

        # 检查证据编号
        if (
            not isinstance(evidence_id, str)
            or not evidence_id.strip()
        ):
            raise ValueError(
                f"第 {index + 1} 条证据缺少有效 evidence_id。"
            )

        evidence_id = evidence_id.strip()

        # 不允许证据编号重复，避免引用映射产生歧义
        if evidence_id in available_ids:
            raise ValueError(
                f"证据编号重复：{evidence_id}"
            )

        available_ids.append(evidence_id)

    # 从回答中提取所有引用，保留出现顺序
    citation_occurrences = CITATION_PATTERN.findall(answer)

    # 去重，但保留第一次出现的位置
    cited_ids = list(dict.fromkeys(citation_occurrences))

    available_set = set(available_ids)
    cited_set = set(cited_ids)

    # 区分合法引用与不存在的引用
    valid_ids = [
        evidence_id
        for evidence_id in cited_ids
        if evidence_id in available_set
    ]

    invalid_ids = [
        evidence_id
        for evidence_id in cited_ids
        if evidence_id not in available_set
    ]

    # 找出没有被回答引用的证据
    uncited_ids = [
        evidence_id
        for evidence_id in available_ids
        if evidence_id not in cited_set
    ]

    # 根据检查结果确定状态
    if not citation_occurrences:
        status = "missing"
    elif invalid_ids:
        status = "invalid"
    else:
        status = "valid"

    # 汇总检查结果
    return {
        "status": status,
        "has_citations": bool(citation_occurrences),
        "all_citations_valid": (
            bool(citation_occurrences)
            and not invalid_ids
        ),
        "citation_count": len(citation_occurrences),
        "cited_ids": cited_ids,
        "valid_ids": valid_ids,
        "invalid_ids": invalid_ids,
        "available_evidence_ids": available_ids,
        "uncited_evidence_ids": uncited_ids
    }
