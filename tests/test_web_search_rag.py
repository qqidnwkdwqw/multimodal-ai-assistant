"""测试检索与 RAG 接口：统一检索、文档范围、问答任务与会话管理。"""

import json

import pytest

from tests.web_helpers import make_pdf_bytes, upload_pdf, wait_job


def test_search_returns_results(web_client):
    """检索接口返回真实文本块与来源信息。"""

    job = upload_pdf(
        web_client,
        text=(
            "操作系统是管理计算机硬件与软件资源的系统软件。"
            "进程是程序的一次执行，是资源分配的基本单位。"
            "内存管理负责为进程分配和回收存储空间。"
        ),
    )

    document_id = job["result_summary"]["document_id"]

    response = web_client.post(
        "/api/v1/search",
        json={
            "query": "什么是操作系统",
            "method": "bm25",
            "top_k": 3,
            "document_ids": [document_id],
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["job_id"]
    assert data["results"], "检索应返回结果"

    first = data["results"][0]

    assert first["rank"] == 1
    assert first["document_id"] == document_id
    assert first["page_number"] == 1
    assert first["chunk_id"].startswith(document_id)
    assert first["text"]

    # 检索过程被记录为观测任务与阶段事件。
    events = web_client.get(
        f"/api/v1/jobs/{data['job_id']}/events"
    ).json()["items"]

    assert any(
        event["stage_name"] == "retrieval"
        and event["event_type"] == "completed"
        for event in events
    )


def test_search_hybrid_emits_candidate_events(web_client):
    """Hybrid 检索记录候选级阶段事件。"""

    upload_pdf(web_client, text="语义检索与关键词检索的混合文档。")

    response = web_client.post(
        "/api/v1/search",
        json={
            "query": "混合检索",
            "method": "hybrid_rrf",
            "top_k": 2,
            "candidate_k": 4,
        },
    )

    assert response.status_code == 200, response.text

    job_id = response.json()["job_id"]

    events = web_client.get(
        f"/api/v1/jobs/{job_id}/events"
    ).json()["items"]

    stages = {event["stage_name"] for event in events}

    assert {
        "dense_retrieval",
        "bm25_retrieval",
        "rrf_fusion",
    } <= stages


def test_search_invalid_document_ids(web_client):
    """文档范围包含不存在的文档时返回 400。"""

    response = web_client.post(
        "/api/v1/search",
        json={
            "query": "测试",
            "method": "bm25",
            "document_ids": ["f" * 32],
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "document_not_found"


class FakeLLMClient:
    """模拟生成模型：返回带引用的回答。"""

    def generate(self, messages, **kwargs):
        return {
            "answer": (
                "操作系统是管理硬件与软件资源的系统软件。[E1]"
            ),
            "model": "fake-llm",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 20,
                "completion_tokens": 10,
                "total_tokens": 30,
            },
        }

    def close(self):
        pass


class FakeFaithfulnessEvaluator:
    """模拟评估模型：返回忠实度 JSON。"""

    def generate(self, messages, **kwargs):
        return {
            "answer": json.dumps(
                {
                    "claims": [
                        {
                            "claim": "操作系统是管理资源的系统软件。",
                            "supported": True,
                            "evidence_ids": ["E1"],
                            "reason": "证据 E1 直接支持。",
                        }
                    ]
                },
                ensure_ascii=False,
            ),
            "model": "fake-evaluator",
            "finish_reason": "stop",
            "usage": None,
        }

    def close(self):
        pass


class FakeRelevanceEvaluator:
    """模拟评估模型：返回相关性 JSON。"""

    def generate(self, messages, **kwargs):
        return {
            "answer": json.dumps(
                {
                    "score": 4,
                    "reason": "回答完整覆盖问题。",
                    "covered_aspects": ["定义"],
                    "missing_aspects": [],
                    "off_topic_content": [],
                },
                ensure_ascii=False,
            ),
            "model": "fake-evaluator",
            "finish_reason": "stop",
            "usage": None,
        }

    def close(self):
        pass


@pytest.fixture
def rag_mocks(monkeypatch):
    """为 RAG 服务注入模拟生成与评估客户端。"""

    import src.web_api.services.rag_service as rag_service

    monkeypatch.setattr(
        rag_service,
        "build_generation_client",
        lambda llm_model, base_url=None: FakeLLMClient(),
    )

    def fake_evaluator():
        return FakeFaithfulnessEvaluator()

    # 两个评估器按阶段区分：先由调用顺序决定。
    evaluations = {"count": 0}

    def fake_evaluator_factory():
        evaluations["count"] += 1

        if evaluations["count"] % 2 == 1:
            return FakeFaithfulnessEvaluator()

        return FakeRelevanceEvaluator()

    monkeypatch.setattr(
        rag_service,
        "build_evaluator_client",
        fake_evaluator_factory,
    )

    return evaluations


def test_rag_ask_full_pipeline(web_client, rag_mocks):
    """RAG 问答任务：检索→生成→引用校验→双评估，阶段事件完整。"""

    upload_pdf(
        web_client,
        text=(
            "操作系统是管理计算机硬件与软件资源的系统软件。"
            "进程是资源分配的基本单位。"
        ),
    )

    response = web_client.post(
        "/api/v1/rag/ask",
        json={
            "query": "什么是操作系统？",
            "method": "bm25",
            "top_k": 3,
            "evaluate": {
                "faithfulness": True,
                "answer_relevance": True,
            },
        },
    )

    assert response.status_code == 202, response.text

    job_id = response.json()["job_id"]

    job = wait_job(web_client, job_id, timeout=120)

    assert job["status"] == "completed", job.get("error")

    summary = job["result_summary"]

    assert summary["status"] == "generated"
    assert "操作系统" in summary["answer_preview"]
    assert summary["citation_check"]["status"] == "valid"
    assert summary["faithfulness"]["faithfulness_score"] == 1.0
    assert summary["answer_relevance"]["answer_relevance_score"] == 1.0

    # 阶段事件覆盖检索到双评估的完整链路。
    events = web_client.get(
        f"/api/v1/jobs/{job_id}/events"
    ).json()["items"]

    stages = [event["stage_name"] for event in events]

    assert "retrieval" in stages
    assert "context_building" in stages
    assert "llm_generation" in stages
    assert "citation_validation" in stages
    assert "faithfulness_evaluation" in stages
    assert "answer_relevance_evaluation" in stages

    # 完整结果保存在任务产物中，含证据与引用信息。
    response = web_client.get(
        f"/api/v1/jobs/{job_id}/artifacts/rag_result"
    )

    assert response.status_code == 200

    rag_result = response.json()["content"]

    assert rag_result["status"] == "generated"
    assert rag_result["evidences"][0]["evidence_id"] == "E1"
    assert rag_result["evidences"][0]["document_id"]
    assert rag_result["faithfulness_evaluation"]["faithfulness_score"] == 1.0


def test_rag_no_evidence_returns_fixed_answer(web_client):
    """没有证据时不调用 LLM，返回固定回答。"""

    response = web_client.post(
        "/api/v1/rag/ask",
        json={
            "query": "这个问题没有任何文档可以回答",
            "method": "bm25",
        },
    )

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "completed"

    summary = job["result_summary"]

    assert summary["status"] in ("no_evidence", "no_usable_context")
    assert summary["citation_check"]["status"] == "not_applicable"


def test_rag_evaluate_post_hoc(web_client, rag_mocks):
    """对已生成的回答补做评估。"""

    upload_pdf(
        web_client,
        text="操作系统是管理计算机硬件与软件资源的系统软件。",
    )

    response = web_client.post(
        "/api/v1/rag/ask",
        json={
            "query": "什么是操作系统？",
            "method": "bm25",
        },
    )

    source_job = wait_job(web_client, response.json()["job_id"])

    response = web_client.post(
        f"/api/v1/rag/jobs/{source_job['job_id']}/evaluate",
        json={"kind": "faithfulness"},
    )

    assert response.status_code == 202

    job = wait_job(web_client, response.json()["job_id"], timeout=120)

    assert job["status"] == "completed"
    assert job["result_summary"]["faithfulness"][
        "faithfulness_score"
    ] == 1.0

    # 补评估写入原任务产物。
    response = web_client.get(
        f"/api/v1/jobs/{source_job['job_id']}/artifacts/rag_result"
    )

    assert response.status_code == 200
    assert response.json()["content"]["faithfulness_evaluation"][
        "faithfulness_score"
    ] == 1.0


def test_rag_ask_with_invalid_document_ids(web_client):
    """RAG 文档范围校验：不存在的文档返回 400。"""

    response = web_client.post(
        "/api/v1/rag/ask",
        json={
            "query": "测试",
            "method": "bm25",
            "document_ids": ["f" * 32],
        },
    )

    assert response.status_code == 202

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ApiError"


def test_sessions_crud_and_message_append(web_client, rag_mocks):
    """会话创建、列表、详情、删除与问答消息关联。"""

    upload_pdf(
        web_client,
        text="操作系统是管理计算机硬件与软件资源的系统软件。",
    )

    # 创建会话。
    response = web_client.post(
        "/api/v1/rag/sessions",
        json={"title": "操作系统问答"},
    )

    assert response.status_code == 200

    session_id = response.json()["session_id"]
    assert response.json()["message_count"] == 0

    # 带会话 ID 提问。
    response = web_client.post(
        "/api/v1/rag/ask",
        json={
            "query": "什么是操作系统？",
            "method": "bm25",
            "session_id": session_id,
        },
    )

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "completed"

    # 会话中出现用户消息与助手消息，助手消息关联任务。
    response = web_client.get(f"/api/v1/rag/sessions/{session_id}")

    assert response.status_code == 200

    session = response.json()

    assert session["message_count"] == 2

    roles = [message["role"] for message in session["messages"]]
    assert roles == ["user", "assistant"]

    assistant = session["messages"][1]
    assert assistant["job_id"] == job["job_id"]
    assert "操作系统" in assistant["content"]

    # 列表包含该会话。
    response = web_client.get("/api/v1/rag/sessions")
    assert response.json()["total"] == 1

    # 删除会话。
    response = web_client.delete(
        f"/api/v1/rag/sessions/{session_id}"
    )
    assert response.status_code == 200

    response = web_client.get(f"/api/v1/rag/sessions/{session_id}")
    assert response.status_code == 404


def test_rag_requires_llm_key(web_client, monkeypatch):
    """未配置生成模型密钥时任务如实失败。"""

    import src.web_api.services.rag_service as rag_service

    upload_pdf(web_client, text="有证据的文档内容。")

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    original = rag_service.build_generation_client
    monkeypatch.setattr(
        rag_service,
        "build_generation_client",
        original,
    )

    response = web_client.post(
        "/api/v1/rag/ask",
        json={"query": "测试问题", "method": "bm25"},
    )

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ApiError"
    assert "DEEPSEEK_API_KEY" in job["error"]["message"]
