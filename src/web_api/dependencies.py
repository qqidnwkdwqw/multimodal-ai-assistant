"""应用级共享资源：DocumentManager、Embedding 模型与检索器的
延迟加载单例，并用锁保护初始化、刷新与查询之间的并发竞争。"""

import threading
from typing import Any

from src.web_api.config import WebConfig


class AppResources:
    """Web API 层的资源容器（依赖注入载体）。

    资源全部延迟加载：
        - DocumentManager 在首次使用时创建；
        - Embedding 模型在首次检索/导入时加载并缓存；
        - MultiDocumentRetriever 在首次检索/RAG 时创建，
          之后通过 refresh() 增量同步文档注册表。
    """

    def __init__(
        self,
        config: WebConfig,
        document_manager: Any | None = None,
    ):
        """初始化资源容器。

        参数：
            config：Web 配置。
            document_manager：可注入的 DocumentManager（测试用）。
        """

        self.config = config
        self._document_manager = document_manager
        self._embedding_model: Any | None = None
        self._retriever: Any | None = None
        self._lock = threading.RLock()

    def get_document_manager(self) -> Any:
        """获取共享的 DocumentManager 实例。"""

        with self._lock:
            if self._document_manager is None:
                from src.document_store.document_manager import (
                    DocumentManager,
                )

                self._document_manager = DocumentManager(
                    registry_path=self.config.registry_path,
                )

            return self._document_manager

    def get_embedding_model(self) -> Any:
        """获取共享的 Embedding 模型（延迟加载，仅加载一次）。"""

        with self._lock:
            if self._embedding_model is None:
                from src.retrieval.embedding import (
                    DEVICE,
                    MODEL_NAME,
                    load_embedding_model,
                )

                self._embedding_model = load_embedding_model(
                    model_name=MODEL_NAME,
                    device=DEVICE,
                )

            return self._embedding_model

    def get_retriever(self) -> Any:
        """获取共享的多文档检索器（首次创建时刷新注册表）。"""

        with self._lock:
            if self._retriever is None:
                from src.retrieval.embedding import MODEL_NAME
                from src.retrieval.multi_document_retriever import (
                    MultiDocumentRetriever,
                )

                # 真实 SentenceTransformer 对象可能不暴露 model_name 属性，
                # 显式传入配置中的模型名称以满足检索器的身份校验。
                self._retriever = MultiDocumentRetriever(
                    document_manager=self.get_document_manager(),
                    model=self.get_embedding_model(),
                    model_name=MODEL_NAME,
                )

            return self._retriever

    def refresh_retriever(self) -> dict[str, int] | None:
        """增量刷新检索器文档缓存；检索器尚未创建时不做任何事。"""

        with self._lock:
            if self._retriever is None:
                return None

            return self._retriever.refresh()

    def search_with_lock(self, **kwargs: Any) -> list[dict[str, Any]]:
        """带锁执行检索，避免与 refresh / 模型初始化并发竞争。"""

        with self._lock:
            return self.get_retriever().search(**kwargs)

    def status(self) -> dict[str, Any]:
        """返回资源加载状态。"""

        with self._lock:
            document_manager = self._document_manager

            document_count = (
                document_manager.list_documents(
                    limit=1
                )["total"]
                if document_manager is not None
                else None
            )

            retriever_document_count = None

            if self._retriever is not None:
                retriever_document_count = len(
                    self._retriever._documents
                )

            return {
                "embedding_model_loaded": (
                    self._embedding_model is not None
                ),
                "retriever_initialized": self._retriever is not None,
                "document_count": document_count,
                "retriever_document_count": retriever_document_count,
            }
