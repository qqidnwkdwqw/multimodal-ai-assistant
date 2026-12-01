"""多文档检索适配层：汇总文档数据并复用统一检索接口。"""

import copy
from collections.abc import Callable
from typing import Any

from src.config import DEFAULT_CONFIG
from src.retrieval.bm25 import DEFAULT_B, DEFAULT_K1
from src.retrieval.embedding import DEVICE, load_embedding_model
from src.retrieval.retriever import UnifiedRetriever


DEFAULT_PAGE_SIZE = 100


class MultiDocumentRetriever:
    """统一管理多份文档的检索范围、数据缓存和检索索引。"""

    supports_document_filter = True
    supports_event_callback = True

    def __init__(
        self,
        document_manager: Any,
        model: Any | None = None,
        device: str = DEVICE,
        k1: float = DEFAULT_K1,
        b: float = DEFAULT_B,
        model_name: str | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> None:
        """初始化多文档检索器。

        参数：
            document_manager：已经初始化的 DocumentManager。
            model：可选的外部 Embedding 模型。
            device：模型运行设备。
            k1、b：BM25 参数。
            model_name：外部模型名称，便于检查模型兼容性。
            page_size：读取文档注册表时的分页大小。
        """

        if not callable(getattr(document_manager, "list_documents", None)):
            raise ValueError("document_manager 必须提供 list_documents 方法。")

        if not callable(getattr(document_manager, "get_artifact", None)):
            raise ValueError("document_manager 必须提供 get_artifact 方法。")

        if not isinstance(device, str) or not device.strip():
            raise ValueError("device 必须是非空字符串。")

        if (
            isinstance(page_size, bool)
            or not isinstance(page_size, int)
            or page_size <= 0
        ):
            raise ValueError("page_size 必须是正整数。")

        if model_name is not None and (
            not isinstance(model_name, str) or not model_name.strip()
        ):
            raise ValueError("model_name 必须是非空字符串或 None。")

        # 尝试从外部模型对象获取模型名称。
        model_object_name = (
            getattr(model, "model_name", None)
            if model is not None
            else None
        )

        # 外部模型必须能够明确识别其身份。
        if model is not None:
            if model_name is None and (
                not isinstance(model_object_name, str)
                or not model_object_name.strip()
            ):
                raise ValueError(
                    "外部传入的 Embedding 模型无法识别模型名称，"
                    "请显式提供 model_name。"
                )

            # 显式名称与模型对象名称冲突时拒绝初始化。
            if (
                model_name is not None
                and model_object_name is not None
                and model_object_name != model_name
            ):
                raise ValueError(
                    "model_name 与外部模型对象的模型名称不一致。"
                )

        self.document_manager = document_manager
        self.device = device
        self.k1 = k1
        self.b = b
        self.page_size = page_size

        self._model = model

        # 优先使用显式名称，其次使用模型对象提供的名称。
        self._model_name = model_name or model_object_name

        self._documents: dict[str, dict[str, Any]] = {}
        self._retrievers: dict[tuple[str, ...], UnifiedRetriever] = {}

        # 初始化时只读取文档数据，不加载 Embedding 模型。
        self.refresh()

    def _load_document(
        self,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """读取并验证单份文档的文本块及向量数据。"""

        document_id = metadata.get("document_id")

        if not isinstance(document_id, str) or not document_id:
            raise ValueError("文档注册信息缺少有效 document_id。")

        chunk_result = self.document_manager.get_artifact(
            document_id,
            "chunks.json",
        )

        if not isinstance(chunk_result, dict):
            raise ValueError(f"文档 {document_id} 的 chunks.json 格式错误。")

        raw_chunks = chunk_result.get("chunks")

        if not isinstance(raw_chunks, list) or not raw_chunks:
            raise ValueError(f"文档 {document_id} 没有有效文本块。")

        # 统一使用当前注册表中的 document_id。
        normalized_chunks = []
        chunk_ids = set()

        for index, raw_chunk in enumerate(raw_chunks):
            if not isinstance(raw_chunk, dict):
                raise ValueError(
                    f"文档 {document_id} 的第 {index + 1} 个文本块格式错误。"
                )

            chunk = copy.deepcopy(raw_chunk)

            existing_id = chunk.get("document_id")

            if existing_id is not None and existing_id != document_id:
                raise ValueError(
                    f"文档 {document_id} 存在不匹配的文本块来源。"
                )

            chunk_id = chunk.get("chunk_id")
            text = chunk.get("text")

            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError(
                    f"文档 {document_id} 存在无效 chunk_id。"
                )

            if chunk_id in chunk_ids:
                raise ValueError(
                    f"文档 {document_id} 存在重复 chunk_id：{chunk_id}"
                )

            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"文档 {document_id} 存在空文本块。"
                )

            chunk["document_id"] = document_id

            if not chunk.get("document_filename"):
                chunk["document_filename"] = metadata.get(
                    "original_filename",
                    "unknown",
                )

            chunk_ids.add(chunk_id)
            normalized_chunks.append(chunk)

        chunk_result = copy.deepcopy(chunk_result)
        chunk_result["chunks"] = normalized_chunks

        document_info = chunk_result.get("document")

        if isinstance(document_info, dict):
            document_info["document_id"] = document_id

        # Embedding 文件缺失时仍保留文本块，允许 BM25 使用。
        try:
            embedding_result = self.document_manager.get_artifact(
                document_id,
                "embeddings.json",
            )
        except FileNotFoundError:
            embedding_result = None

        normalized_embedding_result = None

        if embedding_result is not None:
            if not isinstance(embedding_result, dict):
                raise ValueError(
                    f"文档 {document_id} 的 embeddings.json 格式错误。"
                )

            embedding_chunks = embedding_result.get("chunks")

            if not isinstance(embedding_chunks, list):
                raise ValueError(
                    f"文档 {document_id} 缺少有效 Embedding 文本块。"
                )

            embedding_map = {}

            for embedded_chunk in embedding_chunks:
                if not isinstance(embedded_chunk, dict):
                    raise ValueError("Embedding 文本块格式错误。")

                chunk_id = embedded_chunk.get("chunk_id")

                if not isinstance(chunk_id, str) or not chunk_id:
                    raise ValueError("Embedding 文本块缺少有效 chunk_id。")

                if chunk_id in embedding_map:
                    raise ValueError(
                        f"Embedding 数据存在重复 chunk_id：{chunk_id}"
                    )

                existing_id = embedded_chunk.get("document_id")

                if existing_id is not None and existing_id != document_id:
                    raise ValueError("Embedding 数据的 document_id 不匹配。")

                embedding_map[chunk_id] = embedded_chunk

            if embedding_map.keys() != chunk_ids:
                raise ValueError(
                    f"文档 {document_id} 的文本块与向量数据不一一对应。"
                )

            embedding_info = embedding_result.get("embedding_info")

            if not isinstance(embedding_info, dict):
                embedding_info = {}

            dimension = embedding_info.get("embedding_dimension")
            normalized_embedding_chunks = []

            for chunk in normalized_chunks:
                embedded_chunk = embedding_map[chunk["chunk_id"]]

                if embedded_chunk.get("text") != chunk["text"]:
                    raise ValueError(
                        f"文档 {document_id} 的文本和向量对应关系错误："
                        f"{chunk['chunk_id']}"
                    )

                vector = embedded_chunk.get("embedding")

                if not isinstance(vector, list) or not vector:
                    raise ValueError(
                        f"文本块 {chunk['chunk_id']} 缺少有效向量。"
                    )

                if (
                    isinstance(dimension, int)
                    and not isinstance(dimension, bool)
                    and dimension > 0
                    and len(vector) != dimension
                ):
                    raise ValueError(
                        f"文本块 {chunk['chunk_id']} 的向量维度不匹配。"
                    )

                normalized_embedding_chunks.append({
                    **chunk,
                    "embedding": copy.deepcopy(vector),
                })

            normalized_embedding_result = copy.deepcopy(embedding_result)
            normalized_embedding_result["chunks"] = (
                normalized_embedding_chunks
            )

        return {
            "metadata": copy.deepcopy(metadata),
            "chunk_result": chunk_result,
            "embedded_result": normalized_embedding_result,
            "embedding_info": (
                normalized_embedding_result.get("embedding_info", {})
                if normalized_embedding_result is not None
                else None
            ),
        }

    def refresh(self) -> dict[str, int]:
        """重新读取注册表并刷新文档缓存及检索索引。"""

        new_documents = {}
        offset = 0
        loaded_count = 0
        reused_count = 0

        while True:
            page = self.document_manager.list_documents(
                limit=self.page_size,
                offset=offset,
                status="completed",
            )

            if not isinstance(page, dict):
                raise ValueError("DocumentManager 分页结果格式错误。")

            items = page.get("items")

            if not isinstance(items, list):
                raise ValueError("DocumentManager 缺少文档列表。")

            total = page.get("total")

            for metadata in items:
                if not isinstance(metadata, dict):
                    raise ValueError("文档注册信息格式错误。")

                document_id = metadata.get("document_id")

                if not isinstance(document_id, str) or not document_id:
                    raise ValueError("文档注册信息缺少 document_id。")

                if document_id in new_documents:
                    raise ValueError(f"注册表中存在重复文档：{document_id}")

                old_document = self._documents.get(document_id)

                # 未发生变化的文档直接复用缓存。
                if (
                    old_document is not None
                    and old_document["metadata"] == metadata
                ):
                    new_documents[document_id] = old_document
                    reused_count += 1
                else:
                    new_documents[document_id] = self._load_document(
                        metadata
                    )
                    loaded_count += 1

            offset += len(items)

            if not items:
                break

            if (
                isinstance(total, int)
                and not isinstance(total, bool)
                and offset >= total
            ):
                break

            if len(items) < self.page_size:
                break

        removed_count = len(
            set(self._documents) - set(new_documents)
        )

        self._documents = new_documents

        # 文档集合发生刷新后，旧检索索引全部失效。
        self._retrievers.clear()

        return {
            "document_count": len(self._documents),
            "loaded": loaded_count,
            "reused": reused_count,
            "removed": removed_count,
            "chunk_count": sum(
                len(item["chunk_result"]["chunks"])
                for item in self._documents.values()
            ),
        }

    def _resolve_document_ids(
        self,
        document_ids: list[str] | None,
    ) -> list[str]:
        """确定本次查询允许使用的文档范围。"""

        if document_ids is None:
            selected_ids = list(self._documents)
        else:
            if not isinstance(document_ids, list):
                raise ValueError("document_ids 必须是列表或 None。")

            if not document_ids:
                raise ValueError("document_ids 不能为空列表。")

            if any(
                not isinstance(item, str) or not item.strip()
                for item in document_ids
            ):
                raise ValueError("document_ids 中存在无效文档 ID。")

            if len(document_ids) != len(set(document_ids)):
                raise ValueError("document_ids 中不允许存在重复 ID。")

            selected_ids = list(document_ids)

        if not selected_ids:
            raise ValueError("知识库中没有可供检索的文档。")

        missing_ids = [
            item
            for item in selected_ids
            if item not in self._documents
        ]

        if missing_ids:
            raise KeyError(f"知识库中不存在指定文档：{missing_ids}")

        return selected_ids

    def _validate_embedding_compatibility(
        self,
        document_ids: list[str],
    ) -> dict[str, Any]:
        """检查选中文档的 Embedding 模型和向量配置。"""

        missing = [
            document_id
            for document_id in document_ids
            if self._documents[document_id]["embedded_result"] is None
        ]

        if missing:
            raise ValueError(
                f"以下文档没有 Embedding 数据，无法进行 BGE/Hybrid 检索："
                f"{missing}"
            )

        infos = []

        for document_id in document_ids:
            info = self._documents[document_id]["embedding_info"]

            if not isinstance(info, dict):
                raise ValueError(
                    f"文档 {document_id} 缺少 Embedding 配置信息。"
                )

            model_name = info.get("model_name")
            dimension = info.get("embedding_dimension")
            normalize = info.get("normalize_embeddings")

            if not isinstance(model_name, str) or not model_name.strip():
                raise ValueError(
                    f"文档 {document_id} 的模型名称无效。"
                )

            if (
                isinstance(dimension, bool)
                or not isinstance(dimension, int)
                or dimension <= 0
            ):
                raise ValueError(
                    f"文档 {document_id} 的向量维度无效。"
                )

            if not isinstance(normalize, bool):
                raise ValueError(
                    f"文档 {document_id} 的向量归一化配置无效。"
                )

            infos.append((document_id, info))

        reference = infos[0][1]

        incompatible = []

        for document_id, info in infos[1:]:
            if any(
                info[field] != reference[field]
                for field in (
                    "model_name",
                    "embedding_dimension",
                    "normalize_embeddings",
                )
            ):
                incompatible.append(document_id)

        if incompatible:
            raise ValueError(
                "选中文档的 Embedding 配置不兼容。"
                f"基准文档：{infos[0][0]}；"
                f"不兼容文档：{incompatible}。"
            )

        return reference

    def _get_model(
        self,
        embedding_info: dict[str, Any],
    ) -> Any:
        """按需加载模型，并验证模型身份及向量维度。"""

        required_name = embedding_info["model_name"]
        required_dimension = embedding_info["embedding_dimension"]

        # 检查已有模型是否与文档使用的模型一致。
        if (
            self._model_name is not None
            and self._model_name != required_name
        ):
            raise ValueError(
                f"当前模型为 {self._model_name}，"
                f"但选中文档要求 {required_name}。"
            )

        if self._model is None:
            self._model = load_embedding_model(
                model_name=required_name,
                device=self.device,
            )

            if self._model is None:
                raise RuntimeError("Embedding 模型加载失败。")

            self._model_name = required_name

        # 再次检查模型对象自身提供的身份信息。
        actual_model_name = getattr(
            self._model,
            "model_name",
            None,
        )

        if (
            actual_model_name is not None
            and actual_model_name != required_name
        ):
            raise ValueError(
                f"实际加载模型为 {actual_model_name}，"
                f"但文档要求 {required_name}。"
            )

        # 如果模型能够提供维度信息，则进一步检查。
        dimension_getter = getattr(
            self._model,
            "get_sentence_embedding_dimension",
            None,
        )

        if callable(dimension_getter):
            actual_dimension = dimension_getter()

            if (
                actual_dimension is not None
                and actual_dimension != required_dimension
            ):
                raise ValueError(
                    f"模型向量维度为 {actual_dimension}，"
                    f"但文档要求 {required_dimension}。"
                )

        if self._model_name is None:
            self._model_name = required_name

        return self._model

    def _combine_documents(
        self,
        document_ids: list[str],
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """将选中文档的文本块和向量合并为统一语料。"""

        chunks = []
        embedded_chunks = []
        all_have_embeddings = True

        for document_id in document_ids:
            document = self._documents[document_id]

            chunks.extend(
                copy.deepcopy(document["chunk_result"]["chunks"])
            )

            embedded_result = document["embedded_result"]

            if embedded_result is None:
                all_have_embeddings = False
            else:
                embedded_chunks.extend(
                    copy.deepcopy(embedded_result["chunks"])
                )

        # chunk_id 必须在本次检索语料中唯一。
        seen_ids = set()

        for chunk in chunks:
            chunk_id = chunk["chunk_id"]

            if chunk_id in seen_ids:
                raise ValueError(
                    f"多文档语料存在重复 chunk_id：{chunk_id}"
                )

            seen_ids.add(chunk_id)

        chunk_result = {
            "document": {
                "document_ids": list(document_ids),
            },
            "chunks": chunks,
            "chunk_count": len(chunks),
        }

        embedded_result = None

        if all_have_embeddings:
            reference_info = copy.deepcopy(
                self._documents[document_ids[0]]["embedding_info"]
            )

            embedded_result = {
                "embedding_info": reference_info,
                "chunks": embedded_chunks,
                "chunk_count": len(embedded_chunks),
            }

        return chunk_result, embedded_result

    def _get_retriever(
        self,
        document_ids: list[str],
    ) -> UnifiedRetriever:
        """获取指定文档范围对应的缓存检索器。"""

        cache_key = tuple(document_ids)

        if cache_key not in self._retrievers:
            chunk_result, embedded_result = self._combine_documents(
                document_ids
            )

            self._retrievers[cache_key] = UnifiedRetriever(
                chunk_result=chunk_result,
                embedded_result=embedded_result,
                model=None,
                k1=self.k1,
                b=self.b,
            )

        return self._retrievers[cache_key]

    def search(
        self,
        query: str,
        method: str = DEFAULT_CONFIG.retrieval.method,
        top_k: int = DEFAULT_CONFIG.retrieval.top_k,
        candidate_k: int = DEFAULT_CONFIG.retrieval.candidate_k,
        rrf_k: int = DEFAULT_CONFIG.retrieval.rrf_k,
        document_ids: list[str] | None = None,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[dict[str, Any]]:
        """在指定文档范围内执行统一检索。

        参数：
            query：用户问题。
            method：bge、bm25 或 hybrid_rrf。
            top_k：最终返回数量。
            candidate_k：混合检索候选数量。
            rrf_k：RRF 平滑参数。
            document_ids：指定文档 ID 列表；None 表示全部文档。
            event_callback：可选事件回调，转发给底层统一检索器；
                默认 None 时行为与旧版本完全一致。
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("查询内容不能为空。")

        if method not in UnifiedRetriever.SUPPORTED_METHODS:
            raise ValueError(f"不支持的检索方法：{method}")

        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or top_k <= 0
        ):
            raise ValueError("top_k 必须是正整数。")

        if method == "hybrid_rrf":
            if (
                isinstance(candidate_k, bool)
                or not isinstance(candidate_k, int)
                or candidate_k < top_k
            ):
                raise ValueError(
                    "candidate_k 必须是不小于 top_k 的整数。"
                )

            if (
                isinstance(rrf_k, bool)
                or not isinstance(rrf_k, int)
                or rrf_k <= 0
            ):
                raise ValueError("rrf_k 必须是正整数。")

        selected_ids = self._resolve_document_ids(document_ids)

        model = None

        # BM25 不需要 Embedding 兼容性检查，也不加载模型。
        if method in ("bge", "hybrid_rrf"):
            embedding_info = self._validate_embedding_compatibility(
                selected_ids
            )

            model = self._get_model(embedding_info)

        retriever = self._get_retriever(selected_ids)

        # BM25 索引可以先构建，模型在首次 BGE/Hybrid 查询时注入。
        if model is not None:
            retriever.model = model

        return retriever.search(
            query=query,
            method=method,
            top_k=top_k,
            candidate_k=candidate_k,
            rrf_k=rrf_k,
            event_callback=event_callback,
        )
