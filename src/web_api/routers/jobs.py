"""任务观测接口：列表、详情、事件补发、SSE 实时流与产物读取。"""

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from src.web_api.errors import not_found, unsupported
from src.web_api.observability.models import TERMINAL_STATUSES
from src.web_api.schemas.jobs import (
    ArtifactReadResponse,
    CancelJobResponse,
    EventListResponse,
    JobDetailResponse,
    JobListResponse,
)

router = APIRouter(tags=["jobs"])

# SSE 心跳间隔（秒）
HEARTBEAT_SECONDS = 15

# 产物直接读取的大小上限（超过时提示使用下载）
MAX_INLINE_ARTIFACT_BYTES = 512 * 1024


def get_store(request: Request):
    """获取观测存储。"""

    return request.app.state.observability_store


def get_manager(request: Request):
    """获取任务管理器。"""

    return request.app.state.job_manager


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(
    request: Request,
    task_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    from_iso: str | None = Query(default=None, alias="from"),
    to_iso: str | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, Any]:
    """按条件分页查询任务列表。"""

    store = get_store(request)

    items = store.list_jobs(
        task_type=task_type,
        status=status,
        from_iso=from_iso,
        to_iso=to_iso,
        q=q,
        offset=offset,
        limit=limit,
    )

    total = store.count_jobs(
        task_type=task_type,
        status=status,
        from_iso=from_iso,
        to_iso=to_iso,
        q=q,
    )

    return {
        "items": items,
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/jobs/{job_id}", response_model=JobDetailResponse)
def get_job(job_id: str, request: Request) -> dict[str, Any]:
    """查询任务详情（含执行链路与产物引用）。"""

    store = get_store(request)

    job = store.get_job(job_id)

    if job is None:
        raise not_found("job_not_found", f"任务不存在：{job_id}")

    job["traces"] = store.list_traces(job_id)

    return job


@router.get("/jobs/{job_id}/events", response_model=EventListResponse)
def list_events(
    job_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    """查询任务事件（SSE 断开后的 REST 兜底）。"""

    store = get_store(request)

    if store.get_job(job_id) is None:
        raise not_found("job_not_found", f"任务不存在：{job_id}")

    events = store.list_events(
        job_id,
        after_sequence=after,
        limit=limit,
    )

    return {
        "job_id": job_id,
        "items": events,
        "after": after,
    }


@router.get("/jobs/{job_id}/stream")
async def stream_events(
    job_id: str,
    request: Request,
    after: int = Query(default=0, ge=0),
) -> StreamingResponse:
    """SSE 实时事件流：历史补发 + 实时推送 + 心跳 + 结束通知。"""

    store = get_store(request)
    manager = get_manager(request)

    if store.get_job(job_id) is None:
        raise not_found("job_not_found", f"任务不存在：{job_id}")

    async def generate() -> AsyncIterator[str]:
        # 第一阶段：补发 after 之后的历史事件。
        history = store.list_events(job_id, after_sequence=after)

        last_sequence = after

        for event in history:
            last_sequence = event["sequence"]
            yield _format_sse(
                event["sequence"],
                {
                    "type": "stage_event",
                    "event": event,
                },
            )

        job = store.get_job(job_id)

        # 任务已经结束：直接发送关闭事件。
        if job["status"] in TERMINAL_STATUSES:
            yield _format_sse(
                None,
                {
                    "type": "job_closed",
                    "job_id": job_id,
                    "status": job["status"],
                },
            )
            return

        # 第二阶段：订阅实时事件。
        queue = manager.subscribe(job_id)

        try:
            # 补读「首次补发之后、订阅完成之前」可能落库的事件。
            # 与实时队列可能重叠，按 sequence 去重。
            for event in store.list_events(
                job_id,
                after_sequence=last_sequence,
            ):
                last_sequence = event["sequence"]
                yield _format_sse(
                    event["sequence"],
                    {
                        "type": "stage_event",
                        "event": event,
                    },
                )

            job = store.get_job(job_id)

            # 任务已经结束：直接发送关闭事件。
            if job["status"] in TERMINAL_STATUSES:
                yield _format_sse(
                    None,
                    {
                        "type": "job_closed",
                        "job_id": job_id,
                        "status": job["status"],
                    },
                )
                return

            while True:
                try:
                    payload = await asyncio.wait_for(
                        queue.get(),
                        timeout=HEARTBEAT_SECONDS,
                    )
                except asyncio.TimeoutError:
                    # 心跳：保持连接并探测客户端存活。
                    yield ": ping\n\n"
                    continue

                if payload.get("type") == "stage_event":
                    event = payload["event"]

                    # 补读阶段已经发送过的事件不再重复。
                    if event["sequence"] <= last_sequence:
                        continue

                    last_sequence = event["sequence"]
                    yield _format_sse(
                        event["sequence"],
                        {
                            "type": "stage_event",
                            "event": event,
                        },
                    )

                elif payload.get("type") == "job_closed":
                    yield _format_sse(None, payload)
                    return

        finally:
            manager.unsubscribe(job_id, queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _format_sse(
    event_id: int | None,
    payload: dict[str, Any],
) -> str:
    """将负载格式化为 SSE 帧。"""

    data = json.dumps(payload, ensure_ascii=False)

    lines = []

    if event_id is not None:
        lines.append(f"id: {event_id}")

    lines.append("data: " + data.replace("\n", " "))

    return "\n".join(lines) + "\n\n"


@router.get(
    "/jobs/{job_id}/artifacts/{ref_id}",
    response_model=ArtifactReadResponse,
)
def read_artifact(
    job_id: str,
    ref_id: str,
    request: Request,
) -> dict[str, Any]:
    """读取任务中间产物（仅限登记的产物引用，防路径越界）。"""

    from fastapi.responses import FileResponse

    store = get_store(request)

    job = store.get_job(job_id)

    if job is None:
        raise not_found("job_not_found", f"任务不存在：{job_id}")

    refs = job.get("artifact_refs") or []

    target = next(
        (
            ref for ref in refs
            if ref.get("ref_id") == ref_id
        ),
        None,
    )

    if target is None:
        raise not_found(
            "artifact_not_found",
            f"产物不存在：{ref_id}",
        )

    filename = target["filename"]

    if (
        Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):
        raise not_found(
            "artifact_not_found",
            "产物文件名不合法。",
        )

    artifact_dir = store.db_path.parent / "jobs" / job_id
    path = artifact_dir / filename

    if not path.is_file():
        raise not_found(
            "artifact_not_found",
            f"产物文件不存在：{filename}",
        )

    size = path.stat().st_size

    if size > MAX_INLINE_ARTIFACT_BYTES:
        raise unsupported(
            f"产物较大（{size} 字节），请使用下载接口获取。"
        )

    content = json.loads(path.read_text(encoding="utf-8"))

    return {
        "job_id": job_id,
        "ref_id": ref_id,
        "filename": filename,
        "size_bytes": size,
        "content": content,
    }


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=CancelJobResponse,
)
def cancel_job(job_id: str, request: Request) -> dict[str, Any]:
    """取消任务（如实返回未支持状态）。"""

    store = get_store(request)

    if store.get_job(job_id) is None:
        raise not_found("job_not_found", f"任务不存在：{job_id}")

    raise unsupported(
        "协作式任务取消尚未实现；当前任务会继续运行至结束。"
    )
