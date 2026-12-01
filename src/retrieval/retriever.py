
# 统一检索接口：封装 BGE、BM25 和 RRF 混合检索，提供一致的调用方式

from collections.abc import Callable
from typing import Any

from src.config import DEFAULT_CONFIG
from src.retrieval.similarity import search_chunks as bge_search_chunks
from src.retrieval.bm25 import (
    build_bm25_index,
    search_chunks as bm25_search_chunks
)
from src.retrieval.hybrid import (
    reciprocal_rank_fusion,
    validate_corpus_compatibility
)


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


class UnifiedRetriever:
    """统一管理三种检索方法，复用模型和索引。"""

    # 对外提供的检索方法名称
    SUPPORTED_METHODS = ("bge", "bm25", "hybrid_rrf")

    # 是否支持通过 search() 的 event_callback 接收候选级阶段事件
    supports_event_callback = True

    def __init__(
        self,
        chunk_result: dict[str, Any],
        embedded_result: dict[str, Any] | None = None,
        model: Any = None,
        k1: float = DEFAULT_CONFIG.retrieval.bm25_k1,
        b: float = DEFAULT_CONFIG.retrieval.bm25_b
    ) -> None:
        """初始化检索器。

        参数：
            chunk_result：原始文本分块数据。
            embedded_result：已生成向量的文本块数据。
            model：已经加载的 BGE Embedding 模型。
            k1：BM25 词频饱和参数。
            b：BM25 文档长度归一化参数。

        说明：
            BM25 可独立使用，不要求提供 BGE 模型。
            BGE 和 Hybrid 则需要模型及向量数据。
        """

        # 避免提供模型，却没有对应的文档向量
        if model is not None and embedded_result is None:
            raise ValueError(
                "提供 BGE 模型时，必须同时提供 Embedding 数据。"
            )

        # 构建一次 BM25 索引，后续查询直接复用
        self.bm25_index = build_bm25_index(
            chunk_result,
            k1=k1,
            b=b
        )

        # 保存 BGE 模型和向量数据
        self.embedded_result = embedded_result
        self.model = model

        # 两种检索器必须使用相同的原始文本
        if embedded_result is not None:
            validate_corpus_compatibility(
                embedded_result,
                self.bm25_index
            )

    def _require_bge(self) -> None:
        """检查是否具备执行 BGE 检索的条件。"""

        # 未初始化 BGE 时，允许继续使用 BM25
        if self.embedded_result is None or self.model is None:
            raise ValueError(
                "BGE 或 Hybrid 检索需要 Embedding 数据和模型。"
            )

    @staticmethod
    def _format_results(
        results: list[dict[str, Any]],
        method: str
    ) -> list[dict[str, Any]]:
        """统一不同检索器的返回字段。

        参数：
            results：原始检索结果。
            method：检索方法名称。

        返回：
            包含统一 score、score_type 等字段的结果列表。
        """

        # 三种方法对应不同的原始分数字段
        score_fields = {
            "bge": "similarity",
            "bm25": "bm25_score",
            "hybrid_rrf": "rrf_score"
        }

        # 标明分数类型，避免混淆
        score_types = {
            "bge": "cosine_similarity",
            "bm25": "bm25",
            "hybrid_rrf": "rrf"
        }

        score_field = score_fields[method]
        formatted_results = []

        for rank, result in enumerate(results, start=1):

            # 复制结果，避免修改底层检索函数的输出
            item = result.copy()

            # 检查当前方法是否返回了预期的分数
            if score_field not in item:
                raise ValueError(
                    f"{method} 结果缺少 {score_field} 字段。"
                )

            # 统一排名和主分数字段
            item["rank"] = rank
            item["score"] = float(item[score_field])

            # 标记检索方法和分数类型
            item["retrieval_method"] = method
            item["score_type"] = score_types[method]

            formatted_results.append(item)

        return formatted_results

    def search(
        self,
        query: str,
        method: str = DEFAULT_CONFIG.retrieval.method,
        top_k: int = DEFAULT_CONFIG.retrieval.top_k,
        candidate_k: int = DEFAULT_CONFIG.retrieval.candidate_k,
        rrf_k: int = DEFAULT_CONFIG.retrieval.rrf_k,
        document_ids: list[str] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[dict[str, Any]]:
        """使用指定检索方法查询文本块。

        参数：
            query：用户问题。
            method：bge、bm25 或 hybrid_rrf。
            top_k：最终返回的结果数量。
            candidate_k：Hybrid 中每个检索器的候选数量。
            rrf_k：RRF 平滑参数。
            event_callback：可选事件回调，接收候选级阶段事件
                （dense_retrieval / bm25_retrieval / rrf_fusion）；
                默认 None 时行为与旧版本完全一致。

        返回：
            按分数降序排列的统一格式结果列表。
        """

        # 检查查询内容
        if not isinstance(query, str) or not query.strip():
            raise ValueError("查询内容不能为空。")

        # 检查检索方法
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(
                f"不支持的检索方法：{method}。"
                f"可选：{self.SUPPORTED_METHODS}"
            )

        # 单语料检索器不支持文档范围筛选，避免静默忽略。
        if document_ids is not None:
            raise ValueError(
                "UnifiedRetriever 不支持 document_ids 文档范围筛选，"
                "请使用 MultiDocumentRetriever。"
            )

        # Top-K 必须为正整数
        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or top_k <= 0
        ):
            raise ValueError("top_k 必须是正整数。")

        # BGE：直接使用已有向量和模型
        if method == "bge":

            self._require_bge()

            _emit(
                event_callback,
                "dense_retrieval",
                "started",
                message="开始 BGE 语义检索。",
                data={"top_k": top_k},
            )

            results = bge_search_chunks(
                query=query,
                embedded_result=self.embedded_result,
                model=self.model,
                top_k=top_k
            )

            _emit(
                event_callback,
                "dense_retrieval",
                "completed",
                message="BGE 语义检索完成。",
                data={
                    "result_count": len(results),
                    "top_similarity": (
                        results[0]["similarity"]
                        if results
                        else None
                    ),
                },
            )

        # BM25：直接使用初始化时建立的索引
        elif method == "bm25":

            _emit(
                event_callback,
                "bm25_retrieval",
                "started",
                message="开始 BM25 关键词检索。",
                data={"top_k": top_k},
            )

            results = bm25_search_chunks(
                query=query,
                bm25_index=self.bm25_index,
                top_k=top_k
            )

            _emit(
                event_callback,
                "bm25_retrieval",
                "completed",
                message="BM25 关键词检索完成。",
                data={
                    "result_count": len(results),
                    "top_score": (
                        results[0]["bm25_score"]
                        if results
                        else None
                    ),
                },
            )

        # Hybrid：分别检索候选，再进行 RRF 融合
        else:

            self._require_bge()

            # 候选数量不能小于最终返回数量
            if (
                isinstance(candidate_k, bool)
                or not isinstance(candidate_k, int)
                or candidate_k < top_k
            ):
                raise ValueError(
                    "candidate_k 必须是不小于 top_k 的整数。"
                )

            # RRF 平滑参数必须为正整数
            if (
                isinstance(rrf_k, bool)
                or not isinstance(rrf_k, int)
                or rrf_k <= 0
            ):
                raise ValueError("rrf_k 必须是正整数。")

            # 获取 BGE 语义检索候选
            _emit(
                event_callback,
                "dense_retrieval",
                "started",
                message="开始 BGE 语义候选检索。",
                data={"candidate_k": candidate_k},
            )

            dense_results = bge_search_chunks(
                query=query,
                embedded_result=self.embedded_result,
                model=self.model,
                top_k=candidate_k
            )

            _emit(
                event_callback,
                "dense_retrieval",
                "completed",
                message="BGE 候选检索完成。",
                data={"candidate_count": len(dense_results)},
            )

            # 获取 BM25 关键词检索候选
            _emit(
                event_callback,
                "bm25_retrieval",
                "started",
                message="开始 BM25 关键词候选检索。",
                data={"candidate_k": candidate_k},
            )

            bm25_results = bm25_search_chunks(
                query=query,
                bm25_index=self.bm25_index,
                top_k=candidate_k
            )

            _emit(
                event_callback,
                "bm25_retrieval",
                "completed",
                message="BM25 候选检索完成。",
                data={"candidate_count": len(bm25_results)},
            )

            # 使用 RRF 融合排名，不直接相加原始分数
            _emit(
                event_callback,
                "rrf_fusion",
                "started",
                message="开始 RRF 排名融合。",
                data={"rrf_k": rrf_k, "top_k": top_k},
            )

            results = reciprocal_rank_fusion(
                dense_results=dense_results,
                bm25_results=bm25_results,
                top_k=top_k,
                rrf_k=rrf_k
            )

            _emit(
                event_callback,
                "rrf_fusion",
                "completed",
                message="RRF 融合完成。",
                data={"result_count": len(results)},
            )

        # 三种检索方法返回相同的基础字段
        return self._format_results(
            results=results,
            method=method
        )
