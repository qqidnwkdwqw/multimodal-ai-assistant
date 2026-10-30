from pathlib import Path
from typing import Any

import pymupdf  # 读取pdf，并获取各种信息


def parse_pdf(pdf_path: str | Path) -> dict[str, Any]:
    """
    解析 PDF 文本，保留页码与基础文档元数据。

    Args:
        pdf_path: PDF 文件路径。
        参数可以是字符串路径，也可以是 Path 对象

    Returns:
        包含元数据和逐页文本的字典。
    """

    # 输入检查（路径、格式）
    path = Path(pdf_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"PDF 文件不存在：{path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"文件不是 PDF：{path}")

    pages: list[dict[str, Any]] = []

    with pymupdf.open(path) as doc:
        # 文档加密
        if doc.is_encrypted:
            raise ValueError("PDF 已加密，暂不支持直接解析。")

        metadata = doc.metadata or {}
        page_count = len(doc)  # 获取PDF总页数

        # page_index：页号（1、2、3……）
        # page：每一页对象（doc[1]、doc[2]、doc[3]）
        for page_index, page in enumerate(doc, start=1):
            text = page.get_text("text", sort=True).strip()

            # 每一页信息，构成一个pages列表
            pages.append({
                "page_number": page_index,   # 该页页码，int，从 1 开始
                "text": text,                # 该页提取出的纯文本，str（已去首尾空白，扫描件可能为空串）
                "char_count": len(text),     # 该页文本字符数，int（等于 len(text)）
                "is_empty": not bool(text),  # 该页是否无文本，bool（True 表示空页/无文本层）
            })

    return {
        "document": {
            "filename": path.name,                        # 文件名（含扩展名），str，如 "报告.pdf"
            "source_path": str(path),                     # 绝对路径，str（resolve 后的完整路径）
            "page_count": page_count,                     # 文档总页数，int
            "title": metadata.get("title") or "",         # PDF 元数据标题，str（缺失时为 ""）
            "author": metadata.get("author") or "",       # PDF 元数据作者，str（缺失时为 ""）
        },
        "pages": pages,                                   # 逐页结果列表，list[dict]，每项含 page_number/text/char_count/is_empty
    }