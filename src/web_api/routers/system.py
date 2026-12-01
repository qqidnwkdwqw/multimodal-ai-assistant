"""系统接口：运行状态、配置展示与模块架构。"""

import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request

from src.config import DEFAULT_CONFIG
from src.web_api.config import WebConfig
from src.web_api.dependencies import AppResources
from src.web_api.module_metadata import build_module_graph
from src.web_api.schemas.system import (
    LlmServiceState,
    ModuleGraphResponse,
    SystemConfigResponse,
    SystemStatusResponse,
)

router = APIRouter(tags=["system"])

# 应用启动时间（进程级）
STARTED_AT = datetime.now(timezone.utc).isoformat()


def get_config(request: Request) -> WebConfig:
    """获取 Web 配置。"""

    return request.app.state.web_config


def get_resources(request: Request) -> AppResources:
    """获取应用资源容器。"""

    return request.app.state.resources


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(
    request: Request,
    config: WebConfig = Depends(get_config),
    resources: AppResources = Depends(get_resources),
) -> dict[str, Any]:
    """返回服务运行状态与资源加载情况。"""

    from src.web_api.observability.store import ObservabilityStore

    store: ObservabilityStore = request.app.state.observability_store
    executor = request.app.state.executor

    running = store.count_jobs(status="running")
    failed = store.count_jobs(status="failed")
    interrupted = store.count_jobs(status="interrupted")

    return {
        "status": "ok",
        "version": "0.1.0",
        "python_version": (
            f"{sys.version_info.major}."
            f"{sys.version_info.minor}."
            f"{sys.version_info.micro}"
        ),
        "started_at": STARTED_AT,
        "resources": {
            **resources.status(),
            "observability": {
                "running_jobs": running,
                "failed_jobs": failed,
                "interrupted_jobs": interrupted,
            },
        },
        "executor": executor.stats(),
        "web_config": {
            "host": config.host,
            "port": config.port,
            "lan_mode": config.lan_mode,
            "auth_enabled": config.auth_enabled,
            "max_upload_mb": config.max_upload_mb,
            "max_upload_files": config.max_upload_files,
            "max_pdf_pages": config.max_pdf_pages,
            "allowed_import_dirs": list(config.allowed_import_dirs),
        },
    }


@router.get("/system/config", response_model=SystemConfigResponse)
def system_config(
    config: WebConfig = Depends(get_config),
) -> dict[str, Any]:
    """返回 NLP 冻结配置与 Web 配置（密钥只显示是否配置）。"""

    nlp_config = {
        "embedding": asdict(DEFAULT_CONFIG.embedding),
        "chunking": asdict(DEFAULT_CONFIG.chunking),
        "retrieval": asdict(DEFAULT_CONFIG.retrieval),
        "context": asdict(DEFAULT_CONFIG.context),
    }

    llm_services = {
        "generation": LlmServiceState(
            api_key_env="DEEPSEEK_API_KEY",
            configured=bool(os.getenv("DEEPSEEK_API_KEY")),
            model=None,
        ),
        "evaluation": LlmServiceState(
            api_key_env="OPENAI_API_KEY",
            configured=bool(os.getenv("OPENAI_API_KEY")),
            model=os.getenv("OPENAI_EVALUATOR_MODEL") or None,
        ),
    }

    return {
        "nlp_config": nlp_config,
        "paths": {
            "registry_path": (
                str(config.registry_path)
                if config.registry_path
                else None
            ),
            "observability_db": str(config.observability_db),
            "job_artifact_root": str(config.job_artifact_root),
            "upload_root": str(config.upload_root),
            "frontend_dist": str(config.frontend_dist),
        },
        "web_config": {
            "host": config.host,
            "port": config.port,
            "lan_mode": config.lan_mode,
            "auth_enabled": config.auth_enabled,
            "cors_origins": list(config.cors_origins),
            "max_upload_mb": config.max_upload_mb,
            "max_upload_files": config.max_upload_files,
            "max_pdf_pages": config.max_pdf_pages,
            "ai_workers": config.ai_workers,
            "allowed_import_dirs": list(config.allowed_import_dirs),
        },
        "llm_services": llm_services,
    }


@router.get(
    "/modules/architecture",
    response_model=ModuleGraphResponse,
)
def module_architecture() -> dict[str, Any]:
    """返回模块架构注册表（三层架构图数据）。"""

    return build_module_graph()
