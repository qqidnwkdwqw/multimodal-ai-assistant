"""测试 SSE 实时事件流：实时推送、历史补发与断线续传。"""

import json
import time


def parse_sse_lines(lines):
    """解析 SSE 文本流，返回 (id, payload) 列表。"""

    events = []

    current_id = None
    current_data = None

    for line in lines:
        if line.startswith("id: "):
            current_id = int(line[len("id: "):])
        elif line.startswith("data: "):
            current_data = json.loads(line[len("data: "):])
        elif line == "" and current_data is not None:
            events.append((current_id, current_data))
            current_id = None
            current_data = None

    # 流可能在没有尾部空行时结束，补齐最后一个事件。
    if current_data is not None:
        events.append((current_id, current_data))

    return events


def test_sse_streams_events_and_closes(web_client):
    """SSE 流包含历史补发、实时事件与结束通知。"""

    job_id = web_client.app.state.job_manager.submit(
        task_type="search",
        run_fn=lambda ctx: (
            ctx.emit({
                "stage": "retrieval",
                "event_type": "started",
            }),
            time.sleep(0.05),
            ctx.emit({
                "stage": "retrieval",
                "event_type": "completed",
                "data": {"result_count": 3},
            }),
            {"result_count": 3},
        )[-1],
    )

    received = []

    with web_client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream",
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(
            "text/event-stream"
        )

        # 完整消费流：生成器在 job_closed 后自行结束。
        for line in response.iter_lines():
            received.append(line)

    events = parse_sse_lines(received)

    payloads = [payload for _, payload in events]
    assert any(
        payload.get("type") == "stage_event"
        and payload["event"]["stage_name"] == "retrieval"
        and payload["event"]["event_type"] == "started"
        for payload in payloads
    )

    assert any(
        payload.get("type") == "stage_event"
        and payload["event"]["output_summary"] == {
            "result_count": 3
        }
        for payload in payloads
    )

    assert payloads[-1]["type"] == "job_closed"
    assert payloads[-1]["status"] == "completed"


def test_sse_reconnect_replays_only_new_events(web_client):
    """带 after 参数重连时只补发新事件（Last-Event-ID 语义）。"""

    store = web_client.app.state.observability_store
    manager = web_client.app.state.job_manager

    job_id = manager.submit(
        task_type="search",
        run_fn=lambda ctx: (
            ctx.emit({
                "stage": "work",
                "event_type": "completed",
                "data": {"step": 1},
            }),
            {"done": True},
        )[-1],
    )

    # 等待任务完成，取得全部事件的 sequence。
    deadline = time.time() + 30

    while time.time() < deadline:
        job = store.get_job(job_id)

        if job["status"] in ("completed", "failed"):
            break

        time.sleep(0.05)

    events = store.list_events(job_id)

    assert len(events) == 1
    assert events[0]["sequence"] >= 1

    # 已完成任务：重连补发全部历史 + 关闭事件。
    with web_client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream",
    ) as response:
        lines = list(response.iter_lines())

    parsed = parse_sse_lines(lines)

    payloads = [payload for _, payload in parsed]

    assert any(
        payload.get("type") == "stage_event"
        for payload in payloads
    )
    assert payloads[-1]["type"] == "job_closed"

    # 重连时带上已有 sequence，不再补发历史。
    last_sequence = events[-1]["sequence"]

    with web_client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream?after={last_sequence}",
    ) as response:
        lines = list(response.iter_lines())

    parsed = parse_sse_lines(lines)
    payloads = [payload for _, payload in parsed]

    assert not any(
        payload.get("type") == "stage_event"
        for payload in payloads
    )
    assert payloads[-1]["type"] == "job_closed"


def test_events_endpoint_paginates(web_client):
    """REST 事件接口支持 after 参数（SSE 的兜底通道）。"""

    store = web_client.app.state.observability_store
    manager = web_client.app.state.job_manager

    def run(ctx):
        for step in range(3):
            ctx.emit({
                "stage": "work",
                "event_type": "progress",
                "data": {"step": step},
            })

        return {"steps": 3}

    job_id = manager.submit(task_type="search", run_fn=run)

    deadline = time.time() + 30

    while time.time() < deadline:
        job = store.get_job(job_id)

        if job["status"] in ("completed", "failed"):
            break

        time.sleep(0.05)

    response = web_client.get(f"/api/v1/jobs/{job_id}/events")

    assert response.status_code == 200

    data = response.json()

    assert len(data["items"]) == 3

    first_sequence = data["items"][0]["sequence"]

    response = web_client.get(
        f"/api/v1/jobs/{job_id}/events?after={first_sequence}"
    )

    data = response.json()
    assert len(data["items"]) == 2

    # 不存在任务返回 404 包络。
    response = web_client.get(
        f"/api/v1/jobs/{'f' * 32}/events"
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "job_not_found"
