"""集中管理项目核心默认配置。"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EmbeddingConfig:
    """Embedding 模型配置。"""

    model_name: str = "BAAI/bge-small-zh-v1.5"
    device: str = "cpu"
    batch_size: int = 8
    normalize_embeddings: bool = True


@dataclass(frozen=True)
class ChunkingConfig:
    """文本分块配置。"""

    chunk_size: int = 500
    overlap: int = 80


@dataclass(frozen=True)
class RetrievalConfig:
    """检索模块配置。"""

    method: str = "hybrid_rrf"
    top_k: int = 5
    candidate_k: int = 20
    rrf_k: int = 60

    bm25_k1: float = 1.5
    bm25_b: float = 0.75

    query_instruction: str = (
        "为这个句子生成表示以用于检索相关文章："
    )


@dataclass(frozen=True)
class ContextConfig:
    """RAG 上下文配置。"""

    max_chars: int = 4000
    max_chunks: int = 5
    min_overlap: int = 30


@dataclass(frozen=True)
class AppConfig:
    """项目统一配置入口。"""

    embedding: EmbeddingConfig = field(
        default_factory=EmbeddingConfig
    )

    chunking: ChunkingConfig = field(
        default_factory=ChunkingConfig
    )

    retrieval: RetrievalConfig = field(
        default_factory=RetrievalConfig
    )

    context: ContextConfig = field(
        default_factory=ContextConfig
    )


DEFAULT_CONFIG = AppConfig()
