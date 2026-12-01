"""Web API 统一错误模型。"""

from typing import Any


class ApiError(Exception):
    """业务错误：由路由与服务层抛出，统一异常处理器转为错误包络。"""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        detail: Any | None = None,
    ):
        super().__init__(message)

        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail = detail


def bad_request(code: str, message: str, detail: Any | None = None) -> ApiError:
    """构造 400 错误。"""

    return ApiError(400, code, message, detail)


def unauthorized(message: str = "缺少或无效的访问凭证。") -> ApiError:
    """构造 401 错误。"""

    return ApiError(401, "unauthorized", message)


def forbidden(
    code: str,
    message: str,
    detail: Any | None = None,
) -> ApiError:
    """构造 403 错误。"""

    return ApiError(403, code, message, detail)


def not_found(code: str, message: str) -> ApiError:
    """构造 404 错误。"""

    return ApiError(404, code, message)


def conflict(code: str, message: str, detail: Any | None = None) -> ApiError:
    """构造 409 错误。"""

    return ApiError(409, code, message, detail)


def unsupported(message: str) -> ApiError:
    """构造 501 错误（功能未实现）。"""

    return ApiError(501, "unsupported", message)
