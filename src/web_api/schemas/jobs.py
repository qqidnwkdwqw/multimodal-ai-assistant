"""任务观测接口 Schema。"""

from typing import Any

from pydantic import BaseModel


class JobSummary(BaseModel):
    """任务摘要。"""

    job_id: str
    task_type: str
    status: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None
    input_summary: dict[str, Any] | None = None
    result_summary: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    trace_count: int


class JobListResponse(BaseModel):
    """GET /jobs 响应。"""

    items: list[JobSummary]
    total: int
    offset: int
    limit: int


class TraceSummary(BaseModel):
    """执行链路摘要。"""

    trace_id: str
    attempt_no: int
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None
    event_count: int


class StageEventItem(BaseModel):
    """阶段事件。"""

    sequence: int
    event_id: str
    stage_name: str
    event_type: str
    status: str
    stage_instance_id: str | None = None
    parent_stage_instance_id: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None
    output_summary: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    created_at: str


class JobDetailResponse(JobSummary):
    """GET /jobs/{id} 响应（含链路与产物）。"""

    traces: list[TraceSummary] = []
    artifact_refs: list[dict[str, Any]] = []


class EventListResponse(BaseModel):
    """GET /jobs/{id}/events 响应。"""

    job_id: str
    items: list[StageEventItem]
    after: int


class ArtifactReadResponse(BaseModel):
    """GET /jobs/{id}/artifacts/{ref_id} 响应。"""

    job_id: str
    ref_id: str
    filename: str
    size_bytes: int
    content: Any


class CancelJobResponse(BaseModel):
    """POST /jobs/{id}/cancel 响应。"""

    job_id: str
    cancelled: bool
    message: str
