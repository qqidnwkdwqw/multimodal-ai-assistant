# RAG 批量实验入口：比较多种检索方法的端到端问答效果

import argparse
import contextlib
import hashlib
import io
import json
import os
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from dotenv import load_dotenv

from src.retrieval.embedding import DEVICE, load_embedding_model
from src.retrieval.retriever import UnifiedRetriever
from src.retrieval.evaluation import evaluate_dataset
from src.rag.llm_client import LLMClient
from src.rag.rag_pipeline import RAGPipeline
from src.rag.faithfulness_evaluator import evaluate_faithfulness
from src.rag.answer_relevance_evaluator import evaluate_answer_relevance


EVALUATOR_REASONING_EFFORT_CHOICES = {
    "low",
    "medium",
    "high",
    "xhigh",
    "max"
}

CHECKPOINT_SCHEMA_VERSION = 1
DEFAULT_METHODS = ["bm25", "bge", "hybrid_rrf"]


def load_json(path: str | Path) -> dict[str, Any]:
    """读取 JSON 文件，并检查顶层数据结构。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError(f"JSON 顶层必须是字典：{path}")

    return data


def load_evaluation_queries(path: str | Path) -> tuple[dict, list[dict]]:
    """读取评估集，并统一转换成 evaluation.py 所需的数据结构。

    支持三种历史/当前标注格式：
    1. relevance_judgments：文本块 ID 到相关性等级的映射，保留等级 1/2。
    2. relevant_chunks：evaluation.py 原生使用的文本块 ID 到等级映射。
    3. relevant_chunk_ids：仅包含文本块 ID 的列表，统一按等级 1 处理。

    所有转换只在内存中完成，不修改原始评估集。
    """
    dataset = load_json(path)
    raw_queries = dataset.get("queries")

    if not isinstance(raw_queries, list) or not raw_queries:
        raise ValueError("评估集必须包含非空 queries 列表。")

    normalized_queries = []
    seen_query_ids = set()

    for index, item in enumerate(raw_queries, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 道题必须是字典。")

        query_id = item.get("query_id")
        query = item.get("query")

        if not isinstance(query_id, str) or not query_id.strip():
            raise ValueError(f"第 {index} 道题缺少有效 query_id。")

        if query_id in seen_query_ids:
            raise ValueError(f"评估集存在重复 query_id：{query_id}")
        seen_query_ids.add(query_id)

        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"问题 {query_id} 缺少有效 query。")

        # 优先使用分级标注，避免把等级 2 错误降级为等级 1。
        if "relevance_judgments" in item:
            relevance_data = item["relevance_judgments"]
            source_field = "relevance_judgments"

        elif "relevant_chunks" in item:
            relevance_data = item["relevant_chunks"]
            source_field = "relevant_chunks"

        elif "relevant_chunk_ids" in item:
            relevant_ids = item["relevant_chunk_ids"]
            source_field = "relevant_chunk_ids"

            if not isinstance(relevant_ids, list) or not relevant_ids:
                raise ValueError(
                    f"问题 {query_id} 的 relevant_chunk_ids 必须是非空列表。"
                )

            if not all(
                isinstance(chunk_id, str) and chunk_id.strip()
                for chunk_id in relevant_ids
            ):
                raise ValueError(
                    f"问题 {query_id} 的 relevant_chunk_ids 包含无效文本块 ID。"
                )

            if len(relevant_ids) != len(set(relevant_ids)):
                raise ValueError(
                    f"问题 {query_id} 的 relevant_chunk_ids 存在重复 ID。"
                )

            # 旧版列表没有等级信息，只能按普通相关等级 1 处理。
            relevance_data = {
                chunk_id: 1 for chunk_id in relevant_ids
            }

        else:
            raise ValueError(
                f"问题 {query_id} 缺少 relevance_judgments、"
                "relevant_chunks 或 relevant_chunk_ids。"
            )

        if not isinstance(relevance_data, dict) or not relevance_data:
            raise ValueError(
                f"问题 {query_id} 的 {source_field} 必须是非空字典或有效列表。"
            )

        relevant_chunks = {}
        for chunk_id, grade in relevance_data.items():
            if not isinstance(chunk_id, str) or not chunk_id.strip():
                raise ValueError(
                    f"问题 {query_id} 的 {source_field} 包含无效文本块 ID。"
                )

            if (
                isinstance(grade, bool)
                or not isinstance(grade, int)
                or grade not in (1, 2)
            ):
                raise ValueError(
                    f"问题 {query_id} 的相关性等级必须是整数 1 或 2："
                    f"{chunk_id}={grade!r}。"
                )

            relevant_chunks[chunk_id] = grade

        normalized_item = dict(item)
        normalized_item["query_id"] = query_id.strip()
        normalized_item["query"] = query.strip()
        normalized_item["relevant_chunks"] = relevant_chunks
        normalized_queries.append(normalized_item)

    declared_count = dataset.get("question_count")
    if declared_count is not None and declared_count != len(normalized_queries):
        raise ValueError(
            "评估集 question_count 与实际 queries 数量不一致："
            f"声明 {declared_count}，实际 {len(normalized_queries)}。"
        )

    return dataset, normalized_queries


def create_retriever(args: argparse.Namespace) -> UnifiedRetriever:
    """一次性初始化 BM25、BGE 和 Hybrid 共用的检索器。"""
    chunk_result = load_json(args.chunks)

    need_bge = any(
        method in ("bge", "hybrid_rrf")
        for method in args.methods
    )

    if not need_bge:
        return UnifiedRetriever(chunk_result=chunk_result)

    embedded_result = load_json(args.embeddings)
    model_name = embedded_result["embedding_info"]["model_name"]

    model = load_embedding_model(
        model_name=model_name,
        device=DEVICE
    )

    return UnifiedRetriever(
        chunk_result=chunk_result,
        embedded_result=embedded_result,
        model=model
    )


def build_parser() -> argparse.ArgumentParser:
    """定义批量实验的数据、检索、模型和断点续跑参数。"""
    parser = argparse.ArgumentParser(
        description="批量比较 BGE、BM25 和 Hybrid RRF 的端到端 RAG 效果"
    )

    parser.add_argument(
        "--chunks",
        default="data/processed/operating_systems_sample_chunks.json"
    )
    parser.add_argument(
        "--embeddings",
        default="data/processed/operating_systems_sample_chunks_embeddings.json"
    )
    parser.add_argument(
        "--evaluation",
        default="data/evaluation/operating_systems_retrieval_eval.json"
    )

    parser.add_argument(
        "--methods",
        nargs="+",
        choices=UnifiedRetriever.SUPPORTED_METHODS,
        default=DEFAULT_METHODS
    )

    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--max-context-chars", type=int, default=4000)
    parser.add_argument("--max-context-chunks", type=int, default=3)

    parser.add_argument("--llm-model", default="deepseek-flash")
    parser.add_argument(
        "--base-url",
        default="https://api.deepseek.com"
    )
    parser.add_argument("--api-key-env", default="DEEPSEEK_API_KEY")
    parser.add_argument("--max-tokens", type=int, default=4096)

    parser.add_argument("--evaluator-model", default=None)
    parser.add_argument(
        "--evaluator-api-key-env",
        default="OPENAI_API_KEY"
    )
    parser.add_argument(
        "--evaluator-reasoning-effort",
        choices=sorted(EVALUATOR_REASONING_EFFORT_CHOICES),
        default=None
    )
    parser.add_argument(
        "--evaluator-max-completion-tokens",
        type=int,
        default=4096
    )

    parser.add_argument("--skip-faithfulness", action="store_true")
    parser.add_argument("--skip-answer-relevance", action="store_true")

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="仅运行前 N 道题，用于小规模冒烟测试。"
    )
    parser.add_argument(
        "--output",
        default="outputs/rag_batch_comparison.json"
    )
    parser.add_argument(
        "--checkpoint",
        default=None,
        help="断点文件路径；默认根据 output 自动生成。"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="从已有 checkpoint 继续实验。"
    )
    parser.add_argument(
        "--retry-errors",
        action="store_true",
        help="配合 --resume 使用，重试之前失败的阶段。"
    )
    parser.add_argument(
        "--overwrite-checkpoint",
        action="store_true",
        help="不续跑时允许覆盖已有 checkpoint。"
    )

    return parser


def validate_args(args: argparse.Namespace) -> None:
    """在加载模型和初始化 API 客户端前检查参数。"""
    if not args.methods:
        raise ValueError("至少指定一种检索方法。")

    if len(args.methods) != len(set(args.methods)):
        raise ValueError("--methods 中不能重复指定检索方法。")

    if args.top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    if "hybrid_rrf" in args.methods and args.candidate_k < args.top_k:
        raise ValueError("使用 hybrid_rrf 时，candidate_k 不能小于 top_k。")

    if args.rrf_k <= 0:
        raise ValueError("rrf_k 必须是正整数。")

    if args.max_context_chars <= 0 or args.max_context_chunks <= 0:
        raise ValueError("上下文字符数和文本块数量必须是正整数。")

    if args.max_tokens <= 0:
        raise ValueError("max_tokens 必须是正整数。")

    if args.evaluator_max_completion_tokens <= 0:
        raise ValueError("evaluator_max_completion_tokens 必须是正整数。")

    if args.limit is not None and args.limit <= 0:
        raise ValueError("limit 必须是正整数。")

    if args.retry_errors and not args.resume:
        raise ValueError("--retry-errors 必须与 --resume 一起使用。")

    if args.resume and args.overwrite_checkpoint:
        raise ValueError("--resume 和 --overwrite-checkpoint 不能同时使用。")


def file_signature(path: str | Path, include_hash: bool = False) -> dict[str, Any]:
    """记录输入文件特征，避免从已过期的数据断点续跑。"""
    file_path = Path(path)
    stat = file_path.stat()
    signature = {
        "path": str(file_path.resolve()),
        "size_bytes": stat.st_size,
        "modified_ns": stat.st_mtime_ns
    }

    if include_hash:
        digest = hashlib.sha256()
        with file_path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        signature["sha256"] = digest.hexdigest()

    return signature


def build_experiment_config(
    args: argparse.Namespace,
    evaluator_model: str | None,
    queries: list[dict],
    dataset: dict
) -> dict[str, Any]:
    """生成续跑时用于核对的实验配置。"""
    need_bge = any(m in ("bge", "hybrid_rrf") for m in args.methods)
    return {
        "chunks_file": file_signature(args.chunks),
        "embeddings_file": (
            file_signature(args.embeddings)
            if need_bge
            else None
        ),
        "evaluation_file": file_signature(args.evaluation, include_hash=True),
        "dataset_name": dataset.get("dataset_name"),
        "dataset_version": dataset.get("dataset_version"),
        "category_labels": dataset.get("categories", {}),
        "query_ids": [item["query_id"] for item in queries],
        "methods": list(args.methods),
        "top_k": args.top_k,
        "candidate_k": args.candidate_k,
        "rrf_k": args.rrf_k,
        "max_context_chars": args.max_context_chars,
        "max_context_chunks": args.max_context_chunks,
        "llm_model": args.llm_model,
        "base_url": args.base_url,
        "max_tokens": args.max_tokens,
        "evaluator_model": evaluator_model,
        "evaluator_api_key_env": args.evaluator_api_key_env,
        "evaluator_reasoning_effort": args.evaluator_reasoning_effort,
        "evaluator_max_completion_tokens": args.evaluator_max_completion_tokens,
        "faithfulness_enabled": not args.skip_faithfulness,
        "answer_relevance_enabled": not args.skip_answer_relevance
    }


def save_json_atomic(path: Path, data: dict[str, Any]) -> None:
    """先写临时文件，再替换目标文件，降低中断导致文件损坏的风险。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")

    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temporary_path.replace(path)


def load_or_create_checkpoint(
    path: Path,
    config: dict[str, Any],
    resume: bool,
    overwrite: bool
) -> dict[str, Any]:
    """加载已有断点，或创建新的实验记录。"""
    if resume:
        if not path.exists():
            raise FileNotFoundError(f"找不到待续跑的 checkpoint：{path}")

        checkpoint = load_json(path)

        if checkpoint.get("schema_version") != CHECKPOINT_SCHEMA_VERSION:
            raise ValueError("checkpoint 版本不兼容，请使用新的断点文件。")

        if checkpoint.get("experiment_config") != config:
            raise ValueError(
                "当前实验配置与 checkpoint 不一致。"
                "请检查数据文件、方法、模型及参数，不能混合不同配置的结果。"
            )

        if not isinstance(checkpoint.get("runs"), dict):
            raise ValueError("checkpoint 缺少有效 runs 字典。")

        return checkpoint

    if path.exists() and not overwrite:
        raise FileExistsError(
            f"checkpoint 已存在：{path}\n"
            "如需继续实验，请使用 --resume；如需重新开始，请更换路径或使用 --overwrite-checkpoint。"
        )

    return {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "experiment_config": config,
        "runs": {}
    }


def make_run_key(method: str, query_id: str) -> str:
    """生成方法与问题组合的唯一键。"""
    return f"{method}::{query_id}"


def run_faithfulness(
    result: dict[str, Any],
    evaluator_client: LLMClient,
    args: argparse.Namespace
) -> dict[str, Any]:
    """调用已有忠实度评估模块。"""
    return evaluate_faithfulness(
        answer=result["answer"],
        evidences=result["evidences"],
        llm_client=evaluator_client,
        temperature=None,
        max_completion_tokens=args.evaluator_max_completion_tokens,
        reasoning_effort=args.evaluator_reasoning_effort
    )


def run_answer_relevance(
    query: str,
    result: dict[str, Any],
    evaluator_client: LLMClient,
    args: argparse.Namespace
) -> dict[str, Any]:
    """调用已有回答相关性评估模块。"""
    return evaluate_answer_relevance(
        query=query,
        answer=result["answer"],
        llm_client=evaluator_client,
        temperature=None,
        max_completion_tokens=args.evaluator_max_completion_tokens,
        reasoning_effort=args.evaluator_reasoning_effort
    )


def should_retry_stage(stage_result: dict | None, retry_errors: bool) -> bool:
    """判断评估阶段是否需要执行或重试。"""
    if stage_result is None:
        return True

    return retry_errors and stage_result.get("status") == "error"


def execute_one_run(
    method: str,
    query_item: dict,
    pipeline: RAGPipeline,
    evaluator_client: LLMClient | None,
    args: argparse.Namespace,
    checkpoint: dict[str, Any],
    checkpoint_path: Path
) -> None:
    """执行一个方法与问题组合，并在各阶段完成后保存断点。"""
    query_id = query_item["query_id"]
    query = query_item["query"]
    run_key = make_run_key(method, query_id)
    runs = checkpoint["runs"]

    record = runs.get(run_key)

    if record is None:
        record = {
            "method": method,
            "query_id": query_id,
            "category": query_item.get("category", "unknown"),
            "query": query,
            "status": "in_progress",
            "rag_result": None,
            "rag_error": None,
            "faithfulness_evaluation": None,
            "answer_relevance_evaluation": None,
            "timing": {
                "rag_elapsed_seconds": 0.0,
                "faithfulness_elapsed_seconds": 0.0,
                "answer_relevance_elapsed_seconds": 0.0
            }
        }
        runs[run_key] = record

    elif record.get("status") in ("completed", "error") and not args.retry_errors:
        return

    record["status"] = "in_progress"

    # 如果上次在 RAG 请求阶段失败，只有显式重试时才重新请求生成模型。
    if record.get("rag_result") is None:
        if record.get("rag_error") and not args.retry_errors:
            record["status"] = "error"
            save_json_atomic(checkpoint_path, checkpoint)
            return

        record["rag_error"] = None
        rag_start = time.perf_counter()

        try:
            rag_result = pipeline.ask(
                query=query,
                method=method,
                top_k=args.top_k,
                candidate_k=args.candidate_k,
                rrf_k=args.rrf_k,
                max_context_chars=args.max_context_chars,
                max_context_chunks=args.max_context_chunks,
                max_tokens=args.max_tokens
            )

            record["rag_result"] = rag_result

        except Exception as error:
            record["rag_error"] = {
                "error_type": type(error).__name__,
                "error": str(error)
            }
            record["timing"]["rag_elapsed_seconds"] = round(
                time.perf_counter() - rag_start, 4
            )
            record["status"] = "error"
            save_json_atomic(checkpoint_path, checkpoint)
            return

        record["timing"]["rag_elapsed_seconds"] = round(
            time.perf_counter() - rag_start, 4
        )
        save_json_atomic(checkpoint_path, checkpoint)

    rag_result = record["rag_result"]

    # 没有成功生成回答时，两个回答评估均不适用。
    if rag_result.get("status") != "generated":
        if record.get("faithfulness_evaluation") is None:
            record["faithfulness_evaluation"] = {
                "status": "not_applicable",
                "reason": "RAG 未成功生成回答。"
            }
        if record.get("answer_relevance_evaluation") is None:
            record["answer_relevance_evaluation"] = {
                "status": "not_applicable",
                "reason": "RAG 未成功生成回答。"
            }
        save_json_atomic(checkpoint_path, checkpoint)

    else:
        # Faithfulness：只在该阶段缺失或显式要求重试失败项时调用。
        if args.skip_faithfulness:
            if record.get("faithfulness_evaluation") is None:
                record["faithfulness_evaluation"] = {
                    "status": "skipped",
                    "reason": "评估功能已关闭。"
                }
        elif should_retry_stage(
            record.get("faithfulness_evaluation"),
            args.retry_errors
        ):
            evaluation_start = time.perf_counter()
            try:
                record["faithfulness_evaluation"] = run_faithfulness(
                    result=rag_result,
                    evaluator_client=evaluator_client,
                    args=args
                )
            except Exception as error:
                record["faithfulness_evaluation"] = {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "error": str(error)
                }
            finally:
                record["timing"]["faithfulness_elapsed_seconds"] = round(
                    time.perf_counter() - evaluation_start, 4
                )
            save_json_atomic(checkpoint_path, checkpoint)

        # Answer Relevance：与 Faithfulness 独立执行和保存。
        if args.skip_answer_relevance:
            if record.get("answer_relevance_evaluation") is None:
                record["answer_relevance_evaluation"] = {
                    "status": "skipped",
                    "reason": "评估功能已关闭。"
                }
        elif should_retry_stage(
            record.get("answer_relevance_evaluation"),
            args.retry_errors
        ):
            evaluation_start = time.perf_counter()
            try:
                record["answer_relevance_evaluation"] = run_answer_relevance(
                    query=query,
                    result=rag_result,
                    evaluator_client=evaluator_client,
                    args=args
                )
            except Exception as error:
                record["answer_relevance_evaluation"] = {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "error": str(error)
                }
            finally:
                record["timing"]["answer_relevance_elapsed_seconds"] = round(
                    time.perf_counter() - evaluation_start, 4
                )
            save_json_atomic(checkpoint_path, checkpoint)

    record["status"] = "completed"
    record["elapsed_seconds"] = round(
        sum(record["timing"].values()), 4
    )
    save_json_atomic(checkpoint_path, checkpoint)



def average_or_none(values: list[float]) -> float | None:
    """计算平均值；没有有效数据时返回 None。"""
    return round(mean(values), 4) if values else None


def aggregate_usage(records: list[dict], usage_getter) -> dict[str, int]:
    """累计不同阶段的 Token 用量。"""
    totals = Counter()

    for record in records:
        usage = usage_getter(record)
        if not isinstance(usage, dict):
            continue

        for key, value in usage.items():
            if (
                key.endswith("_tokens")
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
            ):
                totals[key] += int(value)

    return dict(totals)


def summarize_group(
    records: list[dict],
    query_map: dict[str, dict],
    k: int
) -> dict[str, Any]:
    """汇总一个方法或一个问题类别的检索、回答和运行指标。"""
    retrieval_results = {}
    evaluation_queries = []

    for record in records:
        rag_result = record.get("rag_result")
        if not isinstance(rag_result, dict):
            continue

        query_id = record["query_id"]
        raw_results = rag_result.get("retrieval_results")

        if not isinstance(raw_results, list):
            continue

        retrieval_results[query_id] = [
            item["chunk_id"]
            for item in raw_results
            if isinstance(item, dict) and isinstance(item.get("chunk_id"), str)
        ]
        evaluation_queries.append(query_map[query_id])

    retrieval_summary = None
    if evaluation_queries:
        retrieval_summary = evaluate_dataset(
            retrieval_results=retrieval_results,
            evaluation_queries=evaluation_queries,
            k=k
        )

    faithfulness_results = [
        record.get("faithfulness_evaluation")
        for record in records
        if isinstance(record.get("faithfulness_evaluation"), dict)
    ]
    evaluated_faithfulness = [
        item for item in faithfulness_results
        if item.get("status") == "evaluated"
        and isinstance(item.get("faithfulness_score"), (int, float))
    ]

    total_claims = sum(
        item.get("claim_count", 0)
        for item in evaluated_faithfulness
    )
    total_supported_claims = sum(
        item.get("supported_claim_count", 0)
        for item in evaluated_faithfulness
    )

    faithfulness_summary = {
        "evaluated_count": len(evaluated_faithfulness),
        "error_count": sum(
            item.get("status") == "error" for item in faithfulness_results
        ),
        "skipped_count": sum(
            item.get("status") == "skipped" for item in faithfulness_results
        ),
        "not_applicable_count": sum(
            item.get("status") == "not_applicable"
            for item in faithfulness_results
        ),
        "no_claims_count": sum(
            item.get("status") == "no_claims" for item in faithfulness_results
        ),
        "no_evidence_count": sum(
            item.get("status") == "no_evidence" for item in faithfulness_results
        ),
        "macro_average_score": average_or_none([
            item["faithfulness_score"] for item in evaluated_faithfulness
        ]),
        "pooled_score": (
            round(total_supported_claims / total_claims, 4)
            if total_claims else None
        ),
        "claim_count": total_claims,
        "supported_claim_count": total_supported_claims
    }

    relevance_results = [
        record.get("answer_relevance_evaluation")
        for record in records
        if isinstance(record.get("answer_relevance_evaluation"), dict)
    ]
    evaluated_relevance = [
        item for item in relevance_results
        if item.get("status") == "evaluated"
        and isinstance(item.get("answer_relevance_score"), (int, float))
    ]

    relevance_summary = {
        "evaluated_count": len(evaluated_relevance),
        "error_count": sum(
            item.get("status") == "error" for item in relevance_results
        ),
        "skipped_count": sum(
            item.get("status") == "skipped" for item in relevance_results
        ),
        "not_applicable_count": sum(
            item.get("status") == "not_applicable" for item in relevance_results
        ),
        "average_score": average_or_none([
            item["answer_relevance_score"] for item in evaluated_relevance
        ]),
        "average_raw_score": average_or_none([
            item["raw_score"] for item in evaluated_relevance
            if isinstance(item.get("raw_score"), (int, float))
        ])
    }

    rag_records = [
        record for record in records
        if isinstance(record.get("rag_result"), dict)
    ]
    citation_statuses = [
        record["rag_result"].get("citation_check", {}).get("status")
        for record in rag_records
        if isinstance(record["rag_result"].get("citation_check"), dict)
    ]

    timing_summary = {}
    for field in (
        "rag_elapsed_seconds",
        "faithfulness_elapsed_seconds",
        "answer_relevance_elapsed_seconds"
    ):
        values = [
            record.get("timing", {}).get(field, 0.0)
            for record in records
            if isinstance(record.get("timing", {}).get(field, 0.0), (int, float))
        ]
        timing_summary[field] = {
            "total": round(sum(values), 4),
            "average": average_or_none(values)
        }

    timing_summary["total_elapsed_seconds"] = round(
        sum(
            record.get("elapsed_seconds", 0.0)
            for record in records
            if isinstance(record.get("elapsed_seconds", 0.0), (int, float))
        ),
        4
    )

    token_summary = {
        "generation": aggregate_usage(
            records,
            lambda record: (
                record.get("rag_result", {}).get("usage")
                if isinstance(record.get("rag_result"), dict)
                else None
            )
        ),
        "faithfulness": aggregate_usage(
            records,
            lambda record: (
                record.get("faithfulness_evaluation", {}).get("usage")
                if isinstance(record.get("faithfulness_evaluation"), dict)
                else None
            )
        ),
        "answer_relevance": aggregate_usage(
            records,
            lambda record: (
                record.get("answer_relevance_evaluation", {}).get("usage")
                if isinstance(record.get("answer_relevance_evaluation"), dict)
                else None
            )
        )
    }

    return {
        "run_count": len(records),
        "rag_result_count": len(rag_records),
        "rag_error_count": sum(
            record.get("status") == "error" for record in records
        ),
        "generated_count": sum(
            record.get("rag_result", {}).get("status") == "generated"
            for record in rag_records
        ),
        "no_evidence_count": sum(
            record.get("rag_result", {}).get("status") in (
                "no_evidence", "no_usable_context"
            )
            for record in rag_records
        ),
        "citation_check_status_counts": dict(Counter(citation_statuses)),
        "retrieval": retrieval_summary,
        "faithfulness": faithfulness_summary,
        "answer_relevance": relevance_summary,
        "timing": timing_summary,
        "token_usage": token_summary
    }


def build_report(
    checkpoint: dict[str, Any],
    queries: list[dict],
    methods: list[str],
    top_k: int
) -> dict[str, Any]:
    """根据断点中的逐题结果生成最终对比报告。"""
    query_map = {
        item["query_id"]: item
        for item in queries
    }
    all_runs = checkpoint["runs"]
    method_summaries = {}
    ordered_runs = []

    for method in methods:
        method_records = []

        for query_item in queries:
            run_key = make_run_key(method, query_item["query_id"])
            record = all_runs.get(run_key)
            if record is not None:
                method_records.append(record)
                ordered_runs.append(record)

        category_summaries = {}
        categories = sorted({
            item.get("category", "unknown")
            for item in queries
        })

        for category in categories:
            category_records = [
                record for record in method_records
                if record.get("category", "unknown") == category
            ]
            category_summaries[category] = summarize_group(
                category_records,
                query_map,
                top_k
            )

        method_summaries[method] = {
            "expected_query_count": len(queries),
            "completed_or_attempted_count": len(method_records),
            "remaining_count": len(queries) - len(method_records),
            "overall": summarize_group(
                method_records,
                query_map,
                top_k
            ),
            "by_category": category_summaries
        }

    expected_runs = len(queries) * len(methods)
    completed_runs = sum(
        record.get("status") in ("completed", "error")
        for record in all_runs.values()
        if record.get("method") in methods
    )

    has_stage_errors = any(
        record.get("status") == "error"
        or (record.get("faithfulness_evaluation") or {}).get("status") == "error"
        or (record.get("answer_relevance_evaluation") or {}).get("status") == "error"
        for record in ordered_runs
    )
    if completed_runs < expected_runs:
        experiment_status = "partial"
    elif has_stage_errors:
        experiment_status = "completed_with_errors"
    else:
        experiment_status = "completed"

    return {
        "experiment_info": {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "experiment_config": checkpoint["experiment_config"],
            "expected_run_count": expected_runs,
            "attempted_run_count": len(ordered_runs),
            "completed_or_failed_run_count": completed_runs,
            "remaining_run_count": max(expected_runs - completed_runs, 0),
            "status": experiment_status
        },
        "method_comparison": method_summaries,
        "runs": ordered_runs
    }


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


def execute_batch_experiment(
    config: dict[str, Any],
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """程序化执行批量 RAG 对比实验（main() 的库化入口）。

    参数：
        config：实验配置字典，字段与命令行参数一一对应：
            chunks / embeddings / evaluation / methods / top_k /
            candidate_k / rrf_k / max_context_chars /
            max_context_chunks / llm_model / base_url / max_tokens /
            api_key / evaluator_model / evaluator_api_key /
            evaluator_reasoning_effort / evaluator_max_completion_tokens /
            skip_faithfulness / skip_answer_relevance / limit /
            output / checkpoint / resume / retry_errors /
            overwrite_checkpoint / evaluator_api_key_env / api_key_env
        event_callback：可选事件回调，接收 config_check /
            runs_progress / summarize / report_export 阶段事件；
            默认 None 时行为与命令行入口完全一致。

    返回：
        生成的最终对比报告字典。
    """

    args = argparse.Namespace(**config)

    validate_args(args)

    if (
        args.evaluator_reasoning_effort is not None
        and args.evaluator_reasoning_effort
        not in EVALUATOR_REASONING_EFFORT_CHOICES
    ):
        raise ValueError(
            "评估模型推理强度不受支持："
            f"{args.evaluator_reasoning_effort}。"
        )

    dataset, queries = load_evaluation_queries(args.evaluation)

    if args.limit is not None:
        queries = queries[:args.limit]

    expected_runs = len(queries) * len(args.methods)

    _emit(
        event_callback,
        "config_check",
        "completed",
        message="实验配置校验通过。",
        data={
            "methods": list(args.methods),
            "query_count": len(queries),
            "expected_runs": expected_runs,
            "llm_model": args.llm_model,
            "faithfulness_enabled": not args.skip_faithfulness,
            "answer_relevance_enabled": (
                not args.skip_answer_relevance
            ),
        },
    )

    experiment_config = build_experiment_config(
        args=args,
        evaluator_model=args.evaluator_model,
        queries=queries,
        dataset=dataset
    )

    output_path = Path(args.output)
    checkpoint_path = Path(args.checkpoint)

    if output_path.resolve() == checkpoint_path.resolve():
        raise ValueError("实验报告路径不能与 checkpoint 路径相同。")

    checkpoint = load_or_create_checkpoint(
        path=checkpoint_path,
        config=experiment_config,
        resume=args.resume,
        overwrite=args.overwrite_checkpoint
    )
    # 先保存实验配置，模型初始化或首个 API 请求中断时也能续跑。
    save_json_atomic(checkpoint_path, checkpoint)

    llm_client = None
    evaluator_client = None

    # 屏蔽模型加载、逐题处理及第三方库的普通输出。
    # 运行异常仍会向外抛出，不会被吞掉；异常 traceback 仍可见。
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        # 三种方法共用一个检索器，Embedding 模型和 BM25 索引只初始化一次。
        retriever = create_retriever(args)

        try:
            llm_client = LLMClient(
                model_name=args.llm_model,
                api_key=args.api_key,
                base_url=args.base_url
            )

            evaluation_enabled = not (
                args.skip_faithfulness and args.skip_answer_relevance
            )

            if evaluation_enabled:
                evaluator_client = LLMClient(
                    model_name=args.evaluator_model,
                    api_key=args.evaluator_api_key
                )

            pipeline = RAGPipeline(
                retriever=retriever,
                llm_client=llm_client
            )

            for method in args.methods:
                for query_item in queries:
                    run_key = make_run_key(method, query_item["query_id"])
                    existing = checkpoint["runs"].get(run_key)

                    if (
                        existing is not None
                        and existing.get("status") in ("completed", "error")
                        and not args.retry_errors
                    ):
                        continue

                    execute_one_run(
                        method=method,
                        query_item=query_item,
                        pipeline=pipeline,
                        evaluator_client=evaluator_client,
                        args=args,
                        checkpoint=checkpoint,
                        checkpoint_path=checkpoint_path
                    )

                    # 每次运行完成后上报一次真实进度。
                    completed_runs = sum(
                        record.get("status") in ("completed", "error")
                        and record.get("method") in args.methods
                        for record in checkpoint["runs"].values()
                    )

                    _emit(
                        event_callback,
                        "runs_progress",
                        "progress",
                        message=(
                            f"已完成 {completed_runs}/{expected_runs} "
                            f"（{method} :: {query_item['query_id']}）"
                        ),
                        data={
                            "completed": completed_runs,
                            "expected": expected_runs,
                            "method": method,
                            "query_id": query_item["query_id"],
                        },
                    )

        finally:
            if llm_client is not None:
                llm_client.close()
            if evaluator_client is not None:
                evaluator_client.close()

    _emit(
        event_callback,
        "summarize",
        "started",
        message="开始汇总实验报告。",
    )

    report = build_report(
        checkpoint=checkpoint,
        queries=queries,
        methods=args.methods,
        top_k=args.top_k
    )

    _emit(
        event_callback,
        "summarize",
        "completed",
        message="实验报告汇总完成。",
        data={
            "experiment_status": report["experiment_info"]["status"],
        },
    )

    save_json_atomic(output_path, report)

    _emit(
        event_callback,
        "report_export",
        "completed",
        message="实验报告已保存。",
        data={
            "output_path": str(output_path.resolve()),
            "checkpoint_path": str(checkpoint_path.resolve()),
        },
    )

    return report


def main() -> None:
    """执行批量 RAG 实验；逐题结果写入文件，终端只显示保存路径。"""

    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")

    args = build_parser().parse_args()
    validate_args(args)

    api_key = os.environ.get(args.api_key_env)
    if not api_key:
        raise RuntimeError(f"未找到环境变量：{args.api_key_env}")

    evaluation_enabled = not (
        args.skip_faithfulness and args.skip_answer_relevance
    )

    evaluator_api_key = None
    evaluator_model = None

    if evaluation_enabled:
        evaluator_api_key = os.environ.get(args.evaluator_api_key_env)
        evaluator_model = (
            args.evaluator_model
            or os.environ.get("OPENAI_EVALUATOR_MODEL")
        )

        if not evaluator_api_key:
            raise RuntimeError(
                f"未找到评估模型 API Key 环境变量：{args.evaluator_api_key_env}"
            )

        if not evaluator_model:
            raise RuntimeError("未配置 OPENAI_EVALUATOR_MODEL 或 --evaluator-model。")

    evaluator_reasoning_effort = (
        args.evaluator_reasoning_effort
        or os.environ.get("OPENAI_EVALUATOR_REASONING_EFFORT")
        or None
    )
    args.evaluator_reasoning_effort = evaluator_reasoning_effort

    if (
        evaluator_reasoning_effort is not None
        and evaluator_reasoning_effort not in EVALUATOR_REASONING_EFFORT_CHOICES
    ):
        raise ValueError(
            "评估模型推理强度不受支持："
            f"{evaluator_reasoning_effort}。"
        )

    output_path = Path(args.output)
    checkpoint_path = (
        Path(args.checkpoint)
        if args.checkpoint
        else output_path.with_name(
            output_path.stem + "_checkpoint.json"
        )
    )

    config = {
        "chunks": args.chunks,
        "embeddings": args.embeddings,
        "evaluation": args.evaluation,
        "methods": args.methods,
        "top_k": args.top_k,
        "candidate_k": args.candidate_k,
        "rrf_k": args.rrf_k,
        "max_context_chars": args.max_context_chars,
        "max_context_chunks": args.max_context_chunks,
        "llm_model": args.llm_model,
        "base_url": args.base_url,
        "api_key_env": args.api_key_env,
        "api_key": api_key,
        "max_tokens": args.max_tokens,
        "evaluator_model": evaluator_model,
        "evaluator_api_key_env": args.evaluator_api_key_env,
        "evaluator_api_key": evaluator_api_key,
        "evaluator_reasoning_effort": evaluator_reasoning_effort,
        "evaluator_max_completion_tokens": (
            args.evaluator_max_completion_tokens
        ),
        "skip_faithfulness": args.skip_faithfulness,
        "skip_answer_relevance": args.skip_answer_relevance,
        "limit": args.limit,
        "output": str(output_path),
        "checkpoint": str(checkpoint_path),
        "resume": args.resume,
        "retry_errors": args.retry_errors,
        "overwrite_checkpoint": args.overwrite_checkpoint,
    }

    execute_batch_experiment(config)

    # 按要求，终端不打印逐题回答、评估详情或指标汇总，只显示文件路径。
    print(f"实验报告保存路径：{output_path.resolve()}")
    print(f"断点文件保存路径：{checkpoint_path.resolve()}")


if __name__ == "__main__":
    main()
