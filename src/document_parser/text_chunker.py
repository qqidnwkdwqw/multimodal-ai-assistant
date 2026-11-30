
# 将解析后的 PDF 文本按页切分为文本块，并保存分块结果。

import json
from pathlib import Path
from typing import Any

from src.config import DEFAULT_CONFIG


# 核心分块函数：接收 PDF 解析结果，返回带有来源信息的文本块
def chunk_document(
    parsed_result: dict[str, Any],
    chunk_size: int = DEFAULT_CONFIG.chunking.chunk_size,
    overlap: int = DEFAULT_CONFIG.chunking.overlap,
    document_id: str | None = None,
) -> dict[str, Any]:

    # 检查分块参数，避免出现无效长度或无法正常向前移动的情况
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0。")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap 必须大于等于 0，且小于 chunk_size。")

    # 提取整篇文档的信息和每一页的解析结果
    if not isinstance(parsed_result, dict):
        raise ValueError("输入数据必须是字典。")

    document = parsed_result.get("document")  # 字典
    pages = parsed_result.get("pages")  # 列表

    if not isinstance(document, dict) or not isinstance(pages, list):
        raise ValueError("输入数据缺少有效的 document 或 pages。")

    # 获取文档名称，用于生成每个文本块的唯一标识
    filename = document.get("filename") or "unknown"

    if not isinstance(filename, str):
        raise ValueError("文档文件名必须是字符串。")

    # 优先使用调用参数，其次读取文档元数据
    if document_id is None:
        document_id = document.get("document_id")

    if document_id is not None:
        if not isinstance(document_id, str):
            raise ValueError("document_id 必须是字符串。")

        document_id = document_id.strip()

        if not document_id:
            raise ValueError("document_id 不能为空。")

    # 列表：收集所有块
    chunks: list[dict[str, Any]] = []

    # 逐页处理 PDF，不跨页合并，保证每个文本块都能追溯到原始页码
    for page in pages:
        if not isinstance(page, dict):
            raise ValueError("页面数据格式不正确。")

        text = page.get("text", "")       # 当前页面提取出的完整文本
        page_number = page.get("page_number")  # 当前页面在原 PDF 中的页码

        if not isinstance(text, str):
            raise ValueError("页面文本必须是字符串。")

        if not isinstance(page_number, int) or page_number < 1:
            raise ValueError("页面编号必须是正整数。")

        # 去除页面文本首尾的空白字符，跳过没有实际内容的页面
        text = text.strip()
        # 文本为空，text="",值为false
        if not text:
            continue

        # start 表示当前文本块在原页面文本中的起始位置
        # chunk_index 表示当前页面已经生成的文本块编号
        start = 0
        chunk_index = 1

        # 逐页处理：使用固定长度的字符窗口，逐段截取页面文本
        while start < len(text):

            # end 是当前文本块的结束位置，不能超过页面文本长度
            end = min(start + chunk_size, len(text))

            # 根据起止位置截取当前文本块，并清除首尾空白
            chunk_text = text[start:end].strip()

            # 非空块才收录进 chunks
            if chunk_text:
                chunk_item = {
                    "chunk_id": (
                        f"{document_id}:p{page_number}:c{chunk_index}"
                        if document_id is not None
                        else f"{filename}:p{page_number}:c{chunk_index}"
                    ),
                    "document_filename": filename,
                    "page_number": page_number,
                    "chunk_index": chunk_index,
                    "text": chunk_text,
                    "char_count": len(chunk_text),
                }

                if document_id is not None:
                    chunk_item["document_id"] = document_id

                chunks.append(chunk_item)

                chunk_index += 1

            # 如果已经处理到页面末尾，就结束当前页面的分块
            if end == len(text):
                break

            # 下一块向前回退 overlap 个字符，让相邻文本块保留一部分相同内容
            # 例如当前块结束于位置 500，重叠 80 个字符，则下一块从位置 420 开始
            start = end - overlap

    document_result = dict(document)

    if document_id is not None:
        document_result["document_id"] = document_id

    return {
        "document": document_result,       # 带回文档元信息（文件名、页数等），新导入时含 document_id
        "chunk_settings": {                # 记录本次分块参数，方便实验复现/对比
            "chunk_size": chunk_size,      # 每块最大字符数
            "overlap": overlap,            # 相邻块重叠字符数
        },
        "chunk_count": len(chunks),        # 一共切出多少块
        "chunks": chunks,                  # 所有文本块的列表的信息
    }


# 程序入口：读取解析结果 JSON，调用分块函数并保存新的 JSON 文件
def main() -> None:

    # 接收用户输入的 JSON 路径，去除可能存在的首尾空格和引号
    raw_path = input("请输入已解析的 JSON 文件路径：").strip().strip('"')
    input_path = Path(raw_path).expanduser().resolve()

    # 检查输入文件是否存在，以及文件扩展名是否正确
    if not input_path.is_file():
        print(f"文件不存在：{input_path}")
        return

    if input_path.suffix.lower() != ".json":
        print("输入文件必须是 JSON 文件。")
        return

    try:
        # 读取 JSON 文件，并将其中的数据转换为 Python 字典
        parsed_result = json.loads(
            input_path.read_text(encoding="utf-8")
        )

        # 调用核心分块函数，使用默认的 500 字符长度和 80 字符重叠
        result = chunk_document(parsed_result)

        # 根据原文件名生成输出文件名，不覆盖原始解析结果
        output_path = input_path.with_name(
            f"{input_path.stem}_chunks.json"
        )

        # 将分块结果转换成 JSON 文本并保存，保留中文和缩进格式
        output_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    except (json.JSONDecodeError, ValueError, OSError) as error:
        print(f"处理失败：{error}")
        return

    print(f"分块完成，共生成 {result['chunk_count']} 个文本块。")
    print(f"结果已保存到：{output_path}")


if __name__ == "__main__":
    main()
