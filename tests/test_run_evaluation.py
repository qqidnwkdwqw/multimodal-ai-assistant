
# 检索评估运行入口测试：验证分级标注、分类统计和报告生成

import copy
import json

import pytest

from src.retrieval import run_evaluation as evaluation_runner


@pytest.fixture
def sample_data():
    """提供测试使用的向量数据和三级相关性评估集。"""

    embedded_result = {
        "document": {
            "filename": "test.pdf"
        },
        "embedding_info": {
            "model_name": "test-model",
            "device": "cpu",
            "embedding_dimension": 3
        },
        "chunk_count": 3,
        "chunks": [
            {
                "chunk_id": "chunk_a",
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "高度相关的文本内容",
                "embedding": [1.0, 0.0, 0.0]
            },
            {
                "chunk_id": "chunk_b",
                "document_filename": "test.pdf",
                "page_number": 2,
                "text": "部分相关的文本内容",
                "embedding": [0.0, 1.0, 0.0]
            },
            {
                "chunk_id": "chunk_c",
                "document_filename": "test.pdf",
                "page_number": 3,
                "text": "不相关的文本内容",
                "embedding": [0.0, 0.0, 1.0]
            }
        ]
    }

    evaluation_data = {
        "dataset_name": "test_dataset",
        "dataset_version": "1.1",
        "source_document": "test.pdf",
        "categories": {
            "concept": "概念定义类",
            "principle": "原理解释类"
        },
        "queries": [
            {
                "query_id": "Q001",
                "category": "concept",
                "query": "测试问题一",
                "relevance_judgments": {
                    "chunk_a": 2,
                    "chunk_b": 1
                }
            },
            {
                "query_id": "Q002",
                "category": "principle",
                "query": "测试问题二",
                "relevance_judgments": {
                    "chunk_b": 2
                }
            }
        ]
    }

    return embedded_result, evaluation_data


def test_load_json_success(tmp_path, sample_data):
    """测试正确读取 JSON 文件。"""

    file_path = tmp_path / "test.json"

    file_path.write_text(
        json.dumps(sample_data[0]),
        encoding="utf-8"
    )

    result = evaluation_runner.load_json(file_path)

    assert result["chunk_count"] == 3


def test_load_json_missing_file(tmp_path):
    """测试文件不存在时触发异常。"""

    file_path = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        evaluation_runner.load_json(file_path)


def test_load_json_rejects_non_dict(tmp_path):
    """测试 JSON 顶层不是字典时触发异常。"""

    file_path = tmp_path / "invalid.json"

    file_path.write_text(
        json.dumps([1, 2, 3]),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        evaluation_runner.load_json(file_path)


def test_validate_evaluation_data_success(sample_data):
    """测试合法的向量数据和分级评估集。"""

    embedded_result, evaluation_data = sample_data

    result = evaluation_runner.validate_evaluation_data(
        embedded_result,
        evaluation_data
    )

    assert result == {
        "chunk_a",
        "chunk_b",
        "chunk_c"
    }


@pytest.mark.parametrize(
    "invalid_grade",
    [
        0,
        3,
        True,
        1.5
    ]
)
def test_validate_rejects_invalid_relevance_grade(
    sample_data,
    invalid_grade
):
    """测试非法相关性等级是否被拒绝。"""

    embedded_result, evaluation_data = copy.deepcopy(sample_data)

    evaluation_data["queries"][0]["relevance_judgments"]["chunk_a"] = (
        invalid_grade
    )

    with pytest.raises(ValueError):
        evaluation_runner.validate_evaluation_data(
            embedded_result,
            evaluation_data
        )


def test_validate_rejects_missing_chunk(sample_data):
    """测试评估集引用不存在的文本块时触发异常。"""

    embedded_result, evaluation_data = copy.deepcopy(sample_data)

    evaluation_data["queries"][0]["relevance_judgments"][
        "missing_chunk"
    ] = 2

    with pytest.raises(ValueError):
        evaluation_runner.validate_evaluation_data(
            embedded_result,
            evaluation_data
        )


def test_adapt_evaluation_queries_preserves_grades(sample_data):
    """测试数据适配时是否保留原始相关性等级。"""

    _, evaluation_data = sample_data

    result = evaluation_runner.adapt_evaluation_queries(
        evaluation_data["queries"]
    )

    assert result[0]["relevant_chunks"] == {
        "chunk_a": 2,
        "chunk_b": 1
    }

    assert result[1]["relevant_chunks"] == {
        "chunk_b": 2
    }


def test_calculate_category_metrics():
    """测试不同问题类别的指标是否独立计算。"""

    query_results = [
        {
            "query_id": "Q001",
            "category": "concept",
            "recall@2": 0.5,
            "mrr": 1.0,
            "ndcg@2": 0.8
        },
        {
            "query_id": "Q002",
            "category": "concept",
            "recall@2": 1.0,
            "mrr": 0.5,
            "ndcg@2": 0.9
        },
        {
            "query_id": "Q003",
            "category": "principle",
            "recall@2": 1.0,
            "mrr": 1.0,
            "ndcg@2": 1.0
        }
    ]

    categories = {
        "concept": "概念定义类",
        "principle": "原理解释类"
    }

    result = evaluation_runner.calculate_category_metrics(
        query_results,
        categories,
        k=2
    )

    assert result["concept"]["query_count"] == 2

    assert result["concept"]["average_metrics"]["recall@2"] == pytest.approx(
        0.75
    )

    assert result["concept"]["average_metrics"]["mrr"] == pytest.approx(
        0.75
    )

    assert result["principle"]["query_count"] == 1

    assert result["principle"]["average_metrics"]["ndcg@2"] == pytest.approx(
        1.0
    )


def test_build_query_details(sample_data):
    """测试检索详情是否正确记录相关等级和漏检信息。"""

    _, evaluation_data = sample_data

    queries = evaluation_runner.adapt_evaluation_queries(
        evaluation_data["queries"]
    )

    retrieval_details = {
        "Q001": [
            {
                "rank": 1,
                "chunk_id": "chunk_a",
                "page_number": 1,
                "similarity": 0.9,
                "text": "高度相关的文本内容"
            },
            {
                "rank": 2,
                "chunk_id": "chunk_c",
                "page_number": 3,
                "similarity": 0.8,
                "text": "不相关的文本内容"
            }
        ],
        "Q002": [
            {
                "rank": 1,
                "chunk_id": "chunk_b",
                "page_number": 2,
                "similarity": 0.95,
                "text": "部分相关的文本内容"
            }
        ]
    }

    metric_results = [
        {
            "query_id": "Q001",
            "query": "测试问题一",
            "recall@2": 0.5,
            "mrr": 1.0,
            "ndcg@2": 0.8
        },
        {
            "query_id": "Q002",
            "query": "测试问题二",
            "recall@2": 1.0,
            "mrr": 1.0,
            "ndcg@2": 1.0
        }
    ]

    result = evaluation_runner.build_query_details(
        queries,
        retrieval_details,
        metric_results,
        k=2
    )

    first_query = result[0]

    assert first_query["retrieved_results"][0]["relevance_grade"] == 2

    assert first_query["retrieved_results"][1]["relevance_grade"] == 0

    assert first_query["missed_partial_relevance_chunk_ids"] == [
        "chunk_b"
    ]

    assert first_query["missed_high_relevance_chunk_ids"] == []

    assert first_query["is_complete_miss"] is False


def test_analyze_failures():
    """测试完全未命中和不同等级漏检的统计。"""

    query_details = [
        {
            "query_id": "Q001",
            "is_complete_miss": False,
            "missed_relevant_chunks": [
                {"chunk_id": "chunk_a", "relevance_grade": 2},
                {"chunk_id": "chunk_b", "relevance_grade": 1}
            ],
            "missed_high_relevance_chunk_ids": ["chunk_a"],
            "missed_partial_relevance_chunk_ids": ["chunk_b"]
        },
        {
            "query_id": "Q002",
            "is_complete_miss": True,
            "missed_relevant_chunks": [
                {"chunk_id": "chunk_c", "relevance_grade": 2}
            ],
            "missed_high_relevance_chunk_ids": ["chunk_c"],
            "missed_partial_relevance_chunk_ids": []
        }
    ]

    result = evaluation_runner.analyze_failures(query_details)

    assert result["query_count"] == 2
    assert result["complete_miss_query_count"] == 1
    assert result["complete_miss_query_ids"] == ["Q002"]
    assert result["incomplete_query_count"] == 2
    assert result["missed_high_relevance_count"] == 2
    assert result["missed_partial_relevance_count"] == 1


def test_run_evaluation_generates_report(
    tmp_path,
    sample_data,
    monkeypatch
):
    """测试完整评估流程及报告生成。"""

    embedded_result, evaluation_data = sample_data

    embedding_path = tmp_path / "embeddings.json"
    evaluation_path = tmp_path / "evaluation.json"
    output_path = tmp_path / "report.json"

    embedding_path.write_text(
        json.dumps(embedded_result),
        encoding="utf-8"
    )

    evaluation_path.write_text(
        json.dumps(evaluation_data),
        encoding="utf-8"
    )

    # 使用模拟模型，避免测试时重复加载真实 BGE 模型
    monkeypatch.setattr(
        evaluation_runner,
        "load_embedding_model",
        lambda **kwargs: object()
    )

    # 使用固定检索结果，专门测试评估流程
    def fake_search_chunks(query, embedded_result, model, top_k):

        mock_results = {
            "测试问题一": [
                {
                    "rank": 1,
                    "chunk_id": "chunk_a",
                    "document_filename": "test.pdf",
                    "page_number": 1,
                    "text": "高度相关的文本内容",
                    "similarity": 0.9
                },
                {
                    "rank": 2,
                    "chunk_id": "chunk_c",
                    "document_filename": "test.pdf",
                    "page_number": 3,
                    "text": "不相关的文本内容",
                    "similarity": 0.8
                }
            ],
            "测试问题二": [
                {
                    "rank": 1,
                    "chunk_id": "chunk_c",
                    "document_filename": "test.pdf",
                    "page_number": 3,
                    "text": "不相关的文本内容",
                    "similarity": 0.85
                },
                {
                    "rank": 2,
                    "chunk_id": "chunk_b",
                    "document_filename": "test.pdf",
                    "page_number": 2,
                    "text": "部分相关的文本内容",
                    "similarity": 0.75
                }
            ]
        }

        return mock_results[query][:top_k]

    monkeypatch.setattr(
        evaluation_runner,
        "search_chunks",
        fake_search_chunks
    )

    report = evaluation_runner.run_evaluation(
        embedding_path=embedding_path,
        evaluation_path=evaluation_path,
        top_k=2,
        output_path=output_path
    )

    # 检查报告是否成功生成
    assert output_path.is_file()

    saved_report = json.loads(
        output_path.read_text(encoding="utf-8")
    )

    assert saved_report == report

    # 检查整体指标
    assert report["experiment_info"]["query_count"] == 2

    assert report["overall_metrics"]["recall@2"] == pytest.approx(
        0.75
    )

    assert report["overall_metrics"]["mrr"] == pytest.approx(
        0.75
    )

    # 检查分类统计
    assert report["category_metrics"]["concept"]["query_count"] == 1

    assert report["category_metrics"]["principle"]["query_count"] == 1

    # 检查漏检分析
    assert report["failure_analysis"]["complete_miss_query_count"] == 0

    assert report["failure_analysis"]["missed_partial_relevance_count"] == 1

    # 检查每道题的详细检索记录
    assert len(report["query_results"]) == 2

    assert (
        report["query_results"][0]["retrieved_results"][0][
            "relevance_grade"
        ] == 2
    )


@pytest.mark.parametrize(
    "invalid_k",
    [0, -1, 1.5, True]
)
def test_run_evaluation_rejects_invalid_top_k(invalid_k):
    """测试非法 Top-K 参数是否被拒绝。"""

    with pytest.raises(ValueError):
        evaluation_runner.run_evaluation(
            embedding_path="unused.json",
            evaluation_path="unused.json",
            top_k=invalid_k
        )
