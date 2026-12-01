"""检索服务：复用 MultiDocumentRetriever，同步返回结果并记录观测。"""

import time
from typing import Any

from src.web_api.dependencies import AppResources
from src.web_api.errors import ApiError, bad_request, not_found
from src.web_api.observability.models import TASK_TYPE_SEARCH
from src.web_api.services.job_manager import JobRunContext


class SearchService:
    """执行统一检索并维护文档范围校验。"""

    def __init__(self, resources: AppResources):
        self._resources = resources

    def validate_document_ids(
        self,
        document_ids: list[str] | None,
    ) -> None:
        """预先校验文档范围，缺失文档返回明确的 400 错误。"""

        if not document_ids:
            return

        manager = self._resources.get_document_manager()

        missing = []

        for document_id in document_ids:
            if manager.get_document(document_id) is None:
                missing.append(document_id)

        if missing:
            raise bad_request(
                "document_not_found",
                "以下文档不存在：",
                detail={"document_ids": missing},
            )

    def run_search(
        self,
        ctx: JobRunContext,
        query: str,
        method: str,
        top_k: int,
        candidate_k: int | None,
        rrf_k: int | None,
        document_ids: list[str] | None,
    ) -> dict[str, Any]:
        """执行检索任务（在工作线程中运行，返回结果摘要）。"""

        self.validate_document_ids(document_ids)

        ctx.emit({
            "stage": "retrieval",
            "event_type": "started",
            "message": "开始检索。",
            "data": {
                "query": query,
                "method": method,
                "top_k": top_k,
                "document_ids": document_ids,
            },
        })

        start = time.perf_counter()

        # 未显式指定时使用统一配置默认值。
        from src.config import DEFAULT_CONFIG

        effective_candidate_k = (
            candidate_k
            if candidate_k is not None
            else DEFAULT_CONFIG.retrieval.candidate_k
        )
        effective_rrf_k = (
            rrf_k
            if rrf_k is not None
            else DEFAULT_CONFIG.retrieval.rrf_k
        )

        try:
            results = self._resources.search_with_lock(
                query=query,
                method=method,
                top_k=top_k,
                candidate_k=effective_candidate_k,
                rrf_k=effective_rrf_k,
                document_ids=document_ids,
                event_callback=ctx.emit,
            )

        except KeyError as error:
            raise bad_request(
                "document_not_found",
                "检索范围包含不存在的文档。",
                detail={"message": str(error)},
            ) from error

        except ValueError as error:
            raise bad_request(
                "invalid_search",
                f"检索参数无效：{error}",
            ) from error

        elapsed_ms = int((time.perf_counter() - start) * 1000)

        scores = [
            float(result.get("score", 0.0))
            for result in results
        ]

        ctx.emit({
            "stage": "retrieval",
            "event_type": "completed",
            "message": "检索完成。",
            "data": {
                "result_count": len(results),
                "elapsed_ms": elapsed_ms,
                "top_score": scores[0] if scores else None,
                "min_score": scores[-1] if scores else None,
            },
        })

        return {
            "status": "completed",
            "result_count": len(results),
            "elapsed_ms": elapsed_ms,
            "results": results,
        }
