"""任务管理器：任务生命周期、阶段事件持久化与 SSE 实时推送。"""

import asyncio
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from src.web_api.observability.models import (
    TERMINAL_STATUSES,
    now_utc_iso,
    validate_event,
)
from src.web_api.observability.store import ObservabilityStore
from src.web_api.services.executor import TaskExecutor


class JobRunContext:
    """任务执行上下文：提供给任务函数的事件与产物接口。

    任务函数不感知 Web 层存储细节，只通过 emit() 上报事件、
    通过 save_json_artifact() 保存中间产物。
    """

    def __init__(
        self,
        job_id: str,
        trace_id: str,
        artifact_dir: Path,
        manager: "JobManager",
    ):
        self.job_id = job_id
        self.trace_id = trace_id
        self.artifact_dir = artifact_dir
        self._manager = manager

    def emit(self, event: dict[str, Any]) -> None:
        """上报一条阶段事件（线程安全，自动持久化）。"""

        self._manager.emit(self.job_id, self.trace_id, event)

    def save_json_artifact(
        self,
        ref_id: str,
        filename: str,
        data: Any,
        description: str = "",
        kind: str = "json",
    ) -> Path:
        """将数据保存为任务产物文件，并登记产物引用。"""

        self.artifact_dir.mkdir(parents=True, exist_ok=True)

        path = self.artifact_dir / filename
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        self._manager.append_artifact_ref(
            self.job_id,
            {
                "ref_id": ref_id,
                "kind": kind,
                "filename": filename,
                "description": description,
            },
        )

        return path

    def cancel_requested(self) -> bool:
        """检查是否收到协作式取消请求（当前未实现，恒为 False）。"""

        return self._manager.cancel_requested(self.job_id)


class JobManager:
    """统一管理任务提交、事件记录与 SSE 订阅。"""

    def __init__(
        self,
        store: ObservabilityStore,
        executor: TaskExecutor,
    ):
        self._store = store
        self._executor = executor

        # 事件循环引用：首次订阅时从请求上下文捕获。
        self._loop: asyncio.AbstractEventLoop | None = None

        # 每个任务的实时订阅队列。
        self._subscribers: dict[str, set[asyncio.Queue]] = {}
        self._subscribers_lock = threading.Lock()

        # 阶段计时：记录 started 事件时间，completed 时计算真实耗时。
        self._stage_started: dict[tuple, float] = {}
        self._stage_lock = threading.Lock()

        # 协作式取消标志（预留；当前任务执行函数不检查，恒为 False）。
        self._cancel_flags: dict[str, threading.Event] = {}

    # ---------- 任务提交 ----------

    def submit(
        self,
        task_type: str,
        run_fn: Callable[[JobRunContext], dict[str, Any]],
        input_summary: dict[str, Any] | None = None,
        client_request_id: str | None = None,
    ) -> str:
        """创建并提交任务，返回 job_id。

        参数：
            task_type：任务类型（见 observability/models.py）。
            run_fn：任务执行函数，接收 JobRunContext，返回结果摘要。
            input_summary：输入参数摘要（脱敏后的小型字典）。
            client_request_id：可选幂等键；同一 task_type 下重复
                提交会返回已有任务，避免网络重试产生重复任务。

        返回：
            任务 ID（32 位十六进制字符串）。
        """

        # 幂等提交：已有相同幂等键的任务直接复用。
        if client_request_id is not None:
            existing = self._store.find_job_by_request_id(
                task_type,
                client_request_id,
            )

            if existing is not None:
                return existing["job_id"]

        job_id = uuid.uuid4().hex

        artifact_dir = self._store.db_path.parent / "jobs" / job_id

        try:
            self._store.create_job(
                job_id=job_id,
                task_type=task_type,
                input_summary=input_summary,
                client_request_id=client_request_id,
            )
        except Exception:
            # 幂等键冲突（并发提交）：返回已有任务。
            if client_request_id is not None:
                existing = self._store.find_job_by_request_id(
                    task_type,
                    client_request_id,
                )

                if existing is not None:
                    return existing["job_id"]

            raise

        self._executor.submit_ai(
            self._run_job,
            job_id,
            task_type,
            run_fn,
            artifact_dir,
        )

        return job_id

    def _run_job(
        self,
        job_id: str,
        task_type: str,
        run_fn: Callable[[JobRunContext], dict[str, Any]],
        artifact_dir: Path,
    ) -> None:
        """在工作线程中执行任务并维护生命周期状态。"""

        trace_id = uuid.uuid4().hex
        self._store.create_trace(trace_id, job_id, attempt_no=1)

        started_at = now_utc_iso()
        self._store.update_job(
            job_id,
            status="running",
            started_at=started_at,
        )

        context = JobRunContext(
            job_id=job_id,
            trace_id=trace_id,
            artifact_dir=artifact_dir,
            manager=self,
        )

        try:
            result_summary = run_fn(context)

            if not isinstance(result_summary, dict):
                result_summary = {"value": result_summary}

            finished_at = now_utc_iso()

            # 状态、耗时与链路计数在同一次更新中落库，
            # 避免外部先观察到 completed 而 trace_count 尚未更新。
            self._store.update_job(
                job_id,
                status="completed",
                finished_at=finished_at,
                duration_ms=_duration_ms(started_at, finished_at),
                result_summary=result_summary,
                trace_count=self._store.get_job(job_id)[
                    "trace_count"
                ]
                + 1,
            )

            self._store.finish_trace(trace_id, "completed")

        except Exception as error:
            finished_at = now_utc_iso()

            context.emit({
                "stage": "task",
                "event_type": "failed",
                "message": "任务执行失败。",
                "data": {
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                },
            })

            self._store.update_job(
                job_id,
                status="failed",
                finished_at=finished_at,
                duration_ms=_duration_ms(started_at, finished_at),
                error={
                    "type": type(error).__name__,
                    "message": str(error),
                },
                trace_count=self._store.get_job(job_id)[
                    "trace_count"
                ]
                + 1,
            )

            self._store.finish_trace(trace_id, "failed")

        finally:
            self._cleanup_stage_tracking(job_id)
            self._notify(job_id, {
                "type": "job_closed",
                "job_id": job_id,
                "status": self._store.get_job(job_id)["status"],
            })

    # ---------- 事件上报 ----------

    def emit(
        self,
        job_id: str,
        trace_id: str,
        event: dict[str, Any],
    ) -> dict[str, Any]:
        """持久化并推送一条阶段事件。

        真实计时：started 事件记录当前时间；
        completed / failed / skipped 事件以同一阶段最近一次
        started 时间为起点计算耗时。
        """

        event = validate_event(event)

        now_iso = now_utc_iso()
        now_ts = time.time()

        event_type = event["event_type"]
        stage_key = (
            job_id,
            event.get("stage_instance_id"),
            event.get("stage"),
        )

        started_at: str | None = None
        finished_at: str | None = None
        duration_ms: int | None = None

        with self._stage_lock:
            if event_type == "started":
                started_at = now_iso
                self._stage_started[stage_key] = now_ts

            elif event_type == "progress":
                # 进度事件沿用阶段开始时间，不结束阶段。
                started_at = self._started_iso(stage_key, now_iso)

            else:
                # completed / failed / skipped：结束阶段并计算耗时。
                stage_started_ts = self._stage_started.pop(
                    stage_key,
                    None,
                )

                if stage_started_ts is not None:
                    started_at = _ts_to_iso(stage_started_ts)
                    finished_at = now_iso
                    duration_ms = int(
                        (now_ts - stage_started_ts) * 1000
                    )

        if event_type == "failed":
            status = "failed"
        elif event_type == "skipped":
            status = "skipped"
        elif event_type == "completed":
            status = "completed"
        else:
            status = "running"

        record = {
            "event_id": uuid.uuid4().hex,
            "job_id": job_id,
            "trace_id": trace_id,
            "stage_instance_id": event.get("stage_instance_id"),
            "parent_stage_instance_id": event.get(
                "parent_stage_instance_id"
            ),
            "stage_name": event["stage"],
            "event_type": event_type,
            "status": status,
            "started_at": started_at,
            "finished_at": finished_at,
            "duration_ms": duration_ms,
            "input_summary": None,
            "output_summary": event.get("data"),
            "metrics": None,
            "artifact_refs": None,
            "error": (
                event.get("data")
                if event_type == "failed"
                else None
            ),
            "created_at": now_iso,
        }

        record = self._store.insert_event(record)

        self._notify(job_id, {
            "type": "stage_event",
            "event": record,
        })

        return record

    def _started_iso(self, stage_key: tuple, fallback: str) -> str | None:
        """查询阶段开始时间（ISO 格式）。"""

        started_ts = self._stage_started.get(stage_key)

        if started_ts is None:
            return None

        return _ts_to_iso(started_ts)

    def _cleanup_stage_tracking(self, job_id: str) -> None:
        """任务结束时清理未完成的阶段计时。"""

        with self._stage_lock:
            stale = [
                key for key in self._stage_started
                if key[0] == job_id
            ]

            for key in stale:
                self._stage_started.pop(key, None)

    # ---------- 订阅与推送 ----------

    def subscribe(self, job_id: str) -> asyncio.Queue:
        """订阅任务实时事件，返回异步队列。"""

        self._ensure_loop()

        queue: asyncio.Queue = asyncio.Queue()

        with self._subscribers_lock:
            self._subscribers.setdefault(job_id, set()).add(queue)

        return queue

    def unsubscribe(self, job_id: str, queue: asyncio.Queue) -> None:
        """取消订阅。"""

        with self._subscribers_lock:
            subscribers = self._subscribers.get(job_id)

            if subscribers is None:
                return

            subscribers.discard(queue)

            if not subscribers:
                self._subscribers.pop(job_id, None)

    def _ensure_loop(self) -> None:
        """从当前请求上下文捕获事件循环。"""

        if self._loop is None:
            self._loop = asyncio.get_running_loop()

    def _notify(self, job_id: str, payload: dict[str, Any]) -> None:
        """向订阅者推送消息（线程安全）。"""

        loop = self._loop

        if loop is None:
            return

        with self._subscribers_lock:
            subscribers = list(self._subscribers.get(job_id, ()))

        if not subscribers:
            return

        def _put() -> None:
            for queue in subscribers:
                try:
                    queue.put_nowait(payload)
                except asyncio.QueueFull:
                    continue

        loop.call_soon_threadsafe(_put)

    # ---------- 取消与产物 ----------

    def cancel_requested(self, job_id: str) -> bool:
        """检查协作式取消标志（当前恒为 False）。"""

        return False

    def append_artifact_ref(
        self,
        job_id: str,
        artifact_ref: dict[str, Any],
    ) -> None:
        """登记任务产物引用。"""

        self._store.append_artifact_ref(job_id, artifact_ref)

    def shutdown(self) -> None:
        """关闭执行器。"""

        self._executor.shutdown()


def _duration_ms(started_at: str, finished_at: str) -> int | None:
    """计算两条 ISO 时间字符串之间的毫秒差。"""

    from datetime import datetime

    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(finished_at)
    except ValueError:
        return None

    return int((end - start).total_seconds() * 1000)


def _ts_to_iso(timestamp: float) -> str:
    """将 Unix 时间戳转换为 ISO 时间字符串。"""

    from datetime import datetime, timezone

    return datetime.fromtimestamp(
        timestamp,
        tz=timezone.utc,
    ).isoformat()
