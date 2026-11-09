
# 混合检索模块测试：验证语料一致性、RRF 排名融合和检索调用

import copy

import pytest

from src.retrieval import hybrid


@pytest.fixture
def sample_corpus():
    """提供 BGE 和 BM25 使用的相同文本块。"""

    chunks = [
        {
            "chunk_id": "chunk_a",
            "document_filename": "test.pdf",
            "page_number": 1,
            "text": "进程是资源分配的基本单位"
        },
        {
            "chunk_id": "chunk_b",
            "document_filename": "test.pdf",
            "page_number": 2,
            "text": "线程是处理机调度的基本单位"
        },
        {
            "chunk_id": "chunk_c",
            "document_filename": "test.pdf",
            "page_number": 3,
            "text": "进程和线程具有不同的资源管理方式"
        },
        {
            "chunk_id": "chunk_d",
            "document_filename": "test.pdf",
            "page_number": 4,
            "text": "操作系统提供统一的资源管理接口"
        }
    ]

    # 两份数据独立复制，避免测试相互影响
    embedded_result = {
        "chunks": copy.deepcopy(chunks)
    }

    bm25_index = {
        "chunks": copy.deepcopy(chunks)
    }

    return embedded_result, bm25_index


@pytest.fixture
def sample_rankings(sample_corpus):
    """提供两种检索器的模拟排名。"""

    embedded_result, _ = sample_corpus

    chunks = {
        item["chunk_id"]: item
        for item in embedded_result["chunks"]
    }

    # BGE 排名：A、B、C
    dense_results = [
        {
            **chunks["chunk_a"],
            "rank": 1,
            "similarity": 0.90
        },
        {
            **chunks["chunk_b"],
            "rank": 2,
            "similarity": 0.80
        },
        {
            **chunks["chunk_c"],
            "rank": 3,
            "similarity": 0.70
        }
    ]

    # BM25 排名：B、A、D
    bm25_results = [
        {
            **chunks["chunk_b"],
            "rank": 1,
            "bm25_score": 8.0
        },
        {
            **chunks["chunk_a"],
            "rank": 2,
            "bm25_score": 6.0
        },
        {
            **chunks["chunk_d"],
            "rank": 3,
            "bm25_score": 4.0
        }
    ]

    return dense_results, bm25_results


def test_validate_corpus_success(sample_corpus):
    """测试相同文本块可以用于混合检索。"""

    embedded_result, bm25_index = sample_corpus

    # 成功时没有返回值，也不会抛出异常
    result = hybrid.validate_corpus_compatibility(
        embedded_result,
        bm25_index
    )

    assert result is None


def test_validate_corpus_different_order(sample_corpus):
    """测试文本块顺序不同，但内容相同时仍然兼容。"""

    embedded_result, bm25_index = sample_corpus

    # 交换 BM25 中的文本块顺序
    bm25_index["chunks"].reverse()

    # 兼容性依据 ID 和正文，不要求顺序相同
    hybrid.validate_corpus_compatibility(
        embedded_result,
        bm25_index
    )


def test_validate_corpus_missing_chunk(sample_corpus):
    """测试两个检索器的文本块数量不一致。"""

    embedded_result, bm25_index = sample_corpus

    # 删除 BM25 中的一个文本块
    bm25_index["chunks"].pop()

    with pytest.raises(ValueError):
        hybrid.validate_corpus_compatibility(
            embedded_result,
            bm25_index
        )


def test_validate_corpus_different_text(sample_corpus):
    """测试相同 ID 对应不同正文时触发异常。"""

    embedded_result, bm25_index = sample_corpus

    # 修改 BM25 中的正文
    bm25_index["chunks"][0]["text"] = "不同的文本内容"

    with pytest.raises(ValueError):
        hybrid.validate_corpus_compatibility(
            embedded_result,
            bm25_index
        )


def test_validate_corpus_duplicate_id(sample_corpus):
    """测试重复文本块 ID 会触发异常。"""

    embedded_result, bm25_index = sample_corpus

    # 制造重复 ID
    bm25_index["chunks"][1]["chunk_id"] = "chunk_a"

    with pytest.raises(ValueError):
        hybrid.validate_corpus_compatibility(
            embedded_result,
            bm25_index
        )


def test_rrf_score_formula(sample_rankings):
    """测试 RRF 分数符合倒数排名融合公式。"""

    dense_results, bm25_results = sample_rankings

    results = hybrid.reciprocal_rank_fusion(
        dense_results,
        bm25_results,
        top_k=4,
        rrf_k=60
    )

    result_map = {
        item["chunk_id"]: item
        for item in results
    }

    # A 在 BGE 排第 1，在 BM25 排第 2
    expected_a = 1 / 61 + 1 / 62

    # B 在 BGE 排第 2，在 BM25 排第 1
    expected_b = 1 / 62 + 1 / 61

    # C 只出现在 BGE 的第 3 名
    expected_c = 1 / 63

    # D 只出现在 BM25 的第 3 名
    expected_d = 1 / 63

    assert result_map["chunk_a"]["rrf_score"] == pytest.approx(
        expected_a
    )

    assert result_map["chunk_b"]["rrf_score"] == pytest.approx(
        expected_b
    )

    assert result_map["chunk_c"]["rrf_score"] == pytest.approx(
        expected_c
    )

    assert result_map["chunk_d"]["rrf_score"] == pytest.approx(
        expected_d
    )


def test_rrf_ranking_tie_break(sample_rankings):
    """测试 RRF 分数相同时优先使用 BGE 排名。"""

    dense_results, bm25_results = sample_rankings

    results = hybrid.reciprocal_rank_fusion(
        dense_results,
        bm25_results,
        top_k=4
    )

    # A 和 B 的 RRF 分数相同
    # A 的 BGE 排名更高，因此排在前面
    assert [item["chunk_id"] for item in results] == [
        "chunk_a",
        "chunk_b",
        "chunk_c",
        "chunk_d"
    ]

    assert results[0]["rrf_score"] == pytest.approx(
        results[1]["rrf_score"]
    )


def test_rrf_preserves_source_scores(sample_rankings):
    """测试融合结果保留两个检索器的排名和分数。"""

    dense_results, bm25_results = sample_rankings

    results = hybrid.reciprocal_rank_fusion(
        dense_results,
        bm25_results,
        top_k=2
    )

    first = results[0]

    assert first["chunk_id"] == "chunk_a"
    assert first["dense_rank"] == 1
    assert first["bm25_rank"] == 2

    assert first["dense_similarity"] == pytest.approx(0.90)
    assert first["bm25_score"] == pytest.approx(6.0)

    # 统一保留融合分数
    assert first["score"] == first["rrf_score"]
    assert first["retrieval_method"] == "hybrid_rrf"


def test_rrf_only_dense_results(sample_rankings):
    """测试 BM25 没有候选时仍能返回 BGE 结果。"""

    dense_results, _ = sample_rankings

    results = hybrid.reciprocal_rank_fusion(
        dense_results,
        [],
        top_k=2
    )

    assert len(results) == 2

    assert results[0]["chunk_id"] == "chunk_a"
    assert results[0]["dense_rank"] == 1

    # 不在 BM25 中出现，排名和分数为 None
    assert results[0]["bm25_rank"] is None
    assert results[0]["bm25_score"] is None


def test_rrf_only_bm25_results(sample_rankings):
    """测试 BGE 没有候选时仍能返回 BM25 结果。"""

    _, bm25_results = sample_rankings

    results = hybrid.reciprocal_rank_fusion(
        [],
        bm25_results,
        top_k=2
    )

    assert len(results) == 2

    assert results[0]["chunk_id"] == "chunk_b"
    assert results[0]["bm25_rank"] == 1

    assert results[0]["dense_rank"] is None
    assert results[0]["dense_similarity"] is None


def test_rrf_empty_results():
    """测试两个检索器都没有候选时返回空列表。"""

    results = hybrid.reciprocal_rank_fusion(
        [],
        [],
        top_k=5
    )

    assert results == []


def test_rrf_duplicate_chunk_id(sample_rankings):
    """测试同一检索器重复返回文本块时触发异常。"""

    dense_results, bm25_results = sample_rankings

    # 将 A 追加到 BGE 结果中，制造重复 ID
    dense_results.append(copy.deepcopy(dense_results[0]))

    with pytest.raises(ValueError):
        hybrid.reciprocal_rank_fusion(
            dense_results,
            bm25_results
        )


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, True]
)
def test_rrf_invalid_top_k(top_k):
    """测试非法 Top-K 参数。"""

    with pytest.raises(ValueError):
        hybrid.reciprocal_rank_fusion(
            [],
            [],
            top_k=top_k
        )


@pytest.mark.parametrize(
    "rrf_k",
    [0, -1, 1.5, True]
)
def test_rrf_invalid_rrf_k(rrf_k):
    """测试非法 RRF 平滑参数。"""

    with pytest.raises(ValueError):
        hybrid.reciprocal_rank_fusion(
            [],
            [],
            rrf_k=rrf_k
        )


def test_hybrid_search_calls_both_retrievers(
    sample_corpus,
    sample_rankings,
    monkeypatch
):
    """测试混合检索正确调用 BGE、BM25 和 RRF。"""

    embedded_result, bm25_index = sample_corpus
    dense_results, bm25_results = sample_rankings

    # 记录两个检索器实际接收的参数
    calls = {}

    # 模拟 BGE 检索，避免加载真实模型
    def fake_dense_search_chunks(
        query,
        embedded_result,
        model,
        top_k
    ):
        calls["dense"] = {
            "query": query,
            "top_k": top_k,
            "model": model
        }

        return dense_results[:top_k]

    # 模拟 BM25 检索，避免重复计算索引
    def fake_bm25_search_chunks(
        query,
        bm25_index,
        top_k
    ):
        calls["bm25"] = {
            "query": query,
            "top_k": top_k
        }

        return bm25_results[:top_k]

    # 替换 hybrid 模块中的检索函数
    monkeypatch.setattr(
        hybrid,
        "dense_search_chunks",
        fake_dense_search_chunks
    )

    monkeypatch.setattr(
        hybrid,
        "bm25_search_chunks",
        fake_bm25_search_chunks
    )

    # 模型对象由测试提供，无需真实 Embedding 模型
    model = object()

    results = hybrid.search_chunks(
        query="进程和线程",
        embedded_result=embedded_result,
        bm25_index=bm25_index,
        model=model,
        top_k=2,
        candidate_k=3,
        rrf_k=60
    )

    # 两个检索器都应被调用
    assert "dense" in calls
    assert "bm25" in calls

    # 查询内容保持一致
    assert calls["dense"]["query"] == "进程和线程"
    assert calls["bm25"]["query"] == "进程和线程"

    # candidate_k 决定两个检索器各自返回的候选数量
    assert calls["dense"]["top_k"] == 3
    assert calls["bm25"]["top_k"] == 3

    # BGE 使用传入的模型
    assert calls["dense"]["model"] is model

    # 最终结果数量由 top_k 决定
    assert len(results) == 2

    # 检查 RRF 排序结果
    assert [item["chunk_id"] for item in results] == [
        "chunk_a",
        "chunk_b"
    ]


def test_hybrid_search_mismatched_corpus(
    sample_corpus
):
    """测试语料不一致时阻止混合检索。"""

    embedded_result, bm25_index = sample_corpus

    # 两个检索器的正文不一致
    bm25_index["chunks"][0]["text"] = "已修改的文本"

    with pytest.raises(ValueError):
        hybrid.search_chunks(
            query="测试查询",
            embedded_result=embedded_result,
            bm25_index=bm25_index,
            model=object()
        )


@pytest.mark.parametrize(
    "invalid_k",
    [0, -1, True]
)
def test_hybrid_invalid_candidate_k(
    sample_corpus,
    invalid_k
):
    """测试非法候选数量会触发异常。"""

    embedded_result, bm25_index = sample_corpus

    with pytest.raises(ValueError):
        hybrid.search_chunks(
            query="测试查询",
            embedded_result=embedded_result,
            bm25_index=bm25_index,
            model=object(),
            top_k=2,
            candidate_k=invalid_k
        )


def test_hybrid_candidate_k_less_than_top_k(
    sample_corpus
):
    """测试候选数量不能小于最终返回数量。"""

    embedded_result, bm25_index = sample_corpus

    with pytest.raises(ValueError):
        hybrid.search_chunks(
            query="测试查询",
            embedded_result=embedded_result,
            bm25_index=bm25_index,
            model=object(),
            top_k=5,
            candidate_k=3
        )


def test_hybrid_empty_query(sample_corpus):
    """测试空查询会触发异常。"""

    embedded_result, bm25_index = sample_corpus

    with pytest.raises(ValueError):
        hybrid.search_chunks(
            query="",
            embedded_result=embedded_result,
            bm25_index=bm25_index,
            model=object()
        )
