"""FastAPI 应用工厂：装配中间件、路由、资源与异常处理。"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.web_api.config import WebConfig, load_web_config
from src.web_api.dependencies import AppResources
from src.web_api.errors import ApiError
from src.web_api.middleware import (
    AccessTokenMiddleware,
    RequestContextMiddleware,
    build_error_payload,
)
from src.web_api.observability.store import ObservabilityStore
from src.web_api.routers import (
    documents,
    evaluations,
    jobs,
    rag,
    search,
    system,
)
from src.web_api.services.document_service import DocumentService
from src.web_api.services.evaluation_service import EvaluationService
from src.web_api.services.executor import TaskExecutor
from src.web_api.services.job_manager import JobManager
from src.web_api.services.rag_service import RagService
from src.web_api.services.search_service import SearchService
from src.web_api.services.session_store import SessionStore
from src.web_api.services.upload_handler import UploadHandler

logger = logging.getLogger("web_api")

API_PREFIX = "/api/v1"


class SPAStaticFiles(StaticFiles):
    """托管前端构建产物，未知路径回退到 index.html（SPA 路由）。"""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code == 404:
                try:
                    return await super().get_response(
                        "index.html",
                        scope,
                    )
                except StarletteHTTPException:
                    raise error

            raise error


def create_app(
    config: WebConfig | None = None,
    resources: AppResources | None = None,
) -> FastAPI:
    """创建并装配 Web API 应用。

    参数：
        config：Web 配置；缺省时从环境变量读取。
        resources：可注入的资源容器（测试用）。
    """

    config = config or load_web_config()

    observability_store = ObservabilityStore(config.observability_db)

    # 服务重启恢复：遗留的 queued/running 任务如实标记 interrupted。
    interrupted = observability_store.mark_interrupted()

    if interrupted:
        logger.warning(
            "服务启动：%d 个任务因重启被标记为 interrupted。",
            interrupted,
        )

    resources = resources or AppResources(config)

    executor = TaskExecutor(ai_workers=config.ai_workers)
    job_manager = JobManager(observability_store, executor)
    upload_handler = UploadHandler(config)
    session_store = SessionStore(config.observability_db)

    document_service = DocumentService(resources, upload_handler)
    search_service = SearchService(resources)
    rag_service = RagService(
        resources,
        session_store,
        store=observability_store,
    )
    evaluation_service = EvaluationService(
        config,
        resources,
        observability_store,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        executor.shutdown()

    app = FastAPI(
        title="Multimodal AI Assistant Web API",
        version="0.1.0",
        lifespan=lifespan,
    )

    # ---------- 状态容器 ----------
    app.state.web_config = config
    app.state.resources = resources
    app.state.observability_store = observability_store
    app.state.job_manager = job_manager
    app.state.executor = executor
    app.state.upload_handler = upload_handler
    app.state.session_store = session_store
    app.state.document_service = document_service
    app.state.search_service = search_service
    app.state.rag_service = rag_service
    app.state.evaluation_service = evaluation_service

    # ---------- 中间件（后添加者在外层） ----------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Access-Token"],
    )

    app.add_middleware(
        AccessTokenMiddleware,
        access_token=config.access_token,
    )

    app.add_middleware(RequestContextMiddleware)

    # ---------- 异常处理 ----------
    @app.exception_handler(ApiError)
    async def api_error_handler(
        request: Request,
        exc: ApiError,
    ) -> JSONResponse:
        return JSONResponse(
            build_error_payload(
                exc.status_code,
                exc.code,
                exc.message,
                getattr(request.state, "request_id", None),
                exc.detail,
            ),
            status_code=exc.status_code,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        if exc.status_code == 404:
            code = "not_found"
            message = "请求的资源不存在。"
        elif exc.status_code == 405:
            code = "method_not_allowed"
            message = "请求方法不被允许。"
        else:
            code = "http_error"
            message = str(exc.detail)

        return JSONResponse(
            build_error_payload(
                exc.status_code,
                code,
                message,
                getattr(request.state, "request_id", None),
            ),
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            build_error_payload(
                422,
                "validation_error",
                "请求参数校验失败。",
                getattr(request.state, "request_id", None),
                exc.errors(),
            ),
            status_code=422,
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("未处理的服务器异常：%s", exc)

        return JSONResponse(
            build_error_payload(
                500,
                "internal_error",
                "服务器内部错误，请查看服务端日志。",
                getattr(request.state, "request_id", None),
            ),
            status_code=500,
        )

    # ---------- 路由 ----------
    app.include_router(system.router, prefix=API_PREFIX)
    app.include_router(jobs.router, prefix=API_PREFIX)
    app.include_router(documents.router, prefix=API_PREFIX)
    app.include_router(search.router, prefix=API_PREFIX)
    app.include_router(rag.router, prefix=API_PREFIX)
    app.include_router(evaluations.router, prefix=API_PREFIX)

    # ---------- 前端静态托管（生产构建存在时） ----------
    dist_dir = Path(config.frontend_dist)

    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        app.mount(
            "/",
            SPAStaticFiles(directory=dist_dir, html=True),
            name="frontend",
        )

    return app


# 模块级 app 实例（惰性创建）：
# uvicorn 启动入口 `python -m uvicorn src.web_api.app:app`；
# 测试只导入 create_app 时不会创建真实配置的实例。
_module_app: FastAPI | None = None


def __getattr__(name: str):
    if name == "app":
        global _module_app

        if _module_app is None:
            _module_app = create_app()

        return _module_app

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
