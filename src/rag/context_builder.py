
# RAG 上下文构建模块：整理检索证据、处理重复内容并控制上下文长度

from typing import Any

from src.config import DEFAULT_CONFIG


# 默认上下文最大字符数
DEFAULT_MAX_CHARS = DEFAULT_CONFIG.context.max_chars

# 默认最多使用的证据数量
DEFAULT_MAX_CHUNKS = DEFAULT_CONFIG.context.max_chunks

# 至少匹配这么多字符，才认为存在相邻文本重叠
DEFAULT_MIN_OVERLAP = DEFAULT_CONFIG.context.min_overlap


def find_text_overlap(
    left: str,
    right: str,
    min_overlap: int = DEFAULT_MIN_OVERLAP
) -> int:
    """查找左侧文本结尾与右侧文本开头的重叠长度。

    参数：
        left：前一段文本。
        right：后一段文本。
        min_overlap：最小有效重叠长度。

    返回：
        重叠字符数，没有有效重叠时返回 0。
    """

    # 两段文本可能重叠的最大长度
    max_length = min(len(left), len(right))

    # 从最长重叠开始检查
    for length in range(max_length, min_overlap - 1, -1):

        # 前一段的结尾等于后一段的开头
        if left[-length:] == right[:length]:
            return length

    return 0


def remove_redundant_text(
    text: str,
    previous_texts: list[str],
    min_overlap: int = DEFAULT_MIN_OVERLAP
) -> str:
    """去除当前文本与已有证据的重复部分。

    参数：
        text：当前候选文本。
        previous_texts：同一文档、同一页已采用的证据文本。
        min_overlap：最小有效重叠长度。

    返回：
        处理后的文本，完全重复时返回空字符串。
    """

    remaining_text = text

    for previous_text in previous_texts:

        # 当前文本已完全包含在旧证据中
        if remaining_text in previous_text:
            return ""

        # 情况一：旧证据结尾与当前文本开头重叠
        prefix_overlap = find_text_overlap(
            previous_text,
            remaining_text,
            min_overlap
        )

        # 情况二：当前文本结尾与旧证据开头重叠
        suffix_overlap = find_text_overlap(
            remaining_text,
            previous_text,
            min_overlap
        )

        # 优先去掉较长的重叠部分
        if prefix_overlap >= suffix_overlap and prefix_overlap > 0:

            # 删除当前文本开头的重复内容
            remaining_text = remaining_text[prefix_overlap:]

        elif suffix_overlap > 0:

            # 删除当前文本结尾的重复内容
            remaining_text = remaining_text[:-suffix_overlap]

        # 当前内容全部重复时直接结束
        if not remaining_text:
            return ""

    return remaining_text


def format_evidence(
    evidence_id: str,
    document_filename: str,
    page_number: int | None,
    chunk_id: str,
    text: str,
    document_id: str | None = None
) -> str:
    """将一条证据转换为 LLM 可读取的文本格式。

    参数：
        evidence_id：证据编号。
        document_filename：来源文件名。
        page_number：原始文档页码。
        chunk_id：原始文本块 ID。
        text：实际采用的证据内容。
        document_id：文档登记 ID，旧数据没有时保持原格式。

    返回：
        包含来源信息和正文的格式化文本。
    """

    # 部分文档可能没有页码
    page_label = (
        f"第 {page_number} 页"
        if page_number is not None
        else "未提供"
    )

    # 旧数据没有 document_id 时不改变原有格式。
    document_id_line = (
        f"文档 ID：{document_id}\n"
        if document_id is not None
        else ""
    )

    # 证据编号用于后续回答引用
    return (
        f"[证据 {evidence_id}]\n"
        f"来源文档：{document_filename}\n"
        f"{document_id_line}"
        f"页码：{page_label}\n"
        f"文本块：{chunk_id}\n"
        f"正文：\n{text}"
    )


def build_context(
    retrieval_results: list[dict[str, Any]],
    max_chars: int = DEFAULT_MAX_CHARS,
    max_chunks: int = DEFAULT_MAX_CHUNKS,
    min_overlap: int = DEFAULT_MIN_OVERLAP
) -> dict[str, Any]:
    """将检索结果转换为带来源信息的 RAG 上下文。

    参数：
        retrieval_results：统一检索接口返回的排序结果。
        max_chars：上下文最大字符数，包含来源信息。
        max_chunks：最多采用多少条证据。
        min_overlap：判断文本重叠的最小字符数。

    返回：
        context：供 LLM 使用的完整上下文文本。
        evidences：结构化证据列表。
        used_chars：上下文实际字符数。
        truncated：是否因长度限制截断了证据。
    """

    # 检查检索结果类型
    if not isinstance(retrieval_results, list):
        raise ValueError("检索结果必须是列表。")

    # 检查字符数量限制
    if (
        isinstance(max_chars, bool)
        or not isinstance(max_chars, int)
        or max_chars <= 0
    ):
        raise ValueError("max_chars 必须是正整数。")

    # 检查证据数量限制
    if (
        isinstance(max_chunks, bool)
        or not isinstance(max_chunks, int)
        or max_chunks <= 0
    ):
        raise ValueError("max_chunks 必须是正整数。")

    # 检查最小重叠长度
    if (
        isinstance(min_overlap, bool)
        or not isinstance(min_overlap, int)
        or min_overlap <= 0
    ):
        raise ValueError("min_overlap 必须是正整数。")

    # 保存上下文中的各条文本
    context_parts = []

    # 保存证据元数据，供后续引用
    evidences = []

    # 已采用的证据，用于检测内容重叠
    previous_evidences = []

    # 记录已采用的文本块 ID
    used_chunk_ids = set()

    # 记录是否发生长度截断
    truncated = False

    # 按检索器返回的排名依次处理
    for input_rank, result in enumerate(retrieval_results, start=1):

        # 达到证据数量上限
        if len(evidences) >= max_chunks:
            break

        # 检查文本块基本结构
        if not isinstance(result, dict):
            raise ValueError("检索结果中的文本块必须是字典。")

        chunk_id = result.get("chunk_id")
        document_id = result.get("document_id")
        document_filename = result.get("document_filename")
        page_number = result.get("page_number")
        text = result.get("text")

        # 有效引用必须具有文本块 ID
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("检索结果缺少有效 chunk_id。")

        # 文件名用于追溯证据来源
        if (
            not isinstance(document_filename, str)
            or not document_filename.strip()
        ):
            raise ValueError("检索结果缺少有效来源文件名。")

        if document_id is not None and (
            not isinstance(document_id, str)
            or not document_id.strip()
        ):
            raise ValueError("document_id 必须是非空字符串或 None。")

        # 页码可以缺省，但不能使用无效数值
        if page_number is not None and (
            isinstance(page_number, bool)
            or not isinstance(page_number, int)
            or page_number <= 0
        ):
            raise ValueError("page_number 必须是正整数或 None。")

        # 正文不能为空
        if not isinstance(text, str) or not text.strip():
            raise ValueError("检索结果包含空文本。")

        # 同一个文本块只采用一次
        chunk_key = (
            (document_id, chunk_id)
            if document_id is not None
            else (None, chunk_id)
        )

        if chunk_key in used_chunk_ids:
            continue

        # 查找同一文件、同一页已采用的证据
        previous_texts = [
            item["text"]
            for item in previous_evidences
            if (
                item["page_number"] == page_number
                and (
                    (
                        document_id is not None
                        and item["document_id"] == document_id
                    )
                    or (
                        document_id is None
                        and item["document_id"] is None
                        and item["document_filename"] == document_filename
                    )
                )
            )
        ]

        # 尝试去除文本块之间的重复内容
        clean_text = remove_redundant_text(
            text,
            previous_texts,
            min_overlap=min_overlap
        )

        # 完全重复的内容不再加入上下文
        if not clean_text.strip():
            continue

        # 按实际采用的证据顺序编号
        evidence_id = f"E{len(evidences) + 1}"

        # 先构建不包含正文的证据头部
        header = format_evidence(
            evidence_id=evidence_id,
            document_filename=document_filename,
            page_number=page_number,
            chunk_id=chunk_id,
            text="",
            document_id=document_id
        )

        # 证据之间保留两个换行
        separator = "\n\n" if context_parts else ""

        # 统计已使用的字符数
        current_chars = len("".join(context_parts))

        # 计算当前证据正文还能使用多少字符
        remaining_chars = (
            max_chars
            - current_chars
            - len(separator)
            - len(header)
        )

        # 剩余空间连正文都放不下时结束
        if remaining_chars <= 0:
            truncated = True
            break

        # 保留不超过剩余预算的正文
        selected_text = clean_text[:remaining_chars]

        # 判断是否截断了当前证据
        is_truncated = len(selected_text) < len(clean_text)

        if is_truncated:
            truncated = True

        # 将来源信息和正文组合为完整证据
        evidence_text = format_evidence(
            evidence_id=evidence_id,
            document_filename=document_filename,
            page_number=page_number,
            chunk_id=chunk_id,
            text=selected_text,
            document_id=document_id
        )

        # 保存供 LLM 使用的文本
        context_parts.append(separator + evidence_text)

        # 保存结构化来源信息
        evidence = {
            "evidence_id": evidence_id,
            "chunk_id": chunk_id,
            "document_filename": document_filename,
            "page_number": page_number,
            "retrieval_rank": result.get("rank", input_rank),
            "retrieval_method": result.get("retrieval_method"),
            "score": result.get("score"),
            "text": selected_text,
            "is_truncated": is_truncated
        }

        if document_id is not None:
            evidence["document_id"] = document_id

        evidences.append(evidence)

        # 仅记录实际提供给 LLM 的正文
        # 避免删除尚未放入上下文的原文内容
        previous_evidences.append({
            "document_id": document_id,
            "document_filename": document_filename,
            "page_number": page_number,
            "text": selected_text
        })

        used_chunk_ids.add(chunk_key)

        # 当前证据已占满字符预算
        if is_truncated:
            break

    # 拼接最终上下文
    context = "".join(context_parts)

    return {
        "context": context,
        "evidences": evidences,
        "used_chars": len(context),
        "truncated": truncated
    }
