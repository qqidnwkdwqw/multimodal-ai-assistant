
"""测试统一文档管理接口。"""

import numpy as np
import pymupdf

from pathlib import Path

from src.document_store.document_manager import DocumentManager


class FakeEmbeddingModel:
    """模拟 Embedding 模型，避免加载真实模型。"""

    device = "cpu"

    def encode(self, texts, **kwargs):
        return np.asarray(
            [
                [float(len(text)), 1.0, 0.5]
                for text in texts
            ],
            dtype=np.float32,
        )


def create_pdf(pdf_path):
    """创建临时 PDF 测试文件。"""

    with pymupdf.open() as doc:
        page = doc.new_page()

        page.insert_text(
            (72, 72),
            "This is a test document for document management.",
        )

        doc.save(pdf_path)


def create_manager(tmp_path, registry_name="registry.sqlite3"):
    """创建使用独立测试目录的文档管理器。"""

    return DocumentManager(
        registry_path=tmp_path / registry_name,
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )


def test_document_manager_complete_flow(tmp_path):
    """测试导入、登记、查询、读取和删除。"""

    pdf_path = tmp_path / "sample.pdf"

    create_pdf(pdf_path)

    manager = create_manager(tmp_path)

    result = manager.import_pdf(
        pdf_path,
        model=FakeEmbeddingModel(),
    )

    document_id = result["document_id"]

    # 检查导入结果和数据库登记。
    assert result["status"] == "completed"

    document = manager.get_document(document_id)

    assert document is not None
    assert document["original_filename"] == "sample.pdf"

    # 检查文档列表。
    documents = manager.list_documents()

    assert documents["total"] == 1
    assert len(documents["items"]) == 1

    # 检查文本块读取。
    chunks = manager.get_artifact(
        document_id,
        "chunks.json",
    )

    assert chunks["chunk_count"] > 0
    assert chunks["document"]["document_id"] == document_id

    # 记录删除前的文件位置。
    raw_file = Path(result["raw_file_path"])
    processed_dir = Path(result["processed_dir"])

    assert raw_file.is_file()
    assert processed_dir.is_dir()

    # 执行删除。
    deletion = manager.delete_document(document_id)

    assert deletion["deleted"] is True
    assert not raw_file.exists()
    assert not processed_dir.exists()

    assert manager.get_document(document_id) is None
    assert manager.list_documents()["total"] == 0


def test_document_manager_sync_registry(tmp_path):
    """测试从历史 Manifest 恢复数据库登记。"""

    pdf_path = tmp_path / "sample.pdf"

    create_pdf(pdf_path)

    # 第一个管理器导入文档。
    manager1 = create_manager(tmp_path)

    result = manager1.import_pdf(
        pdf_path,
        model=FakeEmbeddingModel(),
    )

    document_id = result["document_id"]

    # 第二个管理器使用新的数据库，但共享原有文件目录。
    manager2 = create_manager(
        tmp_path,
        registry_name="recovered_registry.sqlite3",
    )

    sync_result = manager2.sync_registry()

    assert sync_result["discovered"] == 1
    assert sync_result["registered"] == 1
    assert sync_result["skipped"] == 0

    # 验证数据库已经恢复。
    document = manager2.get_document(document_id)

    assert document is not None
    assert document["status"] == "completed"

    # 重复同步不应该重复登记。
    second_sync = manager2.sync_registry()

    assert second_sync["registered"] == 0
    assert second_sync["skipped"] == 1
