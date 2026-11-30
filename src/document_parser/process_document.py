
# 串联文档清理和分块流程，并分别保存处理结果。

import json
from pathlib import Path
from typing import Any

from src.config import DEFAULT_CONFIG
from src.document_parser.text_cleaner import clean_document
from src.document_parser.text_chunker import chunk_document


# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 输入和输出文件路径
INPUT_PATH = PROJECT_ROOT / "data" / "processed" / "operating_systems_sample.json"
CLEANED_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "operating_systems_sample_cleaned.json"
)
CHUNK_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "operating_systems_sample_chunks.json"
)

# 不同 PDF 可以配置不同的页眉
HEADER_CONFIGS = {
    "operating_systems_sample.pdf": {
        "操作系统基础教程 · 检索评估文本型样本"
    }
}


def load_json(file_path: Path) -> dict[str, Any]:
    """读取 JSON 文件，并检查顶层数据结构。"""
    if not file_path.exists():
        raise FileNotFoundError(f"找不到输入文件：{file_path}")

    with file_path.open("r", encoding="utf-8") as file:
        result = json.load(file)

    if not isinstance(result, dict):
        raise ValueError("JSON 文件的顶层数据必须是字典。")

    return result


def save_json(data: dict[str, Any], file_path: Path) -> None:
    """将处理结果保存为格式化 JSON 文件。"""
    file_path.parent.mkdir(parents=True, exist_ok=True)

    with file_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def process_document() -> None:
    """依次执行文档清理、保存和文本分块。"""
    # 读取 PDF 的原始解析结果
    parsed_result = load_json(INPUT_PATH)

    # 根据 PDF 文件名获取对应的页眉配置
    document = parsed_result.get("document", {})
    filename = document.get("filename", "")

    if not isinstance(filename, str):
        raise ValueError("解析结果中的 filename 必须是字符串。")

    header_texts = HEADER_CONFIGS.get(filename, set())

    # 清理文本，并保存清理后的完整解析结果
    cleaned_result = clean_document(
        parsed_result,
        header_texts=header_texts
    )
    save_json(cleaned_result, CLEANED_OUTPUT_PATH)

    # 使用清理后的结果进行分块
    chunk_result = chunk_document(
        cleaned_result,
        chunk_size=DEFAULT_CONFIG.chunking.chunk_size,
        overlap=DEFAULT_CONFIG.chunking.overlap
    )
    save_json(chunk_result, CHUNK_OUTPUT_PATH)

    print("文档处理完成！")
    print(f"原始解析文件：{INPUT_PATH}")
    print(f"清理结果文件：{CLEANED_OUTPUT_PATH}")
    print(f"分块结果文件：{CHUNK_OUTPUT_PATH}")
    print(f"分块数量：{chunk_result['chunk_count']}")


if __name__ == "__main__":
    process_document()
