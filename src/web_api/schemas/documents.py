"""文档管理接口 Schema。"""

from typing import Any

from pydantic import BaseModel, Field

from src.web_api.schemas.common import PageMeta, StrictModel


class ImportDirectoryRequest(StrictModel):
    """POST /documents/import-directory 请求。"""

    path: str = Field(min_length=1, max_length=1000)


class DuplicateCheckResponse(BaseModel):
    """POST /documents/check-duplicate 响应。"""

    sha256: str
    duplicate: bool
    existing_document: dict[str, Any] | None = None


class DocumentSummary(BaseModel):
    """文档登记元数据摘要。"""

    document_id: str
    original_filename: str
    stored_filename: str
    sha256: str
    imported_at: str
    status: str
    page_count: int
    chunk_count: int
    settings: dict[str, Any]


class DocumentListResponse(BaseModel):
    """GET /documents 响应。"""

    items: list[DocumentSummary]
    total: int
    limit: int
    offset: int


class ChunkItem(BaseModel):
    """文本块条目。"""

    chunk_id: str
    document_id: str | None = None
    document_filename: str
    page_number: int | None = None
    chunk_index: int
    char_count: int
    text: str


class ChunkListResponse(BaseModel):
    """GET /documents/{id}/chunks 响应。"""

    document_id: str
    items: list[ChunkItem]
    total: int
    offset: int
    limit: int


class ArtifactSummaryResponse(BaseModel):
    """GET /documents/{id}/artifacts/{name}/summary 响应。"""

    document_id: str
    artifact_name: str
    summary: dict[str, Any]


class DeleteDocumentResponse(BaseModel):
    """DELETE /documents/{id} 响应。"""

    document_id: str
    deleted: bool
    message: str
    files: dict[str, bool] | None = None


class SyncRegistryResponse(BaseModel):
    """POST /documents/sync-registry 响应（任务提交）。"""

    job_id: str


class UploadSubmitResponse(BaseModel):
    """上传导入类接口的 202 响应。"""

    job_id: str
    task_type: str
