
# 测试 PDF 文本清理功能，检查页眉页脚、空白和数据结构。

import pytest

from src.document_parser.text_cleaner import (
    clean_document,
    clean_page_text,
)


HEADER = "操作系统基础教程 · 检索评估文本型样本"


# 测试能否删除指定页眉和页脚页码
def test_clean_page_text_removes_header_and_footer():
    text = (
        f"{HEADER}\n"
        "第一章 操作系统概述\n"
        "操作系统是计算机系统的重要组成部分。\n"
        "— 1 —"
    )

    result = clean_page_text(
        text,
        header_texts={HEADER},
    )

    assert HEADER not in result
    assert "— 1 —" not in result
    assert "第一章 操作系统概述" in result
    assert "操作系统是计算机系统的重要组成部分。" in result


# 测试是否保留正文行首缩进
def test_clean_page_text_preserves_indentation():
    text = (
        "第一章 操作系统概述\n"
        "    1. 操作系统的定义\n"
        "        - 子项目\n"
        "            具体说明"
    )

    result = clean_page_text(text)

    assert "    1. 操作系统的定义" in result
    assert "        - 子项目" in result
    assert "            具体说明" in result


# 测试是否压缩连续空行，同时保留段落间隔
def test_clean_page_text_removes_extra_blank_lines():
    text = (
        "第一段内容\n"
        "\n"
        "\n"
        "\n"
        "第二段内容"
    )

    result = clean_page_text(text)

    assert result == "第一段内容\n\n第二段内容"


# 测试能否保留原始文档结构和页码
def test_clean_document_preserves_document_structure():
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": f"{HEADER}\n第一页正文\n— 1 —",
            },
            {
                "page_number": 2,
                "text": f"{HEADER}\n第二页正文\n— 2 —",
            },
        ],
    }

    result = clean_document(
        parsed_result,
        header_texts={HEADER},
    )

    assert result["document"]["filename"] == "test.pdf"
    assert len(result["pages"]) == 2

    assert result["pages"][0]["page_number"] == 1
    assert result["pages"][1]["page_number"] == 2

    assert result["pages"][0]["text"] == "第一页正文"
    assert result["pages"][1]["text"] == "第二页正文"


# 测试清理后是否正确更新字符数和空页面标记
def test_clean_document_updates_char_count_and_empty_flag():
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": f"{HEADER}\n正文内容\n— 1 —",
            },
            {
                "page_number": 2,
                "text": f"{HEADER}\n— 2 —",
            },
        ],
    }

    result = clean_document(
        parsed_result,
        header_texts={HEADER},
    )

    first_page = result["pages"][0]
    second_page = result["pages"][1]

    assert first_page["char_count"] == len("正文内容")
    assert first_page["is_empty"] is False

    assert second_page["text"] == ""
    assert second_page["char_count"] == 0
    assert second_page["is_empty"] is True


# 测试清理操作是否会修改原始解析结果
def test_clean_document_does_not_modify_original_data():
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": f"{HEADER}\n正文内容\n— 1 —",
            }
        ],
    }

    original_text = parsed_result["pages"][0]["text"]

    result = clean_document(
        parsed_result,
        header_texts={HEADER},
    )

    assert parsed_result["pages"][0]["text"] == original_text
    assert result["pages"][0]["text"] == "正文内容"


# 测试是否可以通过不同配置清理不同 PDF 的页眉
def test_clean_document_supports_custom_headers():
    custom_header = "另一份 PDF 的页眉"

    parsed_result = {
        "document": {
            "filename": "another.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": f"{custom_header}\n正文内容",
            }
        ],
    }

    result = clean_document(
        parsed_result,
        header_texts={custom_header},
    )

    assert result["pages"][0]["text"] == "正文内容"


# 测试页面文本不是字符串时是否抛出异常
def test_clean_page_text_rejects_invalid_input():
    with pytest.raises(ValueError):
        clean_page_text(123)


# 测试输入数据不是字典时是否抛出异常
def test_clean_document_rejects_invalid_input():
    with pytest.raises(ValueError):
        clean_document([])


# 测试 pages 不是列表时是否抛出异常
def test_clean_document_rejects_invalid_pages():
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": "不是页面列表",
    }

    with pytest.raises(ValueError):
        clean_document(parsed_result)
