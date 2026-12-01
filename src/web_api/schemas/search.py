"""检索与 RAG 接口 Schema。"""

from typing import Any, Literal

from pydantic import BaseModel, Field

from src.web_api.schemas.common import StrictModel

RetrievalMethod = Literal["bge", "bm25", "hybrid_rrf"]


class SearchRequest(StrictModel):
    """POST /search 请求。"""

    query: str = Field(min_length=1, max_length=4000)
    method: RetrievalMethod = "hybrid_rrf"
    top_k: int = Field(default=5, ge=1, le=100)
    candidate_k: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=1000)
    document_ids: list[str] | None = None


class SearchResultItem(BaseModel):
    """统一检索结果条目。"""

    rank: int
    chunk_id: str
    document_id: str | None = None
    document_filename: str | None = None
    page_number: int | None = None
    text: str
    score: float
    retrieval_method: str
    score_type: str | None = None
    extra: dict[str, Any] | None = None


class SearchResponse(BaseModel):
    """POST /search 响应。"""

    results: list[SearchResultItem]
    method: str
    top_k: int
    elapsed_ms: int
    job_id: str


class RagEvaluateOptions(StrictModel):
    """RAG 问答的可选评估开关。"""

    faithfulness: bool = False
    answer_relevance: bool = False


class RagAskRequest(StrictModel):
    """POST /rag/ask 请求。"""

    query: str = Field(min_length=1, max_length=4000)
    method: RetrievalMethod = "hybrid_rrf"
    top_k: int = Field(default=5, ge=1, le=100)
    candidate_k: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=1000)
    max_context_chars: int = Field(default=4000, ge=100, le=100000)
    max_context_chunks: int = Field(default=5, ge=1, le=50)
    min_overlap: int = Field(default=30, ge=1, le=500)
    document_ids: list[str] | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=32768)
    llm_model: str = "deepseek-flash"
    base_url: str | None = None
    evaluate: RagEvaluateOptions = RagEvaluateOptions()
    session_id: str | None = None


class EvaluateJobRequest(StrictModel):
    """POST /rag/jobs/{job_id}/evaluate 请求。"""

    kind: Literal["faithfulness", "answer_relevance", "both"] = "both"


class SessionCreateRequest(StrictModel):
    """POST /rag/sessions 请求。"""

    title: str = Field(default="新会话", min_length=1, max_length=200)


class SessionMessage(BaseModel):
    """会话消息。"""

    message_id: str
    role: str
    content: str
    job_id: str | None = None
    created_at: str


class SessionSummary(BaseModel):
    """会话摘要。"""

    session_id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


class SessionListResponse(BaseModel):
    """GET /rag/sessions 响应。"""

    items: list[SessionSummary]
    total: int
    offset: int
    limit: int


class SessionDetailResponse(BaseModel):
    """GET /rag/sessions/{id} 响应。"""

    session_id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0
    messages: list[SessionMessage] = []
