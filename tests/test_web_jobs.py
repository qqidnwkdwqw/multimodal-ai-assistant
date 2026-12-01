"""测试任务管理器与观测存储：生命周期、持久化、幂等与重启恢复。"""

import time

from src.web_api.observability.store import ObservabilityStore
from src.web_api.services.executor import TaskExecutor
from src.web_api.services.job_manager import JobManager


def build_manager(tmp_path):
    """构建指向临时目录的任务管理器。"""

    store = ObservabilityStore(
        tmp_path / "obs" / "observability.sqlite3"
    )

    executor = TaskExecutor(ai_workers=2)

    manager = JobManager(store, executor)

    return store, executor, manager


def wait_job_status(store, job_id, timeout=30.0):
    """轮询任务状态直到终态。"""

    deadline = time.time() + timeout

    while time.time() < deadline:
        job = store.get_job(job_id)

        if job["status"] in (
            "completed",
            "failed",
            "cancelled",
            "interrupted",
        ):
            return job

        time.sleep(0.05)

    raise TimeoutError(f"任务 {job_id} 未在 {timeout} 秒内结束。")


def test_job_lifecycle_completed(tmp_path):
    """任务完整生命周期：queued → running → completed，事件真实计时。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        ctx.emit({
            "stage": "work",
            "event_type": "started",
        })

        time.sleep(0.05)

        ctx.emit({
            "stage": "work",
            "event_type": "completed",
            "data": {"answer": 42},
        })

        return {"value": 42}

    job_id = manager.submit(
        task_type="document_import",
        run_fn=run,
        input_summary={"filename": "a.pdf"},
    )

    job = wait_job_status(store, job_id)

    assert job["status"] == "completed"
    assert job["started_at"] is not None
    assert job["finished_at"] is not None
    assert job["duration_ms"] >= 50
    assert job["result_summary"] == {"value": 42}
    assert job["trace_count"] == 1

    events = store.list_events(job_id)

    assert len(events) == 2
    assert events[0]["sequence"] < events[1]["sequence"]
    assert events[0]["stage_name"] == "work"
    assert events[0]["event_type"] == "started"

    completed = events[1]
    assert completed["event_type"] == "completed"
    assert completed["duration_ms"] >= 50
    assert completed["started_at"] is not None
    assert completed["finished_at"] is not None
    assert completed["output_summary"] == {"answer": 42}

    traces = store.list_traces(job_id)
    assert len(traces) == 1
    assert traces[0]["status"] == "completed"
    assert traces[0]["event_count"] == 2

    executor.shutdown()


def test_job_failure_records_error(tmp_path):
    """任务失败时记录错误信息并发出 failed 事件。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        raise ValueError("任务爆炸")

    job_id = manager.submit(task_type="search", run_fn=run)

    job = wait_job_status(store, job_id)

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ValueError"
    assert "任务爆炸" in job["error"]["message"]

    events = store.list_events(job_id)

    failed_events = [
        event for event in events
        if event["event_type"] == "failed"
    ]
    assert len(failed_events) == 1
    assert failed_events[0]["stage_name"] == "task"

    executor.shutdown()


def test_idempotent_submit_reuses_job(tmp_path):
    """相同幂等键的重复提交复用已有任务。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        time.sleep(0.1)
        return {"ok": True}

    first = manager.submit(
        task_type="document_import",
        run_fn=run,
        client_request_id="key-1",
    )

    second = manager.submit(
        task_type="document_import",
        run_fn=run,
        client_request_id="key-1",
    )

    assert first == second

    wait_job_status(store, first)
    assert store.count_jobs() == 1

    executor.shutdown()


def test_idempotent_submit_distinguishes_task_types(tmp_path):
    """幂等键按任务类型隔离。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        return {"ok": True}

    first = manager.submit(
        task_type="document_import",
        run_fn=run,
        client_request_id="key-x",
    )
    second = manager.submit(
        task_type="search",
        run_fn=run,
        client_request_id="key-x",
    )

    assert first != second

    executor.shutdown()


def test_mark_interrupted_on_restart(tmp_path):
    """服务重启后遗留的 queued/running 任务被如实标记 interrupted。"""

    store = ObservabilityStore(
        tmp_path / "obs" / "observability.sqlite3"
    )

    store.create_job(
        job_id="a" * 32,
        task_type="search",
        input_summary={"query": "q"},
    )
    store.update_job(job_id="a" * 32, status="running")

    store.create_job(
        job_id="b" * 32,
        task_type="document_import",
    )

    marked = store.mark_interrupted()

    assert marked == 2

    for job_id in ("a" * 32, "b" * 32):
        job = store.get_job(job_id)
        assert job["status"] == "interrupted"
        assert job["error"]["type"] == "ServiceRestart"
        assert job["finished_at"] is not None

    # 已完成任务不受影响。
    store.create_job(
        job_id="c" * 32,
        task_type="search",
    )
    store.update_job(job_id="c" * 32, status="completed")

    assert store.mark_interrupted() == 0
    assert store.get_job("c" * 32)["status"] == "completed"


def test_job_list_filters_and_pagination(tmp_path):
    """任务列表支持类型/状态筛选与分页。"""

    store = ObservabilityStore(
        tmp_path / "obs" / "observability.sqlite3"
    )

    for index in range(5):
        store.create_job(
            job_id=str(index) * 32,
            task_type="search" if index % 2 == 0 else "rag_ask",
            input_summary={
                "query": f"问题 {index}",
                "kind": "rag" if index % 2 == 1 else "search",
            },
        )

    assert store.count_jobs() == 5
    assert store.count_jobs(task_type="search") == 3

    page = store.list_jobs(offset=0, limit=2)
    assert len(page) == 2

    page = store.list_jobs(offset=4, limit=2)
    assert len(page) == 1

    # 按输入摘要关键字搜索。
    matched = store.list_jobs(q="问题 3")
    assert len(matched) == 1


def test_unknown_stage_and_event_types_allowed(tmp_path):
    """未知阶段名与未知事件类型可以正常持久化（可扩展性）。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        ctx.emit({
            "stage": "future_stage_xyz",
            "event_type": "strange_new_type",
            "data": {"anything": True},
        })

        return {"done": True}

    job_id = manager.submit(task_type="future_task", run_fn=run)

    wait_job_status(store, job_id)

    events = store.list_events(job_id)

    assert len(events) == 1
    assert events[0]["stage_name"] == "future_stage_xyz"
    # 未知事件类型按 progress 规范化，保证观测链路可用。
    assert events[0]["event_type"] == "progress"

    executor.shutdown()


def test_invalid_event_rejected(tmp_path):
    """非法事件（缺少 stage）直接报错。"""

    store, executor, manager = build_manager(tmp_path)

    def run(ctx):
        ctx.emit({"event_type": "completed"})

    job_id = manager.submit(task_type="search", run_fn=run)

    job = wait_job_status(store, job_id)

    assert job["status"] == "failed"
    assert job["error"]["type"] == "ValueError"

    executor.shutdown()
