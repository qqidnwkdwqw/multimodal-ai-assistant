---
type: file
node_id: file__src__web_api__app
source_path: src/web_api/app.py
graph_level: 3
tags:
  - file
  - web
  - fastapi
  - project-map
  - graph-level-3
---
# app.py

## 文件路径

`src/web_api/app.py`

## 所属目录

- [[10_目录节点/dir__src__web_api]]

## 主要用途

FastAPI 应用工厂：装配中间件（CORS / 访问令牌 / 请求 ID）、统一异常处理（错误包络 `{error, request_id}`）、以 `/api/v1` 前缀挂载六组路由，并在前端构建产物存在时静态托管（SPA 路由回退 index.html）。启动时执行观测库的重启恢复（遗留任务标记 interrupted）。

## 函数/方法清单

- `create_app(config=None, resources=None) -> FastAPI`（公开）：应用工厂。config 缺省从环境变量读取；resources 可注入（测试用）。
- `SPAStaticFiles`（类，公开）：继承 `StaticFiles`，404 时回退 `index.html`。
- 内部异常处理器：`api_error_handler`（ApiError）、`http_error_handler`（StarletteHTTPException）、`validation_error_handler`（RequestValidationError）、`unhandled_error_handler`（兜底 500）。

## 依赖与调用

依赖 `src/web_api/config`、`middleware`、`errors`、`dependencies`、`observability/store`、`services/*`、`routers/*`。由 `python -m uvicorn src.web_api.app:app` 启动；被测试文件 `tests/test_web_*.py` 直接导入。
