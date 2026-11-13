
# 测试文本分块功能，检查切分长度、内容重叠、页码和异常处理。

import pytest
from src.document_parser.text_chunker import chunk_document

# 测试固定长度分块和重叠机制
def test_chunk_document_splits_text_with_overlap():
    # 构造一份简单的文档数据，模拟 PDF 解析器返回的字典
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            }
        ]
    }

    # 每个文本块最多 10 个字符，相邻文本块重叠 3 个字符
    result = chunk_document(
        parsed_result,
        chunk_size=10,
        overlap=3,
    )

    chunks = result["chunks"]

    # 26 个字符按照每块 10 个字符、重叠 3 个字符，应生成 4 块
    assert result["chunk_count"] == 4

    # 检查实际切分内容，确保起止位置和重叠机制正确
    assert [chunk["text"] for chunk in chunks] == [
        "ABCDEFGHIJ",
        "HIJKLMNOPQ",
        "OPQRSTUVWX",
        "VWXYZ",
    ]

    # 检查任何文本块都没有超过指定长度
    assert all(chunk["char_count"] <= 10 for chunk in chunks)

    # 检查相邻文本块之间确实重叠了 3 个字符
    assert chunks[0]["text"][-3:] == chunks[1]["text"][:3]


# 测试分块结果是否保留原始页码和文档来源
def test_chunk_document_preserves_page_numbers():
    # 模拟一份包含两页内容的 PDF 解析结果
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": "第一页的内容"
            },
            {
                "page_number": 2,
                "text": "第二页的内容"
            },
        ]
    }

    result = chunk_document(
        parsed_result,
        chunk_size=20,
        overlap=5,
    )

    chunks = result["chunks"]

    # 每页内容都应该单独生成文本块，不应该跨页合并
    assert len(chunks) == 2
    assert [chunk["page_number"] for chunk in chunks] == [1, 2]

    # 检查每个文本块是否记录了正确的文档名称
    assert all(
        chunk["document_filename"] == "test.pdf"
        for chunk in chunks
    )

    # 检查不同页面的文本块编号是否正确
    assert chunks[0]["chunk_id"] == "test.pdf:p1:c1"
    assert chunks[1]["chunk_id"] == "test.pdf:p2:c1"


# 测试空页面是否被正确跳过
def test_chunk_document_skips_empty_pages():
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": "   \n  "
            },
            {
                "page_number": 2,
                "text": "有效内容"
            },
        ]
    }

    result = chunk_document(parsed_result)

    # 第一页只有空白字符，不应该生成文本块
    assert result["chunk_count"] == 1
    assert result["chunks"][0]["page_number"] == 2
    assert result["chunks"][0]["text"] == "有效内容"


# 测试无效分块参数是否能够正确触发异常
@pytest.mark.parametrize(
    "chunk_size, overlap",
    [
        (0, 0),     # 分块长度不能为 0
        (10, -1),   # 重叠长度不能为负数
        (10, 10),   # 重叠长度必须小于分块长度
    ]
)
def test_chunk_document_rejects_invalid_parameters(
    chunk_size,  # 每个文本块允许的最大字符数
    overlap,     # 相邻文本块之间重叠的字符数
):
    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": "测试文本"
            }
        ]
    }

    # 参数不符合要求时，分块函数应该抛出 ValueError
    with pytest.raises(ValueError):
        chunk_document(
            parsed_result,
            chunk_size=chunk_size,
            overlap=overlap,
        )


def test_chunk_document_uses_document_id():
    """测试新文档 ID 能否正确生成文本块标识。"""

    parsed_result = {
        "document": {
            "filename": "test.pdf"
        },
        "pages": [
            {
                "page_number": 1,
                "text": "测试文档内容"
            }
        ]
    }

    result = chunk_document(
        parsed_result,
        chunk_size=20,
        overlap=5,
        document_id="doc-001"
    )

    assert result["document"]["document_id"] == "doc-001"

    assert result["chunks"][0]["chunk_id"] == (
        "doc-001:p1:c1"
    )

    assert result["chunks"][0]["document_id"] == "doc-001"
