"""RAG 主流程：协调检索、证据组织、Prompt 和 LLM 回答。"""

from collections.abc import Callable
from typing import Any, Protocol

from src.config import DEFAULT_CONFIG

from src.retrieval.hybrid import (
    DEFAULT_CANDIDATE_K,
    DEFAULT_RRF_K,
)
from src.rag.context_builder import (
    build_context,
    DEFAULT_MAX_CHARS,
    DEFAULT_MAX_CHUNKS,
    DEFAULT_MIN_OVERLAP,
)
from src.rag.prompt_builder import (
    build_prompt,
    NO_EVIDENCE_RESPONSE,
)
from src.rag.llm_client import LLMClient
from src.rag.citation_validator import validate_citations


DEFAULT_RETRIEVAL_METHOD = DEFAULT_CONFIG.retrieval.method
DEFAULT_TOP_K = DEFAULT_CONFIG.retrieval.top_k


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


class RetrieverProtocol(Protocol):
    """RAG 主流程依赖的统一检索器接口。"""

    def search(
        self,
        query: str,
        method: str,
        top_k: int,
        candidate_k: int,
        rrf_k: int,
        document_ids: list[str] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[dict[str, Any]]:
        """根据问题返回统一格式的检索结果。"""
        ...


class RAGPipeline:
    """统一管理 RAG 问答流程。"""

    def __init__(
        self,
        retriever: RetrieverProtocol,
        llm_client: LLMClient | None = None,
    ) -> None:
        """初始化 RAG 主流程。

        参数：
            retriever：实现统一 search 接口的检索器。
            llm_client：可选的 LLM 客户端。
        """

        if not callable(getattr(retriever, "search", None)):
            raise ValueError("retriever 必须提供 search 方法。")

        if llm_client is not None and not callable(
            getattr(llm_client, "generate", None)
        ):
            raise ValueError("llm_client 必须提供 generate 方法。")

        self.retriever = retriever
        self.llm_client = llm_client

    def prepare(
        self,
        query: str,
        method: str = DEFAULT_RETRIEVAL_METHOD,
        top_k: int = DEFAULT_TOP_K,
        candidate_k: int = DEFAULT_CANDIDATE_K,
        rrf_k: int = DEFAULT_RRF_K,
        max_context_chars: int = DEFAULT_MAX_CHARS,
        max_context_chunks: int = DEFAULT_MAX_CHUNKS,
        min_overlap: int = DEFAULT_MIN_OVERLAP,
        document_ids: list[str] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """执行检索、证据组织和 Prompt 构建。

        参数：
            query：用户问题。
            method：检索方法。
            top_k：检索结果数量。
            candidate_k：混合检索候选数量。
            rrf_k：RRF 融合参数。
            max_context_chars：上下文最大字符数。
            max_context_chunks：最多使用的证据数量。
            min_overlap：文本重叠判断的最小字符数。
            document_ids：限定检索的文档 ID 列表。
            event_callback：可选事件回调，接收 retrieval /
                context_building / prompt_building 阶段事件；
                默认 None 时行为与旧版本完全一致。

        返回：
            query：处理后的用户问题。
            retrieval_method：实际使用的检索方法。
            retrieval_results：原始检索结果。
            context_result：上下文构建结果。
            prompt_result：Prompt 构建结果。
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("用户问题不能为空。")

        clean_query = query.strip()

        # 构建统一检索参数。
        search_kwargs = {
            "query": clean_query,
            "method": method,
            "top_k": top_k,
            "candidate_k": candidate_k,
            "rrf_k": rrf_k,
        }

        # 只有支持文档筛选的检索器才能接收 document_ids。
        if document_ids is not None:
            if not getattr(
                self.retriever,
                "supports_document_filter",
                False,
            ):
                raise ValueError(
                    "当前检索器不支持 document_ids 文档范围筛选。"
                    "请使用 MultiDocumentRetriever。"
                )

            search_kwargs["document_ids"] = document_ids

        # 支持候选级事件的检索器可以同步接收回调。
        if event_callback is not None and getattr(
            self.retriever,
            "supports_event_callback",
            False,
        ):
            search_kwargs["event_callback"] = event_callback

        _emit(
            event_callback,
            "retrieval",
            "started",
            message="开始检索。",
            data={
                "method": method,
                "top_k": top_k,
                "document_ids": (
                    document_ids if document_ids is not None else None
                ),
            },
        )

        retrieval_results = self.retriever.search(**search_kwargs)

        _emit(
            event_callback,
            "retrieval",
            "completed",
            message="检索完成。",
            data={
                "method": method,
                "result_count": len(retrieval_results),
                "top_score": (
                    retrieval_results[0].get("score")
                    if retrieval_results
                    else None
                ),
            },
        )

        _emit(
            event_callback,
            "context_building",
            "started",
            message="开始组织上下文证据。",
            data={
                "max_chars": max_context_chars,
                "max_chunks": max_context_chunks,
            },
        )

        context_result = build_context(
            retrieval_results=retrieval_results,
            max_chars=max_context_chars,
            max_chunks=max_context_chunks,
            min_overlap=min_overlap,
        )

        _emit(
            event_callback,
            "context_building",
            "completed",
            message="上下文构建完成。",
            data={
                "evidence_count": len(context_result["evidences"]),
                "used_chars": context_result["used_chars"],
                "truncated": context_result["truncated"],
            },
        )

        _emit(
            event_callback,
            "prompt_building",
            "started",
            message="开始构建 Prompt。",
        )

        prompt_result = build_prompt(
            query=clean_query,
            context_result=context_result,
        )

        _emit(
            event_callback,
            "prompt_building",
            "completed",
            message="Prompt 构建完成。",
            data={
                "has_evidence": prompt_result["has_evidence"],
                "evidence_ids": prompt_result["evidence_ids"],
            },
        )

        return {
            "query": clean_query,
            "retrieval_method": method,
            "retrieval_results": retrieval_results,
            "context_result": context_result,
            "prompt_result": prompt_result,
        }

    def ask(
        self,
        query: str,
        method: str = DEFAULT_RETRIEVAL_METHOD,
        top_k: int = DEFAULT_TOP_K,
        candidate_k: int = DEFAULT_CANDIDATE_K,
        rrf_k: int = DEFAULT_RRF_K,
        max_context_chars: int = DEFAULT_MAX_CHARS,
        max_context_chunks: int = DEFAULT_MAX_CHUNKS,
        min_overlap: int = DEFAULT_MIN_OVERLAP,
        temperature: float | None = None,
        max_tokens: int | None = None,
        document_ids: list[str] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """执行完整 RAG 问答并验证回答中的证据引用。

        参数：
            query：用户问题。
            method：检索方法。
            top_k：检索结果数量。
            candidate_k：混合检索候选数量。
            rrf_k：RRF 融合参数。
            max_context_chars：上下文最大字符数。
            max_context_chunks：最多使用的证据数量。
            min_overlap：文本重叠阈值。
            temperature：模型生成温度。
            max_tokens：最大生成 Token 数。
            document_ids：限定检索的文档 ID 列表。
            event_callback：可选事件回调，在 prepare() 的基础上
                追加 llm_generation / citation_validation 阶段事件；
                默认 None 时行为与旧版本完全一致。

        返回：
            包含回答、检索结果、证据来源、
            引用验证结果和模型运行信息的字典。
        """

        # 将文档筛选条件传递给 prepare。
        prepared = self.prepare(
            query=query,
            method=method,
            top_k=top_k,
            candidate_k=candidate_k,
            rrf_k=rrf_k,
            max_context_chars=max_context_chars,
            max_context_chunks=max_context_chunks,
            min_overlap=min_overlap,
            document_ids=document_ids,
            event_callback=event_callback,
        )

        retrieval_results = prepared["retrieval_results"]
        context_result = prepared["context_result"]
        prompt_result = prepared["prompt_result"]

        result = {
            "query": prepared["query"],
            "retrieval_method": prepared["retrieval_method"],
            "retrieval_results": retrieval_results,
            "context": context_result["context"],
            "evidences": context_result["evidences"],
            "available_evidence_ids": prompt_result["evidence_ids"],
            "context_used_chars": context_result["used_chars"],
            "context_truncated": context_result["truncated"],
            "citation_check": None,
        }

        # 没有可用证据时不调用 LLM。
        if not prompt_result["has_evidence"]:
            status = (
                "no_evidence"
                if not retrieval_results
                else "no_usable_context"
            )

            _emit(
                event_callback,
                "llm_generation",
                "skipped",
                message="没有可用证据，跳过 LLM 生成。",
                data={"reason": status},
            )

            _emit(
                event_callback,
                "citation_validation",
                "skipped",
                message="未生成回答，跳过引用校验。",
                data={"reason": status},
            )

            result.update({
                "answer": NO_EVIDENCE_RESPONSE,
                "status": status,
                "citation_check": {
                    "status": "not_applicable",
                    "reason": "no_usable_evidence",
                },
                "model": None,
                "finish_reason": None,
                "usage": None,
            })

            return result

        if self.llm_client is None:
            raise RuntimeError(
                "尚未配置 LLM 客户端，无法生成回答。"
                "可以先使用 prepare() 检查检索和 Prompt。"
            )

        _emit(
            event_callback,
            "llm_generation",
            "started",
            message="开始调用 LLM 生成回答。",
        )

        generation_result = self.llm_client.generate(
            messages=prompt_result["messages"],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        if not isinstance(generation_result, dict):
            raise RuntimeError("LLM 返回的数据格式不正确。")

        answer = generation_result.get("answer")

        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("LLM 未返回有效回答。")

        answer = answer.strip()

        _emit(
            event_callback,
            "llm_generation",
            "completed",
            message="LLM 生成完成。",
            data={
                "model": generation_result.get("model"),
                "finish_reason": generation_result.get("finish_reason"),
                "usage": generation_result.get("usage"),
            },
        )

        _emit(
            event_callback,
            "citation_validation",
            "started",
            message="开始校验回答中的证据引用。",
        )

        citation_result = validate_citations(
            answer=answer,
            evidences=result["evidences"],
        )

        _emit(
            event_callback,
            "citation_validation",
            "completed",
            message="引用校验完成。",
            data={
                "status": citation_result["status"],
                "citation_count": citation_result["citation_count"],
                "invalid_ids": citation_result["invalid_ids"],
            },
        )

        result.update({
            "answer": answer,
            "status": "generated",
            "citation_check": citation_result,
            "model": generation_result.get("model"),
            "finish_reason": generation_result.get("finish_reason"),
            "usage": generation_result.get("usage"),
        })

        return result
