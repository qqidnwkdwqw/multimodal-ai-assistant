"""测试统一配置模块及模块间配置一致性。"""

import inspect
from dataclasses import FrozenInstanceError

import pytest

from src.config import (
    AppConfig,
    ChunkingConfig,
    ContextConfig,
    DEFAULT_CONFIG,
    EmbeddingConfig,
    RetrievalConfig,
)


def test_default_config_structure():
    """测试配置分组可以正常访问。"""

    assert isinstance(DEFAULT_CONFIG, AppConfig)
    assert isinstance(
        DEFAULT_CONFIG.embedding,
        EmbeddingConfig,
    )
    assert isinstance(
        DEFAULT_CONFIG.chunking,
        ChunkingConfig,
    )
    assert isinstance(
        DEFAULT_CONFIG.retrieval,
        RetrievalConfig,
    )
    assert isinstance(
        DEFAULT_CONFIG.context,
        ContextConfig,
    )


def test_embedding_default_values():
    """测试 Embedding 配置默认值与迁移前一致。"""

    config = DEFAULT_CONFIG.embedding

    assert config.model_name == "BAAI/bge-small-zh-v1.5"
    assert config.device == "cpu"
    assert config.batch_size == 8
    assert config.normalize_embeddings is True


def test_chunking_default_values():
    """测试分块配置默认值与迁移前一致。"""

    config = DEFAULT_CONFIG.chunking

    assert config.chunk_size == 500
    assert config.overlap == 80


def test_retrieval_default_values():
    """测试检索配置默认值与迁移前一致。"""

    config = DEFAULT_CONFIG.retrieval

    assert config.method == "hybrid_rrf"
    assert config.top_k == 5
    assert config.candidate_k == 20
    assert config.rrf_k == 60
    assert config.bm25_k1 == 1.5
    assert config.bm25_b == 0.75
    assert config.query_instruction == (
        "为这个句子生成表示以用于检索相关文章："
    )


def test_context_default_values():
    """测试上下文配置默认值与迁移前一致。"""

    config = DEFAULT_CONFIG.context

    assert config.max_chars == 4000
    assert config.max_chunks == 5
    assert config.min_overlap == 30


def test_config_is_frozen():
    """测试配置对象不可意外修改。"""

    with pytest.raises(FrozenInstanceError):
        DEFAULT_CONFIG.embedding.model_name = "other-model"

    with pytest.raises(FrozenInstanceError):
        DEFAULT_CONFIG.retrieval.top_k = 10

    with pytest.raises(FrozenInstanceError):
        DEFAULT_CONFIG.chunking.chunk_size = 100


def test_embedding_module_constants_match_config():
    """测试 Embedding 模块公开常量与统一配置一致。"""

    from src.retrieval.embedding import (
        BATCH_SIZE,
        DEVICE,
        MODEL_NAME,
    )

    assert MODEL_NAME == DEFAULT_CONFIG.embedding.model_name
    assert DEVICE == DEFAULT_CONFIG.embedding.device
    assert BATCH_SIZE == DEFAULT_CONFIG.embedding.batch_size


def test_ingestion_constants_match_config():
    """测试文档导入模块公开常量与统一配置一致。"""

    from src.pipelines.document_ingestion import (
        DEFAULT_CHUNK_SIZE,
        DEFAULT_OVERLAP,
    )

    assert (
        DEFAULT_CHUNK_SIZE
        == DEFAULT_CONFIG.chunking.chunk_size
    )

    assert (
        DEFAULT_OVERLAP
        == DEFAULT_CONFIG.chunking.overlap
    )


def test_retrieval_constants_match_config():
    """测试检索模块公开常量与统一配置一致。"""

    from src.retrieval.bm25 import DEFAULT_B, DEFAULT_K1
    from src.retrieval.hybrid import (
        DEFAULT_CANDIDATE_K,
        DEFAULT_RRF_K,
    )
    from src.retrieval.similarity import QUERY_INSTRUCTION

    assert DEFAULT_K1 == DEFAULT_CONFIG.retrieval.bm25_k1
    assert DEFAULT_B == DEFAULT_CONFIG.retrieval.bm25_b

    assert (
        DEFAULT_CANDIDATE_K
        == DEFAULT_CONFIG.retrieval.candidate_k
    )

    assert DEFAULT_RRF_K == DEFAULT_CONFIG.retrieval.rrf_k

    assert (
        QUERY_INSTRUCTION
        == DEFAULT_CONFIG.retrieval.query_instruction
    )


def test_rag_constants_match_config():
    """测试 RAG 模块公开常量与统一配置一致。"""

    from src.rag.context_builder import (
        DEFAULT_MAX_CHARS,
        DEFAULT_MAX_CHUNKS,
        DEFAULT_MIN_OVERLAP,
    )
    from src.rag.rag_pipeline import (
        DEFAULT_RETRIEVAL_METHOD,
        DEFAULT_TOP_K,
    )

    assert (
        DEFAULT_MAX_CHARS
        == DEFAULT_CONFIG.context.max_chars
    )

    assert (
        DEFAULT_MAX_CHUNKS
        == DEFAULT_CONFIG.context.max_chunks
    )

    assert (
        DEFAULT_MIN_OVERLAP
        == DEFAULT_CONFIG.context.min_overlap
    )

    assert (
        DEFAULT_RETRIEVAL_METHOD
        == DEFAULT_CONFIG.retrieval.method
    )

    assert DEFAULT_TOP_K == DEFAULT_CONFIG.retrieval.top_k


def test_chunk_document_signature_keeps_defaults():
    """测试 chunk_document 的默认参数与统一配置一致。"""

    from src.document_parser.text_chunker import chunk_document

    signature = inspect.signature(chunk_document)

    assert signature.parameters["chunk_size"].default == (
        DEFAULT_CONFIG.chunking.chunk_size
    )

    assert signature.parameters["overlap"].default == (
        DEFAULT_CONFIG.chunking.overlap
    )


def test_retriever_signature_keeps_defaults():
    """测试统一检索器 search 的默认参数与统一配置一致。"""

    from src.retrieval.retriever import UnifiedRetriever

    signature = inspect.signature(UnifiedRetriever.search)

    assert signature.parameters["method"].default == (
        DEFAULT_CONFIG.retrieval.method
    )

    assert signature.parameters["top_k"].default == (
        DEFAULT_CONFIG.retrieval.top_k
    )

    assert signature.parameters["candidate_k"].default == (
        DEFAULT_CONFIG.retrieval.candidate_k
    )

    assert signature.parameters["rrf_k"].default == (
        DEFAULT_CONFIG.retrieval.rrf_k
    )


def test_explicit_parameters_override_defaults():
    """测试显式传入的参数仍然优先于默认配置。"""

    from src.rag.context_builder import build_context

    results = [
        {
            "chunk_id": "doc:p1:c1",
            "document_id": None,
            "document_filename": "doc.pdf",
            "page_number": 1,
            "text": "First evidence content.",
        },
        {
            "chunk_id": "doc:p1:c2",
            "document_id": None,
            "document_filename": "doc.pdf",
            "page_number": 1,
            "text": "Second evidence content.",
        },
    ]

    # 显式 max_chunks=1 只采用一条证据，
    # 而不是配置默认的 5 条。
    result = build_context(
        retrieval_results=results,
        max_chunks=1,
    )

    assert len(result["evidences"]) == 1
