---
type: file
node_id: file__src__web_api__services__job_manager
source_path: src/web_api/services/job_manager.py
graph_level: 3
tags:
  - file
  - web
  - observability
  - project-map
  - graph-level-3
---
# job_manager.py

## 文件路径

`src/web_api/services/job_manager.py`

## 所属目录

- [[10_目录节点/dir__src__web_api]]

## 主要用途

任务管理器（运行观测系统的核心）：`JobManager.submit()` 创建任务并提交到线程池（支持 `client_request_id` 幂等提交，网络重试不产生重复任务）；工作线程内维护 queued→running→completed/failed 生命周期与真实耗时；`emit()` 校验并持久化阶段事件（started 记录起点，completed/failed/skipped 计算真实耗时）后经 `loop.call_soon_threadsafe` 推送 SSE 订阅者。`JobRunContext` 让任务函数只通过 `ctx.emit()` / `ctx.save_json_artifact()` 上报事件与保存产物，不感知 Web 存储细节。

## 类与方法清单

### 类 `JobRunContext`

- `emit(event)`：上报阶段事件（线程安全，自动持久化）。
- `save_json_artifact(ref_id, filename, data, description="", kind="json") -> Path`：保存任务产物并登记引用。
- `cancel_requested() -> bool`：协作式取消标志（当前恒为 False，如实未实现）。

### 类 `JobManager`

- `__init__(store, executor)`。
- `submit(task_type, run_fn, input_summary=None, client_request_id=None) -> str`：创建并提交任务；幂等键重复提交复用已有 job_id。
- `emit(job_id, trace_id, event) -> dict`：事件校验（`validate_event`）、真实计时、持久化（`store.insert_event`）与推送。
- `subscribe(job_id) -> asyncio.Queue` / `unsubscribe(job_id, queue)`：SSE 订阅管理（订阅时捕获事件循环）。
- `append_artifact_ref(job_id, artifact_ref)` / `shutdown()`。

## 依赖与调用

依赖 `observability/models`（校验与状态约定）、`observability/store`、`services/executor`。被 `routers/*` 与各 service 使用；SSE 实时流由 `routers/jobs.py` 基于本类的订阅接口实现。
