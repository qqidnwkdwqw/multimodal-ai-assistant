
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

    # 仅在指定路径时保存实验结果
    parser.add_argument("--output", default=None)

    return parser


def main() -> None:
    """执行单次真实 RAG 问答，并输出实验结果。"""

    args = build_parser().parse_args()

    # 读取项目根目录的 .env 配置
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")

    # 从环境变量获取 DeepSeek API Key
    api_key = os.environ.get(args.api_key_env)

    if not api_key:
        raise RuntimeError(
            f"未找到环境变量：{args.api_key_env}"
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

    if args.method == "hybrid_rrf":
        if args.candidate_k < args.top_k:
            raise ValueError("candidate_k 不能小于 top_k。")

    # API Key 只从环境变量读取
    api_key = os.environ.get(args.api_key_env)

    if not api_key:
        raise RuntimeError(
            f"未找到环境变量：{args.api_key_env}"
        )

    print(f"\n检索方法：{args.method}")
    print(f"LLM 模型：{args.llm_model}")

    # 初始化检索器及其索引
    retriever = create_retriever(args)

    # 初始化真实模型客户端
    llm_client = LLMClient(
        model_name=args.llm_model,
        api_key=api_key,
        base_url=args.base_url
    )

    # 将检索器和 LLM 交给 RAG 主流程
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_client=llm_client
    )

    start_time = time.perf_counter()

    try:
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

    finally:
        # 无论成功与否都关闭网络连接
        llm_client.close()

    elapsed_seconds = time.perf_counter() - start_time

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
    print("耗时（秒）：", round(elapsed_seconds, 2))
    print("引用检查：", result["citation_check"])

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
                "elapsed_seconds": elapsed_seconds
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
