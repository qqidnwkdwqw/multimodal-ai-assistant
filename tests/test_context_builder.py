
# RAG 上下文构建测试：验证证据去重、来源记录和长度限制

import copy

import pytest

from src.rag.context_builder import (
    find_text_overlap,
    remove_redundant_text,
    format_evidence,
    build_context
)


@pytest.fixture
def sample_results():
    """提供统一检索接口的模拟结果。"""

    return [
        {
            "rank": 1,
            "chunk_id": "chunk_a",
            "document_filename": "test.pdf",
            "page_number": 1,
            "text": "进程是资源分配的基本单位。",
            "score": 0.90,
            "retrieval_method": "bge"
        },
        {
            "rank": 2,
            "chunk_id": "chunk_b",
            "document_filename": "test.pdf",
            "page_number": 2,
            "text": "线程是处理机调度的基本单位。",
            "score": 0.85,
            "retrieval_method": "bge"
        },
        {
            "rank": 3,
            "chunk_id": "chunk_c",
            "document_filename": "other.pdf",
            "page_number": 1,
            "text": "文件系统负责管理存储资源。",
            "score": 0.75,
            "retrieval_method": "bge"
        }
    ]


@pytest.mark.parametrize(
    "left,right,min_overlap,expected",
    [
        ("ABCDE12345", "12345FGHIJ", 5, 5),
        ("ABCDE12345", "12345FGHIJ", 6, 0),
        ("ABCDE", "FGHIJ", 3, 0),
        ("ABCDEFG", "DEFG", 4, 4)
    ]
)
def test_find_text_overlap(
    left,
    right,
    min_overlap,
    expected
):
    """测试文本首尾重叠长度计算。"""

    result = find_text_overlap(
        left,
        right,
        min_overlap=min_overlap
    )

    assert result == expected


def test_remove_exact_duplicate():
    """测试完全相同的文本被删除。"""

    text = "进程和线程的区别"

    result = remove_redundant_text(
        text,
        previous_texts=[text]
    )

    assert result == ""


def test_remove_contained_text():
    """测试已经包含在旧证据中的文本被删除。"""

    result = remove_redundant_text(
        "线程的区别",
        previous_texts=["进程和线程的区别"]
    )

    assert result == ""


def test_remove_prefix_overlap():
    """测试删除当前文本开头的重复内容。"""

    result = remove_redundant_text(
        text="12345FGHIJ",
        previous_texts=["ABCDE12345"],
        min_overlap=5
    )

    # 前五个字符已经出现在旧证据结尾
    assert result == "FGHIJ"


def test_remove_suffix_overlap():
    """测试删除当前文本结尾的重复内容。"""

    result = remove_redundant_text(
        text="ABCDE12345",
        previous_texts=["12345FGHIJ"],
        min_overlap=5
    )

    # 后五个字符已经出现在旧证据开头
    assert result == "ABCDE"


def test_keep_unrelated_text():
    """测试没有重复内容时保留完整正文。"""

    result = remove_redundant_text(
        text="线程负责执行任务",
        previous_texts=["进程管理系统资源"]
    )

    assert result == "线程负责执行任务"


def test_format_evidence():
    """测试证据编号、来源和正文格式。"""

    result = format_evidence(
        evidence_id="E1",
        document_filename="test.pdf",
        page_number=3,
        chunk_id="chunk_a",
        text="测试正文"
    )

    assert "[证据 E1]" in result
    assert "来源文档：test.pdf" in result
    assert "页码：第 3 页" in result
    assert "文本块：chunk_a" in result
    assert "测试正文" in result


def test_format_evidence_without_page():
    """测试没有页码时使用默认提示。"""

    result = format_evidence(
        evidence_id="E1",
        document_filename="test.txt",
        page_number=None,
        chunk_id="chunk_a",
        text="测试正文"
    )

    assert "页码：未提供" in result


def test_build_context_basic(sample_results):
    """测试完整上下文和结构化证据。"""

    result = build_context(
        sample_results,
        max_chars=2000,
        max_chunks=3
    )

    # 三条检索结果都应被采用
    assert len(result["evidences"]) == 3

    # 证据编号按照实际采用顺序生成
    assert [
        item["evidence_id"]
        for item in result["evidences"]
    ] == ["E1", "E2", "E3"]

    # 检查上下文顺序
    assert result["context"].startswith("[证据 E1]")
    assert "\n\n[证据 E2]" in result["context"]
    assert "\n\n[证据 E3]" in result["context"]

    # 实际字符数必须与文本长度一致
    assert result["used_chars"] == len(result["context"])

    # 没有发生字符截断
    assert result["truncated"] is False


def test_build_context_preserves_metadata(sample_results):
    """测试证据保留原始检索信息。"""

    result = build_context(sample_results)

    evidence = result["evidences"][0]

    assert evidence["chunk_id"] == "chunk_a"
    assert evidence["document_filename"] == "test.pdf"
    assert evidence["page_number"] == 1
    assert evidence["retrieval_rank"] == 1
    assert evidence["retrieval_method"] == "bge"
    assert evidence["score"] == pytest.approx(0.90)
    assert evidence["is_truncated"] is False


def test_build_context_empty():
    """测试空检索结果生成空上下文。"""

    result = build_context([])

    assert result["context"] == ""
    assert result["evidences"] == []
    assert result["used_chars"] == 0
    assert result["truncated"] is False


def test_build_context_max_chunks(sample_results):
    """测试最大证据数量限制。"""

    result = build_context(
        sample_results,
        max_chunks=2
    )

    assert len(result["evidences"]) == 2

    # 达到数量上限不代表发生字符截断
    assert result["truncated"] is False


def test_build_context_duplicate_id(sample_results):
    """测试相同 chunk_id 不会重复进入上下文。"""

    data = [
        sample_results[0],
        copy.deepcopy(sample_results[0])
    ]

    result = build_context(data)

    assert len(result["evidences"]) == 1
    assert result["evidences"][0]["evidence_id"] == "E1"


def test_build_context_duplicate_text(sample_results):
    """测试同一文档、同一页的重复正文被去除。"""

    duplicate = copy.deepcopy(sample_results[0])

    # ID 不同，但正文和来源相同
    duplicate["chunk_id"] = "chunk_duplicate"

    result = build_context([
        sample_results[0],
        duplicate
    ])

    assert len(result["evidences"]) == 1


def test_build_context_overlap():
    """测试相邻证据中的重叠内容被去除。"""

    results = [
        {
            "chunk_id": "chunk_a",
            "document_filename": "test.pdf",
            "page_number": 1,
            "text": "程序运行过程包括创建和调度"
        },
        {
            "chunk_id": "chunk_b",
            "document_filename": "test.pdf",
            "page_number": 1,
            "text": "创建和调度以及资源释放"
        }
    ]

    result = build_context(
        results,
        min_overlap=5
    )

    assert len(result["evidences"]) == 2

    # 第二条证据不再重复前一条的结尾
    assert result["evidences"][1]["text"] == "以及资源释放"


def test_build_context_different_documents(sample_results):
    """测试不同文档的相同正文不会被合并。"""

    another = copy.deepcopy(sample_results[0])

    another["chunk_id"] = "chunk_other"
    another["document_filename"] = "other.pdf"

    result = build_context([
        sample_results[0],
        another
    ])

    # 不同文档可能有相同正文，来源仍需保留
    assert len(result["evidences"]) == 2


def test_build_context_different_pages(sample_results):
    """测试不同页码的相同正文不会被合并。"""

    another = copy.deepcopy(sample_results[0])

    another["chunk_id"] = "chunk_other"
    another["page_number"] = 2

    result = build_context([
        sample_results[0],
        another
    ])

    assert len(result["evidences"]) == 2


def test_build_context_exact_char_limit(sample_results):
    """测试上下文长度刚好等于字符上限。"""

    first = sample_results[0]

    # 计算一条完整证据的字符数
    expected_context = format_evidence(
        evidence_id="E1",
        document_filename=first["document_filename"],
        page_number=first["page_number"],
        chunk_id=first["chunk_id"],
        text=first["text"]
    )

    result = build_context(
        [first],
        max_chars=len(expected_context)
    )

    assert result["context"] == expected_context
    assert result["used_chars"] == len(expected_context)
    assert result["truncated"] is False


def test_build_context_truncation(sample_results):
    """测试正文超过字符预算时正确截断。"""

    first = sample_results[0]

    full_context = format_evidence(
        "E1",
        first["document_filename"],
        first["page_number"],
        first["chunk_id"],
        first["text"]
    )

    # 将预算减少两个字符
    max_chars = len(full_context) - 2

    result = build_context(
        [first],
        max_chars=max_chars
    )

    assert result["used_chars"] == max_chars
    assert result["truncated"] is True

    # 只截断正文，不截断来源信息
    assert result["evidences"][0]["text"] == first["text"][:-2]
    assert result["evidences"][0]["is_truncated"] is True


def test_build_context_header_too_long(sample_results):
    """测试空间不足以容纳证据正文的情况。"""

    first = sample_results[0]

    # 计算只包含来源信息的字符数量
    header = format_evidence(
        "E1",
        first["document_filename"],
        first["page_number"],
        first["chunk_id"],
        ""
    )

    result = build_context(
        [first],
        max_chars=len(header)
    )

    # 没有正文空间时，不生成空证据
    assert result["context"] == ""
    assert result["evidences"] == []
    assert result["truncated"] is True


def test_build_context_multiple_chunk_budget(sample_results):
    """测试多条证据共用一个字符预算。"""

    first, second = sample_results[:2]

    # 第一条证据完整保留
    first_text = format_evidence(
        "E1",
        first["document_filename"],
        first["page_number"],
        first["chunk_id"],
        first["text"]
    )

    # 第二条只给三个正文字符的空间
    second_header = format_evidence(
        "E2",
        second["document_filename"],
        second["page_number"],
        second["chunk_id"],
        ""
    )

    max_chars = (
        len(first_text)
        + 2  # 证据之间的两个换行
        + len(second_header)
        + 3
    )

    result = build_context(
        [first, second],
        max_chars=max_chars
    )

    assert len(result["evidences"]) == 2
    assert result["used_chars"] == max_chars
    assert result["truncated"] is True

    # 第一条完整，第二条部分保留
    assert result["evidences"][0]["is_truncated"] is False
    assert result["evidences"][1]["text"] == second["text"][:3]
    assert result["evidences"][1]["is_truncated"] is True


def test_build_context_does_not_modify_input(sample_results):
    """测试上下文构建不会修改原始检索结果。"""

    original = copy.deepcopy(sample_results)

    build_context(
        sample_results,
        max_chars=150,
        max_chunks=2
    )

    assert sample_results == original


@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("chunk_id", ""),
        ("document_filename", None),
        ("page_number", 0),
        ("page_number", True),
        ("text", ""),
        ("text", None)
    ]
)
def test_build_context_invalid_fields(
    sample_results,
    field,
    invalid_value
):
    """测试缺失或无效的文本块字段。"""

    data = copy.deepcopy(sample_results)

    # 修改第一条证据的指定字段
    data[0][field] = invalid_value

    with pytest.raises(ValueError):
        build_context(data)


@pytest.mark.parametrize(
    "invalid_value",
    [None, "invalid", {"chunks": []}]
)
def test_build_context_invalid_results(invalid_value):
    """测试检索结果必须是列表。"""

    with pytest.raises(ValueError):
        build_context(invalid_value)


@pytest.mark.parametrize(
    "parameter,value",
    [
        ("max_chars", 0),
        ("max_chars", -1),
        ("max_chars", 1.5),
        ("max_chars", True),
        ("max_chunks", 0),
        ("max_chunks", -1),
        ("max_chunks", 1.5),
        ("max_chunks", True),
        ("min_overlap", 0),
        ("min_overlap", -1),
        ("min_overlap", 1.5),
        ("min_overlap", True)
    ]
)
def test_build_context_invalid_parameters(
    sample_results,
    parameter,
    value
):
    """测试字符数、证据数和重叠参数的合法性。"""

    # 只修改一个参数，其余使用默认值
    kwargs = {parameter: value}

    with pytest.raises(ValueError):
        build_context(sample_results, **kwargs)
