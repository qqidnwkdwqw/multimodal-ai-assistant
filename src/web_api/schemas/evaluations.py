"""实验与评估接口 Schema。"""

from typing import Any, Literal

from pydantic import BaseModel, Field

from src.web_api.schemas.common import StrictModel
from src.web_api.schemas.search import RetrievalMethod


class DatasetUploadRequest(StrictModel):
    """POST /evaluations/datasets 请求。"""

    name: str = Field(min_length=1, max_length=120)
    content: dict[str, Any]


class DatasetMeta(BaseModel):
    """数据集元信息。"""

    name: str
    dataset_name: str | None = None
    dataset_version: str | None = None
    description: str | None = None
    question_count: int | None = None
    categories: dict[str, str] | None = None
    source: str
    size_bytes: int


class DatasetListResponse(BaseModel):
    """GET /evaluations/datasets 响应。"""

    items: list[DatasetMeta]


class DatasetQueryItem(BaseModel):
    """数据集单题。"""

    query_id: str
    query: str
    category: str | None = None
    relevant_chunks: dict[str, int]


class DatasetDetailResponse(BaseModel):
    """GET /evaluations/datasets/{name} 响应。"""

    name: str
    meta: DatasetMeta
    items: list[DatasetQueryItem]
    total: int
    offset: int
    limit: int


class RetrievalEvalRunRequest(StrictModel):
    """POST /evaluations/retrieval/run 请求。"""

    dataset: str = Field(min_length=1, max_length=120)
    top_k: int = Field(default=5, ge=1, le=100)
    embeddings_file: str | None = None


class RetrievalCompareRunRequest(StrictModel):
    """POST /evaluations/retrieval/compare 请求。"""

    dataset: str = Field(min_length=1, max_length=120)
    top_k: int = Field(default=5, ge=1, le=100)
    candidate_k: int = Field(default=20, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1, le=1000)
    chunks_file: str | None = None
    embeddings_file: str | None = None


class RagBatchRunRequest(StrictModel):
    """POST /evaluations/rag/batch 请求。"""

    dataset: str = Field(min_length=1, max_length=120)
    methods: list[RetrievalMethod] = ["bm25", "bge", "hybrid_rrf"]
    top_k: int = Field(default=5, ge=1, le=100)
    candidate_k: int = Field(default=20, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1, le=1000)
    max_context_chars: int = Field(default=4000, ge=100, le=100000)
    max_context_chunks: int = Field(default=3, ge=1, le=50)
    llm_model: str = "deepseek-flash"
    base_url: str | None = None
    max_tokens: int = Field(default=4096, ge=1, le=32768)
    skip_faithfulness: bool = False
    skip_answer_relevance: bool = False
    evaluator_model: str | None = None
    evaluator_reasoning_effort: Literal[
        "low", "medium", "high", "xhigh", "max"
    ] | None = None
    evaluator_max_completion_tokens: int = Field(
        default=4096, ge=1, le=32768
    )
    chunks_file: str | None = None
    embeddings_file: str | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)


class ReportSummary(BaseModel):
    """实验报告摘要。"""

    report_id: str
    name: str
    source: str
    kind: str
    created_at: str | None = None
    size_bytes: int


class ReportListResponse(BaseModel):
    """GET /evaluations/reports 响应。"""

    items: list[ReportSummary]


class ReportContentResponse(BaseModel):
    """GET /evaluations/reports/{id} 响应（摘要视图，按需分页）。"""

    report_id: str
    name: str
    info: dict[str, Any]
    summary: dict[str, Any]
    queries: list[dict[str, Any]] | None = None
    total_queries: int | None = None
    offset: int | None = None
    limit: int | None = None
