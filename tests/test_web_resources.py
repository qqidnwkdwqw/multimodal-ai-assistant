"""测试 AppResources 资源容器：模型/检索器延迟加载与参数传递。"""

import pytest

from src.web_api.dependencies import AppResources


class FakeModelWithNoNameAttribute:
    """模拟真实 SentenceTransformer：没有 model_name 属性。"""

    device = "cpu"

    def get_sentence_embedding_dimension(self):
        return 3


class FakeDocumentManager:
    """提供空注册表的测试替身。"""

    def __init__(self):
        self.calls = {}

    def list_documents(self, limit=20, offset=0, status=None):
        return {"items": [], "total": 0, "limit": limit, "offset": offset}

    def get_artifact(self, document_id, artifact_name):
        raise AssertionError("空注册表不应该读取产物。")

    def get_document(self, document_id):
        return None


def test_retriever_creation_passes_model_name(web_config, monkeypatch):
    """检索器创建时必须显式传入模型名称。

    真实 SentenceTransformer 对象没有 model_name 属性，
    若不显式传名会被 MultiDocumentRetriever 的身份校验拒绝
    （回归：真实验收时三种检索全部因此 502）。
    """

    received = {}

    def fake_retriever_cls(**kwargs):
        received.update(kwargs)

        class FakeRetriever:
            def refresh(self):
                return {}

        return FakeRetriever()

    monkeypatch.setattr(
        "src.retrieval.multi_document_retriever.MultiDocumentRetriever",
        fake_retriever_cls,
    )

    monkeypatch.setattr(
        "src.retrieval.embedding.load_embedding_model",
        lambda model_name=None, device=None: FakeModelWithNoNameAttribute(),
    )

    resources = AppResources(
        config=web_config,
        document_manager=FakeDocumentManager(),
    )

    resources.get_retriever()

    assert received.get("model") is not None
    assert received.get("model_name") == "BAAI/bge-small-zh-v1.5"
    assert received.get("document_manager") is not None


def test_model_and_retriever_are_singletons(web_config, monkeypatch):
    """模型与检索器只创建一次。"""

    created = {"count": 0}

    def fake_model_factory(model_name=None, device=None):
        created["count"] += 1
        return FakeModelWithNoNameAttribute()

    monkeypatch.setattr(
        "src.retrieval.embedding.load_embedding_model",
        fake_model_factory,
    )

    resources = AppResources(
        config=web_config,
        document_manager=FakeDocumentManager(),
    )

    first = resources.get_embedding_model()
    second = resources.get_embedding_model()

    assert first is second
    assert created["count"] == 1


def test_search_with_lock_delegates_to_retriever(web_config, monkeypatch):
    """带锁检索把参数原样转发给检索器。"""

    calls = []

    class FakeRetriever:
        def search(self, **kwargs):
            calls.append(kwargs)
            return [{"rank": 1, "chunk_id": "x"}]

    resources = AppResources(
        config=web_config,
        document_manager=FakeDocumentManager(),
    )

    # 注入已初始化的检索器，避免真实模型加载。
    resources._retriever = FakeRetriever()

    result = resources.search_with_lock(
        query="测试",
        method="bm25",
        top_k=3,
        candidate_k=10,
        rrf_k=60,
        document_ids=None,
        event_callback=None,
    )

    assert result[0]["rank"] == 1
    assert calls[0]["query"] == "测试"
    assert calls[0]["method"] == "bm25"
