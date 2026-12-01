
"""统一协调 PDF 导入、文档登记、查询和删除。"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.document_store.document_registry import (
    DocumentRegistry,
    SHA256_PATTERN,
)
from src.document_store.document_store import DocumentStore
from src.pipelines.document_ingestion import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP,
    DEFAULT_PROCESSED_ROOT,
    DEFAULT_RAW_ROOT,
    _emit,
    calculate_sha256,
    ingest_pdf,
)
from src.pipelines.batch_ingestion import ingest_pdf_directory
from src.retrieval.embedding import (
    BATCH_SIZE,
    DEVICE,
    MODEL_NAME,
)


class DocumentManager:
    """提供统一的文档管理业务接口。"""

    def __init__(
        self,
        registry_path: str | Path | None = None,
        raw_root: str | Path = DEFAULT_RAW_ROOT,
        processed_root: str | Path = DEFAULT_PROCESSED_ROOT,
    ):
        """初始化文档管理器。

        参数：
            registry_path：SQLite 数据库路径。
            raw_root：原始 PDF 存储目录。
            processed_root：文档处理产物目录。
        """

        self.store = DocumentStore(
            raw_root=raw_root,
            processed_root=processed_root,
        )

        # 默认将数据库放在 processed 目录的上一级。
        if registry_path is None:
            registry_path = (
                self.store.processed_root.parent
                / "document_registry.sqlite3"
            )

        self.registry = DocumentRegistry(registry_path)

    @staticmethod
    def _resolve_pdf_path(
        pdf_path: str | Path,
    ) -> Path:
        """校验并解析待导入 PDF 路径。"""

        source_path = Path(pdf_path).expanduser().resolve()

        if not source_path.is_file():
            raise FileNotFoundError(
                f"PDF 文件不存在：{source_path}"
            )

        if source_path.suffix.lower() != ".pdf":
            raise ValueError(
                f"文件不是 PDF：{source_path}"
            )

        return source_path

    @staticmethod
    def _build_duplicate_result(
        source_path: Path,
        sha256: str,
        existing_document: dict[str, Any],
    ) -> dict[str, Any]:
        """构建重复文档跳过结果。"""

        document_id = existing_document["document_id"]

        return {
            "status": "skipped",
            "reason": "duplicate_content",
            "duplicate": True,
            "message": "内容相同的文档已经存在，已跳过导入。",
            "document_id": document_id,
            "duplicate_of": document_id,
            "original_filename": source_path.name,
            "sha256": sha256,
            "document": existing_document,
            "existing_document": existing_document,
        }

    def check_duplicate_pdf(
        self,
        pdf_path: str | Path,
    ) -> dict[str, Any]:
        """计算 PDF 的 SHA-256 并查询是否已经导入。

        返回：
            sha256：文件摘要。
            duplicate：是否已经存在相同内容的文档。
            existing_document：已有文档记录。
        """

        source_path = self._resolve_pdf_path(pdf_path)

        sha256 = calculate_sha256(source_path)

        existing_document = (
            self.registry.find_document_by_sha256(sha256)
        )

        return {
            "source_path": str(source_path),
            "sha256": sha256,
            "duplicate": existing_document is not None,
            "existing_document": existing_document,
        }

    def _cleanup_import_artifacts(
        self,
        result: dict[str, Any],
    ) -> None:
        """清理本次导入生成的原始文件和处理产物。"""

        try:
            self.store.delete_document(
                document_id=result["document_id"],
                stored_filename=result["stored_filename"],
            )

        except Exception as cleanup_error:
            raise RuntimeError(
                "文档登记失败，且自动清理未能完成。"
                f"请检查文档目录：{result['processed_dir']}"
            ) from cleanup_error

    def import_pdf(
        self,
        pdf_path: str | Path,
        model: Any | None = None,
        model_name: str = MODEL_NAME,
        device: str = DEVICE,
        batch_size: int = BATCH_SIZE,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        overlap: int = DEFAULT_OVERLAP,
        header_texts: set[str] | None = None,
        _precomputed_sha256: str | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """导入 PDF 并自动执行重复检测和文档登记。

        参数：
            pdf_path：待导入 PDF 路径。
            model：已经加载的 Embedding 模型。
            model_name：Embedding 模型名称。
            device：模型运行设备。
            batch_size：向量化批处理数量。
            chunk_size：文本块最大长度。
            overlap：文本块重叠长度。
            header_texts：需要删除的页眉集合。
            _precomputed_sha256：内部使用的预计算文件摘要。
            event_callback：可选事件回调，接收包含 stage、
                event_type、message、data、stage_instance_id 的字典；
                默认 None 时行为与旧版本完全一致。

        返回：
            新导入成功时返回 completed；
            已存在相同内容时返回 skipped。
        """

        source_path = self._resolve_pdf_path(pdf_path)

        # 第一阶段：获取文件 SHA-256。
        if _precomputed_sha256 is None:
            sha256 = calculate_sha256(source_path)

        else:
            if (
                not isinstance(_precomputed_sha256, str)
                or not SHA256_PATTERN.fullmatch(
                    _precomputed_sha256
                )
            ):
                raise ValueError(
                    "预计算 SHA-256 格式不合法。"
                )

            sha256 = _precomputed_sha256

        # 第二阶段：导入前检查重复。
        _emit(
            event_callback,
            "duplicate_check",
            "started",
            message="开始 SHA-256 重复检测。",
            data={"sha256": sha256},
        )

        existing_document = (
            self.registry.find_document_by_sha256(sha256)
        )

        if existing_document is not None:
            _emit(
                event_callback,
                "duplicate_check",
                "skipped",
                message="内容相同的文档已经存在，跳过导入。",
                data={
                    "sha256": sha256,
                    "document_id": existing_document["document_id"],
                },
            )

            return self._build_duplicate_result(
                source_path=source_path,
                sha256=sha256,
                existing_document=existing_document,
            )

        _emit(
            event_callback,
            "duplicate_check",
            "completed",
            message="未发现重复文档。",
            data={"sha256": sha256},
        )

        # 第三阶段：调用原有 PDF 导入流水线。
        # 将已计算的 SHA-256 传入，避免重复读取文件。
        result = ingest_pdf(
            pdf_path=source_path,
            model=model,
            model_name=model_name,
            device=device,
            batch_size=batch_size,
            chunk_size=chunk_size,
            overlap=overlap,
            header_texts=header_texts,
            raw_root=self.store.raw_root,
            processed_root=self.store.processed_root,
            sha256=sha256,
            event_callback=event_callback,
        )

        document_id = result["document_id"]

        # 第四阶段：读取 Manifest 并进行原子登记。
        _emit(
            event_callback,
            "register",
            "started",
            message="开始 SQLite 原子登记。",
            data={"document_id": document_id},
        )

        try:
            manifest = self.store.read_manifest(document_id)

            registration = (
                self.registry.register_document_if_new(
                    manifest
                )
            )

        except Exception:
            _emit(
                event_callback,
                "register",
                "failed",
                message="文档登记失败。",
                data={"document_id": document_id},
            )

            self._cleanup_import_artifacts(result)
            raise

        # 第五阶段：处理并发情况下的重复。
        # 如果另一个请求先完成了相同文件的登记，
        # 本次生成的临时文件需要清理。
        if not registration["registered"]:

            existing_document = registration[
                "existing_document"
            ]

            if existing_document is None:
                self._cleanup_import_artifacts(result)

                raise RuntimeError(
                    "重复登记失败，但没有找到已有文档记录。"
                )

            self._cleanup_import_artifacts(result)

            _emit(
                event_callback,
                "register",
                "skipped",
                message="并发情况下发现相同内容已登记，已清理本次产物。",
                data={
                    "document_id": document_id,
                    "duplicate_of": existing_document["document_id"],
                },
            )

            return self._build_duplicate_result(
                source_path=source_path,
                sha256=sha256,
                existing_document=existing_document,
            )

        # 第六阶段：返回新登记的文档信息。
        _emit(
            event_callback,
            "register",
            "completed",
            message="文档登记完成。",
            data={"document_id": document_id},
        )

        result["document"] = self.registry.get_document(
            document_id
        )

        return result

    def import_directory(
        self,
        directory_path: str | Path,
        model: Any | None = None,
        model_name: str = MODEL_NAME,
        device: str = DEVICE,
        batch_size: int = BATCH_SIZE,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        overlap: int = DEFAULT_OVERLAP,
        recursive: bool = False,
        continue_on_error: bool = True,
        header_texts_by_filename: dict[str, set[str]] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """批量导入目录中的 PDF 文件。

        参数：
            directory_path：待导入的文件夹路径。
            model：可选的外部 Embedding 模型。
            model_name：Embedding 模型名称。
            device：模型运行设备。
            batch_size：向量化批处理数量。
            chunk_size：文本块最大长度。
            overlap：文本块重叠长度。
            recursive：是否递归扫描子目录。
            continue_on_error：失败后是否继续处理。
            header_texts_by_filename：按文件名配置页眉。
            event_callback：可选事件回调；默认 None 时行为不变。

        返回：
            批量导入统计及逐文件处理结果。
        """

        # 将批量处理委托给独立模块。
        return ingest_pdf_directory(
            directory_path=directory_path,
            document_manager=self,
            model=model,
            model_name=model_name,
            device=device,
            batch_size=batch_size,
            chunk_size=chunk_size,
            overlap=overlap,
            recursive=recursive,
            continue_on_error=continue_on_error,
            header_texts_by_filename=header_texts_by_filename,
            event_callback=event_callback,
        )

    def list_documents(
        self,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> dict[str, Any]:
        """分页查询文档列表。

        返回：
            items：当前页文档。
            total：符合条件的文档总数。
            limit：每页数量。
            offset：分页偏移量。
        """

        items = self.registry.list_documents(
            limit=limit,
            offset=offset,
            status=status,
        )

        total = self.registry.count_documents(
            status=status,
        )

        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def get_document(
        self,
        document_id: str,
    ) -> dict[str, Any] | None:
        """根据 ID 查询文档元数据。"""

        return self.registry.get_document(document_id)

    def get_artifact(
        self,
        document_id: str,
        artifact_name: str,
    ) -> dict[str, Any]:
        """读取指定文档的处理产物。

        只有已登记的文档才能通过此接口读取。
        """

        document = self.registry.get_document(document_id)

        if document is None:
            raise KeyError(
                f"未找到文档：{document_id}"
            )

        return self.store.load_artifact(
            document_id=document_id,
            artifact_name=artifact_name,
        )

    def delete_document(
        self,
        document_id: str,
    ) -> dict[str, Any]:
        """删除文档及其所有关联文件。"""

        document = self.registry.get_document(document_id)

        if document is None:
            return {
                "document_id": document_id,
                "deleted": False,
                "message": "文档不存在。",
            }

        # 先删除磁盘文件，文件操作成功后再删除数据库记录。
        deletion_result = self.store.delete_document(
            document_id=document_id,
            stored_filename=document["stored_filename"],
        )

        registry_deleted = self.registry.delete_document(
            document_id
        )

        if not registry_deleted:
            raise RuntimeError(
                "文件已删除，但数据库记录删除失败。"
            )

        return {
            "document_id": document_id,
            "deleted": True,
            "files": deletion_result,
        }

    def sync_registry(self) -> dict[str, int]:
        """扫描已有 Manifest，将未登记且内容不重复的文档同步到 SQLite。"""

        manifests = self.store.list_manifests()

        registered_count = 0
        skipped_count = 0

        for manifest in manifests:

            registration = (
                self.registry.register_document_if_new(
                    manifest
                )
            )

            if registration["registered"]:
                registered_count += 1
            else:
                skipped_count += 1

        return {
            "discovered": len(manifests),
            "registered": registered_count,
            "skipped": skipped_count,
        }
