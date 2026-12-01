
# 检索评估运行入口：执行批量检索、分类统计和失败案例分析

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.retrieval.embedding import (
    DEVICE,
    load_embedding_model
)
from src.retrieval.similarity import search_chunks
from src.retrieval.evaluation import evaluate_dataset


def _emit(
    callback: Callable[[dict[str, Any]], None] | None,
    stage: str,
    event_type: str,
    message: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """调用可选事件回调；未提供回调时不产生任何行为。"""

    if callback is None:
        return

    callback({
        "stage": stage,
        "event_type": event_type,
        "message": message,
        "data": data,
        "stage_instance_id": None,
    })


def load_json(file_path: str | Path) -> dict[str, Any]:
    """读取 JSON 文件，并检查顶层数据格式。"""

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(f"文件不存在：{file_path}")

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("JSON 文件顶层数据必须是字典。")

    return data


def validate_evaluation_data(
    embedded_result: dict[str, Any],
    evaluation_data: dict[str, Any]
) -> set[str]:
    """检查向量数据、评估问题和相关性标注是否完整。"""

    chunks = embedded_result.get("chunks")
    embedding_info = embedded_result.get("embedding_info")
    queries = evaluation_data.get("queries")
    categories = evaluation_data.get("categories")

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("Embedding 文件缺少有效的文本块列表。")

    if not isinstance(embedding_info, dict):
        raise ValueError("Embedding 文件缺少模型信息。")

    model_name = embedding_info.get("model_name")

    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("Embedding 模型名称无效。")

    if not isinstance(queries, list) or not queries:
        raise ValueError("评估集缺少有效的问题列表。")

    if not isinstance(categories, dict) or not categories:
        raise ValueError("评估集缺少有效的问题分类。")

    # 建立实际文本块 ID 集合，检查评估集引用是否有效
    available_chunk_ids = set()

    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            raise ValueError(f"第 {index + 1} 个文本块格式不正确。")

        chunk_id = chunk.get("chunk_id")

        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError(f"第 {index + 1} 个文本块缺少有效 ID。")

        if chunk_id in available_chunk_ids:
            raise ValueError(f"发现重复的文本块 ID：{chunk_id}")

        available_chunk_ids.add(chunk_id)

    # 检查问题 ID、分类和分级相关性标注
    query_ids = set()

    for item in queries:
        if not isinstance(item, dict):
            raise ValueError("评估问题的数据格式不正确。")

        query_id = item.get("query_id")
        query = item.get("query")
        category = item.get("category")
        judgments = item.get("relevance_judgments")

        if not isinstance(query_id, str) or not query_id:
            raise ValueError("评估问题缺少有效的 query_id。")

        if query_id in query_ids:
            raise ValueError(f"发现重复的问题 ID：{query_id}")

        query_ids.add(query_id)

        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"问题 {query_id} 的查询内容无效。")

        if category not in categories:
            raise ValueError(f"问题 {query_id} 的分类无效：{category}")

        if not isinstance(judgments, dict) or not judgments:
            raise ValueError(f"问题 {query_id} 缺少相关性标注。")

        for chunk_id, grade in judgments.items():

            if chunk_id not in available_chunk_ids:
                raise ValueError(
                    f"问题 {query_id} 引用了不存在的文本块：{chunk_id}"
                )

            # 只允许整数 1 和 2，布尔值也不能作为等级
            if (
                isinstance(grade, bool)
                or not isinstance(grade, int)
                or grade not in (1, 2)
            ):
                raise ValueError(
                    f"问题 {query_id} 的相关性等级无效：{chunk_id} = {grade}"
                )

    return available_chunk_ids


def adapt_evaluation_queries(
    queries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """将 JSON 评估数据转换为评估模块需要的格式。"""

    adapted_queries = []

    for item in queries:
        adapted_queries.append({
            "query_id": item["query_id"],
            "query": item["query"],
            "category": item["category"],
            "relevant_chunks": item["relevance_judgments"]
        })

    return adapted_queries


def calculate_category_metrics(
    query_results: list[dict[str, Any]],
    categories: dict[str, str],
    k: int
) -> dict[str, Any]:
    """按照问题分类计算各类别的平均评估指标。"""

    metric_names = [
        f"recall@{k}",
        "mrr",
        f"ndcg@{k}"
    ]

    category_metrics = {}

    for category_code, category_name in categories.items():

        # 找出当前类别的全部问题
        category_queries = [
            item for item in query_results
            if item["category"] == category_code
        ]

        if not category_queries:
            continue

        # 计算当前类别的宏平均指标
        average_metrics = {
            name: sum(item[name] for item in category_queries)
            / len(category_queries)
            for name in metric_names
        }

        category_metrics[category_code] = {
            "category_name": category_name,
            "query_count": len(category_queries),
            "average_metrics": average_metrics
        }

    return category_metrics


def build_query_details(
    evaluation_queries: list[dict[str, Any]],
    retrieval_details: dict[str, list[dict[str, Any]]],
    metric_results: list[dict[str, Any]],
    k: int
) -> list[dict[str, Any]]:
    """整理每道题的检索结果、相关性等级和漏检情况。"""

    metric_map = {
        item["query_id"]: item
        for item in metric_results
    }

    query_details = []

    for item in evaluation_queries:

        query_id = item["query_id"]
        relevant_chunks = item["relevant_chunks"]

        results = retrieval_details[query_id]

        # 记录实际检索结果及其人工相关性等级
        retrieved_details = []

        for result in results:
            chunk_id = result["chunk_id"]

            retrieved_details.append({
                "rank": result["rank"],
                "chunk_id": chunk_id,
                "page_number": result["page_number"],
                "similarity": result["similarity"],
                "relevance_grade": relevant_chunks.get(chunk_id, 0),
                "text": result["text"]
            })

        # 检查前 K 个结果中是否找到了人工标注的相关文本块
        retrieved_ids = {
            result["chunk_id"]
            for result in results[:k]
        }

        missed_chunks = [
            {
                "chunk_id": chunk_id,
                "relevance_grade": grade
            }
            for chunk_id, grade in relevant_chunks.items()
            if chunk_id not in retrieved_ids
        ]

        # 分别统计高度相关和部分相关的漏检
        missed_high_relevance = [
            item["chunk_id"]
            for item in missed_chunks
            if item["relevance_grade"] == 2
        ]

        missed_partial_relevance = [
            item["chunk_id"]
            for item in missed_chunks
            if item["relevance_grade"] == 1
        ]

        query_detail = {
            "query_id": query_id,
            "category": item["category"],
            "query": item["query"],
            "relevance_judgments": relevant_chunks,
            "retrieved_relevant_count": len(
                set(relevant_chunks) & retrieved_ids
            ),
            "relevant_chunk_count": len(relevant_chunks),
            **metric_map[query_id],
            "retrieved_results": retrieved_details,
            "missed_relevant_chunks": missed_chunks,
            "missed_high_relevance_chunk_ids": missed_high_relevance,
            "missed_partial_relevance_chunk_ids": missed_partial_relevance,
            "is_complete_miss": len(retrieved_ids & set(relevant_chunks)) == 0
        }

        query_details.append(query_detail)

    return query_details


def analyze_failures(
    query_details: list[dict[str, Any]]
) -> dict[str, Any]:
    """汇总整个评估集的漏检和未命中情况。"""

    missed_high_count = sum(
        len(item["missed_high_relevance_chunk_ids"])
        for item in query_details
    )

    missed_partial_count = sum(
        len(item["missed_partial_relevance_chunk_ids"])
        for item in query_details
    )

    complete_miss_queries = [
        item["query_id"]
        for item in query_details
        if item["is_complete_miss"]
    ]

    incomplete_queries = [
        item["query_id"]
        for item in query_details
        if item["missed_relevant_chunks"]
    ]

    return {
        "query_count": len(query_details),
        "complete_miss_query_count": len(complete_miss_queries),
        "complete_miss_query_ids": complete_miss_queries,
        "incomplete_query_count": len(incomplete_queries),
        "incomplete_query_ids": incomplete_queries,
        "missed_high_relevance_count": missed_high_count,
        "missed_partial_relevance_count": missed_partial_count
    }


def run_evaluation(
    embedding_path: str | Path,
    evaluation_path: str | Path,
    top_k: int = 5,
    output_path: str | Path | None = None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """执行完整的 BGE 检索评估，并生成实验报告。

    event_callback：可选事件回调，接收 dataset_validation /
        query_batch / summarize / report_export 阶段事件；
        默认 None 时行为与旧版本完全一致。
    """

    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    # 读取向量化结果和人工标注评估集
    embedded_result = load_json(embedding_path)
    evaluation_data = load_json(evaluation_path)

    # 在加载模型之前检查数据，避免无效数据浪费模型加载时间
    _emit(
        event_callback,
        "dataset_validation",
        "started",
        message="开始校验评估集与向量数据。",
    )

    validate_evaluation_data(
        embedded_result,
        evaluation_data
    )

    _emit(
        event_callback,
        "dataset_validation",
        "completed",
        message="评估集校验通过。",
        data={
            "query_count": len(evaluation_data["queries"]),
            "chunk_count": len(embedded_result["chunks"]),
        },
    )

    evaluation_queries = adapt_evaluation_queries(
        evaluation_data["queries"]
    )

    # 使用生成文档向量时记录的模型名称
    model_name = embedded_result["embedding_info"]["model_name"]

    model = load_embedding_model(
        model_name=model_name,
        device=DEVICE
    )

    retrieval_results = {}
    retrieval_details = {}

    # 对每道问题执行一次真实的 BGE 向量检索
    _emit(
        event_callback,
        "query_batch",
        "started",
        message="开始逐题检索。",
        data={"total": len(evaluation_queries)},
    )

    for completed, item in enumerate(evaluation_queries, start=1):

        query_id = item["query_id"]

        results = search_chunks(
            query=item["query"],
            embedded_result=embedded_result,
            model=model,
            top_k=top_k
        )

        retrieval_details[query_id] = results

        retrieval_results[query_id] = [
            result["chunk_id"]
            for result in results
        ]

        _emit(
            event_callback,
            "query_batch",
            "progress",
            message=f"完成检索：{query_id}（{item['category']}）",
            data={
                "completed": completed,
                "total": len(evaluation_queries),
                "query_id": query_id,
                "category": item["category"],
            },
        )

        print(
            f"完成检索：{query_id} "
            f"({item['category']})"
        )

    _emit(
        event_callback,
        "query_batch",
        "completed",
        message="逐题检索完成。",
        data={"completed": len(evaluation_queries)},
    )

    # 调用原有评估模块计算三个指标
    _emit(
        event_callback,
        "summarize",
        "started",
        message="开始汇总评估指标。",
    )

    evaluation_report = evaluate_dataset(
        retrieval_results,
        evaluation_queries,
        k=top_k
    )

    # 补充分类信息、每道题的检索详情和漏检分析
    query_details = build_query_details(
        evaluation_queries,
        retrieval_details,
        evaluation_report["query_results"],
        top_k
    )

    category_metrics = calculate_category_metrics(
        query_details,
        evaluation_data["categories"],
        top_k
    )

    failure_analysis = analyze_failures(query_details)

    _emit(
        event_callback,
        "summarize",
        "completed",
        message="指标汇总完成。",
        data={
            "recall": evaluation_report["average_metrics"][
                f"recall@{top_k}"
            ],
            "mrr": evaluation_report["average_metrics"]["mrr"],
            "ndcg": evaluation_report["average_metrics"][
                f"ndcg@{top_k}"
            ],
        },
    )

    # 汇总实验报告，保留后续不同检索算法对比所需的信息
    report = {
        "experiment_info": {
            "dataset_name": evaluation_data.get("dataset_name"),
            "dataset_version": evaluation_data.get("dataset_version"),
            "source_document": evaluation_data.get("source_document"),
            "retrieval_method": "BGE_dense_retrieval",
            "model_name": model_name,
            "document_embedding_device": embedded_result["embedding_info"].get("device"),
            "query_embedding_device": DEVICE,
            "embedding_dimension": embedded_result["embedding_info"].get(
                "embedding_dimension"
            ),
            "chunk_count": embedded_result["chunk_count"],
            "query_count": len(evaluation_queries),
            "top_k": top_k,
            "relevance_grading": "graded",
            "relevance_scale": {
                "0": "不相关",
                "1": "部分相关",
                "2": "高度相关"
            }
        },
        "overall_metrics": evaluation_report["average_metrics"],
        "category_metrics": category_metrics,
        "failure_analysis": failure_analysis,
        "query_results": query_details
    }

    # 确定报告保存位置
    if output_path is None:
        output_path = (
            Path("outputs/evaluation")
            / "operating_systems_bge_retrieval_report.json"
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 使用 UTF-8 保存，保留中文内容
    output_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    _emit(
        event_callback,
        "report_export",
        "completed",
        message="评估报告已保存。",
        data={"output_path": str(output_path.resolve())},
    )

    # 输出整体评估结果
    print("\n========== BGE 检索评估报告 ==========")

    print(f"评估问题数量：{len(evaluation_queries)}")
    print(f"Top-K：{top_k}")
    print(f"Embedding 模型：{model_name}")

    print("\n整体平均指标：")

    for name, value in report["overall_metrics"].items():
        print(f"  {name}：{value:.4f}")

    print("\n分类评估指标：")

    for category in category_metrics.values():

        print(
            f"\n{category['category_name']} "
            f"（{category['query_count']} 道题）"
        )

        for name, value in category["average_metrics"].items():
            print(f"  {name}：{value:.4f}")

    print("\n漏检分析：")
    print(
        "完全未命中问题数量：",
        failure_analysis["complete_miss_query_count"]
    )
    print(
        "存在漏检的问题数量：",
        failure_analysis["incomplete_query_count"]
    )
    print(
        "高度相关文本块漏检数量：",
        failure_analysis["missed_high_relevance_count"]
    )
    print(
        "部分相关文本块漏检数量：",
        failure_analysis["missed_partial_relevance_count"]
    )

    print(f"\n评估报告已保存：{output_path.resolve()}")

    return report


def main():
    """项目 BGE 检索评估的默认运行入口。"""

    embedding_path = (
        "data/processed/"
        "operating_systems_sample_chunks_embeddings.json"
    )

    evaluation_path = (
        "data/evaluation/"
        "operating_systems_retrieval_eval.json"
    )

    run_evaluation(
        embedding_path=embedding_path,
        evaluation_path=evaluation_path,
        top_k=5
    )


if __name__ == "__main__":
    main()
