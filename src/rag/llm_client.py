
# LLM 调用模块：统一模型配置、消息发送、结果解析和异常处理

import math
import os
from typing import Any
from urllib.parse import urlparse

from openai import (
    OpenAI,
    APIError,
    APIStatusError,
    APIConnectionError,
    APITimeoutError
)


# 默认使用官方 API，也可以配置兼容协议的其他服务
DEFAULT_BASE_URL = "https://api.openai.com/v1"

# 网络请求参数
DEFAULT_TIMEOUT = 60.0
DEFAULT_MAX_RETRIES = 1

# 当前 RAG 只需要基本的文本对话角色
SUPPORTED_ROLES = {
    "system",
    "developer",
    "user",
    "assistant"
}


def validate_messages(
    messages: list[dict[str, str]]
) -> list[dict[str, str]]:
    """检查 LLM 消息格式。

    参数：
        messages：由 Prompt Builder 生成的消息列表。

    返回：
        校验后的消息列表，不修改原始数据。
    """

    # 至少需要一条消息
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages 必须是非空列表。")

    validated_messages = []

    for index, message in enumerate(messages, start=1):

        # 每条消息必须包含角色和正文
        if not isinstance(message, dict):
            raise ValueError(
                f"第 {index} 条消息必须是字典。"
            )

        role = message.get("role")
        content = message.get("content")

        # 限制当前支持的消息角色
        if role not in SUPPORTED_ROLES:
            raise ValueError(
                f"第 {index} 条消息的 role 无效。"
            )

        # 暂时只支持纯文本消息
        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                f"第 {index} 条消息的 content 不能为空。"
            )

        # 复制必要字段，避免修改原始消息
        validated_messages.append({
            "role": role,
            "content": content
        })

    return validated_messages


class LLMClient:
    """统一的 LLM 文本生成客户端。

    负责管理模型连接和执行文本生成。
    不处理检索、证据组织或 Prompt 构建。
    """

    def __init__(
        self,
        model_name: str,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES
    ) -> None:
        """初始化 LLM 客户端。

        参数：
            model_name：模型服务使用的模型 ID。
            api_key：API 密钥，默认服务可读取环境变量。
            base_url：自定义模型服务地址。
            timeout：单次请求超时时间，单位为秒。
            max_retries：SDK 自动重试次数。
        """

        # 模型名称由外部配置，不写死具体模型
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("model_name 不能为空。")

        # 检查请求超时时间
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout 必须是正数。")

        # 检查自动重试次数
        if (
            isinstance(max_retries, bool)
            or not isinstance(max_retries, int)
            or max_retries < 0
        ):
            raise ValueError("max_retries 必须是非负整数。")

        # 显式传入的密钥必须是非空字符串
        if api_key is not None and (
            not isinstance(api_key, str)
            or not api_key.strip()
        ):
            raise ValueError("api_key 必须是非空字符串。")

        # 未指定地址时使用默认 API
        if base_url is None:

            endpoint = DEFAULT_BASE_URL

            # 默认服务允许从环境变量获取密钥
            resolved_key = (
                api_key
                if api_key is not None
                else os.getenv("OPENAI_API_KEY")
            )

        else:

            # 自定义服务必须提供有效 URL
            if not isinstance(base_url, str) or not base_url.strip():
                raise ValueError("base_url 必须是有效地址。")

            endpoint = base_url.strip().rstrip("/")
            parsed_url = urlparse(endpoint)

            if (
                parsed_url.scheme not in ("http", "https")
                or not parsed_url.hostname
            ):
                raise ValueError(
                    "base_url 必须使用 http 或 https 协议。"
                )

            # 判断是否为本机模型服务
            is_local = parsed_url.hostname in {
                "localhost",
                "127.0.0.1",
                "::1"
            }

            # 远程服务必须使用加密连接
            if not is_local and parsed_url.scheme != "https":
                raise ValueError(
                    "远程模型服务必须使用 HTTPS。"
                )

            # 本地兼容服务通常不需要真实密钥
            # 自定义远程服务则必须显式配置密钥
            if api_key is not None:
                resolved_key = api_key
            elif is_local:
                resolved_key = "not-required"
            else:
                resolved_key = None

        # 避免缺失密钥后发送无效远程请求
        if not resolved_key:
            raise ValueError(
                "缺少 API Key。请设置 OPENAI_API_KEY，"
                "或向客户端显式传入 api_key。"
            )

        # 保存模型名称
        self.model_name = model_name.strip()

        # 保存服务地址，便于检查当前配置
        self.base_url = endpoint

        # SDK 客户端只初始化一次
        self._client = OpenAI(
            api_key=resolved_key,
            base_url=endpoint,
            timeout=float(timeout),
            max_retries=max_retries
        )

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        max_completion_tokens: int | None = None,
        reasoning_effort: str | None = None
    ) -> dict[str, Any]:
        """调用 LLM 生成文本回答。

        参数：
            messages：Prompt Builder 输出的消息列表。
            temperature：可选的生成随机性参数。
            max_tokens：可选的最大生成 Token 数。
            max_completion_tokens：OpenAI 模型使用的最大生成 Token 数。
            reasoning_effort：OpenAI 推理模型使用的推理强度。

        返回：
            answer：模型生成的回答。
            model：实际返回的模型名称。
            finish_reason：生成结束原因。
            usage：请求消耗的 Token 数量。
        """

        # 发送之前检查消息格式
        validated_messages = validate_messages(messages)

        # temperature 并非所有模型都支持
        if temperature is not None:

            if (
                isinstance(temperature, bool)
                or not isinstance(temperature, (int, float))
                or not math.isfinite(temperature)
                or not 0 <= temperature <= 2
            ):
                raise ValueError(
                    "temperature 必须在 0 到 2 之间。"
                )

        # 两种 Token 上限不能同时设置
        if max_tokens is not None and max_completion_tokens is not None:
            raise ValueError(
                "max_tokens 和 max_completion_tokens 不能同时设置。"
            )

        # 限制生成长度的参数必须为正整数
        for name, value in (
            ("max_tokens", max_tokens),
            ("max_completion_tokens", max_completion_tokens)
        ):
            if value is not None:

                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or value <= 0
                ):
                    raise ValueError(
                        f"{name} 必须是正整数。"
                    )

        # 检查推理强度参数
        if reasoning_effort is not None:

            if (
                not isinstance(reasoning_effort, str)
                or not reasoning_effort.strip()
            ):
                raise ValueError(
                    "reasoning_effort 必须是非空字符串。"
                )

        # 构造通用请求参数
        request_params = {
            "model": self.model_name,
            "messages": validated_messages
        }

        # 仅在显式设置时传入可选参数
        # 避免部分模型不支持指定参数
        if temperature is not None:
            request_params["temperature"] = float(temperature)

        # 保留原有模型的 Token 参数
        if max_tokens is not None:
            request_params["max_tokens"] = max_tokens

        # 新增 OpenAI 模型使用的 Token 参数
        if max_completion_tokens is not None:
            request_params["max_completion_tokens"] = (
                max_completion_tokens
            )

        # 仅在显式设置时传递推理强度
        if reasoning_effort is not None:
            request_params["reasoning_effort"] = reasoning_effort

        try:
            # 调用兼容 Chat Completions 的模型服务
            response = self._client.chat.completions.create(
                **request_params
            )

        except APITimeoutError as error:
            # 服务未在规定时间内返回
            raise RuntimeError(
                "LLM 请求超时，请检查网络或模型服务。"
            ) from error

        except APIConnectionError as error:
            # 无法连接到模型服务
            raise RuntimeError(
                "LLM 连接失败，请检查服务地址和网络。"
            ) from error

        except APIStatusError as error:
            # 服务返回 HTTP 错误状态
            raise RuntimeError(
                f"LLM 请求失败，HTTP 状态码："
                f"{error.status_code}。"
                "请检查模型、密钥和请求参数。"
            ) from error

        except APIError as error:
            # 处理 SDK 的其他 API 异常
            raise RuntimeError(
                f"LLM 请求失败：{type(error).__name__}。"
            ) from error

        # 响应必须包含至少一个候选结果
        if not response.choices:
            raise RuntimeError(
                "LLM 未返回有效的候选结果。"
            )

        # 第一版只使用第一个生成结果
        choice = response.choices[0]
        answer = choice.message.content

        # 当前模块只支持文本回答
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError(
                "LLM 未返回有效的文本回答。"
            )

        # 有些兼容服务可能不返回 Token 用量
        usage = getattr(response, "usage", None)

        usage_info = None

        if usage is not None:

            usage_info = {
                "prompt_tokens": getattr(
                    usage, "prompt_tokens", None
                ),
                "completion_tokens": getattr(
                    usage, "completion_tokens", None
                ),
                "total_tokens": getattr(
                    usage, "total_tokens", None
                )
            }

        # 返回统一结构，不暴露 SDK 内部对象
        return {
            "answer": answer.strip(),
            "model": getattr(
                response, "model", self.model_name
            ),
            "finish_reason": choice.finish_reason,
            "usage": usage_info
        }

    def close(self) -> None:
        """关闭客户端，释放网络连接资源。"""

        self._client.close()
