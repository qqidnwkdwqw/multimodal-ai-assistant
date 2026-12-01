"""测试 AI 核心可选事件回调扩展：默认行为不变，传入回调时收到真实阶段事件。"""

import numpy as np
import pytest

from src.document_store.document_manager import DocumentManager
from src.pipelines.document_ingestion import ingest_pdf
from src.pipelines.batch_ingestion import ingest_pdf_directory
from src.rag.rag_pipeline import RAGPipeline
from src.retrieval.retriever import UnifiedRetriever

from tests.test_document_ingestion import (
    FakeEmbeddingModel,
    create_pdf,
)


class RecordingCallback:
    """记录全部回调事件。"""

    def __init__(self):
        self.events = []

    def __call__(self, event):
        self.events.append(event)


def build_small_corpus():
    """构造两份小文本块数据，供检索器测试使用。"""

    chunks = [
        {
            "chunk_id": "doc1:p1:c1",
            "document_filename": "doc1.pdf",
            "page_number": 1,
            "text": "操作系统是管理计算机硬件与软件资源的系统软件。",
        },
        {
            "chunk_id": "doc1:p1:c2",
            "document_filename": "doc1.pdf",
            "page_number": 1,
            "text": "进程是程序的一次执行，是资源分配的基本单位。",
        },
        {
            "chunk_id": "doc2:p1:c1",
            "document_filename": "doc2.pdf",
            "page_number": 1,
            "text": "向量检索使用余弦相似度计算文本之间的语义相关性。",
        },
    ]

    chunk_result = {
        "document": {"filename": "docs"},
        "chunks": chunks,
        "chunk_count": len(chunks),
    }

    embedded_chunks = [
        {**chunk, "embedding": [float(i), 0.5, 1.0]}
        for i, chunk in enumerate(chunks)
    ]

    embedded_result = {
        "document": {"filename": "docs"},
        "chunk_settings": {},
        "embedding_info": {
            "model_name": "fake-model",
            "device": "cpu",
            "batch_size": 8,
            "normalize_embeddings": True,
            "embedding_dimension": 3,
        },
        "chunk_count": len(chunks),
        "chunks": embedded_chunks,
    }

    return chunk_result, embedded_result


class QueryEmbeddingModel:
    """可回答查询向量化的模拟模型。"""

    device = "cpu"

    def encode(self, texts, **kwargs):
        return np.asarray(
            [
                [0.0, 0.5, 1.0]
                for _ in texts
            ],
            dtype=np.float32,
        )


def test_ingest_pdf_without_callback_behavior_unchanged(tmp_path):
    """未传入回调时事件代码路径完全不触发。"""

    pdf_path = tmp_path / "plain.pdf"
    create_pdf(pdf_path, text="Hello, callback-free document.")

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    assert result["status"] == "completed"


def test_ingest_pdf_emits_stage_events_in_order(tmp_path):
    """导入流水线按真实执行顺序发出阶段事件。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(
        pdf_path,
        text="操作系统是计算机系统的核心软件。",
    )

    callback = RecordingCallback()

    result = ingest_pdf(
        pdf_path=pdf_path,
        model=FakeEmbeddingModel(),
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
        event_callback=callback,
    )

    stages = [event["stage"] for event in callback.events]
    assert stages == [
        "validate",
        "parse",
        "parse",
        "clean",
        "clean",
        "chunk",
        "chunk",
        "embed",
        "embed",
        "archive",
        "archive",
    ]

    completed_events = [
        event for event in callback.events
        if event["event_type"] == "completed"
    ]

    by_stage = {
        event["stage"]: event
        for event in completed_events
    }

    assert by_stage["validate"]["data"]["sha256"] == result["sha256"]
    assert by_stage["parse"]["data"]["page_count"] == 1
    assert by_stage["chunk"]["data"]["chunk_count"] == 1
    assert by_stage["embed"]["data"]["model_name"] == (
        "BAAI/bge-small-zh-v1.5"
    )
    assert by_stage["archive"]["data"]["document_id"] == (
        result["document_id"]
    )

    # 事件字典携带观测约定中的全部字段。
    for event in callback.events:
        assert set(event) == {
            "stage",
            "event_type",
            "message",
            "data",
            "stage_instance_id",
        }


def test_import_pdf_duplicate_emits_skipped(tmp_path):
    """重复导入发出 duplicate_check skipped，不再进入导入流水线。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path, text="Duplicate detection document.")

    manager = DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    manager.import_pdf(pdf_path, model=FakeEmbeddingModel())

    callback = RecordingCallback()

    result = manager.import_pdf(
        pdf_path,
        model=FakeEmbeddingModel(),
        event_callback=callback,
    )

    assert result["status"] == "skipped"

    skipped = [
        event for event in callback.events
        if event["event_type"] == "skipped"
    ]
    assert len(skipped) == 1
    assert skipped[0]["stage"] == "duplicate_check"


def test_import_pdf_new_document_emits_register(tmp_path):
    """新文档导入发出 register completed 事件。"""

    pdf_path = tmp_path / "sample.pdf"
    create_pdf(pdf_path, text="Register stage document.")

    manager = DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    callback = RecordingCallback()

    result = manager.import_pdf(
        pdf_path,
        model=FakeEmbeddingModel(),
        event_callback=callback,
    )

    assert result["status"] == "completed"

    register_events = [
        event for event in callback.events
        if event["stage"] == "register"
    ]
    assert [e["event_type"] for e in register_events] == [
        "started",
        "completed",
    ]


def test_batch_ingestion_emits_per_file_events(tmp_path):
    """批量导入发出 scan 事件与带 stage_instance_id 的逐文件事件。"""

    pdf_dir = tmp_path / "pdfs"
    pdf_dir.mkdir()

    first = pdf_dir / "alpha.pdf"
    second = pdf_dir / "beta.pdf"
    create_pdf(first, text="First batch document.")
    create_pdf(second, text="Second batch document.")

    manager = DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed",
    )

    callback = RecordingCallback()

    result = ingest_pdf_directory(
        directory_path=pdf_dir,
        document_manager=manager,
        model=FakeEmbeddingModel(),
        event_callback=callback,
    )

    assert result["success_count"] == 2

    scan_events = [
        event for event in callback.events
        if event["stage"] == "scan"
    ]
    assert len(scan_events) == 1
    assert scan_events[0]["data"]["file_count"] == 2

    file_events = [
        event for event in callback.events
        if event["stage"] == "file_import"
    ]

    completed_files = {
        event["stage_instance_id"]
        for event in file_events
        if event["event_type"] == "completed"
    }

    assert completed_files == {"alpha.pdf", "beta.pdf"}

    # 单文件内部阶段事件也携带对应文件的实例标识。
    parse_events = [
        event for event in callback.events
        if event["stage"] == "parse"
    ]
    assert parse_events
    assert all(
        event["stage_instance_id"] in {"alpha.pdf", "beta.pdf"}
        for event in parse_events
    )


def test_unified_retriever_hybrid_emits_candidate_events():
    """Hybrid 检索发出 dense / bm25 / rrf 三个候选级阶段事件。"""

    chunk_result, embedded_result = build_small_corpus()

    retriever = UnifiedRetriever(
        chunk_result=chunk_result,
        embedded_result=embedded_result,
        model=QueryEmbeddingModel(),
    )

    callback = RecordingCallback()

    results = retriever.search(
        query="什么是操作系统",
        method="hybrid_rrf",
        top_k=2,
        candidate_k=3,
        rrf_k=60,
        event_callback=callback,
    )

    assert results

    stages = [event["stage"] for event in callback.events]
    assert stages == [
        "dense_retrieval",
        "dense_retrieval",
        "bm25_retrieval",
        "bm25_retrieval",
        "rrf_fusion",
        "rrf_fusion",
    ]

    completed = {
        event["stage"]: event
        for event in callback.events
        if event["event_type"] == "completed"
    }
    assert completed["dense_retrieval"]["data"]["candidate_count"] == 3
    assert completed["bm25_retrieval"]["data"]["candidate_count"] >= 1
    assert completed["rrf_fusion"]["data"]["result_count"] == 2


def test_unified_retriever_rejects_document_ids():
    """单语料检索器收到 document_ids 时明确拒绝。"""

    chunk_result, _ = build_small_corpus()

    retriever = UnifiedRetriever(chunk_result=chunk_result)

    with pytest.raises(ValueError, match="MultiDocumentRetriever"):
        retriever.search(
            query="测试",
            method="bm25",
            document_ids=["a" * 32],
        )


class FakeRetriever:
    """提供固定检索结果的测试检索器。"""

    supports_document_filter = True
    supports_event_callback = True

    def __init__(self):
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)

        return [
            {
                "rank": 1,
                "chunk_id": "doc1:p1:c1",
                "document_filename": "doc1.pdf",
                "page_number": 1,
                "text": "操作系统是管理计算机硬件与软件资源的系统软件。",
                "score": 0.9,
                "retrieval_method": kwargs.get("method"),
            }
        ]


class FakeLLMClient:
    """提供固定回答的测试 LLM 客户端。"""

    def generate(self, messages, **kwargs):
        return {
            "answer": (
                "操作系统是管理硬件与软件资源的系统软件。[E1]"
            ),
            "model": "fake-llm",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15,
            },
        }


def test_rag_pipeline_ask_emits_full_stage_sequence():
    """RAG 主流程发出检索、上下文、生成、引用校验阶段事件。"""

    retriever = FakeRetriever()

    pipeline = RAGPipeline(
        retriever=retriever,
        llm_client=FakeLLMClient(),
    )

    callback = RecordingCallback()

    result = pipeline.ask(
        query="什么是操作系统？",
        method="bm25",
        top_k=3,
        event_callback=callback,
    )

    assert result["status"] == "generated"
    assert result["citation_check"]["status"] == "valid"

    stages = [event["stage"] for event in callback.events]
    assert stages == [
        "retrieval",
        "retrieval",
        "context_building",
        "context_building",
        "prompt_building",
        "prompt_building",
        "llm_generation",
        "llm_generation",
        "citation_validation",
        "citation_validation",
    ]

    # 事件回调被转发给支持候选级事件的检索器。
    assert retriever.calls[0]["event_callback"] is callback

    completed = {
        event["stage"]: event
        for event in callback.events
        if event["event_type"] == "completed"
    }

    assert completed["retrieval"]["data"]["result_count"] == 1
    assert completed["context_building"]["data"]["evidence_count"] == 1
    assert completed["llm_generation"]["data"]["model"] == "fake-llm"
    assert completed["citation_validation"]["data"]["status"] == "valid"


def test_rag_pipeline_no_evidence_emits_skipped_events():
    """没有可用证据时发出 skipped 事件，不调用 LLM。"""

    class EmptyRetriever:
        supports_document_filter = True

        def search(self, **kwargs):
            return []

    pipeline = RAGPipeline(
        retriever=EmptyRetriever(),
        llm_client=FakeLLMClient(),
    )

    callback = RecordingCallback()

    result = pipeline.ask(
        query="这个问题没有答案",
        method="bm25",
        event_callback=callback,
    )

    assert result["status"] == "no_evidence"

    skipped = [
        event for event in callback.events
        if event["event_type"] == "skipped"
    ]
    assert {event["stage"] for event in skipped} == {
        "llm_generation",
        "citation_validation",
    }
