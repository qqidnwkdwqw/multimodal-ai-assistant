"""文档管理接口：上传导入、查重、列表、详情、产物与删除。"""

import json
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
)

from src.web_api.errors import ApiError, bad_request, forbidden
from src.web_api.observability.models import (
    TASK_TYPE_BATCH_IMPORT,
    TASK_TYPE_DIRECTORY_IMPORT,
    TASK_TYPE_IMPORT,
    TASK_TYPE_REGISTRY_SYNC,
)
from src.web_api.schemas.documents import (
    ArtifactSummaryResponse,
    ChunkListResponse,
    DeleteDocumentResponse,
    DocumentListResponse,
    DuplicateCheckResponse,
    ImportDirectoryRequest,
    SyncRegistryResponse,
    UploadSubmitResponse,
)
from src.web_api.services.document_service import DocumentService
from src.web_api.services.upload_handler import UploadHandler

router = APIRouter(tags=["documents"])


def get_service(request: Request) -> DocumentService:
    """获取文档服务。"""

    return request.app.state.document_service


def get_uploads(request: Request) -> UploadHandler:
    """获取上传处理器。"""

    return request.app.state.upload_handler


def get_manager(request: Request):
    """获取任务管理器。"""

    return request.app.state.job_manager


def get_resources(request: Request):
    """获取资源容器。"""

    return request.app.state.resources


def _parse_header_texts(raw: str | None) -> list[str] | None:
    """解析可选页眉配置（JSON 字符串数组）。"""

    if raw is None or not raw.strip():
        return None

    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise bad_request(
            "invalid_header_texts",
            "header_texts 必须是 JSON 字符串数组。",
        ) from error

    if (
        not isinstance(value, list)
        or any(not isinstance(item, str) for item in value)
    ):
        raise bad_request(
            "invalid_header_texts",
            "header_texts 必须是 JSON 字符串数组。",
        )

    return value


def _client_request_id(request: Request) -> str | None:
    """读取幂等键请求头。"""

    raw = request.headers.get("idempotency-key") or None

    if raw is not None and len(raw) > 200:
        raise bad_request(
            "invalid_idempotency_key",
            "Idempotency-Key 长度不能超过 200 字符。",
        )

    return raw


@router.post(
    "/documents",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def upload_document(
    request: Request,
    file: UploadFile = File(...),
    header_texts: str | None = Form(default=None),
    service: DocumentService = Depends(get_service),
    uploads: UploadHandler = Depends(get_uploads),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """上传并导入单个 PDF 文档（后台任务）。"""

    staging_dir = uploads.create_staging_dir()

    saved = uploads.save_upload(file, staging_dir)
    uploads.validate_pdf_pages(saved["saved_path"])

    header_list = _parse_header_texts(header_texts)

    def run_import(ctx):
        try:
            return service.run_import_single(
                ctx,
                saved["saved_path"],
                header_list,
            )
        finally:
            uploads.cleanup_staging_dir(staging_dir)

    job_id = manager.submit(
        task_type=TASK_TYPE_IMPORT,
        run_fn=run_import,
        input_summary={
            "filename": saved["original_name"],
            "size_bytes": saved["size_bytes"],
            "header_texts": header_list,
        },
        client_request_id=_client_request_id(request),
    )

    return {"job_id": job_id, "task_type": TASK_TYPE_IMPORT}


@router.post(
    "/documents/batch",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def upload_documents_batch(
    request: Request,
    files: list[UploadFile] = File(...),
    service: DocumentService = Depends(get_service),
    uploads: UploadHandler = Depends(get_uploads),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """批量上传并导入 PDF 文档（后台任务）。"""

    if len(files) > uploads.config.max_upload_files:
        raise ApiError(
            413,
            "too_many_files",
            f"文件数量超过限制"
            f"（{uploads.config.max_upload_files} 个）。",
        )

    staging_dir = uploads.create_staging_dir()

    saved_files = []

    for upload_file in files:
        saved = uploads.save_upload(upload_file, staging_dir)
        uploads.validate_pdf_pages(saved["saved_path"])
        saved_files.append(saved)

    def run_batch(ctx):
        try:
            return service.run_import_batch(ctx, staging_dir)
        finally:
            uploads.cleanup_staging_dir(staging_dir)

    job_id = manager.submit(
        task_type=TASK_TYPE_BATCH_IMPORT,
        run_fn=run_batch,
        input_summary={
            "file_count": len(saved_files),
            "filenames": [
                item["original_name"] for item in saved_files
            ],
        },
        client_request_id=_client_request_id(request),
    )

    return {
        "job_id": job_id,
        "task_type": TASK_TYPE_BATCH_IMPORT,
    }


@router.post(
    "/documents/check-duplicate",
    response_model=DuplicateCheckResponse,
)
def check_duplicate(
    file: UploadFile = File(...),
    service: DocumentService = Depends(get_service),
    uploads: UploadHandler = Depends(get_uploads),
) -> dict[str, Any]:
    """上传文件并检查内容重复（不导入）。"""

    staging_dir = uploads.create_staging_dir()

    try:
        saved = uploads.save_upload(file, staging_dir)
        result = service.check_duplicate(saved["saved_path"])

        return {
            "sha256": result["sha256"],
            "duplicate": result["duplicate"],
            "existing_document": result["existing_document"],
        }

    finally:
        uploads.cleanup_staging_dir(staging_dir)


@router.post(
    "/documents/import-directory",
    response_model=UploadSubmitResponse,
    status_code=202,
)
def import_directory(
    payload: ImportDirectoryRequest,
    request: Request,
    service: DocumentService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """导入服务器端白名单目录（默认关闭）。"""

    config = request.app.state.web_config

    requested = Path(payload.path).expanduser().resolve()

    allowed = False

    for directory in config.allowed_import_dirs:
        root = Path(directory).expanduser().resolve()

        if str(requested).startswith(str(root)):
            allowed = True
            break

    if not allowed:
        raise forbidden(
            "import_directory_disabled",
            "该目录不在服务器端导入白名单内。"
            "请通过 WEB_ALLOWED_IMPORT_DIRS 配置。",
        )

    if not requested.is_dir():
        raise bad_request(
            "invalid_directory",
            "目标路径不是有效目录。",
        )

    def run_directory_import(ctx):
        return service.run_import_batch(ctx, requested)

    job_id = manager.submit(
        task_type=TASK_TYPE_DIRECTORY_IMPORT,
        run_fn=run_directory_import,
        input_summary={"directory": str(requested)},
        client_request_id=_client_request_id(request),
    )

    return {
        "job_id": job_id,
        "task_type": TASK_TYPE_DIRECTORY_IMPORT,
    }


@router.post(
    "/documents/sync-registry",
    response_model=SyncRegistryResponse,
    status_code=202,
)
def sync_registry(
    request: Request,
    service: DocumentService = Depends(get_service),
    manager=Depends(get_manager),
) -> dict[str, Any]:
    """扫描已有产物并同步注册库（后台任务）。"""

    job_id = manager.submit(
        task_type=TASK_TYPE_REGISTRY_SYNC,
        run_fn=service.run_sync_registry,
        input_summary={},
    )

    return {"job_id": job_id}


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(
    request: Request,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None),
    service: DocumentService = Depends(get_service),
) -> dict[str, Any]:
    """分页查询文档列表。"""

    return service.list_documents(
        limit=limit,
        offset=offset,
        status=status,
    )


@router.get("/documents/{document_id}")
def get_document(
    document_id: str,
    service: DocumentService = Depends(get_service),
) -> dict[str, Any]:
    """查询文档登记元数据。"""

    return service.get_document(document_id)


@router.get(
    "/documents/{document_id}/chunks",
    response_model=ChunkListResponse,
)
def list_chunks(
    document_id: str,
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    service: DocumentService = Depends(get_service),
) -> dict[str, Any]:
    """分页浏览文档文本块。"""

    return service.list_chunks(
        document_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/documents/{document_id}/artifacts/{artifact_name}/summary",
    response_model=ArtifactSummaryResponse,
)
def get_artifact_summary(
    document_id: str,
    artifact_name: str,
    service: DocumentService = Depends(get_service),
) -> dict[str, Any]:
    """读取文档处理产物摘要（不下发全文与向量）。"""

    return service.get_artifact_summary(
        document_id,
        artifact_name,
    )


@router.delete(
    "/documents/{document_id}",
    response_model=DeleteDocumentResponse,
)
def delete_document(
    document_id: str,
    service: DocumentService = Depends(get_service),
) -> dict[str, Any]:
    """删除文档及其全部关联文件。"""

    return service.delete_document(document_id)
