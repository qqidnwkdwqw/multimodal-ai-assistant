---
type: file
node_id: file__src__web_api__observability__store
source_path: src/web_api/observability/store.py
graph_level: 3
tags:
  - file
  - web
  - observability
  - sqlite
  - project-map
  - graph-level-3
---
# store.py

## 文件路径

`src/web_api/observability/store.py`

## 所属目录

- [[10_目录节点/dir__src__web_api]]

## 主要用途

观测数据持久化（SQLite，WAL 模式）：jobs（任务）、traces（执行链路）、stage_events（阶段事件，全局自增 sequence）三张表。每次操作独立连接；任务字段更新走白名单（防止写入任意列）；JSON 字段自动序列化/解析；`mark_interrupted()` 在服务启动时把遗留 queued/running 任务如实标记 interrupted（进程内执行器不具备重启恢复能力）。

## 类与方法清单

### 类 `ObservabilityStore`

- `__init__(db_path)`：建库建表（含幂等键唯一索引 `idx_jobs_client_request`、事件序列索引）。
- `create_job(job_id, task_type, input_summary=None, client_request_id=None) -> dict`。
- `get_job(job_id) -> dict | None`；`find_job_by_request_id(task_type, client_request_id)`。
- `update_job(job_id, **fields)`：白名单字段更新。
- `list_jobs / count_jobs(...)`：条件分页查询（task_type / status / 时间范围 / 关键字）。
- `append_artifact_ref(job_id, artifact_ref)`。
- `mark_interrupted() -> int`：重启恢复。
- `create_trace / finish_trace / get_trace / list_traces`：执行链路。
- `insert_event(record) -> dict`：持久化事件并返回带全局 sequence 的记录。
- `list_events(job_id, after_sequence=0, limit=None)`：历史补发与分页。

## 依赖与调用

仅依赖标准库与 `observability/models`。被 `services/job_manager.py`（事件与任务生命周期）、`routers/jobs.py`（查询/SSE 补发）、`services/evaluation_service.py`（数据集来源记录、报告）使用。
