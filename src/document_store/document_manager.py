
"""统一协调 PDF 导入、文档登记、查询和删除。"""

from pathlib import Path
from typing import Any

from src.document_store.document_registry import DocumentRegistry
from src.document_store.document_store import DocumentStore
from src.pipelines.document_ingestion import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP,
    DEFAULT_PROCESSED_ROOT,
    DEFAULT_RAW_ROOT,
    ingest_pdf,
)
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
    ) -> dict[str, Any]:
        """导入 PDF 并自动登记文档。

        参数：
            pdf_path：待导入 PDF 路径。
            model：已经加载的 Embedding 模型，可用于复用。
            model_name：Embedding 模型名称。
            device：模型运行设备。
            batch_size：向量化批处理数量。
            chunk_size：文本块最大长度。
            overlap：文本块重叠长度。
            header_texts：需要删除的页眉集合。

        返回：
            导入结果及对应的文档登记信息。
        """

        # 调用现有流水线，不重复实现 PDF 处理逻辑。
        result = ingest_pdf(
            pdf_path=pdf_path,
            model=model,
            model_name=model_name,
            device=device,
            batch_size=batch_size,
            chunk_size=chunk_size,
            overlap=overlap,
            header_texts=header_texts,
            raw_root=self.store.raw_root,
            processed_root=self.store.processed_root,
        )

        document_id = result["document_id"]

        # 读取导入流水线最后生成的 Manifest 并登记。
        try:
            manifest = self.store.read_manifest(document_id)

            registered = self.registry.register_document(manifest)

            if not registered:
                raise RuntimeError(
                    f"文档已经登记：{document_id}"
                )

        except Exception:
            # 登记失败时，清理本次已经生成的文件产物。
            try:
                self.store.delete_document(
                    document_id=document_id,
                    stored_filename=result["stored_filename"],
                )
            except Exception as cleanup_error:
                raise RuntimeError(
                    "文档登记失败，且自动清理未能完成。"
                    f"请检查文档目录：{result['processed_dir']}"
                ) from cleanup_error

            raise

        result["document"] = self.registry.get_document(
            document_id
        )

        return result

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
        """扫描已有 Manifest，将未登记的历史文档同步到 SQLite。

        适用于首次启用文档注册表，或恢复数据库后重新建立索引。
        """

        manifests = self.store.list_manifests()

        registered_count = 0
        skipped_count = 0

        for manifest in manifests:
            inserted = self.registry.register_document(manifest)

            if inserted:
                registered_count += 1
            else:
                skipped_count += 1

        return {
            "discovered": len(manifests),
            "registered": registered_count,
            "skipped": skipped_count,
        }
