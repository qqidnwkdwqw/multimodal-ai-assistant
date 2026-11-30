"""测试 PDF 批量导入模块。"""

from pathlib import Path

import numpy as np
import pytest
import pymupdf

import src.pipelines.batch_ingestion as batch_ingestion

from src.pipelines.batch_ingestion import ingest_pdf_directory
from src.document_store.document_manager import DocumentManager


class FakeEmbeddingModel:
    """模拟 Embedding 模型。"""

    device = "cpu"

    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))

        return np.asarray(
            [
                [float(len(text)), 1.0, 0.5]
                for text in texts
            ],
            dtype=np.float32,
        )


class FakeDocumentManager:
    """模拟文档管理器，记录导入调用。"""

    def __init__(self, fail_names=None):
        self.calls = []
        self.fail_names = set(fail_names or [])

    def import_pdf(self, **kwargs):
        pdf_path = Path(kwargs["pdf_path"])
        self.calls.append(kwargs)

        if pdf_path.name in self.fail_names:
            raise ValueError("模拟文档导入失败。")

        return {
            "status": "completed",
            "document_id": pdf_path.stem,
            "original_filename": pdf_path.name,
        }


def create_pdf(pdf_path, content="Batch import test."):
    """创建测试 PDF。"""

    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), content)
        doc.save(pdf_path)


def test_batch_import_reuses_one_model(tmp_path, monkeypatch):
    """测试多份 PDF 只加载一次模型，并按顺序处理。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    (source_dir / "b.pdf").write_bytes(b"fake")
    (source_dir / "a.PDF").write_bytes(b"fake")
    (source_dir / "ignore.txt").write_text("ignore")

    model = FakeEmbeddingModel()
    load_calls = []

    def fake_load(model_name, device):
        load_calls.append((model_name, device))
        return model

    monkeypatch.setattr(
        batch_ingestion,
        "load_embedding_model",
        fake_load,
    )

    manager = FakeDocumentManager()

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=manager,
    )

    assert result["status"] == "completed"
    assert result["total_files"] == 2
    assert result["success_count"] == 2
    assert result["failure_count"] == 0

    # 只加载一次模型。
    assert len(load_calls) == 1

    # 两份 PDF 使用同一个模型对象。
    assert len(manager.calls) == 2

    assert all(
        call["model"] is model
        for call in manager.calls
    )

    # 文件按名称排序。
    assert [
        Path(call["pdf_path"]).name
        for call in manager.calls
    ] == ["a.PDF", "b.pdf"]


def test_batch_import_uses_filename_header_config(tmp_path):
    """测试不同 PDF 可以使用独立的页眉配置。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    (source_dir / "a.pdf").write_bytes(b"fake")
    (source_dir / "b.pdf").write_bytes(b"fake")

    manager = FakeDocumentManager()

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=manager,
        model=FakeEmbeddingModel(),
        header_texts_by_filename={
            "a.pdf": {"header-a"},
            "b.pdf": {"header-b"},
        },
    )

    assert result["success_count"] == 2

    assert manager.calls[0]["header_texts"] == {"header-a"}
    assert manager.calls[1]["header_texts"] == {"header-b"}


def test_batch_import_continues_after_failure(tmp_path):
    """测试单份 PDF 失败后继续处理其他文件。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    for filename in ("a.pdf", "b.pdf", "c.pdf"):
        (source_dir / filename).write_bytes(b"fake")

    manager = FakeDocumentManager(
        fail_names={"b.pdf"}
    )

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=manager,
        model=FakeEmbeddingModel(),
    )

    assert result["status"] == "partial"
    assert result["total_files"] == 3
    assert result["processed_count"] == 3
    assert result["success_count"] == 2
    assert result["failure_count"] == 1

    failed_item = result["items"][1]

    assert failed_item["status"] == "failed"
    assert failed_item["error_type"] == "ValueError"

    assert len(manager.calls) == 3


def test_batch_import_stops_after_failure_when_disabled(tmp_path):
    """测试关闭继续处理后，在首次失败时停止。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    for filename in ("a.pdf", "b.pdf", "c.pdf"):
        (source_dir / filename).write_bytes(b"fake")

    manager = FakeDocumentManager(
        fail_names={"b.pdf"}
    )

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=manager,
        model=FakeEmbeddingModel(),
        continue_on_error=False,
    )

    assert result["status"] == "partial"
    assert result["total_files"] == 3
    assert result["processed_count"] == 2
    assert result["success_count"] == 1
    assert result["failure_count"] == 1
    assert result["stopped_early"] is True


def test_batch_import_recursive_scan(tmp_path):
    """测试递归扫描子目录。"""

    source_dir = tmp_path / "source"

    (source_dir / "sub").mkdir(parents=True)

    (source_dir / "a.pdf").write_bytes(b"fake")
    (source_dir / "sub" / "b.pdf").write_bytes(b"fake")

    manager = FakeDocumentManager()

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=manager,
        model=FakeEmbeddingModel(),
        recursive=True,
    )

    assert result["total_files"] == 2
    assert result["success_count"] == 2


def test_batch_import_empty_directory_does_not_load_model(
    tmp_path,
    monkeypatch,
):
    """测试空目录不触发模型加载。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    def fail_if_loading(*args, **kwargs):
        raise AssertionError("空目录不应该加载模型。")

    monkeypatch.setattr(
        batch_ingestion,
        "load_embedding_model",
        fail_if_loading,
    )

    result = ingest_pdf_directory(
        directory_path=source_dir,
        document_manager=FakeDocumentManager(),
    )

    assert result["status"] == "completed"
    assert result["total_files"] == 0
    assert result["success_count"] == 0
    assert result["model_info"] is None


def test_batch_import_rejects_invalid_directory(tmp_path):
    """测试无效目录被拒绝。"""

    with pytest.raises(FileNotFoundError):
        ingest_pdf_directory(
            directory_path=tmp_path / "missing",
            document_manager=FakeDocumentManager(),
        )

    file_path = tmp_path / "file.txt"
    file_path.write_text("test")

    with pytest.raises(NotADirectoryError):
        ingest_pdf_directory(
            directory_path=file_path,
            document_manager=FakeDocumentManager(),
        )


@pytest.mark.parametrize(
    ("kwargs", "error_message"),
    [
        ({"batch_size": 0}, "batch_size"),
        ({"chunk_size": 0}, "chunk_size"),
        ({"chunk_size": 100, "overlap": 100}, "overlap"),
        ({"recursive": 1}, "recursive"),
    ],
)
def test_batch_import_rejects_invalid_settings(
    tmp_path,
    kwargs,
    error_message,
):
    """测试批量导入参数校验。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    with pytest.raises(ValueError, match=error_message):
        ingest_pdf_directory(
            directory_path=source_dir,
            document_manager=FakeDocumentManager(),
            **kwargs,
        )


def test_document_manager_import_directory_delegates(
    tmp_path,
    monkeypatch,
):
    """测试 DocumentManager 正确委托批量导入模块。"""

    import src.document_store.document_manager as manager_module

    manager = DocumentManager.__new__(DocumentManager)
    captured = {}

    def fake_ingest_pdf_directory(**kwargs):
        captured.update(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(
        manager_module,
        "ingest_pdf_directory",
        fake_ingest_pdf_directory,
    )

    result = manager.import_directory(
        directory_path=tmp_path,
        recursive=True,
    )

    assert result["status"] == "completed"
    assert captured["document_manager"] is manager
    assert captured["recursive"] is True


def test_batch_import_complete_document_manager_flow(tmp_path):
    """测试批量导入与真实文档管理流程的集成。"""

    source_dir = tmp_path / "source"
    source_dir.mkdir()

    create_pdf(source_dir / "a.pdf", "First document content.")
    create_pdf(source_dir / "b.pdf", "Second document content.")

    manager = DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    model = FakeEmbeddingModel()

    result = manager.import_directory(
        directory_path=source_dir,
        model=model,
        model_name="test-embedding-model",
    )

    assert result["status"] == "completed"
    assert result["success_count"] == 2
    assert result["failure_count"] == 0

    # 每份 PDF 都执行一次向量化，但没有重复创建模型。
    assert len(model.calls) == 2

    # 两份文档均进入 SQLite 注册表。
    documents = manager.list_documents()

    assert documents["total"] == 2

    # 检查向量化结果和文档 ID。
    for item in result["items"]:
        document_id = item["document_id"]

        embedding_result = manager.get_artifact(
            document_id,
            "embeddings.json",
        )

        assert (
            embedding_result["embedding_info"]["model_name"]
            == "test-embedding-model"
        )

        assert embedding_result["chunk_count"] > 0
