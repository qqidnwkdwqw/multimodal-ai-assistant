"""多文档检索测试：验证文档筛选、缓存、模型管理和来源追踪。"""

import copy

import numpy as np
import pytest

from src.retrieval import multi_document_retriever as retriever_module
from src.retrieval.multi_document_retriever import MultiDocumentRetriever
from src.rag.context_builder import build_context
from src.rag.rag_pipeline import RAGPipeline


class FakeDocumentManager:
    """模拟 DocumentManager，避免读取真实文件。"""

    def __init__(self, documents):
        self.documents = {
            item["metadata"]["document_id"]: copy.deepcopy(item)
            for item in documents
        }

    def list_documents(self, limit=20, offset=0, status=None):
        """模拟分页查询文档注册表。"""

        items = [
            item["metadata"]
            for item in self.documents.values()
            if status is None or item["metadata"]["status"] == status
        ]

        return {
            "items": copy.deepcopy(items[offset:offset + limit]),
            "total": len(items)
        }

    def get_artifact(self, document_id, artifact_name):
        """模拟读取文档 JSON 产物。"""

        if document_id not in self.documents:
            raise KeyError(document_id)

        artifacts = self.documents[document_id]["artifacts"]

        if artifact_name not in artifacts:
            raise FileNotFoundError(artifact_name)

        return copy.deepcopy(artifacts[artifact_name])


class FakeModel:
    """模拟 SentenceTransformer。"""

    model_name = "model-a"
    device = "cpu"

    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, **kwargs):
        return np.tile(
            np.array([[1.0, 0.0]], dtype=np.float32),
            (len(texts), 1)
        )


def make_document(
    document_id,
    filename,
    text,
    model_name="model-a",
    dimension=2,
    normalize=True,
    include_embeddings=True
):
    """构造一份包含文本块和向量的模拟文档。"""

    chunk = {
        "chunk_id": f"{document_id}:p1:c1",
        "document_id": document_id,
        "document_filename": filename,
        "page_number": 1,
        "chunk_index": 1,
        "text": text,
        "char_count": len(text)
    }

    artifacts = {
        "chunks.json": {
            "document": {
                "document_id": document_id,
                "filename": filename
            },
            "chunk_count": 1,
            "chunks": [chunk]
        }
    }

    if include_embeddings:
        artifacts["embeddings.json"] = {
            "embedding_info": {
                "model_name": model_name,
                "embedding_dimension": dimension,
                "normalize_embeddings": normalize,
                "device": "cpu",
                "batch_size": 8
            },
            "chunk_count": 1,
            "chunks": [
                {
                    **chunk,
                    "embedding": [1.0, 0.0]
                }
            ]
        }

    metadata = {
        "document_id": document_id,
        "original_filename": filename,
        "stored_filename": f"{document_id}_{filename}",
        "status": "completed",
        "updated_at": "2026-11-14",
        "chunk_count": 1,
        "settings": {}
    }

    return {
        "metadata": metadata,
        "artifacts": artifacts
    }


@pytest.fixture
def sample_manager():
    """提供两份不同来源的模拟文档。"""

    return FakeDocumentManager([
        make_document(
            "a" * 32,
            "same.pdf",
            "retrieval systems use indexing"
        ),
        make_document(
            "b" * 32,
            "same.pdf",
            "retrieval systems organize documents"
        )
    ])


def test_initialization_does_not_load_model(sample_manager, monkeypatch):
    """测试初始化和刷新不会加载 Embedding 模型。"""

    def unexpected_load(**kwargs):
        raise AssertionError("初始化阶段不应该加载模型。")

    monkeypatch.setattr(
        retriever_module,
        "load_embedding_model",
        unexpected_load
    )

    retriever = MultiDocumentRetriever(
        sample_manager,
        page_size=1
    )

    assert len(retriever._documents) == 2
    assert retriever._model is None


def test_bm25_search_all_documents(sample_manager):
    """测试 BM25 可以跨多份文档检索。"""

    retriever = MultiDocumentRetriever(sample_manager)

    results = retriever.search(
        query="retrieval",
        method="bm25",
        top_k=5
    )

    assert len(results) == 2

    assert {
        item["document_id"]
        for item in results
    } == {"a" * 32, "b" * 32}


def test_search_selected_document(sample_manager):
    """测试只在指定文档范围内检索。"""

    retriever = MultiDocumentRetriever(sample_manager)

    results = retriever.search(
        query="retrieval",
        method="bm25",
        document_ids=["a" * 32]
    )

    assert len(results) == 1
    assert results[0]["document_id"] == "a" * 32


@pytest.mark.parametrize(
    "document_ids,error_type",
    [
        ([], ValueError),
        ("a" * 32, ValueError),
        (["a" * 32, "a" * 32], ValueError),
        (["c" * 32], KeyError)
    ]
)
def test_invalid_document_ids(
    sample_manager,
    document_ids,
    error_type
):
    """测试无效文档范围被拒绝。"""

    retriever = MultiDocumentRetriever(sample_manager)

    with pytest.raises(error_type):
        retriever.search(
            query="retrieval",
            method="bm25",
            document_ids=document_ids
        )


def test_refresh_updates_document_cache(sample_manager):
    """测试新增和删除文档后可以刷新缓存。"""

    retriever = MultiDocumentRetriever(sample_manager)

    retriever.search(
        query="retrieval",
        method="bm25"
    )

    assert retriever._retrievers

    sample_manager.documents["c" * 32] = make_document(
        "c" * 32,
        "third.pdf",
        "retrieval indexing architecture"
    )

    refresh_result = retriever.refresh()

    assert refresh_result["document_count"] == 3
    assert refresh_result["loaded"] == 1
    assert not retriever._retrievers

    del sample_manager.documents["a" * 32]

    refresh_result = retriever.refresh()

    assert refresh_result["document_count"] == 2
    assert refresh_result["removed"] == 1

    results = retriever.search(
        query="retrieval",
        method="bm25"
    )

    assert "a" * 32 not in {
        item["document_id"]
        for item in results
    }


def test_bge_loads_model_once(sample_manager, monkeypatch):
    """测试首次 BGE 检索加载模型，后续查询复用。"""

    calls = []

    def fake_load(model_name, device):
        calls.append((model_name, device))
        return FakeModel()

    monkeypatch.setattr(
        retriever_module,
        "load_embedding_model",
        fake_load
    )

    retriever = MultiDocumentRetriever(sample_manager)

    first = retriever.search(
        query="retrieval",
        method="bge"
    )

    second = retriever.search(
        query="retrieval",
        method="bge"
    )

    assert len(first) > 0
    assert len(second) > 0
    assert len(calls) == 1

    assert all(
        item["document_id"] in {"a" * 32, "b" * 32}
        for item in first
    )


def test_hybrid_preserves_document_id(sample_manager, monkeypatch):
    """测试 Hybrid RRF 融合结果保留来源 ID。"""

    monkeypatch.setattr(
        retriever_module,
        "load_embedding_model",
        lambda **kwargs: FakeModel()
    )

    retriever = MultiDocumentRetriever(sample_manager)

    results = retriever.search(
        query="retrieval",
        method="hybrid_rrf",
        top_k=2,
        candidate_k=5
    )

    assert len(results) == 2

    assert all(
        item["document_id"] in {"a" * 32, "b" * 32}
        for item in results
    )


def test_incompatible_models_block_bge_but_not_bm25():
    """测试模型不兼容时只禁止 BGE 和 Hybrid。"""

    manager = FakeDocumentManager([
        make_document(
            "a" * 32,
            "a.pdf",
            "retrieval indexing",
            model_name="model-a"
        ),
        make_document(
            "b" * 32,
            "b.pdf",
            "retrieval documents",
            model_name="model-b"
        )
    ])

    retriever = MultiDocumentRetriever(manager)

    # BM25 不依赖 Embedding 模型。
    assert retriever.search(
        query="retrieval",
        method="bm25"
    )

    with pytest.raises(ValueError, match="不兼容"):
        retriever.search(
            query="retrieval",
            method="bge"
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("embedding_dimension", 3),
        ("normalize_embeddings", False)
    ]
)
def test_incompatible_embedding_settings(field, value):
    """测试向量维度或归一化配置不一致时拒绝 BGE。"""

    first = make_document(
        "a" * 32,
        "a.pdf",
        "retrieval indexing"
    )

    second = make_document(
        "b" * 32,
        "b.pdf",
        "retrieval documents"
    )

    second["artifacts"]["embeddings.json"]["embedding_info"][field] = value

    if field == "embedding_dimension":
        second["artifacts"]["embeddings.json"]["chunks"][0]["embedding"] = [
            1.0,
            0.0,
            0.0
        ]

    manager = FakeDocumentManager([first, second])
    retriever = MultiDocumentRetriever(manager)

    with pytest.raises(ValueError, match="不兼容"):
        retriever.search(
            query="retrieval",
            method="bge"
        )


def test_missing_embedding_still_supports_bm25():
    """测试缺少向量文件的文档仍能使用 BM25。"""

    manager = FakeDocumentManager([
        make_document(
            "a" * 32,
            "a.pdf",
            "retrieval indexing"
        ),
        make_document(
            "b" * 32,
            "b.pdf",
            "retrieval documents",
            include_embeddings=False
        )
    ])

    retriever = MultiDocumentRetriever(manager)

    assert retriever.search(
        query="retrieval",
        method="bm25"
    )

    with pytest.raises(ValueError, match="没有 Embedding 数据"):
        retriever.search(
            query="retrieval",
            method="bge"
        )


def test_duplicate_chunk_id_across_documents_is_rejected():
    """测试不同文档之间不允许出现相同 chunk_id。"""

    first = make_document(
        "a" * 32,
        "a.pdf",
        "retrieval indexing"
    )

    second = make_document(
        "b" * 32,
        "b.pdf",
        "retrieval documents"
    )

    second_id = first["artifacts"]["chunks.json"]["chunks"][0]["chunk_id"]

    second["artifacts"]["chunks.json"]["chunks"][0]["chunk_id"] = second_id
    second["artifacts"]["embeddings.json"]["chunks"][0]["chunk_id"] = second_id

    manager = FakeDocumentManager([first, second])
    retriever = MultiDocumentRetriever(manager)

    with pytest.raises(ValueError, match="重复 chunk_id"):
        retriever.search(
            query="retrieval",
            method="bm25"
        )


def test_context_builder_does_not_merge_same_filename_documents():
    """测试同名 PDF 的证据不会被错误去重。"""

    text = "This is the same evidence content from two documents."

    results = [
        {
            "chunk_id": "a:p1:c1",
            "document_id": "a" * 32,
            "document_filename": "same.pdf",
            "page_number": 1,
            "text": text
        },
        {
            "chunk_id": "b:p1:c1",
            "document_id": "b" * 32,
            "document_filename": "same.pdf",
            "page_number": 1,
            "text": text
        }
    ]

    result = build_context(results)

    assert len(result["evidences"]) == 2

    assert {
        item["document_id"]
        for item in result["evidences"]
    } == {"a" * 32, "b" * 32}


def test_context_builder_deduplicates_same_document():
    """测试同一文档同一页的重复证据仍然去重。"""

    text = "This is the same evidence content from one document."

    results = [
        {
            "chunk_id": "a:p1:c1",
            "document_id": "a" * 32,
            "document_filename": "same.pdf",
            "page_number": 1,
            "text": text
        },
        {
            "chunk_id": "a:p1:c2",
            "document_id": "a" * 32,
            "document_filename": "same.pdf",
            "page_number": 1,
            "text": text
        }
    ]

    result = build_context(results)

    assert len(result["evidences"]) == 1


def test_rag_pipeline_passes_document_ids():
    """测试 RAGPipeline 将文档范围传递给多文档检索器。"""

    document_id = "a" * 32

    class FakeFilteredRetriever:
        supports_document_filter = True

        def __init__(self):
            self.calls = []

        def search(self, **kwargs):
            self.calls.append(kwargs)

            return [{
                "rank": 1,
                "chunk_id": f"{document_id}:p1:c1",
                "document_id": document_id,
                "document_filename": "test.pdf",
                "page_number": 1,
                "text": "retrieval evidence",
                "score": 0.9,
                "retrieval_method": "bm25"
            }]

    retriever = FakeFilteredRetriever()
    pipeline = RAGPipeline(retriever=retriever)

    result = pipeline.prepare(
        query="retrieval",
        method="bm25",
        document_ids=[document_id]
    )

    assert retriever.calls[0]["document_ids"] == [document_id]

    assert result["context_result"]["evidences"][0]["document_id"] == (
        document_id
    )
