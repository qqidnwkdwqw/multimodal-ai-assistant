
# RAG 主流程模块：串联检索、证据组织、Prompt 构建和 LLM 回答生成

from typing import Any

from src.retrieval.retriever import UnifiedRetriever
from src.retrieval.hybrid import (
    DEFAULT_CANDIDATE_K,
    DEFAULT_RRF_K
)
from src.rag.context_builder import (
    build_context,
    DEFAULT_MAX_CHARS,
    DEFAULT_MAX_CHUNKS,
    DEFAULT_MIN_OVERLAP
)
from src.rag.prompt_builder import (
    build_prompt,
    NO_EVIDENCE_RESPONSE
)
from src.rag.llm_client import LLMClient


# 默认使用混合检索
DEFAULT_RETRIEVAL_METHOD = "hybrid_rrf"

# 默认返回前五条检索结果
DEFAULT_TOP_K = 5


class RAGPipeline:
    """统一管理 RAG 问答流程。

    检索器和 LLM 客户端由外部初始化。
    当前模块只负责协调各模块，不重复实现底层算法。
    """

    def __init__(
        self,
        retriever: UnifiedRetriever,
        llm_client: LLMClient | None = None
    ) -> None:
        """初始化 RAG 主流程。

        参数：
            retriever：已经初始化的统一检索器。
            llm_client：可选的 LLM 客户端。

        说明：
            不提供 LLM 客户端时，仍可调用 prepare()。
            执行实际回答生成时，需要提供 LLM 客户端。
        """

        # 检索器必须提供 search 方法
        if not callable(getattr(retriever, "search", None)):
            raise ValueError("retriever 必须提供 search 方法。")

        # LLM 客户端必须提供 generate 方法
        if llm_client is not None and not callable(
            getattr(llm_client, "generate", None)
        ):
            raise ValueError(
                "llm_client 必须提供 generate 方法。"
            )

        # 保存检索器，复用已加载的模型和索引
        self.retriever = retriever

        # 保存 LLM 客户端，可暂时不配置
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
        min_overlap: int = DEFAULT_MIN_OVERLAP
    ) -> dict[str, Any]:
        """执行检索、证据组织和 Prompt 构建。

        参数：
            query：用户输入的问题。
            method：检索方法，支持 bge、bm25、hybrid_rrf。
            top_k：检索结果数量。
            candidate_k：混合检索的候选数量。
            rrf_k：RRF 融合参数。
            max_context_chars：上下文最大字符数。
            max_context_chunks：最多使用的证据数量。
            min_overlap：文本重叠判断的最小字符数。

        返回：
            query：原始问题，已去除首尾空白。
            retrieval_method：实际使用的检索方法。
            retrieval_results：原始检索结果。
            context_result：Context Builder 的输出。
            prompt_result：Prompt Builder 的输出。
        """

        # 检查用户问题
        if not isinstance(query, str) or not query.strip():
            raise ValueError("用户问题不能为空。")

        # 去除问题两端的空白
        clean_query = query.strip()

        # 第一步：使用指定检索器查询文本块
        retrieval_results = self.retriever.search(
            query=clean_query,
            method=method,
            top_k=top_k,
            candidate_k=candidate_k,
            rrf_k=rrf_k
        )

        # 第二步：整理检索结果，生成带编号的证据
        context_result = build_context(
            retrieval_results=retrieval_results,
            max_chars=max_context_chars,
            max_chunks=max_context_chunks,
            min_overlap=min_overlap
        )

        # 第三步：将问题和证据构造成 LLM 消息
        prompt_result = build_prompt(
            query=clean_query,
            context_result=context_result
        )

        # 只准备模型输入，不执行 LLM 调用
        return {
            "query": clean_query,
            "retrieval_method": method,
            "retrieval_results": retrieval_results,
            "context_result": context_result,
            "prompt_result": prompt_result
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
        max_tokens: int | None = None
    ) -> dict[str, Any]:
        """执行完整 RAG 问答。

        参数：
            query：用户输入的问题。
            method：检索方法。
            top_k：检索结果数量。
            candidate_k：混合检索的候选数量。
            rrf_k：RRF 融合参数。
            max_context_chars：上下文最大字符数。
            max_context_chunks：最多使用的证据数量。
            min_overlap：文本重叠阈值。
            temperature：可选的 LLM 生成参数。
            max_tokens：可选的最大生成 Token 数。

        返回：
            包含回答、执行状态、检索结果、
            证据来源、模型信息及 Token 用量的字典。
        """

        # 复用 prepare，避免重复实现检索和 Prompt 逻辑
        prepared = self.prepare(
            query=query,
            method=method,
            top_k=top_k,
            candidate_k=candidate_k,
            rrf_k=rrf_k,
            max_context_chars=max_context_chars,
            max_context_chunks=max_context_chunks,
            min_overlap=min_overlap
        )

        # 获取各模块输出
        retrieval_results = prepared["retrieval_results"]
        context_result = prepared["context_result"]
        prompt_result = prepared["prompt_result"]

        # 整理统一返回字段
        # 这些字段不依赖具体的 LLM 服务
        result = {
            "query": prepared["query"],
            "retrieval_method": prepared["retrieval_method"],
            "retrieval_results": retrieval_results,
            "context": context_result["context"],
            "evidences": context_result["evidences"],
            "available_evidence_ids": prompt_result["evidence_ids"],
            "context_used_chars": context_result["used_chars"],
            "context_truncated": context_result["truncated"],
            "citation_check": "not_performed"
        }

        # 第四步：判断是否存在可用证据
        if not prompt_result["has_evidence"]:

            # 区分检索失败和上下文预算不足
            status = (
                "no_evidence"
                if not retrieval_results
                else "no_usable_context"
            )

            # 没有可用证据时，直接返回预设提示
            # 避免无意义地调用大语言模型
            result.update({
                "answer": NO_EVIDENCE_RESPONSE,
                "status": status,
                "model": None,
                "finish_reason": None,
                "usage": None
            })

            return result

        # 有证据时，需要已配置的 LLM 客户端
        if self.llm_client is None:
            raise RuntimeError(
                "尚未配置 LLM 客户端，无法生成回答。"
                "可以先使用 prepare() 检查检索和 Prompt。"
            )

        # 第五步：发送消息并生成回答
        generation_result = self.llm_client.generate(
            messages=prompt_result["messages"],
            temperature=temperature,
            max_tokens=max_tokens
        )

        # 检查模型客户端的返回格式
        if not isinstance(generation_result, dict):
            raise RuntimeError("LLM 返回的数据格式不正确。")

        answer = generation_result.get("answer")

        # 不接受空回答
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("LLM 未返回有效回答。")

        # 第六步：合并回答和模型运行信息
        result.update({
            "answer": answer.strip(),
            "status": "generated",
            "model": generation_result.get("model"),
            "finish_reason": generation_result.get(
                "finish_reason"
            ),
            "usage": generation_result.get("usage")
        })

        return result
