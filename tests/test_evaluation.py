
# 检索评估模块测试：验证 Recall@K、MRR 和 nDCG@K

import pytest

from src.retrieval.evaluation import (
    recall_at_k,
    reciprocal_rank,
    ndcg_at_k,
    evaluate_query,
    evaluate_dataset
)


@pytest.fixture
def relevant_chunks():
    """提供一组测试用的相关性标注。"""
    return {
        "chunk_a": 2,
        "chunk_b": 1,
        "chunk_c": 2
    }


def test_recall_at_k(relevant_chunks):
    retrieved = ["chunk_a", "chunk_x", "chunk_b"]

    result = recall_at_k(retrieved, relevant_chunks, 3)

    assert result == pytest.approx(2 / 3)


def test_recall_at_k_perfect(relevant_chunks):
    retrieved = ["chunk_a", "chunk_b", "chunk_c"]

    result = recall_at_k(retrieved, relevant_chunks, 3)

    assert result == pytest.approx(1.0)


def test_reciprocal_rank(relevant_chunks):
    retrieved = ["chunk_x", "chunk_b", "chunk_a"]

    result = reciprocal_rank(retrieved, relevant_chunks)

    assert result == pytest.approx(1 / 2)


def test_reciprocal_rank_no_relevant(relevant_chunks):
    retrieved = ["chunk_x", "chunk_y"]

    result = reciprocal_rank(retrieved, relevant_chunks)

    assert result == 0.0


def test_ndcg_perfect_order(relevant_chunks):
    retrieved = ["chunk_a", "chunk_c", "chunk_b"]

    result = ndcg_at_k(retrieved, relevant_chunks, 3)

    assert result == pytest.approx(1.0)


def test_ndcg_reversed_order(relevant_chunks):
    retrieved = ["chunk_b", "chunk_a", "chunk_c"]

    result = ndcg_at_k(retrieved, relevant_chunks, 3)

    assert 0 < result < 1


def test_evaluate_query(relevant_chunks):
    retrieved = ["chunk_a", "chunk_x", "chunk_b"]

    result = evaluate_query(
        retrieved,
        relevant_chunks,
        k=3
    )

    assert result["recall@3"] == pytest.approx(2 / 3)
    assert result["mrr"] == pytest.approx(1.0)
    assert 0 <= result["ndcg@3"] <= 1


def test_evaluate_dataset():
    queries = [
        {
            "query_id": "q1",
            "query": "测试问题",
            "relevant_chunks": {
                "chunk_a": 2,
                "chunk_b": 1
            }
        },
        {
            "query_id": "q2",
            "query": "另一个测试问题",
            "relevant_chunks": {
                "chunk_c": 2
            }
        }
    ]

    retrieval_results = {
        "q1": ["chunk_a", "chunk_x"],
        "q2": ["chunk_c", "chunk_y"]
    }

    result = evaluate_dataset(
        retrieval_results,
        queries,
        k=2
    )

    assert result["query_count"] == 2
    assert result["average_metrics"]["recall@2"] == pytest.approx(0.75)
    assert result["average_metrics"]["mrr"] == pytest.approx(1.0)


def test_invalid_k(relevant_chunks):
    with pytest.raises(ValueError):
        recall_at_k(["chunk_a"], relevant_chunks, 0)

    with pytest.raises(ValueError):
        ndcg_at_k(["chunk_a"], relevant_chunks, -1)


def test_empty_relevant_chunks():
    with pytest.raises(ValueError):
        recall_at_k(["chunk_a"], {}, 3)


def test_missing_query_result():
    queries = [
        {
            "query_id": "q1",
            "query": "测试问题",
            "relevant_chunks": {"chunk_a": 2}
        }
    ]

    with pytest.raises(ValueError):
        evaluate_dataset({}, queries)
