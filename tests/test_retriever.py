

# 统一检索接口测试：验证三种检索方式、资源复用和返回格式

import copy

import pytest

from src.retrieval import retriever as retriever_module
from src.retrieval.retriever import UnifiedRetriever


@pytest.fixture
def sample_chunks():
    """提供简单文本块，供所有测试复用。"""

    return {
        "chunks": [
            {
                "chunk_id": "chunk_a",
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "apple apple banana"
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


@pytest.fixture
def full_retriever(sample_chunks):
    """创建包含模拟 BGE 模型的完整检索器。"""

    # 模拟已经生成向量的文档数据
    embedded_result = {
        "chunks": copy.deepcopy(sample_chunks["chunks"])
    }

    # 使用普通对象代替真实 BGE 模型
    model = object()

    return UnifiedRetriever(
        chunk_result=sample_chunks,
        embedded_result=embedded_result,
        model=model
    )


def test_supported_methods():
    """测试统一接口支持三种检索方法。"""

    assert UnifiedRetriever.SUPPORTED_METHODS == (
        "bge",
        "bm25",
        "hybrid_rrf"
    )


def test_bm25_without_bge(sample_chunks):
    """测试没有 BGE 模型时，BM25 仍能独立工作。"""

    # 只提供文本块，不加载任何模型
    retriever = UnifiedRetriever(sample_chunks)

    results = retriever.search(
        query="apple",
        method="bm25",
        top_k=2
    )

    # apple 只出现在第一个文本块中
    assert len(results) == 1
    assert results[0]["chunk_id"] == "chunk_a"

    # 检查统一输出字段
    assert results[0]["retrieval_method"] == "bm25"
    assert results[0]["score_type"] == "bm25"
    assert results[0]["score"] > 0


def test_bm25_index_built_once(sample_chunks, monkeypatch):
    """测试多次查询不会重复构建 BM25 索引。"""

    original_build = retriever_module.build_bm25_index
    build_count = 0

    def tracked_build(*args, **kwargs):
        """记录索引构建次数。"""

        nonlocal build_count
        build_count += 1

        return original_build(*args, **kwargs)

    # 临时替换构建函数，记录调用次数
    monkeypatch.setattr(
        retriever_module,
        "build_bm25_index",
        tracked_build
    )

    retriever = UnifiedRetriever(sample_chunks)

    # 同一个检索器连续执行两次查询
    retriever.search("apple", method="bm25")
    retriever.search("banana", method="bm25")

    # 索引只应在初始化时构建一次
    assert build_count == 1


def test_model_requires_embeddings(sample_chunks):
    """测试提供模型时必须同时提供向量数据。"""

    with pytest.raises(ValueError):
        UnifiedRetriever(
            chunk_result=sample_chunks,
            model=object()
        )


@pytest.mark.parametrize("method", ["bge", "hybrid_rrf"])
def test_bge_model_required(sample_chunks, method):
    """测试 BGE 和 Hybrid 必须具备模型及向量数据。"""

    retriever = UnifiedRetriever(sample_chunks)

    with pytest.raises(ValueError):
        retriever.search(
            query="apple",
            method=method
        )


def test_embeddings_without_model(sample_chunks):
    """测试缺少模型时不能执行 BGE 检索。"""

    embedded_result = {
        "chunks": copy.deepcopy(sample_chunks["chunks"])
    }

    retriever = UnifiedRetriever(
        chunk_result=sample_chunks,
        embedded_result=embedded_result
    )

    with pytest.raises(ValueError):
        retriever.search(
            query="apple",
            method="bge"
        )


def test_incompatible_corpus(sample_chunks):
    """测试正文不一致时拒绝初始化完整检索器。"""

    embedded_result = {
        "chunks": copy.deepcopy(sample_chunks["chunks"])
    }

    # 修改向量数据对应的原始正文
    embedded_result["chunks"][0]["text"] = "different text"

    with pytest.raises(ValueError):
        UnifiedRetriever(
            chunk_result=sample_chunks,
            embedded_result=embedded_result,
            model=object()
        )


def test_bge_search_call(full_retriever, sample_chunks, monkeypatch):
    """测试 BGE 查询正确调用已有检索函数。"""

    calls = {}

    # 模拟 BGE 返回的原始结果
    raw_results = [
        {
            **sample_chunks["chunks"][0],
            "rank": 9,
            "similarity": 0.85
        }
    ]

    def fake_bge_search(**kwargs):
        """记录 BGE 调用参数并返回模拟结果。"""

        calls.update(kwargs)
        return raw_results

    # 不加载模型，也不执行真实向量计算
    monkeypatch.setattr(
        retriever_module,
        "bge_search_chunks",
        fake_bge_search
    )

    results = full_retriever.search(
        query="apple",
        method="bge",
        top_k=2
    )

    # 检查调用参数
    assert calls["query"] == "apple"
    assert calls["top_k"] == 2
    assert calls["model"] is full_retriever.model
    assert calls["embedded_result"] is full_retriever.embedded_result

    # 检查统一输出
    assert results[0]["rank"] == 1
    assert results[0]["score"] == pytest.approx(0.85)
    assert results[0]["score_type"] == "cosine_similarity"

    # 统一格式化不能修改原始结果
    assert raw_results[0]["rank"] == 9


def test_hybrid_search_call(
    full_retriever,
    sample_chunks,
    monkeypatch
):
    """测试 Hybrid 正确调用两种检索器并执行 RRF。"""

    chunks = sample_chunks["chunks"]
    calls = {}

    # BGE 排名：A、B
    dense_results = [
        {**chunks[0], "similarity": 0.90},
        {**chunks[1], "similarity": 0.80}
    ]

    # BM25 排名：B、A
    bm25_results = [
        {**chunks[1], "bm25_score": 8.0},
        {**chunks[0], "bm25_score": 7.0}
    ]

    def fake_bge_search(**kwargs):
        """模拟 BGE 检索。"""

        calls["bge"] = kwargs
        return dense_results

    def fake_bm25_search(**kwargs):
        """模拟 BM25 检索。"""

        calls["bm25"] = kwargs
        return bm25_results

    # 替换两个底层检索函数
    monkeypatch.setattr(
        retriever_module,
        "bge_search_chunks",
        fake_bge_search
    )

    monkeypatch.setattr(
        retriever_module,
        "bm25_search_chunks",
        fake_bm25_search
    )

    # 使用统一入口执行混合检索
    results = full_retriever.search(
        query="apple",
        method="hybrid_rrf",
        top_k=2,
        candidate_k=2,
        rrf_k=60
    )

    # 检查两个检索器都收到了相同查询
    assert calls["bge"]["query"] == "apple"
    assert calls["bm25"]["query"] == "apple"

    # 每种检索器返回两个候选
    assert calls["bge"]["top_k"] == 2
    assert calls["bm25"]["top_k"] == 2

    # A 和 B 的 RRF 分数相同
    # 按既有规则，BGE 排名更高的 A 优先
    assert [item["chunk_id"] for item in results] == [
        "chunk_a",
        "chunk_b"
    ]

    # 验证 RRF 公式
    expected_score = 1 / 61 + 1 / 62

    assert results[0]["score"] == pytest.approx(
        expected_score
    )

    # 验证两个检索器的原始排名
    assert results[0]["dense_rank"] == 1
    assert results[0]["bm25_rank"] == 2

    assert results[0]["score_type"] == "rrf"


@pytest.mark.parametrize(
    "method,score_field,score_type",
    [
        ("bge", "similarity", "cosine_similarity"),
        ("bm25", "bm25_score", "bm25"),
        ("hybrid_rrf", "rrf_score", "rrf")
    ]
)
def test_unified_result_format(
    method,
    score_field,
    score_type
):
    """测试三种检索结果具有一致的基础字段。"""

    # 模拟不同算法返回的原始分数
    raw_results = [
        {
            "chunk_id": "chunk_a",
            "rank": 5,
            "text": "测试正文",
            score_field: 0.75
        }
    ]

    results = UnifiedRetriever._format_results(
        raw_results,
        method
    )

    result = results[0]

    # 统一排名、分数和方法名称
    assert result["rank"] == 1
    assert result["score"] == pytest.approx(0.75)
    assert result["score_type"] == score_type
    assert result["retrieval_method"] == method

    # 保留文本块信息和原始分数
    assert result["chunk_id"] == "chunk_a"
    assert result["text"] == "测试正文"
    assert result[score_field] == 0.75

    # 不修改调用者传入的数据
    assert raw_results[0]["rank"] == 5


def test_missing_score_field():
    """测试原始结果缺少分数字段时触发异常。"""

    with pytest.raises(ValueError):
        UnifiedRetriever._format_results(
            [{"chunk_id": "chunk_a"}],
            method="bge"
        )


@pytest.mark.parametrize("query", ["", "   ", None])
def test_invalid_query(sample_chunks, query):
    """测试空查询和非法查询类型。"""

    retriever = UnifiedRetriever(sample_chunks)

    with pytest.raises(ValueError):
        retriever.search(
            query=query,
            method="bm25"
        )


@pytest.mark.parametrize("top_k", [0, -1, 1.5, True])
def test_invalid_top_k(sample_chunks, top_k):
    """测试非法 Top-K 参数。"""

    retriever = UnifiedRetriever(sample_chunks)

    with pytest.raises(ValueError):
        retriever.search(
            query="apple",
            method="bm25",
            top_k=top_k
        )


def test_invalid_method(sample_chunks):
    """测试不支持的检索方法。"""

    retriever = UnifiedRetriever(sample_chunks)

    with pytest.raises(ValueError):
        retriever.search(
            query="apple",
            method="unknown"
        )


@pytest.mark.parametrize(
    "candidate_k",
    [0, 1, 1.5, True]
)
def test_invalid_candidate_k(full_retriever, candidate_k):
    """测试 Hybrid 的候选数量必须符合要求。"""

    with pytest.raises(ValueError):
        full_retriever.search(
            query="apple",
            method="hybrid_rrf",
            top_k=2,
            candidate_k=candidate_k
        )


@pytest.mark.parametrize(
    "rrf_k",
    [0, -1, 1.5, True]
)
def test_invalid_rrf_k(full_retriever, rrf_k):
    """测试非法 RRF 平滑参数。"""

    with pytest.raises(ValueError):
        full_retriever.search(
            query="apple",
            method="hybrid_rrf",
            top_k=2,
            candidate_k=2,
            rrf_k=rrf_k
        )
