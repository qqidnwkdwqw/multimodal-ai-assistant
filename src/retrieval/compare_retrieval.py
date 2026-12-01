
# 统一检索评估：比较 BGE、BM25 和 Hybrid 的检索效果

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.retrieval.embedding import DEVICE, load_embedding_model
from src.retrieval.similarity import search_chunks as dense_search_chunks
from src.retrieval.bm25 import (
    build_bm25_index,
    search_chunks as bm25_search_chunks
)
from src.retrieval.hybrid import (
    reciprocal_rank_fusion,
    validate_corpus_compatibility
)
from src.retrieval.evaluation import evaluate_dataset
from src.retrieval.run_evaluation import (
    load_json,
    validate_evaluation_data,
    adapt_evaluation_queries,
    calculate_category_metrics
)


# 三种检索方法的名称
METHOD_NAMES = ("bge", "bm25", "hybrid_rrf")

# 默认实验参数
DEFAULT_TOP_K = 5
DEFAULT_CANDIDATE_K = 20
DEFAULT_RRF_K = 60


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


def build_method_report(
    method_name: str,
    retrieval_details: dict[str, list[dict[str, Any]]],
    evaluation_queries: list[dict[str, Any]],
    categories: dict[str, str],
    top_k: int
) -> dict[str, Any]:
    """生成单种检索方法的完整评估报告。

    参数：
        method_name：检索方法名称。
        retrieval_details：每道题的实际检索结果。
        evaluation_queries：适配后的分级评估数据。
        categories：问题分类名称。
        top_k：评估的结果数量。

    返回：
        包含整体指标、分类指标和逐题详情的字典。
    """

    # 不同检索方法使用不同的分数字段
    score_fields = {
        "bge": "similarity",
        "bm25": "bm25_score",
        "hybrid_rrf": "rrf_score"
    }

    if method_name not in score_fields:
        raise ValueError(f"未知的检索方法：{method_name}")

    # 将完整检索结果转换为 chunk_id 排名列表
    # evaluation.py 只需要文本块 ID，不需要正文和分数
    retrieval_results = {
        query_id: [
            result["chunk_id"]
            for result in results
        ]
        for query_id, results in retrieval_details.items()
    }

    # 复用原有模块计算三个评估指标
    metric_report = evaluate_dataset(
        retrieval_results,
        evaluation_queries,
        k=top_k
    )

    # 建立问题 ID 与指标结果的对应关系
    metric_map = {
        item["query_id"]: item
        for item in metric_report["query_results"]
    }

    query_results = []

    # 逐题补充分类、相关性等级和漏检信息
    for query_item in evaluation_queries:

        query_id = query_item["query_id"]

        # 人工标注：chunk_id 对应等级 1 或 2
        relevant_chunks = query_item["relevant_chunks"]

        # 获取当前方法对该问题返回的结果
        results = retrieval_details[query_id]

        # 记录实际命中的文本块 ID
        retrieved_ids = {
            result["chunk_id"]
            for result in results[:top_k]
        }

        detailed_results = []

        # 为每条检索结果补充人工相关性等级
        for result in results:

            chunk_id = result["chunk_id"]

            # 未在标注中出现的文本块，等级默认为 0
            grade = relevant_chunks.get(chunk_id, 0)

            detail = {
                "rank": result["rank"],
                "chunk_id": chunk_id,
                "page_number": result.get("page_number"),
                "score": result[score_fields[method_name]],
                "relevance_grade": grade,
                "text": result.get("text")
            }

            # 混合检索额外记录两个检索器的原始排名
            if method_name == "hybrid_rrf":
                detail.update({
                    "dense_rank": result.get("dense_rank"),
                    "bm25_rank": result.get("bm25_rank"),
                    "dense_similarity": result.get(
                        "dense_similarity"
                    ),
                    "bm25_score": result.get("bm25_score")
                })

            detailed_results.append(detail)

        # 找出没有出现在 Top-K 中的相关文本块
        missed_chunks = [
            {
                "chunk_id": chunk_id,
                "relevance_grade": grade
            }
            for chunk_id, grade in relevant_chunks.items()
            if chunk_id not in retrieved_ids
        ]

        # 分别记录高度相关和部分相关的漏检
        missed_high = [
            item["chunk_id"]
            for item in missed_chunks
            if item["relevance_grade"] == 2
        ]

        missed_partial = [
            item["chunk_id"]
            for item in missed_chunks
            if item["relevance_grade"] == 1
        ]

        # 检查是否完全没有命中相关文本块
        found_ids = retrieved_ids & set(relevant_chunks)

        # 合并指标和检索详情
        query_results.append({
            "query_id": query_id,
            "category": query_item["category"],
            "query": query_item["query"],
            "relevance_judgments": relevant_chunks,
            f"recall@{top_k}": metric_map[query_id][f"recall@{top_k}"],
            "mrr": metric_map[query_id]["mrr"],
            f"ndcg@{top_k}": metric_map[query_id][f"ndcg@{top_k}"],
            "retrieved_results": detailed_results,
            "missed_relevant_chunks": missed_chunks,
            "missed_high_relevance_chunk_ids": missed_high,
            "missed_partial_relevance_chunk_ids": missed_partial,
            "is_complete_miss": len(found_ids) == 0
        })

    # 使用相同指标计算五种问题类型的平均值
    category_metrics = calculate_category_metrics(
        query_results,
        categories,
        top_k
    )

    # 汇总漏检情况
    complete_misses = [
        item["query_id"]
        for item in query_results
        if item["is_complete_miss"]
    ]

    incomplete_queries = [
        item["query_id"]
        for item in query_results
        if item["missed_relevant_chunks"]
    ]

    missed_high_count = sum(
        len(item["missed_high_relevance_chunk_ids"])
        for item in query_results
    )

    missed_partial_count = sum(
        len(item["missed_partial_relevance_chunk_ids"])
        for item in query_results
    )

    return {
        "query_count": len(query_results),
        "overall_metrics": metric_report["average_metrics"],
        "category_metrics": category_metrics,
        "failure_analysis": {
            "complete_miss_query_ids": complete_misses,
            "complete_miss_query_count": len(complete_misses),
            "incomplete_query_ids": incomplete_queries,
            "incomplete_query_count": len(incomplete_queries),
            "missed_high_relevance_count": missed_high_count,
            "missed_partial_relevance_count": missed_partial_count
        },
        "query_results": query_results
    }


def compare_hybrid_ndcg(
    method_reports: dict[str, Any],
    top_k: int
) -> dict[str, Any]:
    """逐题比较 Hybrid 与两个基线的 nDCG@K。

    参数：
        method_reports：三种检索方法的评估报告。
        top_k：nDCG 的截断排名。

    返回：
        Hybrid 相对 BGE、BM25 的胜、平、负数量。
    """

    metric_name = f"ndcg@{top_k}"

    # 按问题 ID 整理三种方法的 nDCG 分数
    scores = {
        method_name: {
            item["query_id"]: item[metric_name]
            for item in report["query_results"]
        }
        for method_name, report in method_reports.items()
    }

    hybrid_scores = scores["hybrid_rrf"]

    comparisons = {}

    # 分别比较 Hybrid 与两种独立检索方法
    for baseline in ("bge", "bm25"):

        wins = 0
        ties = 0
        losses = 0

        for query_id, hybrid_score in hybrid_scores.items():

            baseline_score = scores[baseline][query_id]
            difference = hybrid_score - baseline_score

            # 允许浮点计算产生极小误差
            if difference > 1e-9:
                wins += 1
            elif difference < -1e-9:
                losses += 1
            else:
                ties += 1

        comparisons[f"hybrid_vs_{baseline}"] = {
            "wins": wins,
            "ties": ties,
            "losses": losses
        }

    return comparisons


def run_comparison(
    chunk_path: str | Path,
    embedding_path: str | Path,
    evaluation_path: str | Path,
    top_k: int = DEFAULT_TOP_K,
    candidate_k: int = DEFAULT_CANDIDATE_K,
    rrf_k: int = DEFAULT_RRF_K,
    output_path: str | Path | None = None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """运行三种检索方法，并生成统一实验报告。

    参数：
        chunk_path：原始文本分块 JSON 路径。
        embedding_path：BGE 向量 JSON 路径。
        evaluation_path：三级相关性评估集路径。
        top_k：每种方法最终参与评估的结果数量。
        candidate_k：每个检索器提供的候选数量。
        rrf_k：RRF 平滑参数。
        output_path：实验报告保存位置。

    返回：
        包含三种方法指标和比较结果的完整报告。
    """

    # 检查 Top-K 和候选数量
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    if (
        isinstance(candidate_k, bool)
        or not isinstance(candidate_k, int)
        or candidate_k < top_k
    ):
        raise ValueError("candidate_k 必须是不小于 top_k 的整数。")

    # RRF 平滑参数必须为正整数
    if isinstance(rrf_k, bool) or not isinstance(rrf_k, int) or rrf_k <= 0:
        raise ValueError("rrf_k 必须是正整数。")

    # 读取三份实验数据
    chunk_result = load_json(chunk_path)
    embedded_result = load_json(embedding_path)
    evaluation_data = load_json(evaluation_path)

    # 检查评估标注和文本块 ID
    _emit(
        event_callback,
        "dataset_validation",
        "started",
        message="开始校验评估集与语料数据。",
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

    # 构建 BM25 索引，只执行一次
    bm25_index = build_bm25_index(chunk_result)

    # 确保两种检索器使用相同的文本块和正文
    validate_corpus_compatibility(
        embedded_result,
        bm25_index
    )

    # 转换为 evaluation.py 需要的相关性格式
    evaluation_queries = adapt_evaluation_queries(
        evaluation_data["queries"]
    )

    # 使用文档向量对应的 BGE 模型
    model_name = embedded_result["embedding_info"]["model_name"]

    model = load_embedding_model(
        model_name=model_name,
        device=DEVICE
    )

    # 分别保存三种检索方法的逐题结果
    method_results = {
        method_name: {}
        for method_name in METHOD_NAMES
    }

    # 对同一问题分别执行 BGE 和 BM25，再融合排名
    _emit(
        event_callback,
        "query_batch",
        "started",
        message="开始逐题执行三种检索方法。",
        data={"total": len(evaluation_queries)},
    )

    for index, item in enumerate(evaluation_queries, start=1):

        query_id = item["query_id"]
        query = item["query"]

        # BGE：获取语义检索候选
        dense_candidates = dense_search_chunks(
            query=query,
            embedded_result=embedded_result,
            model=model,
            top_k=candidate_k
        )

        # BM25：获取关键词检索候选
        bm25_candidates = bm25_search_chunks(
            query=query,
            bm25_index=bm25_index,
            top_k=candidate_k
        )

        # RRF：使用已有候选进行排名融合
        # 不再重复执行模型推理
        hybrid_results = reciprocal_rank_fusion(
            dense_results=dense_candidates,
            bm25_results=bm25_candidates,
            top_k=top_k,
            rrf_k=rrf_k
        )

        # 独立检索方法只保留 Top-K 参与评估
        method_results["bge"][query_id] = (
            dense_candidates[:top_k]
        )

        method_results["bm25"][query_id] = (
            bm25_candidates[:top_k]
        )

        method_results["hybrid_rrf"][query_id] = (
            hybrid_results
        )

        _emit(
            event_callback,
            "query_batch",
            "progress",
            message=f"完成检索：{query_id}",
            data={
                "completed": index,
                "total": len(evaluation_queries),
                "query_id": query_id,
            },
        )

        print(
            f"[{index}/{len(evaluation_queries)}] "
            f"已完成：{query_id}"
        )

    _emit(
        event_callback,
        "query_batch",
        "completed",
        message="逐题检索完成。",
        data={"completed": len(evaluation_queries)},
    )

    # 分别生成三种检索方法的评估报告
    method_reports = {}

    for method_name in METHOD_NAMES:

        _emit(
            event_callback,
            "summarize",
            "started",
            message=f"开始汇总 {method_name} 评估指标。",
            data={"method": method_name},
        )

        method_reports[method_name] = build_method_report(
            method_name=method_name,
            retrieval_details=method_results[method_name],
            evaluation_queries=evaluation_queries,
            categories=evaluation_data["categories"],
            top_k=top_k
        )

        _emit(
            event_callback,
            "summarize",
            "completed",
            message=f"{method_name} 指标汇总完成。",
            data={
                "method": method_name,
                "recall": method_reports[method_name][
                    "overall_metrics"
                ][f"recall@{top_k}"],
                "mrr": method_reports[method_name][
                    "overall_metrics"
                ]["mrr"],
                "ndcg": method_reports[method_name][
                    "overall_metrics"
                ][f"ndcg@{top_k}"],
            },
        )

    # 比较 Hybrid 在每道题上的排序表现
    pairwise_comparison = compare_hybrid_ndcg(
        method_reports,
        top_k
    )

    # 汇总数据来源、实验参数和评估结果
    report = {
        "experiment_info": {
            "experiment_name": "retrieval_method_comparison",
            "dataset_name": evaluation_data.get("dataset_name"),
            "dataset_version": evaluation_data.get("dataset_version"),
            "source_document": evaluation_data.get("source_document"),
            "chunk_path": str(chunk_path),
            "embedding_path": str(embedding_path),
            "evaluation_path": str(evaluation_path),
            "chunk_count": len(embedded_result["chunks"]),
            "query_count": len(evaluation_queries),
            "model_name": model_name,
            "device": DEVICE,
            "top_k": top_k,
            "candidate_k": candidate_k,
            "rrf_k": rrf_k,
            "bm25_parameters": {
                "k1": bm25_index["k1"],
                "b": bm25_index["b"],
                "tokenizer": bm25_index["tokenizer"]
            },
            "relevance_grading": evaluation_data.get(
                "relevance_judgment"
            )
        },
        "methods": method_reports,
        "pairwise_ndcg_comparison": pairwise_comparison
    }

    # 默认保存到统一评估目录
    if output_path is None:
        output_path = (
            Path("outputs/evaluation")
            / "retrieval_comparison_report.json"
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 保存完整报告，便于后续分析和复现实验
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=4),
        encoding="utf-8"
    )

    _emit(
        event_callback,
        "report_export",
        "completed",
        message="对比实验报告已保存。",
        data={"output_path": str(output_path.resolve())},
    )

    # 输出整体指标对比
    print("\n========== 三种检索方法对比 ==========")

    print(
        f"{'方法':<14}"
        f"{'Recall':>12}"
        f"{'MRR':>12}"
        f"{'nDCG':>12}"
    )

    for method_name in METHOD_NAMES:

        metrics = method_reports[method_name]["overall_metrics"]

        print(
            f"{method_name:<14}"
            f"{metrics[f'recall@{top_k}']:>12.4f}"
            f"{metrics['mrr']:>12.4f}"
            f"{metrics[f'ndcg@{top_k}']:>12.4f}"
        )

    # 输出五种问题类型的指标
    print("\n========== 分类评估结果 ==========")

    for category_code, category_name in evaluation_data["categories"].items():

        print(f"\n{category_name}：")

        for method_name in METHOD_NAMES:

            category = method_reports[method_name][
                "category_metrics"
            ].get(category_code)

            if category is None:
                continue

            metrics = category["average_metrics"]

            print(
                f"  {method_name:<12}"
                f"Recall={metrics[f'recall@{top_k}']:.4f}  "
                f"MRR={metrics['mrr']:.4f}  "
                f"nDCG={metrics[f'ndcg@{top_k}']:.4f}"
            )

    # 输出 RRF 与两个基线的逐题比较
    print("\n========== Hybrid nDCG 逐题比较 ==========")

    for name, result in pairwise_comparison.items():

        print(
            f"{name}："
            f"胜 {result['wins']}，"
            f"平 {result['ties']}，"
            f"负 {result['losses']}"
        )

    print(f"\n完整实验报告：{output_path.resolve()}")

    return report


def main() -> None:
    """使用操作系统评估集执行默认对比实验。"""

    # 三种检索方法使用相同的文本分块
    chunk_path = (
        "data/processed/"
        "operating_systems_sample_chunks.json"
    )

    # BGE 使用已经生成的文档向量
    embedding_path = (
        "data/processed/"
        "operating_systems_sample_chunks_embeddings.json"
    )

    # 统一使用三级相关性评估集
    evaluation_path = (
        "data/evaluation/"
        "operating_systems_retrieval_eval.json"
    )

    run_comparison(
        chunk_path=chunk_path,
        embedding_path=embedding_path,
        evaluation_path=evaluation_path,
        top_k=DEFAULT_TOP_K,
        candidate_k=DEFAULT_CANDIDATE_K,
        rrf_k=DEFAULT_RRF_K
    )


if __name__ == "__main__":
    main()
