
# 测试文档处理流程，包括清理、分块和结果保存。

import importlib
import json
from pathlib import Path

import pytest


process_module = importlib.import_module(
    "src.document_parser.process_document"
)


def create_parsed_result():
    """创建用于测试的 PDF 原始解析结果。"""
    return {
        "document": {
            "filename": "operating_systems_sample.pdf",
            "page_count": 1,
            "title": "测试文档",
            "author": ""
        },
        "pages": [
            {
                "page_number": 1,
                "text": (
                    "操作系统基础教程 · 检索评估文本型样本\n"
                    "这是用于测试的正文内容。\n"
                    "操作系统负责管理计算机硬件和软件资源。\n"
                    "— 1 —"
                ),
                "char_count": 100,
                "is_empty": False
            }
        ]
    }


def test_process_document_success(tmp_path, monkeypatch):
    """测试完整流程以及两个处理结果的保存。"""
    # 使用临时目录，避免修改项目中的真实数据
    input_path = tmp_path / "input.json"
    cleaned_path = tmp_path / "cleaned.json"
    chunk_path = tmp_path / "chunks.json"

    original_result = create_parsed_result()

    input_path.write_text(
        json.dumps(original_result, ensure_ascii=False),
        encoding="utf-8"
    )

    # 将流程入口的文件路径替换为临时路径
    monkeypatch.setattr(process_module, "INPUT_PATH", input_path)
    monkeypatch.setattr(
        process_module, "CLEANED_OUTPUT_PATH", cleaned_path
    )
    monkeypatch.setattr(
        process_module, "CHUNK_OUTPUT_PATH", chunk_path
    )

    # 执行完整处理流程
    process_module.process_document()

    # 检查两个输出文件是否生成
    assert cleaned_path.exists()
    assert chunk_path.exists()

    cleaned_result = json.loads(
        cleaned_path.read_text(encoding="utf-8")
    )
    chunk_result = json.loads(
        chunk_path.read_text(encoding="utf-8")
    )

    # 检查清理结果
    cleaned_text = cleaned_result["pages"][0]["text"]

    assert "操作系统基础教程 · 检索评估文本型样本" not in cleaned_text
    assert "— 1 —" not in cleaned_text
    assert "操作系统负责管理计算机硬件和软件资源。" in cleaned_text

    # 检查分块结果
    assert chunk_result["chunk_count"] > 0
    assert len(chunk_result["chunks"]) == chunk_result["chunk_count"]

    for chunk in chunk_result["chunks"]:
        assert "操作系统基础教程 · 检索评估文本型样本" not in chunk["text"]
        assert "— 1 —" not in chunk["text"]

    # 检查原始文件没有被修改
    saved_original = json.loads(
        input_path.read_text(encoding="utf-8")
    )
    assert saved_original == original_result


def test_process_document_missing_input(tmp_path, monkeypatch):
    """测试输入文件不存在时是否抛出异常。"""
    missing_path = tmp_path / "missing.json"

    monkeypatch.setattr(process_module, "INPUT_PATH", missing_path)

    with pytest.raises(FileNotFoundError):
        process_module.process_document()


def test_load_json_rejects_non_dict(tmp_path):
    """测试 JSON 顶层数据不是字典时是否报错。"""
    input_path = tmp_path / "invalid.json"
    input_path.write_text(
        json.dumps([1, 2, 3]),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        process_module.load_json(input_path)


def test_load_json_success(tmp_path):
    """测试正常 JSON 文件能否正确读取。"""
    input_path = tmp_path / "valid.json"
    expected_result = create_parsed_result()

    input_path.write_text(
        json.dumps(expected_result, ensure_ascii=False),
        encoding="utf-8"
    )

    actual_result = process_module.load_json(input_path)

    assert actual_result == expected_result
