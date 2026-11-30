"""测试重复文档检测和幂等导入。"""

import hashlib
import json

from pathlib import Path

import numpy as np
import pymupdf
import pytest

from src.document_store.document_registry import DocumentRegistry
from src.document_store.document_manager import DocumentManager

from src.pipelines.document_ingestion import ingest_pdf

import src.pipelines.document_ingestion as ingestion
import src.pipelines.batch_ingestion as batch_ingestion


class FakeEmbeddingModel:
    """模拟 Embedding 模型。"""

    device = "cpu"

    def encode(self, texts, **kwargs):
        return np.asarray(
            [
                [float(len(text)), 1.0, 0.5]
                for text in texts
            ],
            dtype=np.float32,
        )


class RecordingEmbeddingModel(FakeEmbeddingModel):
    """记录模型实际执行的向量化次数。"""

    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))
        return super().encode(texts, **kwargs)


def create_pdf(pdf_path, content="Deduplication test content."):
    """创建测试 PDF。"""

    pdf_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), content)
        doc.save(pdf_path)


def create_manager(tmp_path):
    """创建独立测试目录的文档管理器。"""

    return DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )


def make_manifest(
    document_id,
    sha256,
    filename="sample.pdf",
):
    """构造合法 Manifest。"""

    return {
        "document_id": document_id,
        "original_filename": filename,
        "stored_filename": f"{document_id}_{filename}",
        "sha256": sha256,
        "imported_at": "2026-11-13T00:00:00+00:00",
        "status": "completed",
        "page_count": 1,
        "chunk_count": 1,
        "settings": {
            "chunk_size": 500,
            "overlap": 80,
            "model_name": "test-model",
            "device": "cpu",
            "batch_size": 8,
        },
    }


def test_find_document_by_sha256(tmp_path):
    """测试根据 SHA-256 查询文档。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    sha256 = "a" * 64

    manifest = make_manifest(
        document_id="1" * 32,
        sha256=sha256,
    )

    registry.register_document(manifest)

    document = registry.find_document_by_sha256(
        sha256
    )

    assert document is not None
    assert document["document_id"] == "1" * 32
    assert document["sha256"] == sha256

    assert registry.find_document_by_sha256(
        "b" * 64
    ) is None


def test_find_document_by_sha256_rejects_invalid_value(tmp_path):
    """测试非法 SHA-256 被拒绝。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    with pytest.raises(ValueError):
        registry.find_document_by_sha256("invalid")


def test_register_document_if_new_is_idempotent(tmp_path):
    """测试相同内容只登记一次。"""

    registry = DocumentRegistry(
        tmp_path / "registry.sqlite3"
    )

    sha256 = "c" * 64

    first = registry.register_document_if_new(
        make_manifest(
            document_id="1" * 32,
            sha256=sha256,
            filename="first.pdf",
        )
    )

    second = registry.register_document_if_new(
        make_manifest(
            document_id="2" * 32,
            sha256=sha256,
            filename="second.pdf",
        )
    )

    assert first["registered"] is True
    assert first["existing_document"] is None

    assert second["registered"] is False
    assert second["existing_document"]["document_id"] == (
        "1" * 32
    )

    assert registry.count_documents() == 1


def test_import_pdf_skips_duplicate_before_embedding(tmp_path):
    """测试重复 PDF 不重复执行 Embedding。"""

    first_pdf = tmp_path / "first.pdf"
    second_pdf = tmp_path / "second.pdf"

    create_pdf(first_pdf)

    # 复制完全相同的文件内容，但使用不同文件名。
    second_pdf.write_bytes(first_pdf.read_bytes())

    manager = create_manager(tmp_path)
    model = RecordingEmbeddingModel()

    first_result = manager.import_pdf(
        first_pdf,
        model=model,
    )

    assert first_result["status"] == "completed"

    original_call_count = len(model.calls)

    second_result = manager.import_pdf(
        second_pdf,
        model=model,
    )

    assert second_result["status"] == "skipped"
    assert second_result["duplicate"] is True

    assert second_result["document_id"] == (
        first_result["document_id"]
    )

    assert second_result["duplicate_of"] == (
        first_result["document_id"]
    )

    # 重复文件没有再次执行向量化。
    assert len(model.calls) == original_call_count

    # SQLite 只登记了一份文档。
    assert manager.list_documents()["total"] == 1

    # 原始 PDF 只保存了一份。
    assert len(list((tmp_path / "raw").glob("*.pdf"))) == 1


def test_import_pdf_accepts_different_content(tmp_path):
    """测试不同内容的 PDF 正常导入。"""

    first_pdf = tmp_path / "first.pdf"
    second_pdf = tmp_path / "second.pdf"

    create_pdf(first_pdf, "First document content.")
    create_pdf(second_pdf, "Completely different document content.")

    manager = create_manager(tmp_path)
    model = FakeEmbeddingModel()

    first_result = manager.import_pdf(
        first_pdf,
        model=model,
    )

    second_result = manager.import_pdf(
        second_pdf,
        model=model,
    )

    assert first_result["status"] == "completed"
    assert second_result["status"] == "completed"

    assert first_result["document_id"] != (
        second_result["document_id"]
    )

    assert manager.list_documents()["total"] == 2


def test_check_duplicate_pdf(tmp_path):
    """测试重复检测接口返回正确结果。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path)

    manager = create_manager(tmp_path)

    before_import = manager.check_duplicate_pdf(
        pdf_path
    )

    assert before_import["duplicate"] is False
    assert before_import["existing_document"] is None
    assert len(before_import["sha256"]) == 64

    imported = manager.import_pdf(
        pdf_path,
        model=FakeEmbeddingModel(),
    )

    after_import = manager.check_duplicate_pdf(
        pdf_path
    )

    assert after_import["duplicate"] is True

    assert after_import["existing_document"]["document_id"] == (
        imported["document_id"]
    )


def test_batch_skips_existing_duplicate_without_loading_model(
    tmp_path,
    monkeypatch,
):
    """测试全部文件均重复时不加载 Embedding 模型。"""

    original_pdf = tmp_path / "original.pdf"
    create_pdf(original_pdf)

    manager = create_manager(tmp_path)

    imported = manager.import_pdf(
        original_pdf,
        model=FakeEmbeddingModel(),
    )

    source_dir = tmp_path / "incoming"
    source_dir.mkdir()

    duplicate_pdf = source_dir / "duplicate.pdf"
    duplicate_pdf.write_bytes(
        original_pdf.read_bytes()
    )

    def fail_if_loading(*args, **kwargs):
        raise AssertionError(
            "全部文件重复时不应该加载 Embedding 模型。"
        )

    monkeypatch.setattr(
        batch_ingestion,
        "load_embedding_model",
        fail_if_loading,
    )

    result = manager.import_directory(
        directory_path=source_dir,
    )

    assert result["status"] == "completed"
    assert result["total_files"] == 1
    assert result["processed_count"] == 1

    assert result["success_count"] == 0
    assert result["skipped_count"] == 1
    assert result["failure_count"] == 0

    assert result["model_info"] is None

    assert result["items"][0]["status"] == "skipped"
    assert result["items"][0]["document_id"] == (
        imported["document_id"]
    )

    assert manager.list_documents()["total"] == 1


def test_batch_skips_duplicates_within_same_directory(
    tmp_path,
    monkeypatch,
):
    """测试同一批次中重复的 PDF 只导入一次。"""

    source_dir = tmp_path / "incoming"
    source_dir.mkdir()

    first_pdf = source_dir / "first.pdf"
    second_pdf = source_dir / "second.pdf"

    create_pdf(first_pdf)

    second_pdf.write_bytes(
        first_pdf.read_bytes()
    )

    manager = create_manager(tmp_path)

    model = RecordingEmbeddingModel()
    load_calls = []

    def fake_load(model_name, device):
        load_calls.append((model_name, device))
        return model

    monkeypatch.setattr(
        batch_ingestion,
        "load_embedding_model",
        fake_load,
    )

    result = manager.import_directory(
        directory_path=source_dir,
    )

    assert result["status"] == "completed"

    assert result["total_files"] == 2
    assert result["processed_count"] == 2

    assert result["success_count"] == 1
    assert result["skipped_count"] == 1
    assert result["failure_count"] == 0

    # 模型只加载一次。
    assert len(load_calls) == 1

    # 两个文件只产生一份文档登记。
    assert manager.list_documents()["total"] == 1

    assert [
        item["status"]
        for item in result["items"]
    ] == ["completed", "skipped"]


def test_ingest_pdf_accepts_precomputed_sha256(
    tmp_path,
    monkeypatch,
):
    """测试导入流水线可以复用预先计算的 SHA-256。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path)

    expected_sha256 = hashlib.sha256(
        pdf_path.read_bytes()
    ).hexdigest()

    def fail_if_calculating(*args, **kwargs):
        raise AssertionError(
            "提供 SHA-256 后不应该重新计算。"
        )

    monkeypatch.setattr(
        ingestion,
        "calculate_sha256",
        fail_if_calculating,
    )

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        sha256=expected_sha256,
    )

    manifest_path = (
        Path(result["processed_dir"]) / "manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    assert manifest["sha256"] == expected_sha256


def test_ingest_pdf_rejects_invalid_precomputed_sha256(
    tmp_path,
):
    """测试非法预计算 SHA-256 被拒绝。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path)

    with pytest.raises(ValueError, match="sha256"):
        ingest_pdf(
            pdf_path=pdf_path,
            model=FakeEmbeddingModel(),
            raw_root=tmp_path / "raw",
            processed_root=tmp_path / "processed",
            sha256="invalid",
        )
