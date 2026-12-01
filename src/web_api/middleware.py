"""Web API 中间件：请求 ID、访问令牌与跨域控制。"""

import hmac
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response


# 允许匿名访问的路径（健康状态，便于局域网探活）
ANONYMOUS_PATHS = {"/api/v1/system/status"}


def build_error_payload(
    status_code: int,
    code: str,
    message: str,
    request_id: str | None,
    detail: object | None = None,
) -> dict:
    """构建统一错误包络。"""

    return {
        "error": {
            "code": code,
            "message": message,
            "detail": detail,
        },
        "request_id": request_id,
    }


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成 request_id，并写入响应头。"""

    async def dispatch(
        self,
        request: Request,
        call_next,
    ) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id

        response = await call_next(request)

        response.headers["X-Request-Id"] = request_id

        return response


class AccessTokenMiddleware(BaseHTTPMiddleware):
    """访问令牌校验（局域网模式的安全边界）。

    通过 Authorization: Bearer <token> 或 X-Access-Token 请求头
    提供令牌；OPTIONS 预检与健康状态路径豁免。
    """

    def __init__(self, app, access_token: str | None):
        super().__init__(app)
        self._access_token = access_token

    async def dispatch(
        self,
        request: Request,
        call_next,
    ) -> Response:
        if (
            self._access_token is None
            or request.method == "OPTIONS"
            or request.url.path in ANONYMOUS_PATHS
        ):
            return await call_next(request)

        provided = _extract_token(request)

        if provided is None or not _tokens_equal(
            provided,
            self._access_token,
        ):
            request_id = getattr(
                request.state,
                "request_id",
                None,
            )

            return JSONResponse(
                build_error_payload(
                    401,
                    "unauthorized",
                    "缺少或无效的访问凭证。",
                    request_id,
                ),
                status_code=401,
            )

        return await call_next(request)


def _extract_token(request: Request) -> str | None:
    """从请求头提取访问令牌。"""

    authorization = request.headers.get("authorization")

    if authorization:
        scheme, _, credential = authorization.partition(" ")

        if scheme.lower() == "bearer" and credential.strip():
            return credential.strip()

    return request.headers.get("x-access-token")


def _tokens_equal(provided: str, expected: str) -> bool:
    """常量时间比较，避免时序侧信道。"""

    return hmac.compare_digest(
        provided.encode("utf-8"),
        expected.encode("utf-8"),
    )
