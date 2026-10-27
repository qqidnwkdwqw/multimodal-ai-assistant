# 提取pdf原始文档的每一页页码和信息，之后作为整个项目的文档输入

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
        page_count = len(doc) # 获取PDF总页数

        # page_index：页号（1、2、3……）
        # page：每一页对象（doc[1]、doc[2]、doc[3]）
        for page_index, page in enumerate(doc, start=1):
            text = page.get_text("text", sort=True).strip()

            # 每一页信息，构成一个pages列表
            pages.append({
                "page_number": page_index,
                "text": text,
                "char_count": len(text),
                "is_empty": not bool(text),
            })

    return {
        "document": {
            "filename": path.name,
            "source_path": str(path),
            "page_count": page_count,
            "title": metadata.get("title") or "",
            "author": metadata.get("author") or "",
        },
        "pages": pages,
    }