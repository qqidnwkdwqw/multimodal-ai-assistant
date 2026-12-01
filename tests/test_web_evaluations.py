"""测试实验与评估接口：数据集管理、检索评估、方法对比与报告。"""

import json
from pathlib import Path

from tests.web_helpers import wait_job


def build_corpus(project_root: Path) -> None:
    """在临时项目根下构造自包含的语料与向量文件。"""

    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    chunks = [
        {
            "chunk_id": "corpus.pdf:p1:c1",
            "document_filename": "corpus.pdf",
            "page_number": 1,
            "chunk_index": 1,
            "text": "操作系统是管理计算机硬件与软件资源的系统软件。",
            "char_count": 26,
        },
        {
            "chunk_id": "corpus.pdf:p1:c2",
            "document_filename": "corpus.pdf",
            "page_number": 1,
            "chunk_index": 2,
            "text": "进程是程序的一次执行，是资源分配的基本单位。",
            "char_count": 24,
        },
        {
            "chunk_id": "corpus.pdf:p2:c1",
            "document_filename": "corpus.pdf",
            "page_number": 2,
            "chunk_index": 1,
            "text": "向量检索使用余弦相似度计算语义相关性。",
            "char_count": 21,
        },
    ]

    chunk_result = {
        "document": {
            "filename": "corpus.pdf",
            "page_count": 2,
        },
        "chunk_settings": {
            "chunk_size": 500,
            "overlap": 80,
        },
        "chunk_count": len(chunks),
        "chunks": chunks,
    }

    embedded_result = {
        "document": chunk_result["document"],
        "chunk_settings": chunk_result["chunk_settings"],
        "embedding_info": {
            "model_name": "BAAI/bge-small-zh-v1.5",
            "device": "cpu",
            "batch_size": 8,
            "normalize_embeddings": True,
            "embedding_dimension": 3,
        },
        "chunk_count": len(chunks),
        "chunks": [
            {**chunk, "embedding": [float(i), 0.5, 1.0]}
            for i, chunk in enumerate(chunks)
        ],
    }

    (processed_dir / "corpus_chunks.json").write_text(
        json.dumps(chunk_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (processed_dir / "corpus_chunks_embeddings.json").write_text(
        json.dumps(embedded_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_dataset() -> dict:
    """构造与语料一致的评估集。"""

    return {
        "dataset_name": "web_test_dataset",
        "dataset_version": "1.0",
        "description": "Web 测试评估集。",
        "source_document": "corpus.pdf",
        "source_chunk_count": 3,
        "question_count": 2,
        "categories": {
            "concept": "概念定义",
            "principle": "原理解释",
        },
        "relevance_judgment": {
            "0": "不相关",
            "1": "部分相关",
            "2": "高度相关",
        },
        "queries": [
            {
                "query_id": "Q001",
                "query": "什么是操作系统？",
                "category": "concept",
                "relevance_judgments": {
                    "corpus.pdf:p1:c1": 2,
                    "corpus.pdf:p1:c2": 1,
                },
            },
            {
                "query_id": "Q002",
                "query": "向量检索如何计算相似度？",
                "category": "principle",
                "relevance_judgments": {
                    "corpus.pdf:p2:c1": 2,
                },
            },
        ],
    }


def test_dataset_upload_validation_and_listing(web_client, web_config):
    """数据集上传校验、列表与删除（本地数据集受保护）。"""

    # 非法数据集被拒绝。
    response = web_client.post(
        "/api/v1/evaluations/datasets",
        json={
            "name": "bad_dataset.json",
            "content": {"queries": []},
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_dataset"

    # 合法数据集上传成功。
    dataset = build_dataset()

    response = web_client.post(
        "/api/v1/evaluations/datasets",
        json={
            "name": "web_dataset.json",
            "content": dataset,
        },
    )

    assert response.status_code == 201

    # 列表可见，来源为 web。
    response = web_client.get("/api/v1/evaluations/datasets")

    assert response.status_code == 200

    items = response.json()["items"]

    assert any(item["name"] == "web_dataset.json" for item in items)
    assert items[0]["source"] == "web"
    assert items[0]["question_count"] == 2

    # 详情分页。
    response = web_client.get(
        "/api/v1/evaluations/datasets/web_dataset.json?offset=0&limit=1"
    )

    assert response.status_code == 200

    detail = response.json()

    assert detail["total"] == 2
    assert len(detail["items"]) == 1
    assert detail["items"][0]["query_id"] == "Q001"

    # 删除 Web 数据集。
    response = web_client.delete(
        "/api/v1/evaluations/datasets/web_dataset.json"
    )

    assert response.status_code == 200

    response = web_client.get("/api/v1/evaluations/datasets")
    assert response.json()["items"] == []


def test_local_dataset_cannot_be_deleted(web_client, web_config):
    """本地数据集禁止删除、禁止覆盖。"""

    evaluation_dir = web_config.project_root / "data" / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    (evaluation_dir / "local_set.json").write_text(
        json.dumps(build_dataset(), ensure_ascii=False),
        encoding="utf-8",
    )

    response = web_client.delete(
        "/api/v1/evaluations/datasets/local_set.json"
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "protected_dataset"

    # 同名上传被拒绝（不能覆盖本地数据集）。
    response = web_client.post(
        "/api/v1/evaluations/datasets",
        json={
            "name": "local_set.json",
            "content": build_dataset(),
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "dataset_exists"


def test_retrieval_eval_run(web_client, web_config):
    """检索评估任务复用 run_evaluation 并产出报告。"""

    build_corpus(web_config.project_root)

    evaluation_dir = web_config.project_root / "data" / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    (evaluation_dir / "eval_set.json").write_text(
        json.dumps(build_dataset(), ensure_ascii=False),
        encoding="utf-8",
    )

    response = web_client.post(
        "/api/v1/evaluations/retrieval/run",
        json={"dataset": "eval_set.json", "top_k": 2},
    )

    assert response.status_code == 202, response.text

    job = wait_job(web_client, response.json()["job_id"], timeout=120)

    assert job["status"] == "completed", job.get("error")

    overall = job["result_summary"]["overall_metrics"]
    assert "recall@2" in overall
    assert "mrr" in overall
    assert "ndcg@2" in overall

    # 阶段事件覆盖校验、逐题检索、汇总与导出。
    events = web_client.get(
        f"/api/v1/jobs/{job['job_id']}/events"
    ).json()["items"]

    stages = {event["stage_name"] for event in events}
    assert {
        "dataset_validation",
        "query_batch",
        "summarize",
        "report_export",
    } <= stages

    progress = [
        event for event in events
        if event["stage_name"] == "query_batch"
        and event["event_type"] == "progress"
    ]
    assert len(progress) == 2

    # 报告进入报告列表并可读取。
    response = web_client.get("/api/v1/evaluations/reports")

    assert response.status_code == 200

    items = response.json()["items"]

    report_id = next(
        item["report_id"]
        for item in items
        if item["source"] == "job"
    )

    response = web_client.get(
        f"/api/v1/evaluations/reports/{report_id}"
    )

    assert response.status_code == 200

    report = response.json()

    assert report["summary"]["overall_metrics"]["recall@2"] is not None

    # 逐题结果分页。
    response = web_client.get(
        f"/api/v1/evaluations/reports/{report_id}"
        "?include_queries=true&offset=0&limit=1"
    )

    assert response.status_code == 200

    queries = response.json()

    assert queries["total_queries"] == 2
    assert len(queries["queries"]) == 1


def test_retrieval_compare_run(web_client, web_config):
    """检索方法对比任务复用 run_comparison 并产出三方法指标。"""

    build_corpus(web_config.project_root)

    evaluation_dir = web_config.project_root / "data" / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    (evaluation_dir / "cmp_set.json").write_text(
        json.dumps(build_dataset(), ensure_ascii=False),
        encoding="utf-8",
    )

    response = web_client.post(
        "/api/v1/evaluations/retrieval/compare",
        json={
            "dataset": "cmp_set.json",
            "top_k": 2,
            "candidate_k": 3,
        },
    )

    assert response.status_code == 202, response.text

    job = wait_job(web_client, response.json()["job_id"], timeout=120)

    assert job["status"] == "completed", job.get("error")

    overall = job["result_summary"]["overall_metrics"]

    assert set(overall) == {"bge", "bm25", "hybrid_rrf"}
    assert overall["hybrid_rrf"]["recall@2"] is not None


def test_rag_batch_requires_llm_key(web_client, web_config, monkeypatch):
    """RAG 批量实验缺少密钥时任务如实失败。"""

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    build_corpus(web_config.project_root)

    evaluation_dir = web_config.project_root / "data" / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    (evaluation_dir / "batch_set.json").write_text(
        json.dumps(build_dataset(), ensure_ascii=False),
        encoding="utf-8",
    )

    response = web_client.post(
        "/api/v1/evaluations/rag/batch",
        json={
            "dataset": "batch_set.json",
            "methods": ["bm25"],
            "limit": 1,
            "skip_faithfulness": True,
            "skip_answer_relevance": True,
        },
    )

    assert response.status_code == 202

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ApiError"
    assert "DEEPSEEK_API_KEY" in job["error"]["message"]


def test_rag_batch_unknown_dataset(web_client):
    """RAG 批量实验引用不存在的评估集返回 404 失败任务。"""

    response = web_client.post(
        "/api/v1/evaluations/rag/batch",
        json={
            "dataset": "not_exists.json",
            "methods": ["bm25"],
        },
    )

    assert response.status_code == 202

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ApiError"
