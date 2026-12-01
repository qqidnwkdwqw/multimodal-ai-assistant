"""实验与评估接口：数据集管理、实验运行与报告浏览。"""

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse

from src.web_api.observability.models import (
    TASK_TYPE_RAG_BATCH_EVAL,
    TASK_TYPE_RETRIEVAL_COMPARE,
    TASK_TYPE_RETRIEVAL_EVAL,
)
from src.web_api.schemas.documents import UploadSubmitResponse
from src.web_api.schemas.evaluations import (
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetUploadRequest,
    RagBatchRunRequest,
    ReportContentResponse,
    ReportListResponse,
    RetrievalCompareRunRequest,
    RetrievalEvalRunRequest,
)
from src.web_api.services.evaluation_service import EvaluationService

router = APIRouter(tags=["evaluations"])


def get_service(request: Request) -> EvaluationService:
    """获取实验服务。"""

    return request.app.state.evaluation_service


def get_manager(request: Request):
    """获取任务管理器。"""

    return request.app.state.job_manager


# ---------- 数据集 ----------

@router.get("/evaluations/datasets", response_model=DatasetListResponse)
def list_datasets(
    service: EvaluationService = Depends(get_service),
) -> dict[str, Any]:
    """列出评估目录中的数据集。"""

    return service.list_datasets()


@router.get(
    "/evaluations/datasets/{name}",
    response_model=DatasetDetailResponse,
)
def get_dataset(
    name: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
    service: EvaluationService = Depends(get_service),
) -> dict[str, Any]:
    """读取数据集元信息与分页题目。"""

    return service.get_dataset(name, offset=offset, limit=limit)


@router.post("/evaluations/datasets", status_code=201)
def upload_dataset(
    payload: DatasetUploadRequest,
    service: EvaluationService = Depends(get_service),
) -> dict[str, Any]:
    """校验并保存 Web 上传的数据集。"""

    return service.upload_dataset(payload.name, payload.content)


@router.delete("/evaluations/datasets/{name}")
def delete_dataset(
    name: str,
    service: EvaluationService = Depends(get_service),
) -> dict[str, Any]:
    """删除 Web 上传的数据集（本地数据集受保护）。"""

    return service.delete_dataset(name)


# ---------- 实验运行 ----------

@router.post(
    "/evaluations/retrieval/run",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def run_retrieval_eval(
    payload: RetrievalEvalRunRequest,
    request: Request,
    service: EvaluationService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """运行 BGE 检索评估（复用 run_evaluation）。"""

    params = payload.model_dump()

    job_id = manager.submit(
        task_type=TASK_TYPE_RETRIEVAL_EVAL,
        run_fn=lambda ctx: service.run_retrieval_eval(ctx, params),
        input_summary={
            "dataset": payload.dataset,
            "top_k": payload.top_k,
        },
    )

    return {"job_id": job_id, "task_type": TASK_TYPE_RETRIEVAL_EVAL}


@router.post(
    "/evaluations/retrieval/compare",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def run_retrieval_compare(
    payload: RetrievalCompareRunRequest,
    request: Request,
    service: EvaluationService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """运行三种检索方法对比（复用 run_comparison）。"""

    params = payload.model_dump()

    job_id = manager.submit(
        task_type=TASK_TYPE_RETRIEVAL_COMPARE,
        run_fn=lambda ctx: service.run_retrieval_compare(ctx, params),
        input_summary={
            "dataset": payload.dataset,
            "top_k": payload.top_k,
            "candidate_k": payload.candidate_k,
        },
    )

    return {
        "job_id": job_id,
        "task_type": TASK_TYPE_RETRIEVAL_COMPARE,
    }


@router.post(
    "/evaluations/rag/batch",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def run_rag_batch(
    payload: RagBatchRunRequest,
    request: Request,
    service: EvaluationService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """运行 RAG 批量对比实验（复用 execute_batch_experiment）。"""

    params = payload.model_dump()

    job_id = manager.submit(
        task_type=TASK_TYPE_RAG_BATCH_EVAL,
        run_fn=lambda ctx: service.run_rag_batch_eval(ctx, params),
        input_summary={
            "dataset": payload.dataset,
            "methods": payload.methods,
            "llm_model": payload.llm_model,
            "limit": payload.limit,
        },
    )

    return {
        "job_id": job_id,
        "task_type": TASK_TYPE_RAG_BATCH_EVAL,
    }


# ---------- 报告 ----------

@router.get("/evaluations/reports", response_model=ReportListResponse)
def list_reports(
    service: EvaluationService = Depends(get_service),
) -> dict[str, Any]:
    """汇总本地与任务生成的实验报告。"""

    return service.list_reports()


@router.get(
    "/evaluations/reports/{report_id:path}",
    response_model=ReportContentResponse,
)
def get_report(
    report_id: str,
    include_queries: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=500),
    download: bool = Query(default=False),
    service: EvaluationService = Depends(get_service),
):
    """读取实验报告（摘要视图 + 分页题目；download=1 导出全文）。"""

    result = service.get_report(
        report_id,
        include_queries=include_queries,
        offset=offset,
        limit=limit,
        download=download,
    )

    if download:
        return FileResponse(
            result,
            media_type="application/json",
            filename=result.name,
        )

    return result
