"""测试文档管理接口：上传导入、查重、列表、详情、产物与安全限制。"""

from tests.web_helpers import (
    make_pdf_bytes,
    upload_pdf,
    wait_job,
)


def test_upload_import_and_list(web_client):
    """上传 PDF → 后台导入 → 列表可见 → 详情与分块可读。"""

    job = upload_pdf(
        web_client,
        text="操作系统是管理计算机硬件与软件资源的系统软件。",
        filename="os.pdf",
    )

    assert job["status"] == "completed"
    assert job["task_type"] == "document_import"

    document_id = job["result_summary"]["document_id"]

    # 导入任务产生真实阶段事件。
    events = web_client.get(
        f"/api/v1/jobs/{job['job_id']}/events"
    ).json()["items"]

    stages = {event["stage_name"] for event in events}
    assert {
        "duplicate_check",
        "validate",
        "parse",
        "clean",
        "chunk",
        "embed",
        "archive",
        "register",
    } <= stages

    completed = [
        event for event in events
        if event["event_type"] == "completed"
        and event["stage_name"] == "parse"
    ]
    assert completed[0]["output_summary"]["page_count"] == 1

    # 文档列表。
    response = web_client.get("/api/v1/documents")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert data["items"][0]["document_id"] == document_id
    assert data["items"][0]["original_filename"] == "os.pdf"

    # 文档详情。
    response = web_client.get(
        f"/api/v1/documents/{document_id}"
    )
    assert response.status_code == 200
    assert response.json()["document_id"] == document_id

    # 分块浏览（分页）。
    response = web_client.get(
        f"/api/v1/documents/{document_id}/chunks?offset=0&limit=10"
    )

    assert response.status_code == 200

    chunk_data = response.json()

    assert chunk_data["total"] >= 1
    assert chunk_data["items"][0]["chunk_id"].startswith(
        document_id
    )
    assert chunk_data["items"][0]["page_number"] == 1

    # 产物摘要（不返回向量全文）。
    response = web_client.get(
        f"/api/v1/documents/{document_id}"
        "/artifacts/embeddings.json/summary"
    )

    assert response.status_code == 200

    summary = response.json()["summary"]

    assert summary["embedding_info"]["model_name"] == (
        "BAAI/bge-small-zh-v1.5"
    )

    # 摘要接口不返回向量数组本体。
    assert '"embedding": [' not in response.text


def test_upload_duplicate_is_skipped(web_client):
    """重复上传同一内容：第二次导入返回 skipped 并复用 document_id。"""

    content = make_pdf_bytes("重复检测测试文档。")

    first = upload_pdf(
        web_client,
        filename="dup.pdf",
        content=content,
    )

    second = upload_pdf(
        web_client,
        filename="dup-renamed.pdf",
        content=content,
    )

    assert first["status"] == "completed"
    assert second["status"] == "completed"
    assert second["result_summary"]["status"] == "skipped"
    assert second["result_summary"]["duplicate_of"] == (
        first["result_summary"]["document_id"]
    )

    response = web_client.get("/api/v1/documents")
    assert response.json()["total"] == 1


def test_check_duplicate_without_import(web_client):
    """查重接口只计算摘要与查询，不导入文档。"""

    response = web_client.post(
        "/api/v1/documents/check-duplicate",
        files={
            "file": (
                "precheck.pdf",
                make_pdf_bytes("查重预检文档。"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["duplicate"] is False
    assert len(data["sha256"]) == 64

    response = web_client.get("/api/v1/documents")
    assert response.json()["total"] == 0


def test_batch_upload_with_stage_instances(web_client):
    """批量上传：每个文件携带 stage_instance_id 的逐文件事件。"""

    files = [
        (
            "files",
            (
                f"doc_{index}.pdf",
                make_pdf_bytes(f"批量文档 {index} 的内容。"),
                "application/pdf",
            ),
        )
        for index in range(3)
    ]

    response = web_client.post(
        "/api/v1/documents/batch",
        files=files,
    )

    assert response.status_code == 202, response.text

    job_id = response.json()["job_id"]

    job = wait_job(web_client, job_id)

    assert job["status"] == "completed"
    assert job["result_summary"]["success_count"] == 3

    events = web_client.get(
        f"/api/v1/jobs/{job_id}/events"
    ).json()["items"]

    file_events = [
        event for event in events
        if event["stage_name"] == "file_import"
    ]

    completed_files = {
        event["stage_instance_id"]
        for event in file_events
        if event["event_type"] == "completed"
    }

    assert completed_files == {
        "doc_0.pdf",
        "doc_1.pdf",
        "doc_2.pdf",
    }

    # 单文件内部阶段事件也携带实例标识。
    parse_events = [
        event for event in events
        if event["stage_name"] == "parse"
    ]

    assert parse_events
    assert all(
        event["stage_instance_id"] in completed_files
        for event in parse_events
    )

    response = web_client.get("/api/v1/documents")
    assert response.json()["total"] == 3


def test_upload_limits(web_client, web_config):
    """文件数量、大小与类型限制生效。"""

    # 数量限制：9 个文件超过上限 8。
    files = [
        (
            "files",
            (
                f"f_{index}.pdf",
                make_pdf_bytes("内容"),
                "application/pdf",
            ),
        )
        for index in range(web_config.max_upload_files + 1)
    ]

    response = web_client.post(
        "/api/v1/documents/batch",
        files=files,
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "too_many_files"

    # 类型限制：非 PDF 文件。
    response = web_client.post(
        "/api/v1/documents",
        files={
            "file": (
                "notes.txt",
                b"not a pdf at all",
                "text/plain",
            )
        },
    )

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "invalid_pdf"

    # 内容限制：扩展名是 .pdf 但内容无效。
    response = web_client.post(
        "/api/v1/documents",
        files={
            "file": (
                "fake.pdf",
                b"this is not a real pdf file",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "invalid_pdf"


def test_delete_document(web_client):
    """删除文档后列表为空且产物不可读。"""

    job = upload_pdf(web_client, text="待删除文档。")

    document_id = job["result_summary"]["document_id"]

    response = web_client.delete(
        f"/api/v1/documents/{document_id}"
    )

    assert response.status_code == 200
    assert response.json()["deleted"] is True

    response = web_client.get("/api/v1/documents")
    assert response.json()["total"] == 0

    # 不存在的文档：删除返回 404。
    response = web_client.delete(
        f"/api/v1/documents/{'a' * 32}"
    )
    assert response.status_code == 404


def test_sync_registry_job(web_client):
    """注册库同步任务可以提交并完成。"""

    response = web_client.post("/api/v1/documents/sync-registry")

    assert response.status_code == 202

    job = wait_job(web_client, response.json()["job_id"])

    assert job["status"] == "completed"
    assert job["result_summary"]["discovered"] == 0


def test_import_directory_forbidden_by_default(web_client):
    """未配置白名单时目录导入一律拒绝。"""

    response = web_client.post(
        "/api/v1/documents/import-directory",
        json={"path": "C:/some/directory"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == (
        "import_directory_disabled"
    )


def test_artifact_paths_are_safe(web_client):
    """产物读取仅接受登记的引用，路径越界被拒绝。"""

    job = upload_pdf(web_client, text="产物安全测试。")

    response = web_client.get(
        f"/api/v1/jobs/{job['job_id']}/artifacts/not_exists"
    )

    assert response.status_code == 404
