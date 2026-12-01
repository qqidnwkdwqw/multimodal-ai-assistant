"""系统接口 Schema：运行状态、配置与模块架构。"""

from typing import Any

from pydantic import BaseModel


class SystemStatusResponse(BaseModel):
    """GET /system/status 响应。"""

    status: str
    version: str
    python_version: str
    started_at: str
    resources: dict[str, Any]
    executor: dict[str, Any]
    web_config: dict[str, Any]


class LlmServiceState(BaseModel):
    """LLM 服务配置状态（绝不包含密钥原文）。"""

    api_key_env: str
    configured: bool
    model: str | None = None


class SystemConfigResponse(BaseModel):
    """GET /system/config 响应。"""

    nlp_config: dict[str, Any]
    paths: dict[str, str | None]
    web_config: dict[str, Any]
    llm_services: dict[str, LlmServiceState]


class ModuleNode(BaseModel):
    """架构图节点。"""

    id: str
    name: str
    layer: str
    description: str
    interfaces: list[str]
    depends_on: list[str]


class ModuleEdge(BaseModel):
    """架构图边。"""

    source: str
    target: str
    label: str


class ModuleGraphResponse(BaseModel):
    """GET /modules/architecture 响应。"""

    layers: list[str]
    nodes: list[ModuleNode]
    edges: list[ModuleEdge]
