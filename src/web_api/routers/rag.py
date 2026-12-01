"""RAG 问答与会话管理接口。"""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from src.web_api.errors import not_found
from src.web_api.observability.models import (
    TASK_TYPE_RAG_ASK,
    TASK_TYPE_RAG_EVALUATE,
)
from src.web_api.schemas.search import (
    RagAskRequest,
    EvaluateJobRequest,
    SessionCreateRequest,
    SessionDetailResponse,
    SessionListResponse,
)
from src.web_api.schemas.documents import UploadSubmitResponse
from src.web_api.services.rag_service import RagService
from src.web_api.services.session_store import SessionStore

router = APIRouter(tags=["rag"])


def get_service(request: Request) -> RagService:
    """获取 RAG 服务。"""

    return request.app.state.rag_service


def get_sessions(request: Request) -> SessionStore:
    """获取会话存储。"""

    return request.app.state.session_store


def get_manager(request: Request):
    """获取任务管理器。"""

    return request.app.state.job_manager


@router.post(
    "/rag/ask",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def rag_ask(
    payload: RagAskRequest,
    request: Request,
    service: RagService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """提交 RAG 问答任务（检索 → 生成 → 可选双评估）。"""

    params = payload.model_dump()

    def run_ask(ctx):
        return service.run_rag_ask(ctx, params)

    job_id = manager.submit(
        task_type=TASK_TYPE_RAG_ASK,
        run_fn=run_ask,
        input_summary={
            "query": payload.query,
            "method": payload.method,
            "top_k": payload.top_k,
            "document_ids": payload.document_ids,
            "faithfulness_enabled": payload.evaluate.faithfulness,
            "answer_relevance_enabled": (
                payload.evaluate.answer_relevance
            ),
            "session_id": payload.session_id,
        },
    )

    return {"job_id": job_id, "task_type": TASK_TYPE_RAG_ASK}


@router.post(
    "/rag/jobs/{job_id}/evaluate",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def rag_evaluate(
    job_id: str,
    payload: EvaluateJobRequest,
    request: Request,
    service: RagService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """对已完成的 RAG 任务补做评估（后台任务）。"""

    def run_evaluate(ctx):
        return service.run_rag_evaluate(ctx, job_id, payload.kind)

    new_job_id = manager.submit(
        task_type=TASK_TYPE_RAG_EVALUATE,
        run_fn=run_evaluate,
        input_summary={
            "source_job_id": job_id,
            "kind": payload.kind,
        },
    )

    return {
        "job_id": new_job_id,
        "task_type": TASK_TYPE_RAG_EVALUATE,
    }


# ---------- 会话管理 ----------

@router.get("/rag/sessions", response_model=SessionListResponse)
def list_sessions(
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    sessions: SessionStore = Depends(get_sessions),
) -> dict[str, Any]:
    """分页查询会话列表。"""

    return sessions.list_sessions(offset=offset, limit=limit)


@router.post("/rag/sessions", response_model=SessionDetailResponse)
def create_session(
    payload: SessionCreateRequest,
    sessions: SessionStore = Depends(get_sessions),
) -> dict[str, Any]:
    """创建新会话。"""

    return sessions.create_session(title=payload.title)


@router.get(
    "/rag/sessions/{session_id}",
    response_model=SessionDetailResponse,
)
def get_session(
    session_id: str,
    sessions: SessionStore = Depends(get_sessions),
) -> dict[str, Any]:
    """查询会话详情（含消息）。"""

    session = sessions.get_session(session_id)

    if session is None:
        raise not_found(
            "session_not_found",
            f"会话不存在：{session_id}",
        )

    return session


@router.delete("/rag/sessions/{session_id}")
def delete_session(
    session_id: str,
    sessions: SessionStore = Depends(get_sessions),
) -> dict[str, Any]:
    """删除会话及其消息。"""

    deleted = sessions.delete_session(session_id)

    if not deleted:
        raise not_found(
            "session_not_found",
            f"会话不存在：{session_id}",
        )

    return {"session_id": session_id, "deleted": True}
