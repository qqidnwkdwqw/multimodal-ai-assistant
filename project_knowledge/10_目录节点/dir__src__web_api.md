---
type: directory
node_id: dir__src__web_api
source_path: src/web_api
graph_level: 2
tags:
  - directory
  - web
  - fastapi
  - project-map
  - graph-level-2
---
# src/web_api

## 目录职责

Web API 适配层（W1～W8 新增）：把 AI 核心能力（文档导入、检索、RAG、实验评估）以 REST + SSE 方式对外提供，并建立统一运行观测系统（Job / Trace / Stage Event）。依赖方向固定为 `web_api -> src 核心模块`，AI 核心永不反向依赖本包；AI 阻塞操作全部在线程池执行，不阻塞 FastAPI 事件循环。

## 上级目录

- [[10_目录节点/dir__src]]

## 子目录与核心文件

- `app.py`：应用工厂（中间件、路由、异常处理、前端静态托管）
- `config.py`：Web 配置（WEB_* 环境变量）
- `middleware.py`：请求 ID、访问令牌、CORS
- `dependencies.py`：DocumentManager / Embedding 模型 / 检索器的延迟加载单例
- `errors.py`：统一业务错误模型 ApiError
- `module_metadata.py`：模块架构注册表（三层架构图数据源）
- `routers/`：system / documents / search / rag / evaluations / jobs 六组 REST 接口
- `schemas/`：Pydantic 请求与响应模型（前后端契约）
- `services/`：executor（线程池）/ job_manager（任务生命周期与 SSE）/ 上传、文档、检索、RAG、会话、实验服务
- `observability/`：models / store（SQLite WAL）/ stages（阶段注册表）/ import_observer（产物摘要）

## 运行方式

```bash
python -m uvicorn src.web_api.app:app --reload --port 8000   # 本地开发
```

## 关联模块

- [[10_目录节点/dir__web]]（前端项目）
- [[20_核心文件节点/file__src__web_api__app]]
- [[20_核心文件节点/file__src__web_api__services__job_manager]]
- [[20_核心文件节点/file__src__web_api__observability__store]]
- [[20_核心文件节点/file__src__web_api__config]]
