"""观测数据模型：Job / Trace / StageEvent 的字段约定与校验。"""

from datetime import datetime, timezone
from typing import Any

# 任务状态：queued / running / completed / failed / cancelled / interrupted
JOB_STATUSES = (
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
)

# 任务已结束、不会再变化的状态
TERMINAL_STATUSES = (
    "completed",
    "failed",
    "cancelled",
    "interrupted",
)

# 阶段事件类型
EVENT_TYPES = ("started", "progress", "completed", "failed", "skipped")

# 任务类型注册表键（stages.py 中定义各类型的阶段集合）
TASK_TYPE_IMPORT = "document_import"
TASK_TYPE_BATCH_IMPORT = "document_batch_import"
TASK_TYPE_DIRECTORY_IMPORT = "directory_import"
TASK_TYPE_SEARCH = "search"
TASK_TYPE_RAG_ASK = "rag_ask"
TASK_TYPE_RAG_EVALUATE = "rag_evaluate"
TASK_TYPE_RETRIEVAL_EVAL = "retrieval_eval"
TASK_TYPE_RETRIEVAL_COMPARE = "retrieval_compare"
TASK_TYPE_RAG_BATCH_EVAL = "rag_batch_eval"
TASK_TYPE_REGISTRY_SYNC = "registry_sync"

# 观测数据模型版本，用于未来结构升级
SCHEMA_VERSION = 1


def now_utc_iso() -> str:
    """返回当前 UTC 时间（ISO 8601 字符串）。"""

    return datetime.now(timezone.utc).isoformat()


def validate_event(event: dict[str, Any]) -> dict[str, Any]:
    """校验事件回调产生的事件字典，返回规范化的副本。

    事件字典允许未知 stage_name（动态扩展要求），
    但 stage / event_type 必须是合法的字符串。
    """

    if not isinstance(event, dict):
        raise ValueError("事件必须是字典。")

    stage = event.get("stage")
    event_type = event.get("event_type")

    if not isinstance(stage, str) or not stage.strip():
        raise ValueError("事件缺少有效的 stage 字段。")

    if not isinstance(event_type, str) or not event_type.strip():
        raise ValueError("事件缺少有效的 event_type 字段。")

    if event_type not in EVENT_TYPES:
        # 未知事件类型按 progress 处理，保证观测系统可扩展。
        event_type = "progress"

    data = event.get("data")
    if data is not None and not isinstance(data, dict):
        raise ValueError("事件的 data 字段必须是字典或 None。")

    return {
        "stage": stage,
        "event_type": event_type,
        "message": event.get("message"),
        "data": data,
        "stage_instance_id": event.get("stage_instance_id"),
        "parent_stage_instance_id": event.get("parent_stage_instance_id"),
    }
