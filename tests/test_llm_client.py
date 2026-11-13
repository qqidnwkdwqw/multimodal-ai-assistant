
# LLM 客户端测试：验证消息格式、模型配置、响应解析和异常处理

from types import SimpleNamespace

import pytest

from src.rag import llm_client
from src.rag.llm_client import LLMClient, validate_messages


@pytest.fixture
def sample_messages():
    """提供符合 Chat Completions 格式的消息。"""

    return [
        {
            "role": "system",
            "content": "请根据证据回答问题。"
        },
        {
            "role": "user",
            "content": "什么是进程？"
        }
    ]


@pytest.fixture
def mock_sdk(monkeypatch):
    """模拟 OpenAI SDK，避免真实网络请求。"""

    # 记录 SDK 初始化参数、请求参数和运行状态
    state = {
        "init_kwargs": None,
        "requests": [],
        "error": None,
        "closed": False
    }

    # 模拟一次正常的模型响应
    state["response"] = SimpleNamespace(
        model="mock-model",
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content="  进程是资源分配的基本单位。[E1]  "
                ),
                finish_reason="stop"
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=20,
            total_tokens=120
        )
    )

    class MockCompletions:
        """模拟 chat.completions 请求接口。"""

        def create(self, **kwargs):
            # 保存模型实际接收到的参数
            state["requests"].append(kwargs)

            # 按测试需要模拟请求异常
            if state["error"] is not None:
                raise state["error"]

            return state["response"]

    class MockSDKClient:
        """模拟 SDK 客户端对象。"""

        def __init__(self):
            # 保持与真实 SDK 相同的调用层级
            self.chat = SimpleNamespace(
                completions=MockCompletions()
            )

        def close(self):
            state["closed"] = True

    def fake_openai(**kwargs):
        """记录初始化配置并返回模拟客户端。"""

        state["init_kwargs"] = kwargs
        return MockSDKClient()

    # 替换 LLMClient 使用的 SDK 构造函数
    monkeypatch.setattr(
        llm_client,
        "OpenAI",
        fake_openai
    )

    # 提供仅用于测试的虚拟密钥
    monkeypatch.setenv(
        "OPENAI_API_KEY",
        "test-api-key"
    )

    return state


def test_validate_messages_success(sample_messages):
    """测试合法消息能够正常通过校验。"""

    result = validate_messages(sample_messages)

    assert result == sample_messages

    # 返回新列表，不直接复用原始对象
    assert result is not sample_messages
    assert result[0] is not sample_messages[0]


@pytest.mark.parametrize(
    "invalid_messages",
    [
        None,
        [],
        "invalid",
        {},
        123
    ]
)
def test_validate_messages_invalid_input(invalid_messages):
    """测试消息列表不能为空或使用错误类型。"""

    with pytest.raises(ValueError):
        validate_messages(invalid_messages)


@pytest.mark.parametrize(
    "invalid_role",
    [
        "",
        "unknown",
        "tool",
        None
    ]
)
def test_validate_messages_invalid_role(invalid_role):
    """测试不支持的消息角色。"""

    messages = [
        {
            "role": invalid_role,
            "content": "测试内容"
        }
    ]

    with pytest.raises(ValueError):
        validate_messages(messages)


@pytest.mark.parametrize(
    "invalid_content",
    [
        "",
        "   ",
        None,
        123,
        []
    ]
)
def test_validate_messages_invalid_content(invalid_content):
    """测试消息正文必须是非空字符串。"""

    messages = [
        {
            "role": "user",
            "content": invalid_content
        }
    ]

    with pytest.raises(ValueError):
        validate_messages(messages)


def test_validate_messages_invalid_item():
    """测试消息列表不能包含非字典元素。"""

    with pytest.raises(ValueError):
        validate_messages(["invalid"])


def test_client_default_configuration(mock_sdk):
    """测试默认服务地址和环境变量密钥。"""

    client = LLMClient(
        model_name="test-model"
    )

    config = mock_sdk["init_kwargs"]

    # 检查模型和服务地址
    assert client.model_name == "test-model"
    assert client.base_url == "https://api.openai.com/v1"

    # SDK 应读取环境变量中的测试密钥
    assert config["api_key"] == "test-api-key"

    assert config["timeout"] == 60.0
    assert config["max_retries"] == 1


def test_client_explicit_api_key(mock_sdk):
    """测试显式传入的密钥优先于环境变量。"""

    LLMClient(
        model_name="test-model",
        api_key="custom-key"
    )

    assert mock_sdk["init_kwargs"]["api_key"] == "custom-key"


def test_client_local_service(mock_sdk):
    """测试本地兼容服务可以使用占位密钥。"""

    client = LLMClient(
        model_name="local-model",
        base_url="http://127.0.0.1:11434/v1"
    )

    assert client.base_url == "http://127.0.0.1:11434/v1"

    # 本地服务不要求真实 API Key
    assert mock_sdk["init_kwargs"]["api_key"] == "not-required"


def test_client_custom_remote_service(mock_sdk):
    """测试自定义 HTTPS 模型服务。"""

    client = LLMClient(
        model_name="remote-model",
        api_key="remote-key",
        base_url="https://example.com/v1/"
    )

    # 去掉服务地址末尾多余的斜杠
    assert client.base_url == "https://example.com/v1"

    assert mock_sdk["init_kwargs"]["api_key"] == "remote-key"


@pytest.mark.parametrize(
    "invalid_url",
    [
        "",
        "example.com/v1",
        "ftp://example.com",
        "http://example.com/v1"
    ]
)
def test_client_invalid_base_url(mock_sdk, invalid_url):
    """测试非法地址以及非 HTTPS 远程服务。"""

    with pytest.raises(ValueError):
        LLMClient(
            model_name="test-model",
            api_key="test-key",
            base_url=invalid_url
        )


def test_client_missing_api_key(mock_sdk, monkeypatch):
    """测试远程服务缺少密钥时拒绝初始化。"""

    # 删除模拟的环境变量
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(ValueError, match="API Key"):
        LLMClient(
            model_name="test-model"
        )


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        None,
        123
    ]
)
def test_client_invalid_model_name(mock_sdk, invalid_name):
    """测试模型名称不能为空。"""

    with pytest.raises(ValueError):
        LLMClient(
            model_name=invalid_name
        )


@pytest.mark.parametrize(
    "invalid_timeout",
    [
        0,
        -1,
        True,
        float("nan"),
        float("inf")
    ]
)
def test_client_invalid_timeout(mock_sdk, invalid_timeout):
    """测试超时时间必须是有限正数。"""

    with pytest.raises(ValueError):
        LLMClient(
            model_name="test-model",
            timeout=invalid_timeout
        )


@pytest.mark.parametrize(
    "invalid_retries",
    [
        -1,
        True,
        1.5
    ]
)
def test_client_invalid_retries(mock_sdk, invalid_retries):
    """测试重试次数必须是非负整数。"""

    with pytest.raises(ValueError):
        LLMClient(
            model_name="test-model",
            max_retries=invalid_retries
        )


def test_generate_success(mock_sdk, sample_messages):
    """测试正常生成回答并解析返回结果。"""

    client = LLMClient(
        model_name="test-model"
    )

    result = client.generate(sample_messages)

    # 去除回答两端的多余空白
    assert result["answer"] == (
        "进程是资源分配的基本单位。[E1]"
    )

    # 保留模型名称和结束原因
    assert result["model"] == "mock-model"
    assert result["finish_reason"] == "stop"

    # 检查 Token 用量
    assert result["usage"] == {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120
    }


def test_generate_request_parameters(mock_sdk, sample_messages):
    """测试消息和生成参数正确传递给 SDK。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.generate(
        messages=sample_messages,
        temperature=0.3,
        max_tokens=256
    )

    request = mock_sdk["requests"][0]

    assert request["model"] == "test-model"
    assert request["messages"] == sample_messages
    assert request["temperature"] == pytest.approx(0.3)
    assert request["max_tokens"] == 256

    # 确认只发送了一次请求
    assert len(mock_sdk["requests"]) == 1


def test_generate_optional_parameters_omitted(
    mock_sdk,
    sample_messages
):
    """测试未指定可选参数时不会传给模型服务。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.generate(sample_messages)

    request = mock_sdk["requests"][0]

    # 避免给不兼容的模型发送额外参数
    assert "temperature" not in request
    assert "max_tokens" not in request


def test_generate_without_usage(mock_sdk, sample_messages):
    """测试模型没有返回 Token 统计信息。"""

    # 模拟不提供 usage 的兼容服务
    mock_sdk["response"].usage = None

    client = LLMClient(
        model_name="test-model"
    )

    result = client.generate(sample_messages)

    assert result["usage"] is None


def test_generate_empty_choices(mock_sdk, sample_messages):
    """测试模型没有返回候选结果。"""

    mock_sdk["response"].choices = []

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="候选结果"):
        client.generate(sample_messages)


@pytest.mark.parametrize(
    "invalid_answer",
    [
        None,
        "",
        "   "
    ]
)
def test_generate_empty_answer(
    mock_sdk,
    sample_messages,
    invalid_answer
):
    """测试模型未返回有效文本时触发异常。"""

    # 修改模拟响应中的回答正文
    mock_sdk["response"].choices[0].message.content = invalid_answer

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="文本回答"):
        client.generate(sample_messages)


@pytest.mark.parametrize(
    "invalid_temperature",
    [
        -0.1,
        2.1,
        True,
        float("nan"),
        float("inf")
    ]
)
def test_generate_invalid_temperature(
    mock_sdk,
    sample_messages,
    invalid_temperature
):
    """测试非法生成随机性参数。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError):
        client.generate(
            sample_messages,
            temperature=invalid_temperature
        )

    # 参数校验失败时，不应发送 API 请求
    assert mock_sdk["requests"] == []


@pytest.mark.parametrize(
    "invalid_max_tokens",
    [
        0,
        -1,
        1.5,
        True
    ]
)
def test_generate_invalid_max_tokens(
    mock_sdk,
    sample_messages,
    invalid_max_tokens
):
    """测试最大生成 Token 数必须是正整数。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError):
        client.generate(
            sample_messages,
            max_tokens=invalid_max_tokens
        )

    assert mock_sdk["requests"] == []


def test_generate_max_tokens_backward_compatible(
    mock_sdk,
    sample_messages
):
    """测试原有 max_tokens 调用方式保持兼容。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.generate(
        sample_messages,
        max_tokens=256
    )

    request = mock_sdk["requests"][0]

    assert request["max_tokens"] == 256

    # OpenAI 专属参数不应传给 DeepSeek
    assert "max_completion_tokens" not in request
    assert "reasoning_effort" not in request


def test_generate_max_completion_tokens(
    mock_sdk,
    sample_messages
):
    """测试 OpenAI 模型使用的 Token 参数正确传递。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.generate(
        sample_messages,
        max_completion_tokens=512
    )

    request = mock_sdk["requests"][0]

    assert request["max_completion_tokens"] == 512

    # 未设置的参数不应传给模型服务
    assert "max_tokens" not in request
    assert "reasoning_effort" not in request


def test_generate_reasoning_effort(
    mock_sdk,
    sample_messages
):
    """测试推理强度参数正确传递。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.generate(
        sample_messages,
        max_completion_tokens=512,
        reasoning_effort="medium"
    )

    request = mock_sdk["requests"][0]

    assert request["max_completion_tokens"] == 512
    assert request["reasoning_effort"] == "medium"


def test_generate_token_params_conflict(
    mock_sdk,
    sample_messages
):
    """测试两种 Token 上限不能同时设置。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError, match="不能同时设置"):
        client.generate(
            sample_messages,
            max_tokens=256,
            max_completion_tokens=512
        )

    # 参数校验失败时，不应发送 API 请求
    assert mock_sdk["requests"] == []


@pytest.mark.parametrize(
    "invalid_max_completion_tokens",
    [
        0,
        -1,
        1.5,
        True
    ]
)
def test_generate_invalid_max_completion_tokens(
    mock_sdk,
    sample_messages,
    invalid_max_completion_tokens
):
    """测试最大生成 Token 数必须是正整数。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError):
        client.generate(
            sample_messages,
            max_completion_tokens=invalid_max_completion_tokens
        )

    assert mock_sdk["requests"] == []


@pytest.mark.parametrize(
    "invalid_reasoning_effort",
    [
        "",
        "   ",
        123,
        True
    ]
)
def test_generate_invalid_reasoning_effort(
    mock_sdk,
    sample_messages,
    invalid_reasoning_effort
):
    """测试推理强度必须是非空字符串。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError):
        client.generate(
            sample_messages,
            reasoning_effort=invalid_reasoning_effort
        )

    assert mock_sdk["requests"] == []


def test_generate_invalid_messages(mock_sdk):
    """测试非法消息在网络请求之前被拒绝。"""

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(ValueError):
        client.generate([
            {
                "role": "user",
                "content": ""
            }
        ])

    assert mock_sdk["requests"] == []


def test_generate_timeout_error(
    mock_sdk,
    sample_messages,
    monkeypatch
):
    """测试请求超时被转换为统一异常。"""

    class FakeTimeoutError(Exception):
        """模拟 SDK 超时异常。"""

    # 替换 SDK 异常类型
    monkeypatch.setattr(
        llm_client,
        "APITimeoutError",
        FakeTimeoutError
    )

    mock_sdk["error"] = FakeTimeoutError()

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="请求超时"):
        client.generate(sample_messages)


def test_generate_connection_error(
    mock_sdk,
    sample_messages,
    monkeypatch
):
    """测试连接失败被转换为统一异常。"""

    class FakeConnectionError(Exception):
        """模拟 SDK 连接异常。"""

    monkeypatch.setattr(
        llm_client,
        "APIConnectionError",
        FakeConnectionError
    )

    mock_sdk["error"] = FakeConnectionError()

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="连接失败"):
        client.generate(sample_messages)


def test_generate_status_error(
    mock_sdk,
    sample_messages,
    monkeypatch
):
    """测试 HTTP 错误能够保留状态码。"""

    class FakeStatusError(Exception):
        """模拟具有状态码的 SDK 异常。"""

        def __init__(self, status_code):
            self.status_code = status_code

    monkeypatch.setattr(
        llm_client,
        "APIStatusError",
        FakeStatusError
    )

    # 模拟请求频率限制
    mock_sdk["error"] = FakeStatusError(429)

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="429"):
        client.generate(sample_messages)


def test_generate_api_error(
    mock_sdk,
    sample_messages,
    monkeypatch
):
    """测试其他 API 异常能够被统一处理。"""

    class FakeAPIError(Exception):
        """模拟普通 SDK API 异常。"""

    monkeypatch.setattr(
        llm_client,
        "APIError",
        FakeAPIError
    )

    mock_sdk["error"] = FakeAPIError()

    client = LLMClient(
        model_name="test-model"
    )

    with pytest.raises(RuntimeError, match="LLM 请求失败"):
        client.generate(sample_messages)


def test_client_close(mock_sdk):
    """测试关闭客户端能够释放连接。"""

    client = LLMClient(
        model_name="test-model"
    )

    client.close()

    assert mock_sdk["closed"] is True
