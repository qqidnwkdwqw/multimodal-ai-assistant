"""测试 PDF 文档导入流水线。"""

import hashlib
import json
from pathlib import Path

import numpy as np
import pymupdf
import pytest

import src.pipelines.document_ingestion as ingestion
from src.pipelines.document_ingestion import ingest_pdf


class FakeEmbeddingModel:
    """模拟 Embedding 模型，避免测试时下载和加载真实模型。"""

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
    """记录向量化调用内容的模拟模型。"""

    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))
        return super().encode(texts, **kwargs)


def create_pdf(pdf_path, text=None):
    """创建临时 PDF 测试文件。"""

    with pymupdf.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
        doc.save(pdf_path)


def read_json(path):
    """读取并解析 JSON 文件。"""

    return json.loads(path.read_text(encoding="utf-8"))


def test_ingest_pdf_complete_flow(tmp_path):
    """测试完整导入流程：解析、清洗、分块、向量化与保存。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(
        pdf_path,
        text="Hello world, this is a test document."
    )

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    document_id = result["document_id"]

    # 每次导入生成独立的 32 位十六进制 UUID
    assert len(document_id) == 32

    # 原始文件以 UUID 前缀归档到 raw 目录
    stored_path = tmp_path / "raw" / f"{document_id}_sample.pdf"
    assert stored_path.is_file()

    # 五个处理产物都保存在 document_id 目录中
    document_dir = tmp_path / "processed" / document_id

    for artifact_name in (
        "parsed.json",
        "cleaned.json",
        "chunks.json",
        "embeddings.json",
        "manifest.json",
    ):
        assert (document_dir / artifact_name).is_file()

    # 文本块 ID 使用文档 UUID，而不是文件名
    chunks_data = read_json(document_dir / "chunks.json")

    assert chunks_data["document"]["document_id"] == document_id
    assert chunks_data["chunks"][0]["chunk_id"] == (
        f"{document_id}:p1:c1"
    )
    assert chunks_data["chunks"][0]["document_id"] == document_id

    # 向量由模拟模型生成，首维是文本块长度
    embeddings_data = read_json(
        document_dir / "embeddings.json"
    )

    assert embeddings_data["chunks"][0]["embedding"][0] > 0.0

    # 清单最后写入，并记录原始文件内容摘要
    manifest = read_json(document_dir / "manifest.json")

    assert manifest["status"] == "completed"
    assert manifest["document_id"] == document_id

    expected_sha256 = hashlib.sha256(
        pdf_path.read_bytes()
    ).hexdigest()

    assert manifest["sha256"] == expected_sha256

    # 返回结果与磁盘产物保持一致
    assert result["status"] == "completed"
    assert result["processed_dir"] == str(document_dir)
    assert result["chunk_count"] == chunks_data["chunk_count"]


def test_ingest_pdf_rejects_missing_file(tmp_path):
    """测试不存在的 PDF 被正确拒绝。"""

    with pytest.raises(FileNotFoundError):
        ingest_pdf(
            pdf_path=tmp_path / "missing.pdf",
            model=FakeEmbeddingModel(),
            raw_root=tmp_path / "raw",
            processed_root=tmp_path / "processed",
        )


def test_ingest_pdf_rejects_empty_pdf(tmp_path):
    """测试没有可提取文本的 PDF 被正确拒绝。"""

    pdf_path = tmp_path / "empty.pdf"
    create_pdf(pdf_path)  # 只创建页面，不写入文本

    processed_root = tmp_path / "processed"

    with pytest.raises(
        ValueError,
        match="文本",
    ):
        ingest_pdf(
            pdf_path=pdf_path,
            model=FakeEmbeddingModel(),
            raw_root=tmp_path / "raw",
            processed_root=processed_root,
        )

    # 导入失败时不应留下任何处理产物
    assert not processed_root.exists()


def test_ingest_pdf_reuses_provided_model(tmp_path, monkeypatch):
    """测试复用外部加载的模型，不重复初始化。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path, text="Model reuse test content.")

    def fail_if_loading(*args, **kwargs):
        raise AssertionError(
            "提供模型时不应再次加载模型"
        )

    monkeypatch.setattr(
        ingestion,
        "load_embedding_model",
        fail_if_loading,
    )

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    assert result["status"] == "completed"


def test_ingest_pdf_calls_embedding_with_chunk_texts(tmp_path):
    """测试向量化接口收到全部文本块正文。"""

    pdf_path = tmp_path / "sample.pdf"

    create_pdf(
        pdf_path,
        text=(
            "First sentence for chunking. "
            "Second sentence for chunking."
        ),
    )

    model = RecordingEmbeddingModel()

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=model,
        chunk_size=20,
        overlap=0,
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    # 所有文本块一次性交给模型，只调用一次
    assert len(model.calls) == 1

    chunks_data = read_json(
        Path(result["processed_dir"]) / "chunks.json"
    )

    assert model.calls[0] == [
        chunk["text"] for chunk in chunks_data["chunks"]
    ]


def test_ingest_pdf_default_header_set_is_empty(
    tmp_path,
    monkeypatch,
):
    """测试新流水线默认不删除任何页眉。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path, text="Ordinary document content.")

    import src.document_parser.text_cleaner as cleaner

    real_clean_document = cleaner.clean_document
    received = {}

    def spy_clean_document(parsed_result, header_texts=None):
        received["header_texts"] = header_texts
        return real_clean_document(parsed_result, header_texts)

    monkeypatch.setattr(
        ingestion,
        "clean_document",
        spy_clean_document,
    )

    ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    # 未传页眉参数时，流水线传入空集合而不是默认页眉
    assert received["header_texts"] == set()
