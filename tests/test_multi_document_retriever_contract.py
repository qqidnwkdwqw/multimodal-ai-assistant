"""测试多文档检索器与 RAGPipeline 的接口契约。"""

import pytest

from src.retrieval.multi_document_retriever import MultiDocumentRetriever
from src.rag.rag_pipeline import RAGPipeline


class EmptyDocumentManager:
    """提供空文档注册表的测试对象。"""

    def list_documents(self, limit=20, offset=0, status=None):
        return {
            "items": [],
            "total": 0,
            "limit": limit,
            "offset": offset,
        }

    def get_artifact(self, document_id, artifact_name):
        raise AssertionError("空文档管理器不应该读取产物。")


class ModelWithoutName:
    """模拟无法自动识别模型名称的外部模型。"""

    def get_sentence_embedding_dimension(self):
        return 512


class NamedModel:
    """模拟具有明确模型名称的外部模型。"""

    def __init__(self, model_name):
        self.model_name = model_name

    def get_sentence_embedding_dimension(self):
        return 512


def test_external_model_without_name_requires_explicit_name():
    """测试无法识别身份的外部模型必须显式提供名称。"""

    with pytest.raises(ValueError, match="model_name"):
        MultiDocumentRetriever(
            document_manager=EmptyDocumentManager(),
            model=ModelWithoutName(),
        )


def test_external_model_accepts_explicit_name():
    """测试外部模型显式提供名称后可以正常初始化。"""

    retriever = MultiDocumentRetriever(
        document_manager=EmptyDocumentManager(),
        model=ModelWithoutName(),
        model_name="BAAI/bge-small-zh-v1.5",
    )

    assert retriever._model_name == "BAAI/bge-small-zh-v1.5"


def test_external_model_name_conflict_is_rejected():
    """测试模型对象名称与显式名称不一致时拒绝初始化。"""

    with pytest.raises(ValueError, match="不一致"):
        MultiDocumentRetriever(
            document_manager=EmptyDocumentManager(),
            model=NamedModel("model-a"),
            model_name="model-b",
        )


def test_same_dimension_different_model_is_rejected():
    """测试向量维度相同但模型名称不同仍然拒绝使用。"""

    retriever = MultiDocumentRetriever(
        document_manager=EmptyDocumentManager(),
        model=NamedModel("model-b"),
    )

    # 两个模型均为 512 维，但模型身份不同。
    with pytest.raises(ValueError, match="当前模型"):
        retriever._get_model({
            "model_name": "model-a",
            "embedding_dimension": 512,
        })


def test_rag_pipeline_ask_passes_document_ids():
    """测试 ask() 将 document_ids 传递到实际检索调用。"""

    document_id = "a" * 32

    class FakeFilteredRetriever:
        supports_document_filter = True

        def __init__(self):
            self.calls = []

        def search(self, **kwargs):
            self.calls.append(kwargs)
            return []

    retriever = FakeFilteredRetriever()

    pipeline = RAGPipeline(
        retriever=retriever,
    )

    result = pipeline.ask(
        query="测试问题",
        method="bm25",
        document_ids=[document_id],
    )

    assert len(retriever.calls) == 1

    assert retriever.calls[0]["document_ids"] == [
        document_id
    ]

    assert result["status"] == "no_evidence"


def test_legacy_retriever_rejects_document_filter():
    """测试旧检索器不能静默忽略文档筛选条件。"""

    class FakeLegacyRetriever:
        def search(self, **kwargs):
            return []

    pipeline = RAGPipeline(
        retriever=FakeLegacyRetriever(),
    )

    with pytest.raises(ValueError, match="不支持"):
        pipeline.prepare(
            query="测试问题",
            method="bm25",
            document_ids=["a" * 32],
        )
