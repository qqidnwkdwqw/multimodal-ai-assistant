
# BM25 模块测试：验证中文分词、索引统计、评分公式和检索排序

import copy
import math

import pytest

from src.retrieval.bm25 import (
    tokenize_text,
    build_bm25_index,
    search_chunks
)


@pytest.fixture
def sample_chunks():
    """提供三个文本块，用于测试 BM25 索引和检索。"""

    return {
        "chunks": [
            {
                "chunk_id": "chunk_a",
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "apple banana apple"
            },
            {
                "chunk_id": "chunk_b",
                "document_filename": "test.pdf",
                "page_number": 2,
                "text": "banana orange"
            },
            {
                "chunk_id": "chunk_c",
                "document_filename": "test.pdf",
                "page_number": 3,
                "text": "orange pear"
            }
        ]
    }


def test_tokenize_chinese():
    """测试中文分词及标点过滤。"""

    tokens = tokenize_text("进程和线程有什么区别？")

    assert "进程" in tokens
    assert "线程" in tokens
    assert "？" not in tokens


def test_tokenize_english():
    """测试英文大小写统一和标点过滤。"""

    tokens = tokenize_text("Apple, BANANA!")

    assert tokens == ["apple", "banana"]


def test_tokenize_empty_text():
    """测试空字符串返回空列表。"""

    assert tokenize_text("") == []
    assert tokenize_text("   ") == []


def test_tokenize_invalid_input():
    """测试分词函数拒绝非字符串输入。"""

    with pytest.raises(ValueError):
        tokenize_text(123)


def test_build_index_statistics(sample_chunks):
    """测试索引中的文档数量、长度和词语统计。"""

    index = build_bm25_index(sample_chunks)

    # 三个 Chunk 分别作为三个文档
    assert index["document_count"] == 3

    # 文档长度按照分词后的词语数量统计
    assert index["document_lengths"] == [3, 2, 2]

    assert index["average_document_length"] == pytest.approx(7 / 3)

    # apple 在第一个文档出现两次，但 DF 只计一次
    assert index["document_frequencies"]["apple"] == 1

    # banana 出现在两个不同文档中
    assert index["document_frequencies"]["banana"] == 2

    # 出现文档越少，通常 IDF 越大
    assert index["idf"]["apple"] > index["idf"]["banana"]


def test_build_index_default_parameters(sample_chunks):
    """测试索引使用正确的默认 BM25 参数。"""

    index = build_bm25_index(sample_chunks)

    assert index["k1"] == pytest.approx(1.5)
    assert index["b"] == pytest.approx(0.75)
    assert index["tokenizer"] == "jieba"


@pytest.mark.parametrize(
    "k1,b",
    [
        (0, 0.75),
        (-1, 0.75),
        (float("nan"), 0.75),
        (True, 0.75),
        (1.5, -0.1),
        (1.5, 1.1),
        (1.5, float("inf"))
    ]
)
def test_build_index_invalid_parameters(sample_chunks, k1, b):
    """测试非法 BM25 参数会触发异常。"""

    with pytest.raises(ValueError):
        build_bm25_index(sample_chunks, k1=k1, b=b)


def test_build_index_duplicate_ids(sample_chunks):
    """测试重复文本块 ID 会触发异常。"""

    data = copy.deepcopy(sample_chunks)

    # 将第二个文本块的 ID 改成第一个的 ID
    data["chunks"][1]["chunk_id"] = "chunk_a"

    with pytest.raises(ValueError):
        build_bm25_index(data)


def test_build_index_invalid_text(sample_chunks):
    """测试文本块缺少有效正文时触发异常。"""

    data = copy.deepcopy(sample_chunks)

    data["chunks"][0]["text"] = ""

    with pytest.raises(ValueError):
        build_bm25_index(data)


def test_build_index_empty_chunks():
    """测试空文档集合不能构建索引。"""

    with pytest.raises(ValueError):
        build_bm25_index({"chunks": []})


def test_bm25_score_formula():
    """测试 BM25 实际分数是否符合公式。"""

    # 单文档测试，便于手动计算理论分数
    data = {
        "chunks": [
            {
                "chunk_id": "chunk_a",
                "text": "apple apple",
                "page_number": 1
            }
        ]
    }

    index = build_bm25_index(data, k1=1.5, b=0.75)

    results = search_chunks("apple", index, top_k=1)

    # 只有一个文档，因此 N=1、df=1
    idf = math.log(1 + 0.5 / 1.5)

    # 当前文档长度等于平均长度，归一化系数为 1
    # apple 出现两次，因此 tf=2
    expected_score = idf * (
        2 * (1.5 + 1) / (2 + 1.5)
    )

    assert len(results) == 1

    assert results[0]["bm25_score"] == pytest.approx(
        expected_score
    )


def test_search_ranking(sample_chunks):
    """测试包含更多查询词的文档是否优先返回。"""

    index = build_bm25_index(sample_chunks)

    results = search_chunks(
        "apple banana",
        index,
        top_k=3
    )

    # chunk_a 同时包含 apple 和 banana
    assert results[0]["chunk_id"] == "chunk_a"

    # chunk_b 只包含 banana
    assert results[1]["chunk_id"] == "chunk_b"

    # chunk_c 不含任何查询词，不应被返回
    assert len(results) == 2

    assert results[0]["bm25_score"] > results[1]["bm25_score"]


def test_search_top_k(sample_chunks):
    """测试 Top-K 正确限制返回数量。"""

    index = build_bm25_index(sample_chunks)

    results = search_chunks(
        "banana orange",
        index,
        top_k=1
    )

    assert len(results) == 1
    assert results[0]["rank"] == 1


def test_search_no_match(sample_chunks):
    """测试没有词语匹配时返回空列表。"""

    index = build_bm25_index(sample_chunks)

    results = search_chunks(
        "不存在于文档中的检索词",
        index
    )

    assert results == []


def test_search_result_fields(sample_chunks):
    """测试检索结果保留文本块来源信息。"""

    index = build_bm25_index(sample_chunks)

    result = search_chunks(
        "apple",
        index,
        top_k=1
    )[0]

    assert result["rank"] == 1
    assert result["chunk_id"] == "chunk_a"
    assert result["document_filename"] == "test.pdf"
    assert result["page_number"] == 1
    assert result["text"] == "apple banana apple"

    # BM25 分数应为正数
    assert result["bm25_score"] > 0
    assert result["score"] == result["bm25_score"]

    assert result["retrieval_method"] == "bm25"


def test_search_stable_ranking():
    """测试分数相同时保留原来的文本块顺序。"""

    data = {
        "chunks": [
            {
                "chunk_id": "chunk_a",
                "text": "apple"
            },
            {
                "chunk_id": "chunk_b",
                "text": "apple"
            }
        ]
    }

    index = build_bm25_index(data)

    results = search_chunks("apple", index)

    assert [item["chunk_id"] for item in results] == [
        "chunk_a",
        "chunk_b"
    ]


@pytest.mark.parametrize(
    "invalid_k",
    [0, -1, 1.5, True]
)
def test_search_invalid_top_k(sample_chunks, invalid_k):
    """测试非法 Top-K 参数会触发异常。"""

    index = build_bm25_index(sample_chunks)

    with pytest.raises(ValueError):
        search_chunks("apple", index, top_k=invalid_k)


def test_search_empty_query(sample_chunks):
    """测试空查询内容会触发异常。"""

    index = build_bm25_index(sample_chunks)

    with pytest.raises(ValueError):
        search_chunks("", index)
