"""pytest 公共夹具：为 Web API 测试提供模拟模型与应用工厂。"""

import numpy as np
import pytest

from src.document_store.document_manager import DocumentManager
from src.web_api.app import create_app
from src.web_api.config import WebConfig
from src.web_api.dependencies import AppResources


class WebFakeEmbeddingModel:
    """模拟 BGE 模型：3 维向量，与默认模型名一致，避免下载真实模型。"""

    model_name = "BAAI/bge-small-zh-v1.5"
    device = "cpu"

    def encode(self, texts, **kwargs):
        return np.asarray(
            [
                [float(len(text)) % 7.0 + 0.1, 0.5, 1.0]
                for text in texts
            ],
            dtype=np.float32,
        )

    def get_sentence_embedding_dimension(self):
        return 3

    def get_embedding_dimension(self):
        return 3


@pytest.fixture
def fake_embedding_model_factory():
    """返回模型工厂函数（每次创建新实例）。"""

    return lambda: WebFakeEmbeddingModel()


@pytest.fixture
def web_config(tmp_path):
    """构建指向临时目录的 Web 配置。"""

    return WebConfig(
        host="127.0.0.1",
        port=8000,
        access_token=None,
        cors_origins=(),
        max_upload_mb=10,
        max_upload_files=8,
        max_pdf_pages=100,
        ai_workers=2,
        allowed_import_dirs=(),
        project_root=tmp_path,
        frontend_dist=tmp_path / "web" / "dist",
        observability_db=(
            tmp_path / "data" / "processed" / "observability"
            / "observability.sqlite3"
        ),
        job_artifact_root=(
            tmp_path / "data" / "processed" / "observability" / "jobs"
        ),
        upload_root=tmp_path / "data" / "processed" / "uploads",
        registry_path=None,
    )


@pytest.fixture
def web_resources(web_config, tmp_path, monkeypatch):
    """构建资源容器：注入临时 DocumentManager，模拟模型加载。"""

    fake_factory = lambda model_name=None, device=None: (
        WebFakeEmbeddingModel()
    )

    # 补丁模型加载：包括评估入口模块在 import 时绑定的本地引用，
    # 避免测试间顺序导致真实模型被下载加载。
    monkeypatch.setattr(
        "src.retrieval.embedding.load_embedding_model",
        fake_factory,
    )

    for module_path in (
        "src.retrieval.run_evaluation",
        "src.retrieval.compare_retrieval",
        "src.retrieval.similarity",
        "src.retrieval.hybrid",
    ):
        module = __import__(module_path, fromlist=["load_embedding_model"])

        monkeypatch.setattr(
            module,
            "load_embedding_model",
            fake_factory,
        )

    document_manager = DocumentManager(
        registry_path=tmp_path / "registry.sqlite3",
        raw_root=tmp_path / "raw",
        processed_root=tmp_path / "processed_docs",
    )

    return AppResources(
        config=web_config,
        document_manager=document_manager,
    )


@pytest.fixture
def web_client(web_config, web_resources):
    """构建测试客户端（不进入 lifespan，避免关闭共享执行器）。"""

    app = create_app(
        config=web_config,
        resources=web_resources,
    )

    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        yield client
