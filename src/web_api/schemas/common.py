"""通用 Schema：错误包络与分页结构。"""

from typing import Any

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """请求模型的公共配置：忽略未知字段，保持接口宽松兼容。"""

    model_config = ConfigDict(extra="ignore")


class ErrorDetail(BaseModel):
    """错误详情。"""

    code: str
    message: str
    detail: Any | None = None


class ErrorEnvelope(BaseModel):
    """统一错误响应包络。"""

    error: ErrorDetail
    request_id: str | None = None


class PageMeta(BaseModel):
    """分页元信息。"""

    total: int
    limit: int
    offset: int
