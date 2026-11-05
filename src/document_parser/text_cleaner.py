
# 清理 PDF 解析结果中的重复页眉、页脚和多余空白。

import copy
import re
from typing import Any


# 当前评估样本 PDF 中重复出现的页眉。
DEFAULT_HEADERS = {
    "操作系统基础教程 · 检索评估文本型样本"
}

# 正则匹配类似“— 1 —”的页脚页码。
FOOTER_PATTERN = re.compile(r"^[—–-]\s*\d+\s*[—–-]$")


def clean_page_text(
    text: str,
    header_texts: set[str] | None = None,
) -> str:
    """清理单页文本中的页眉、页脚和多余空白。

    Args:
        text: PDF 解析器提取出的页面文本。
        header_texts: 需要删除的完整页眉文本。
    """
    if not isinstance(text, str):
        raise ValueError("页面文本必须是字符串。")

    headers = DEFAULT_HEADERS if header_texts is None else header_texts

    cleaned_lines = []

    # 逐行检查，只删除完整匹配的页眉和页脚。
    for line in text.splitlines():
        stripped_line = line.strip()

        if not stripped_line:
            cleaned_lines.append("")
            continue

        if stripped_line in headers:
            continue

        if FOOTER_PATTERN.fullmatch(stripped_line):
            continue

        cleaned_lines.append(line.rstrip())  # 保留首行缩进，之去掉尾部空白

    # 压缩连续空行，保留段落之间的基本间隔。
    cleaned_text = "\n".join(cleaned_lines)
    cleaned_text = re.sub(r"\n{3,}", "\n\n", cleaned_text)

    return cleaned_text.strip()


def clean_document(
    parsed_result: dict[str, Any],
    header_texts: set[str] | None = None,
) -> dict[str, Any]:
    """清理整份 PDF 解析结果，并保留原有文档结构。

    Args:
        parsed_result: PDF 解析器返回的完整字典。
        header_texts: 需要删除的完整页眉文本。
    """
    if not isinstance(parsed_result, dict):
        raise ValueError("输入数据必须是字典。")

    document = parsed_result.get("document")
    pages = parsed_result.get("pages")

    if not isinstance(document, dict) or not isinstance(pages, list):
        raise ValueError("输入数据缺少有效的 document 或 pages。")

    # 复制原始数据，避免清理操作修改原始解析结果。
    cleaned_result = copy.deepcopy(parsed_result)

    for page in cleaned_result["pages"]:
        if not isinstance(page, dict):
            raise ValueError("页面数据格式不正确。")

        text = page.get("text", "")

        if not isinstance(text, str):
            raise ValueError("页面文本必须是字符串。")

        # 清理文本后，同步更新字符数和空页面标记。
        cleaned_text = clean_page_text(text, header_texts)
        page["text"] = cleaned_text
        page["char_count"] = len(cleaned_text)
        page["is_empty"] = not bool(cleaned_text.strip())

    return cleaned_result
