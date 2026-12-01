"""观测数据持久化：SQLite（WAL）存储任务、执行链路与阶段事件。"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from src.web_api.observability.models import (
    JOB_STATUSES,
    SCHEMA_VERSION,
    TERMINAL_STATUSES,
    now_utc_iso,
)

# 允许动态更新的任务字段（防止调用方写入任意列）
_UPDATABLE_JOB_FIELDS = {
    "status",
    "started_at",
    "finished_at",
    "duration_ms",
    "input_summary",
    "result_summary",
    "error",
    "artifact_refs",
    "trace_count",
}


def _dumps(value: Any) -> str:
    """将 JSON 字段序列化为文本，None 保持 NULL。"""

    if value is None:
        return "null"

    return json.dumps(value, ensure_ascii=False)


def _loads(value: str | None) -> Any:
    """将 JSON 文本解析为 Python 对象。"""

    if value is None:
        return None

    return json.loads(value)


class ObservabilityStore:
    """管理 jobs / traces / stage_events 三张表的读写。"""

    def __init__(self, db_path: str | Path):
        """初始化观测数据库。"""

        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """创建独立连接，统一管理事务与关闭。"""

        connection = sqlite3.connect(
            self.db_path,
            timeout=30,
        )
        connection.row_factory = sqlite3.Row

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        """创建三张表与查询索引。"""

        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")

            connection.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    client_request_id TEXT,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    duration_ms INTEGER,
                    input_summary TEXT,
                    result_summary TEXT,
                    error TEXT,
                    artifact_refs TEXT,
                    trace_count INTEGER NOT NULL DEFAULT 0,
                    schema_version INTEGER NOT NULL DEFAULT 1
                )
            """)

            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_client_request
                ON jobs(task_type, client_request_id)
                WHERE client_request_id IS NOT NULL
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_jobs_created_at
                ON jobs(created_at DESC)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_jobs_status
                ON jobs(status)
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    attempt_no INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    duration_ms INTEGER,
                    event_count INTEGER NOT NULL DEFAULT 0
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_traces_job
                ON traces(job_id)
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS stage_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    job_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    stage_instance_id TEXT,
                    parent_stage_instance_id TEXT,
                    stage_name TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    duration_ms INTEGER,
                    input_summary TEXT,
                    output_summary TEXT,
                    metrics TEXT,
                    artifact_refs TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_events_job_seq
                ON stage_events(job_id, sequence)
            """)

    # ---------- Job ----------

    def create_job(
        self,
        job_id: str,
        task_type: str,
        input_summary: dict[str, Any] | None = None,
        client_request_id: str | None = None,
    ) -> dict[str, Any]:
        """创建 queued 状态的任务记录。"""

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    job_id, client_request_id, task_type, status,
                    created_at, input_summary, schema_version
                )
                VALUES (?, ?, ?, 'queued', ?, ?, ?)
                """,
                (
                    job_id,
                    client_request_id,
                    task_type,
                    now_utc_iso(),
                    _dumps(input_summary),
                    SCHEMA_VERSION,
                ),
            )

        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        """根据 ID 查询任务。"""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()

        if row is None:
            return None

        return self._job_row_to_dict(row)

    def find_job_by_request_id(
        self,
        task_type: str,
        client_request_id: str,
    ) -> dict[str, Any] | None:
        """根据客户端幂等键查询任务。"""

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT * FROM jobs
                WHERE task_type = ? AND client_request_id = ?
                """,
                (task_type, client_request_id),
            ).fetchone()

        if row is None:
            return None

        return self._job_row_to_dict(row)

    def update_job(self, job_id: str, **fields: Any) -> None:
        """更新任务字段（仅允许白名单列）。"""

        invalid = set(fields) - _UPDATABLE_JOB_FIELDS

        if invalid:
            raise ValueError(f"不允许更新的任务字段：{sorted(invalid)}")

        if not fields:
            return

        assignments = ", ".join(f"{name} = ?" for name in fields)

        # JSON 字段需要序列化为文本后才能写入 SQLite。
        json_fields = {
            "input_summary",
            "result_summary",
            "error",
            "artifact_refs",
        }

        values = [
            _dumps(value) if name in json_fields else value
            for name, value in fields.items()
        ]

        with self._connection() as connection:
            connection.execute(
                f"UPDATE jobs SET {assignments} WHERE job_id = ?",
                (*values, job_id),
            )

    def list_jobs(
        self,
        task_type: str | None = None,
        status: str | None = None,
        from_iso: str | None = None,
        to_iso: str | None = None,
        q: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """按条件分页查询任务列表。"""

        conditions: list[str] = []
        parameters: list[Any] = []

        if task_type is not None:
            conditions.append("task_type = ?")
            parameters.append(task_type)

        if status is not None:
            conditions.append("status = ?")
            parameters.append(status)

        if from_iso is not None:
            conditions.append("created_at >= ?")
            parameters.append(from_iso)

        if to_iso is not None:
            conditions.append("created_at <= ?")
            parameters.append(to_iso)

        if q is not None and q.strip():
            conditions.append("input_summary LIKE ?")
            parameters.append(f"%{q.strip()}%")

        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""

        sql = (
            "SELECT * FROM jobs"
            f"{where}"
            " ORDER BY created_at DESC, job_id DESC"
            " LIMIT ? OFFSET ?"
        )
        parameters.extend([limit, offset])

        with self._connection() as connection:
            rows = connection.execute(sql, parameters).fetchall()

        return [self._job_row_to_dict(row) for row in rows]

    def count_jobs(
        self,
        task_type: str | None = None,
        status: str | None = None,
        from_iso: str | None = None,
        to_iso: str | None = None,
        q: str | None = None,
    ) -> int:
        """统计符合条件的任务数量。"""

        conditions: list[str] = []
        parameters: list[Any] = []

        if task_type is not None:
            conditions.append("task_type = ?")
            parameters.append(task_type)

        if status is not None:
            conditions.append("status = ?")
            parameters.append(status)

        if from_iso is not None:
            conditions.append("created_at >= ?")
            parameters.append(from_iso)

        if to_iso is not None:
            conditions.append("created_at <= ?")
            parameters.append(to_iso)

        if q is not None and q.strip():
            conditions.append("input_summary LIKE ?")
            parameters.append(f"%{q.strip()}%")

        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""

        with self._connection() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) FROM jobs{where}",
                parameters,
            ).fetchone()

        return int(row[0])

    def append_artifact_ref(
        self,
        job_id: str,
        artifact_ref: dict[str, Any],
    ) -> None:
        """向任务追加一个产物引用。"""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT artifact_refs FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()

            if row is None:
                raise KeyError(f"任务不存在：{job_id}")

            refs = _loads(row["artifact_refs"]) or []
            refs.append(artifact_ref)

            connection.execute(
                "UPDATE jobs SET artifact_refs = ? WHERE job_id = ?",
                (_dumps(refs), job_id),
            )

    def mark_interrupted(self) -> int:
        """服务启动时把遗留的 queued/running 任务标记为 interrupted。

        进程内执行器不具备重启恢复能力，如实记录而非伪装自动继续。
        """

        interrupted_at = now_utc_iso()

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT job_id FROM jobs
                WHERE status IN ('queued', 'running')
                """,
            ).fetchall()

            if not rows:
                return 0

            connection.execute(
                """
                UPDATE jobs
                SET status = 'interrupted',
                    finished_at = ?,
                    error = ?
                WHERE status IN ('queued', 'running')
                """,
                (
                    interrupted_at,
                    _dumps({
                        "type": "ServiceRestart",
                        "message": "服务重启，任务未能恢复执行。",
                    }),
                ),
            )

        return len(rows)

    @staticmethod
    def _job_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        """将任务行转换为字典（缺失的 JSON 字段归一化为空值）。"""

        result = dict(row)

        result["input_summary"] = _loads(result["input_summary"])
        result["result_summary"] = _loads(result["result_summary"])
        result["error"] = _loads(result["error"])
        result["artifact_refs"] = _loads(result["artifact_refs"]) or []

        return result

    # ---------- Trace ----------

    def create_trace(
        self,
        trace_id: str,
        job_id: str,
        attempt_no: int,
    ) -> dict[str, Any]:
        """创建执行链路记录。"""

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO traces (
                    trace_id, job_id, attempt_no, status, started_at
                )
                VALUES (?, ?, ?, 'running', ?)
                """,
                (trace_id, job_id, attempt_no, now_utc_iso()),
            )

        return self.get_trace(trace_id)

    def finish_trace(
        self,
        trace_id: str,
        status: str,
    ) -> None:
        """结束执行链路并计算耗时。"""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT started_at FROM traces WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()

            if row is None:
                return

            finished_at = now_utc_iso()
            duration_ms = None

            if row["started_at"]:
                duration_ms = _iso_duration_ms(
                    row["started_at"],
                    finished_at,
                )

            connection.execute(
                """
                UPDATE traces
                SET status = ?, finished_at = ?, duration_ms = ?
                WHERE trace_id = ?
                """,
                (status, finished_at, duration_ms, trace_id),
            )

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        """查询执行链路。"""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM traces WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()

        if row is None:
            return None

        return dict(row)

    def list_traces(self, job_id: str) -> list[dict[str, Any]]:
        """查询任务的全部执行链路。"""

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM traces
                WHERE job_id = ?
                ORDER BY attempt_no ASC
                """,
                (job_id,),
            ).fetchall()

        return [dict(row) for row in rows]

    # ---------- Stage Event ----------

    def insert_event(self, record: dict[str, Any]) -> dict[str, Any]:
        """持久化一条阶段事件，返回带全局 sequence 的完整记录。"""

        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO stage_events (
                    event_id, job_id, trace_id, stage_instance_id,
                    parent_stage_instance_id, stage_name, event_type,
                    status, started_at, finished_at, duration_ms,
                    input_summary, output_summary, metrics,
                    artifact_refs, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["event_id"],
                    record["job_id"],
                    record["trace_id"],
                    record["stage_instance_id"],
                    record["parent_stage_instance_id"],
                    record["stage_name"],
                    record["event_type"],
                    record["status"],
                    record["started_at"],
                    record["finished_at"],
                    record["duration_ms"],
                    _dumps(record["input_summary"]),
                    _dumps(record["output_summary"]),
                    _dumps(record["metrics"]),
                    _dumps(record["artifact_refs"]),
                    _dumps(record["error"]),
                    record["created_at"],
                ),
            )

            sequence = int(cursor.lastrowid)

            connection.execute(
                """
                UPDATE traces
                SET event_count = event_count + 1
                WHERE trace_id = ?
                """,
                (record["trace_id"],),
            )

        record["sequence"] = sequence
        return record

    def list_events(
        self,
        job_id: str,
        after_sequence: int = 0,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """按 sequence 查询任务事件（用于历史补发与分页）。"""

        sql = (
            "SELECT * FROM stage_events"
            " WHERE job_id = ? AND sequence > ?"
            " ORDER BY sequence ASC"
        )
        parameters: list[Any] = [job_id, after_sequence]

        if limit is not None:
            sql += " LIMIT ?"
            parameters.append(limit)

        with self._connection() as connection:
            rows = connection.execute(sql, parameters).fetchall()

        return [self._event_row_to_dict(row) for row in rows]

    def get_event_by_sequence(
        self,
        job_id: str,
        sequence: int,
    ) -> dict[str, Any] | None:
        """查询单条事件。"""

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT * FROM stage_events
                WHERE job_id = ? AND sequence = ?
                """,
                (job_id, sequence),
            ).fetchone()

        if row is None:
            return None

        return self._event_row_to_dict(row)

    @staticmethod
    def _event_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        """将事件行转换为字典。"""

        result = dict(row)

        result["input_summary"] = _loads(result["input_summary"])
        result["output_summary"] = _loads(result["output_summary"])
        result["metrics"] = _loads(result["metrics"])
        result["artifact_refs"] = _loads(result["artifact_refs"])
        result["error"] = _loads(result["error"])

        return result


def _iso_duration_ms(started_at: str, finished_at: str) -> int | None:
    """计算两条 ISO 时间字符串之间的毫秒差。"""

    from datetime import datetime

    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(finished_at)
    except ValueError:
        return None

    return int((end - start).total_seconds() * 1000)
