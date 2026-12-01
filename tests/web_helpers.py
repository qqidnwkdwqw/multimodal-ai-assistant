"""Web 测试公共辅助：PDF 生成、任务等待与上传构造。"""

import time

import pymupdf

TERMINAL_STATUSES = (
    "completed",
    "failed",
    "cancelled",
    "interrupted",
)


def create_pdf(pdf_path, text="Web 测试文档内容。"):
    """用 pymupdf 生成带文本的 PDF。"""

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontname="china-s")
        doc.save(pdf_path)


def make_pdf_bytes(text="Web 测试文档内容。"):
    """在内存中生成 PDF 字节。"""

    import io

    buffer = io.BytesIO()

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontname="china-s")
        doc.save(buffer)

    return buffer.getvalue()


def wait_job(client, job_id, timeout=90.0):
    """轮询任务直到进入终态，返回任务记录。"""

    deadline = time.time() + timeout

    while time.time() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200, response.text

        job = response.json()

        if job["status"] in TERMINAL_STATUSES:
            return job

        time.sleep(0.1)

    raise TimeoutError(f"任务 {job_id} 未在 {timeout} 秒内结束。")


def upload_pdf(
    client,
    text="Web 测试文档内容。",
    filename="test.pdf",
    content=None,
):
    """上传单个 PDF，等待导入任务完成，返回任务记录。

    content：可复用的 PDF 字节；缺省时按 text 生成。
    """

    response = client.post(
        "/api/v1/documents",
        files={
            "file": (
                filename,
                content if content is not None else make_pdf_bytes(text),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 202, response.text
    job_id = response.json()["job_id"]

    return wait_job(client, job_id)
