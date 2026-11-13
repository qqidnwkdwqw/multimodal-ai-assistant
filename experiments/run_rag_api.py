
# RAG 实验入口：加载文档检索器，调用真实 LLM 并记录问答结果

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

from src.retrieval.embedding import DEVICE, load_embedding_model
from src.retrieval.retriever import UnifiedRetriever
from src.rag.llm_client import LLMClient
from src.rag.rag_pipeline import RAGPipeline
from src.rag.faithfulness_evaluator import (
    evaluate_faithfulness
)
from src.rag.answer_relevance_evaluator import (
    evaluate_answer_relevance
)


# GPT-6.1 Sol 支持的推理强度取值
# 不传时使用模型默认值 medium
EVALUATOR_REASONING_EFFORT_CHOICES = {
    "low",
    "medium",
    "high",
    "xhigh",
    "max"
}


def load_json(path: str) -> dict:
    """读取 JSON 文件，并检查顶层数据结构。

    参数：
        path：JSON 文件路径。

    返回：
        文件对应的字典数据。
    """

    # 使用 UTF-8 读取，避免中文乱码
    data = json.loads(
        Path(path).read_text(encoding="utf-8")
    )

    if not isinstance(data, dict):
        raise ValueError(f"JSON 顶层必须是字典：{path}")

    return data


def create_retriever(args: argparse.Namespace) -> UnifiedRetriever:
    """根据检索方式初始化统一检索器。

    参数：
        args：命令行配置。

    返回：
        已初始化的 UnifiedRetriever。
    """

    # 所有检索方式都需要原始文本块
    chunk_result = load_json(args.chunks)

    # BM25 不依赖 Embedding 模型
    if args.method == "bm25":
        return UnifiedRetriever(
            chunk_result=chunk_result
        )

    # BGE 和 Hybrid 需要已有文档向量
    embedded_result = load_json(args.embeddings)

    # 查询必须使用生成文档向量时的模型
    model_name = embedded_result["embedding_info"]["model_name"]

    # 模型只加载一次，后续由检索器复用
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
    """定义实验参数，支持更换问题、数据和模型。"""

    parser = argparse.ArgumentParser(
        description="使用真实 LLM API 运行单次 RAG 问答"
    )

    # 数据来源不固定，可换成其他文档
    parser.add_argument(
        "--chunks",
        default="data/processed/operating_systems_sample_chunks.json"
    )

    parser.add_argument(
        "--embeddings",
        default="data/processed/operating_systems_sample_chunks_embeddings.json"
    )

    # 支持三种已有的检索方式
    parser.add_argument(
        "--method",
        choices=["bge", "bm25", "hybrid_rrf"],
        default="bm25"
    )

    # 不传问题时，运行时交互输入
    parser.add_argument("--query", default=None)

    # 检索和上下文参数
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--candidate-k", type=int, default=20)
    parser.add_argument("--max-context-chars", type=int, default=4000)
    parser.add_argument("--max-context-chunks", type=int, default=3)

    # LLM 服务配置
    parser.add_argument("--llm-model", default="deepseek-flash")
    parser.add_argument(
        "--base-url",
        default="https://api.deepseek.com"
    )
    parser.add_argument(
        "--api-key-env",
        default="DEEPSEEK_API_KEY"
    )
    parser.add_argument("--max-tokens", type=int, default=4096)

    # 忠实度评估模型配置
    parser.add_argument(
        "--evaluator-model",
        default=None
    )

    parser.add_argument(
        "--evaluator-api-key-env",
        default="OPENAI_API_KEY"
    )

    parser.add_argument(
        "--evaluator-reasoning-effort",
        default=None
    )

    parser.add_argument(
        "--evaluator-max-completion-tokens",
        type=int,
        default=4096
    )

    # 允许单独运行 RAG，不执行忠实度评估
    parser.add_argument(
        "--skip-faithfulness",
        action="store_true"
    )

    # 允许单独跳过回答相关性评估
    parser.add_argument(
        "--skip-answer-relevance",
        action="store_true",
        help="跳过回答相关性评估"
    )

    # 仅在指定路径时保存实验结果
    parser.add_argument("--output", default=None)

    return parser


def main() -> None:
    """执行单次真实 RAG 问答，并输出实验结果。"""

    # 先加载 .env，再解析命令行参数
    project_root = Path(__file__).resolve().parents[1]

    load_dotenv(project_root / ".env")

    args = build_parser().parse_args()

    # 读取 DeepSeek API Key
    api_key = os.environ.get(args.api_key_env)

    if not api_key:
        raise RuntimeError(
            f"未找到环境变量：{args.api_key_env}"
        )

    # 只要有一个评估模块启用，就需要 GPT 客户端
    evaluation_enabled = not (
        args.skip_faithfulness
        and args.skip_answer_relevance
    )

    evaluator_api_key = None
    evaluator_model = None

    if evaluation_enabled:

        evaluator_api_key = os.environ.get(
            args.evaluator_api_key_env
        )

        evaluator_model = (
            args.evaluator_model
            or os.environ.get("OPENAI_EVALUATOR_MODEL")
        )

        if not evaluator_api_key:
            raise RuntimeError(
                "未找到 OPENAI_API_KEY。"
            )

        if not evaluator_model:
            raise RuntimeError(
                "未配置 OPENAI_EVALUATOR_MODEL。"
            )

    # 读取可选推理强度配置
    evaluator_reasoning_effort = (
        args.evaluator_reasoning_effort
        or os.environ.get("OPENAI_EVALUATOR_REASONING_EFFORT")
        or None
    )

    # 检查推理强度是否在评估模型支持范围内
    # 不传时保持模型默认值，不做任何检查
    if (
        evaluation_enabled
        and evaluator_reasoning_effort is not None
        and evaluator_reasoning_effort
        not in EVALUATOR_REASONING_EFFORT_CHOICES
    ):
        raise ValueError(
            "evaluator_reasoning_effort 不受评估模型支持："
            f"{evaluator_reasoning_effort}。"
            "可选值：low、medium、high、xhigh、max。"
        )

    # 优先使用命令行问题，否则交互输入
    query = args.query

    if query is None:
        query = input("请输入问题：").strip()

    if not query or not query.strip():
        raise ValueError("问题不能为空。")

    # 在初始化模型之前检查实验参数
    if args.top_k <= 0:
        raise ValueError("top_k 必须是正整数。")

    if args.max_tokens <= 0:
        raise ValueError("max_tokens 必须是正整数。")

    if args.evaluator_max_completion_tokens <= 0:
        raise ValueError(
            "evaluator_max_completion_tokens 必须是正整数。"
        )

    if args.method == "hybrid_rrf":
        if args.candidate_k < args.top_k:
            raise ValueError("candidate_k 不能小于 top_k。")

    print(f"\n检索方法：{args.method}")
    print(f"LLM 模型：{args.llm_model}")

    # 初始化检索器及其索引
    retriever = create_retriever(args)

    # 客户端先初始化为 None
    # 初始化过程全部放在 try 内，确保 finally 能够正确释放
    llm_client = None
    evaluator_client = None

    # 分别记录 RAG 生成和评估耗时
    rag_elapsed_seconds = 0.0

    faithfulness_elapsed_seconds = 0.0

    answer_relevance_elapsed_seconds = 0.0

    evaluation_elapsed_seconds = 0.0

    try:

        # 初始化 DeepSeek 客户端：负责 RAG 回答生成
        llm_client = LLMClient(
            model_name=args.llm_model,
            api_key=api_key,
            base_url=args.base_url
        )

        # 初始化 GPT 客户端：负责两个评估模块
        # 使用 LLMClient 默认的 OpenAI 官方 API 地址
        if evaluation_enabled:
            evaluator_client = LLMClient(
                model_name=evaluator_model,
                api_key=evaluator_api_key
            )

        # 将检索器和 LLM 交给 RAG 主流程
        pipeline = RAGPipeline(
            retriever=retriever,
            llm_client=llm_client
        )

        rag_start = time.perf_counter()

        # 完整执行检索、Prompt 和回答生成
        result = pipeline.ask(
            query=query,
            method=args.method,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            max_context_chars=args.max_context_chars,
            max_context_chunks=args.max_context_chunks,
            max_tokens=args.max_tokens
        )

        rag_elapsed_seconds = (
            time.perf_counter() - rag_start
        )

        # GPT 忠实度评估
        if args.skip_faithfulness:

            faithfulness_result = {
                "status": "skipped",
                "reason": "评估功能已关闭。"
            }

        elif result["status"] != "generated":

            faithfulness_result = {
                "status": "not_applicable",
                "reason": "RAG 未成功生成回答。"
            }

        else:

            evaluation_start = time.perf_counter()

            try:
                faithfulness_result = evaluate_faithfulness(
                    answer=result["answer"],
                    evidences=result["evidences"],
                    llm_client=evaluator_client,
                    temperature=None,
                    max_completion_tokens=(
                        args.evaluator_max_completion_tokens
                    ),
                    reasoning_effort=(
                        evaluator_reasoning_effort
                    )
                )

            except Exception as error:

                # 评估失败不能丢失已经生成的回答
                faithfulness_result = {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "error": str(error)
                }

            finally:
                faithfulness_elapsed_seconds = (
                    time.perf_counter() - evaluation_start
                )

        result["faithfulness_evaluation"] = (
            faithfulness_result
        )

        # GPT 回答相关性评估
        if args.skip_answer_relevance:

            answer_relevance_result = {
                "status": "skipped",
                "reason": "评估功能已关闭。"
            }

        elif result["status"] != "generated":

            answer_relevance_result = {
                "status": "not_applicable",
                "reason": "RAG 未成功生成回答。"
            }

        else:

            relevance_start = time.perf_counter()

            try:
                answer_relevance_result = (
                    evaluate_answer_relevance(
                        query=query,
                        answer=result["answer"],
                        llm_client=evaluator_client,
                        temperature=None,
                        max_completion_tokens=(
                            args.evaluator_max_completion_tokens
                        ),
                        reasoning_effort=(
                            evaluator_reasoning_effort
                        )
                    )
                )

            except Exception as error:

                # 相关性评估失败不能影响其他评估结果
                answer_relevance_result = {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "error": str(error)
                }

            finally:
                answer_relevance_elapsed_seconds = (
                    time.perf_counter() - relevance_start
                )

        result["answer_relevance_evaluation"] = (
            answer_relevance_result
        )

        # 汇总两个评估模块的耗时
        evaluation_elapsed_seconds = (
            faithfulness_elapsed_seconds
            + answer_relevance_elapsed_seconds
        )

    finally:
        # 无论成功与否都关闭网络连接
        # 分别检查客户端是否成功初始化，再决定是否关闭
        if llm_client is not None:
            llm_client.close()

        if evaluator_client is not None:
            evaluator_client.close()

    # 输出最终回答
    print("\n========== RAG 回答 ==========")
    print(result["answer"])

    # 显示模型使用的证据来源
    print("\n========== 检索证据 ==========")

    for evidence in result["evidences"]:
        print(
            f"[{evidence['evidence_id']}] "
            f"{evidence['document_filename']} "
            f"第 {evidence['page_number']} 页"
        )
        print(f"文本块：{evidence['chunk_id']}")

    # 输出实验运行信息
    print("\n========== 运行信息 ==========")
    print("状态：", result["status"])
    print("模型：", result["model"])
    print("结束原因：", result["finish_reason"])
    print("Token 用量：", result["usage"])
    print(
        "耗时（秒）：",
        round(
            rag_elapsed_seconds + evaluation_elapsed_seconds,
            2
        )
    )
    print("引用检查：", result["citation_check"])

    # 输出忠实度评估结果
    print("\n========== Faithfulness 评估 ==========")

    faithfulness = result["faithfulness_evaluation"]

    print("评估状态：", faithfulness["status"])

    if faithfulness["status"] == "evaluated":

        print(
            "Faithfulness Score：",
            faithfulness["faithfulness_score"]
        )

        print("事实陈述总数：", faithfulness["claim_count"])

        print(
            "得到证据支持：",
            faithfulness["supported_claim_count"]
        )

        print(
            "缺乏证据支持：",
            faithfulness["unsupported_claim_count"]
        )

        for index, claim in enumerate(
            faithfulness["claims"],
            start=1
        ):
            print(f"\n事实陈述 {index}：{claim['claim']}")
            print("是否支持：", claim["supported"])
            print("支持证据：", claim["evidence_ids"])
            print("判断理由：", claim["reason"])

        print("评估模型：", faithfulness["model"])
        print("评估 Token 用量：", faithfulness["usage"])

    elif faithfulness["status"] == "error":

        print("评估失败：", faithfulness["error"])

    # 输出回答相关性评估结果
    print("\n========== Answer Relevance 评估 ==========")

    relevance = result["answer_relevance_evaluation"]

    print("评估状态：", relevance["status"])

    if relevance["status"] == "evaluated":

        print(
            "Answer Relevance Score：",
            relevance["answer_relevance_score"]
        )

        print(
            "原始评分：",
            relevance["raw_score"],
            "/",
            relevance["max_score"]
        )

        print("评分理由：", relevance["reason"])

        print("已覆盖内容：", relevance["covered_aspects"])

        print("遗漏内容：", relevance["missing_aspects"])

        print("无关内容：", relevance["off_topic_content"])

        print("评估模型：", relevance["model"])

        print("Token 用量：", relevance["usage"])

    elif relevance["status"] == "error":

        print("评估失败：", relevance["error"])

    # 保存结果属于可选操作
    if args.output:
        output_path = Path(args.output)

        # 自动创建报告目录
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        report = {
            "experiment_info": {
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "retrieval_method": args.method,
                "llm_model": args.llm_model,
                "base_url": args.base_url,
                "chunks_path": args.chunks,
                "embeddings_path": (
                    args.embeddings
                    if args.method != "bm25"
                    else None
                ),
                "top_k": args.top_k,
                "candidate_k": (
                    args.candidate_k
                    if args.method == "hybrid_rrf"
                    else None
                ),
                "max_context_chars": args.max_context_chars,
                "max_context_chunks": args.max_context_chunks,
                "max_tokens": args.max_tokens,
                "evaluator_model": evaluator_model,
                "evaluator_reasoning_effort": (
                    evaluator_reasoning_effort
                ),
                "faithfulness_enabled": (
                    not args.skip_faithfulness
                ),
                "answer_relevance_enabled": (
                    not args.skip_answer_relevance
                ),
                "rag_elapsed_seconds": rag_elapsed_seconds,
                "faithfulness_elapsed_seconds": (
                    faithfulness_elapsed_seconds
                ),
                "answer_relevance_elapsed_seconds": (
                    answer_relevance_elapsed_seconds
                ),
                "evaluation_elapsed_seconds": (
                    evaluation_elapsed_seconds
                ),
                "elapsed_seconds": (
                    rag_elapsed_seconds
                    + evaluation_elapsed_seconds
                )
            },
            "result": result
        }

        # 不保存 API Key
        output_path.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        print(f"\n实验报告：{output_path.resolve()}")


if __name__ == "__main__":
    main()
