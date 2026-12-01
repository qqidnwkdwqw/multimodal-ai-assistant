"""检索接口：同步返回统一检索结果，同时记录观测任务。"""

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Depends, Request

from src.web_api.errors import ApiError, not_found
from src.web_api.observability.models import (
    TERMINAL_STATUSES,
    TASK_TYPE_SEARCH,
)
from src.web_api.schemas.search import SearchRequest, SearchResponse
from src.web_api.services.search_service import SearchService

router = APIRouter(tags=["search"])

# 等待检索任务完成的最长时间（秒）
WAIT_TIMEOUT_SECONDS = 120
# 轮询间隔（秒）
POLL_INTERVAL_SECONDS = 0.1


def get_service(request: Request) -> SearchService:
    """获取检索服务。"""

    return request.app.state.search_service


def get_manager(request: Request):
    """获取任务管理器。"""

    return request.app.state.job_manager


@router.post("/search", response_model=SearchResponse)
async def search(
    payload: SearchRequest,
    request: Request,
    service: SearchService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """执行统一检索（BGE / BM25 / Hybrid）。"""

    store = request.app.state.observability_store

    # 提交任务前同步校验文档范围，参数错误直接返回 400。
    service.validate_document_ids(payload.document_ids)

    def run_search(ctx):
        return service.run_search(
            ctx,
            query=payload.query,
            method=payload.method,
            top_k=payload.top_k,
            candidate_k=payload.candidate_k,
            rrf_k=payload.rrf_k,
            document_ids=payload.document_ids,
        )

    job_id = manager.submit(
        task_type=TASK_TYPE_SEARCH,
        run_fn=run_search,
        input_summary={
            "query": payload.query,
            "method": payload.method,
            "top_k": payload.top_k,
            "document_ids": payload.document_ids,
        },
    )

    started = time.perf_counter()

    while True:
        job = store.get_job(job_id)

        if job["status"] in TERMINAL_STATUSES:
            break

        if time.perf_counter() - started > WAIT_TIMEOUT_SECONDS:
            raise ApiError(
                504,
                "search_timeout",
                "检索超时，可在运行观测中查看任务状态。",
                detail={"job_id": job_id},
            )

        await asyncio.sleep(POLL_INTERVAL_SECONDS)

    if job["status"] != "completed":
        error = job.get("error") or {}
        raise ApiError(
            502,
            "search_failed",
            f"检索失败：{error.get('message', '未知错误')}",
            detail={"job_id": job_id},
        )

    summary = job.get("result_summary") or {}

    results = summary.get("results", [])

    return {
        "results": results,
        "method": payload.method,
        "top_k": payload.top_k,
        "elapsed_ms": summary.get("elapsed_ms", 0),
        "job_id": job_id,
    }
