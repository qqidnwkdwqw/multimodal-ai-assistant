"""文档管理服务：复用 DocumentManager 完成导入、查询与删除。"""

from pathlib import Path
from typing import Any

from src.web_api.dependencies import AppResources
from src.web_api.errors import not_found
from src.web_api.observability.import_observer import (
    build_import_artifact_summary,
)
from src.web_api.observability.models import (
    TASK_TYPE_BATCH_IMPORT,
    TASK_TYPE_IMPORT,
    TASK_TYPE_REGISTRY_SYNC,
)
from src.web_api.services.job_manager import JobRunContext
from src.web_api.services.upload_handler import UploadHandler

# 分块浏览每页默认数量
DEFAULT_CHUNK_PAGE_SIZE = 50

# 允许读取的产物类型
ALLOWED_ARTIFACTS = (
    "parsed.json",
    "cleaned.json",
    "chunks.json",
    "embeddings.json",
    "manifest.json",
)


class DocumentService:
    """文档导入、查询、产物浏览与删除的业务服务。"""

    def __init__(
        self,
        resources: AppResources,
        upload_handler: UploadHandler,
    ):
        self._resources = resources
        self._uploads = upload_handler

    # ---------- 导入任务 ----------

    def run_import_single(
        self,
        ctx: JobRunContext,
        saved_path: Path,
        header_texts: list[str] | None,
    ) -> dict[str, Any]:
        """执行单文档导入任务（工作线程中运行）。"""

        manager = self._resources.get_document_manager()

        result = manager.import_pdf(
            pdf_path=saved_path,
            model=self._resources.get_embedding_model(),
            header_texts=(
                set(header_texts) if header_texts else None
            ),
            event_callback=ctx.emit,
        )

        if result["status"] == "skipped":
            return {
                "status": "skipped",
                "reason": result.get("reason"),
                "document_id": result["document_id"],
                "duplicate_of": result.get("duplicate_of"),
                "original_filename": result["original_filename"],
            }

        document_id = result["document_id"]

        self._resources.refresh_retriever()

        return {
            "status": "completed",
            "document_id": document_id,
            "original_filename": result["original_filename"],
            "chunk_count": result["chunk_count"],
            "artifact_summary": build_import_artifact_summary(
                manager,
                document_id,
            ),
        }

    def run_import_batch(
        self,
        ctx: JobRunContext,
        staging_dir: Path,
    ) -> dict[str, Any]:
        """执行批量导入任务（工作线程中运行）。"""

        manager = self._resources.get_document_manager()

        result = manager.import_directory(
            directory_path=staging_dir,
            model=self._resources.get_embedding_model(),
            recursive=False,
            continue_on_error=True,
            event_callback=ctx.emit,
        )

        self._resources.refresh_retriever()

        items = []

        for item in result["items"]:
            items.append({
                "filename": Path(item["source_path"]).name,
                "status": item["status"],
                "document_id": item.get("document_id"),
                "reason": item.get("reason"),
                "error": item.get("error_message"),
            })

        return {
            "status": result["status"],
            "total_files": result["total_files"],
            "success_count": result["success_count"],
            "skipped_count": result["skipped_count"],
            "failure_count": result["failure_count"],
            "items": items,
        }

    def run_sync_registry(self, ctx: JobRunContext) -> dict[str, Any]:
        """执行注册库同步任务。"""

        manager = self._resources.get_document_manager()

        ctx.emit({
            "stage": "scan",
            "event_type": "started",
            "message": "开始扫描已有 Manifest。",
        })

        result = manager.sync_registry()

        ctx.emit({
            "stage": "scan",
            "event_type": "completed",
            "message": "扫描完成。",
            "data": result,
        })

        ctx.emit({
            "stage": "register",
            "event_type": "completed",
            "message": "登记同步完成。",
            "data": result,
        })

        self._resources.refresh_retriever()

        return result

    # ---------- 查询接口 ----------

    def check_duplicate(self, saved_path: Path) -> dict[str, Any]:
        """计算文件摘要并查询重复（不导入）。"""

        manager = self._resources.get_document_manager()

        return manager.check_duplicate_pdf(saved_path)

    def list_documents(
        self,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> dict[str, Any]:
        """分页查询文档列表。"""

        return self._resources.get_document_manager().list_documents(
            limit=limit,
            offset=offset,
            status=status,
        )

    def get_document(self, document_id: str) -> dict[str, Any]:
        """查询文档元数据。"""

        document = self._resources.get_document_manager().get_document(
            document_id
        )

        if document is None:
            raise not_found(
                "document_not_found",
                f"未找到文档：{document_id}",
            )

        return document

    def list_chunks(
        self,
        document_id: str,
        offset: int = 0,
        limit: int = DEFAULT_CHUNK_PAGE_SIZE,
    ) -> dict[str, Any]:
        """分页浏览文档文本块。"""

        self.get_document(document_id)

        chunks_artifact = self._resources.get_document_manager().get_artifact(
            document_id,
            "chunks.json",
        )

        chunks = chunks_artifact.get("chunks", [])

        page = chunks[offset:offset + limit]

        items = []

        for chunk in page:
            items.append({
                "chunk_id": chunk.get("chunk_id"),
                "document_id": chunk.get("document_id"),
                "document_filename": chunk.get("document_filename"),
                "page_number": chunk.get("page_number"),
                "chunk_index": chunk.get("chunk_index"),
                "char_count": chunk.get("char_count"),
                "text": chunk.get("text"),
            })

        return {
            "document_id": document_id,
            "items": items,
            "total": len(chunks),
            "offset": offset,
            "limit": limit,
        }

    def get_artifact_summary(
        self,
        document_id: str,
        artifact_name: str,
    ) -> dict[str, Any]:
        """读取产物摘要（不下发全文与向量）。"""

        if artifact_name not in ALLOWED_ARTIFACTS:
            raise not_found(
                "artifact_not_found",
                f"不支持的产物类型：{artifact_name}",
            )

        self.get_document(document_id)

        artifact = self._resources.get_document_manager().get_artifact(
            document_id,
            artifact_name,
        )

        if artifact_name == "manifest.json":
            summary = dict(artifact)

        elif artifact_name == "parsed.json":
            pages = artifact.get("pages", [])
            summary = {
                "page_count": len(pages),
                "total_chars": sum(
                    page.get("char_count", 0) for page in pages
                ),
                "empty_page_count": sum(
                    bool(page.get("is_empty")) for page in pages
                ),
                "document": artifact.get("document"),
            }

        elif artifact_name == "cleaned.json":
            pages = artifact.get("pages", [])
            summary = {
                "page_count": len(pages),
                "total_chars": sum(
                    page.get("char_count", 0) for page in pages
                ),
                "document": artifact.get("document"),
            }

        elif artifact_name == "chunks.json":
            lengths = [
                chunk.get("char_count", 0)
                for chunk in artifact.get("chunks", [])
            ]
            summary = {
                "chunk_count": artifact.get("chunk_count"),
                "chunk_settings": artifact.get("chunk_settings"),
                "min_chunk_chars": min(lengths) if lengths else 0,
                "max_chunk_chars": max(lengths) if lengths else 0,
            }

        else:  # embeddings.json
            summary = {
                "chunk_count": artifact.get("chunk_count"),
                "embedding_info": artifact.get("embedding_info"),
            }

        return {
            "document_id": document_id,
            "artifact_name": artifact_name,
            "summary": summary,
        }

    def delete_document(self, document_id: str) -> dict[str, Any]:
        """删除文档及关联文件。"""

        result = self._resources.get_document_manager().delete_document(
            document_id
        )

        if not result.get("deleted"):
            raise not_found(
                "document_not_found",
                f"未找到文档：{document_id}",
            )

        self._resources.refresh_retriever()

        return {
            **result,
            "message": "文档已删除。",
        }

    # ---------- 任务类型常量（供路由层引用） ----------

    @staticmethod
    def task_types() -> tuple[str, str, str]:
        """返回单导入、批量导入与注册同步的任务类型。"""

        return (
            TASK_TYPE_IMPORT,
            TASK_TYPE_BATCH_IMPORT,
            TASK_TYPE_REGISTRY_SYNC,
        )
