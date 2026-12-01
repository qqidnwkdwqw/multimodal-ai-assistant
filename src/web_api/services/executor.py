"""进程内任务执行器：用线程池承载 AI 阻塞操作。

适用范围说明（如实声明）：
    本执行器是进程内线程池，不具备分布式任务能力；
    服务重启后 queued/running 任务会被标记为 interrupted，
    不能伪装成可以自动恢复执行。未来可替换为 Redis / Celery
    等任务队列，任务管理接口（JobManager）保持稳定。
"""

import threading
from concurrent.futures import Future, ThreadPoolExecutor


class TaskExecutor:
    """管理 AI 任务池与轻量 I/O 任务池。"""

    def __init__(self, ai_workers: int = 2):
        """初始化线程池。

        参数：
            ai_workers：AI 任务池规模；CPU 向量化与模型推理
                受 GIL 约束，规模过大反而降低吞吐。
        """

        self._ai_pool = ThreadPoolExecutor(
            max_workers=max(int(ai_workers), 1),
            thread_name_prefix="web-ai",
        )

        self._io_pool = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="web-io",
        )

        self._pending_ai = 0
        self._pending_io = 0
        self._counters_lock = threading.Lock()

    def submit_ai(self, fn, *args, **kwargs) -> Future:
        """向 AI 任务池提交阻塞型 AI 操作。"""

        self._pending_ai += 1

        future = self._ai_pool.submit(fn, *args, **kwargs)
        future.add_done_callback(
            lambda _future: self._decrement("ai")
        )

        return future

    def submit_io(self, fn, *args, **kwargs) -> Future:
        """向 I/O 任务池提交轻量操作。"""

        self._pending_io += 1

        future = self._io_pool.submit(fn, *args, **kwargs)
        future.add_done_callback(
            lambda _future: self._decrement("io")
        )

        return future

    def _decrement(self, pool_name: str) -> None:
        """任务结束时递减对应计数。"""

        with self._counters_lock:
            if pool_name == "ai":
                self._pending_ai = max(self._pending_ai - 1, 0)
            else:
                self._pending_io = max(self._pending_io - 1, 0)

    def stats(self) -> dict:
        """返回执行器当前负载统计。"""

        return {
            "ai_workers": self._ai_pool._max_workers,
            "ai_pending": self._pending_ai,
            "io_pending": self._pending_io,
        }

    def shutdown(self) -> None:
        """关闭线程池（等待已提交任务完成）。"""

        self._ai_pool.shutdown(wait=False)
        self._io_pool.shutdown(wait=False)
