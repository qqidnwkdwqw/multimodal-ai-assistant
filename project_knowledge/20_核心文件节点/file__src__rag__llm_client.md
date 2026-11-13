---
type: file
node_id: file__src__rag__llm_client
source_path: src/rag/llm_client.py
graph_level: 3
tags:
  - file
  - rag
  - llm
  - project-map
  - graph-level-3
---
# llm_client.py

## 文件路径

`src/rag/llm_client.py`

## 所属目录

- [[10_目录节点/dir__src__rag]]

## 主要用途

封装 OpenAI 兼容协议的 LLM 调用，负责消息校验、请求参数处理和异常转换。

## 函数/方法清单

### `validate_messages(messages)`

- **作用**：校验消息列表——至少一条、每条含合法 role（system / developer / user / assistant）与非空纯文本 content；返回深拷贝，不修改原始数据。
- **参数**：
  - `messages`（list[dict]）：消息列表。
- **返回**：list[dict]，仅保留 role 与 content 的校验后消息。

### 类 `LLMClient`

#### `__init__(model_name, api_key=None, base_url=None, timeout=60.0, max_retries=1)`

- **作用**：初始化 OpenAI SDK 客户端。未指定 base_url 时使用官方 API（`https://api.openai.com/v1`），api_key 缺省时从环境变量 `OPENAI_API_KEY` 读取；自定义 base_url 支持本地服务（占位密钥）与远程 HTTPS 服务。
- **参数**：
  - `model_name`（str）：模型 ID。
  - `api_key`（str 或 None）：API 密钥。
  - `base_url`（str 或 None）：服务地址。
  - `timeout`（float）：单次请求超时秒数，默认 60。
  - `max_retries`（int）：SDK 自动重试次数，默认 1。
- **异常**：模型名 / 超时 / 重试次数 / 密钥 / URL 非法时抛 ValueError。

#### `generate(messages, temperature=None, max_tokens=None, max_completion_tokens=None, reasoning_effort=None)`

- **作用**：调用 Chat Completions 生成文本；可选参数仅在显式设置时传给服务（兼容不同模型）；四类 SDK 异常统一转为 RuntimeError。
- **参数**：
  - `messages`（list[dict]）：消息列表（先经 `validate_messages()`）。
  - `temperature`（float 或 None）：生成随机性，0～2。
  - `max_tokens`（int 或 None）：最大生成 Token 数（兼容旧接口，与 max_completion_tokens 互斥）。
  - `max_completion_tokens`（int 或 None）：OpenAI 模型的最大生成 Token 数。
  - `reasoning_effort`（str 或 None）：推理模型推理强度。
- **返回**：dict，含 answer（去空白文本）、model、finish_reason、usage（prompt_tokens / completion_tokens / total_tokens，服务未返回时为 None）。
- **异常**：超时 / 连接失败 / HTTP 错误 / 其他 SDK 异常分别转为带中文说明的 RuntimeError；响应无候选或无文本抛 RuntimeError。

#### `close()`

- **作用**：关闭底层 SDK 客户端，释放网络连接。

## 模块常量

- `DEFAULT_BASE_URL = "https://api.openai.com/v1"`、`DEFAULT_TIMEOUT = 60.0`、`DEFAULT_MAX_RETRIES = 1`、`SUPPORTED_ROLES`。

## 依赖与调用

- 依赖：openai SDK。
- 被 [[20_核心文件节点/file__src__rag__rag_pipeline]]（DeepSeek 生成）、两个实验入口（DeepSeek 生成 + OpenAI 评估共用一个类，不同实例）、两个评估器（经 llm_client 参数注入）使用。
