
# Prompt Builder 测试：验证证据校验、消息构建和异常处理

import copy

import pytest

from src.rag.context_builder import build_context
from src.rag.prompt_builder import (
    NO_EVIDENCE_RESPONSE,
    SYSTEM_PROMPT,
    validate_context,
    build_prompt
)


@pytest.fixture
def sample_results():
    """提供两条模拟检索结果。"""

    return [
        {
            "rank": 1,
            "chunk_id": "chunk_a",
            "document_filename": "test.pdf",
            "page_number": 1,
            "text": "进程是资源分配的基本单位。",
            "score": 0.9,
            "retrieval_method": "bge"
        },
        {
            "rank": 2,
            "chunk_id": "chunk_b",
            "document_filename": "test.pdf",
            "page_number": 2,
            "text": "线程是处理机调度的基本单位。",
            "score": 0.8,
            "retrieval_method": "bge"
        }
    ]


@pytest.fixture
def sample_context(sample_results):
    """使用真实 Context Builder 构造测试上下文。"""

    # 测试模块间的数据结构是否兼容
    return build_context(
        retrieval_results=sample_results,
        max_chars=2000,
        max_chunks=2
    )


def test_validate_context_success(sample_context):
    """测试正常上下文能够通过校验。"""

    evidence_ids = validate_context(sample_context)

    # 编号按证据列表顺序返回
    assert evidence_ids == ["E1", "E2"]


def test_validate_empty_context():
    """测试没有证据时返回空编号列表。"""

    context_result = {
        "context": "",
        "evidences": [],
        "truncated": False
    }

    assert validate_context(context_result) == []


@pytest.mark.parametrize(
    "invalid_data",
    [None, [], "invalid", 123]
)
def test_validate_invalid_context_type(invalid_data):
    """测试上下文必须使用字典结构。"""

    with pytest.raises(ValueError):
        validate_context(invalid_data)


@pytest.mark.parametrize(
    "field,invalid_value",
    [
        ("context", None),
        ("context", 123),
        ("evidences", None),
        ("evidences", "invalid")
    ]
)
def test_validate_invalid_fields(
    sample_context,
    field,
    invalid_value
):
    """测试上下文必要字段的类型。"""

    data = copy.deepcopy(sample_context)

    # 只修改当前测试的目标字段
    data[field] = invalid_value

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_context_without_evidences(sample_context):
    """测试有上下文正文却没有证据列表。"""

    data = copy.deepcopy(sample_context)

    data["evidences"] = []

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_evidences_without_context(sample_context):
    """测试有证据列表却没有上下文正文。"""

    data = copy.deepcopy(sample_context)

    data["context"] = ""

    with pytest.raises(ValueError):
        validate_context(data)


@pytest.mark.parametrize(
    "invalid_id",
    ["", "E0", "E01", "A1", "1", None]
)
def test_validate_invalid_evidence_id(
    sample_context,
    invalid_id
):
    """测试证据编号必须符合 E1、E2 等格式。"""

    data = copy.deepcopy(sample_context)

    # 修改第一条证据的编号
    data["evidences"][0]["evidence_id"] = invalid_id

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_duplicate_evidence_id(sample_context):
    """测试重复证据编号会触发异常。"""

    data = copy.deepcopy(sample_context)

    # 两条证据使用相同编号
    data["evidences"][1]["evidence_id"] = "E1"

    with pytest.raises(ValueError):
        validate_context(data)


@pytest.mark.parametrize(
    "invalid_text",
    ["", "   ", None, 123]
)
def test_validate_invalid_evidence_text(
    sample_context,
    invalid_text
):
    """测试证据正文不能为空或使用错误类型。"""

    data = copy.deepcopy(sample_context)

    data["evidences"][0]["text"] = invalid_text

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_invalid_evidence_item(sample_context):
    """测试证据列表不能包含非字典元素。"""

    data = copy.deepcopy(sample_context)

    data["evidences"][0] = "invalid"

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_missing_evidence_marker(sample_context):
    """测试上下文缺少指定证据编号。"""

    data = copy.deepcopy(sample_context)

    # 修改上下文中的 E2 标记
    data["context"] = data["context"].replace(
        "[证据 E2]",
        "[证据 E9]"
    )

    with pytest.raises(ValueError):
        validate_context(data)


def test_validate_missing_evidence_text(sample_context):
    """测试证据正文必须存在于上下文中。"""

    data = copy.deepcopy(sample_context)

    # 保留证据编号，但删除第二条正文
    original_text = data["evidences"][1]["text"]

    data["context"] = data["context"].replace(
        original_text,
        "其他文本内容"
    )

    with pytest.raises(ValueError):
        validate_context(data)


def test_build_prompt_message_structure(sample_context):
    """测试 Prompt 生成正确的消息结构。"""

    result = build_prompt(
        query="进程和线程有什么区别？",
        context_result=sample_context
    )

    messages = result["messages"]

    # 当前采用 system + user 两条消息
    assert len(messages) == 2

    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"

    # 系统消息包含统一回答规则
    assert messages[0]["content"] == SYSTEM_PROMPT


def test_build_prompt_query_content(sample_context):
    """测试用户问题正确进入 Prompt。"""

    result = build_prompt(
        query="  什么是线程？  ",
        context_result=sample_context
    )

    user_content = result["messages"][1]["content"]

    # 用户问题两端空白应被清理
    assert "用户问题：\n什么是线程？" in user_content

    assert "  什么是线程？  " not in user_content


def test_build_prompt_evidence_content(sample_context):
    """测试检索证据被完整加入用户消息。"""

    result = build_prompt(
        query="进程和线程有什么区别？",
        context_result=sample_context
    )

    user_content = result["messages"][1]["content"]

    # 检查证据边界标记
    assert "<<<证据开始>>>" in user_content
    assert "<<<证据结束>>>" in user_content

    # 检查两条证据都已加入
    assert "[证据 E1]" in user_content
    assert "[证据 E2]" in user_content

    assert "进程是资源分配的基本单位。" in user_content
    assert "线程是处理机调度的基本单位。" in user_content


def test_build_prompt_evidence_metadata(sample_context):
    """测试返回有效证据编号及状态信息。"""

    result = build_prompt(
        query="什么是进程？",
        context_result=sample_context
    )

    assert result["evidence_ids"] == ["E1", "E2"]
    assert result["has_evidence"] is True
    assert result["context_truncated"] is False


def test_build_prompt_without_evidence():
    """测试无证据时仍能构建有效消息。"""

    context_result = {
        "context": "",
        "evidences": [],
        "truncated": False
    }

    result = build_prompt(
        query="什么是进程？",
        context_result=context_result
    )

    user_content = result["messages"][1]["content"]

    # 没有可供引用的证据编号
    assert result["evidence_ids"] == []
    assert result["has_evidence"] is False

    # 明确提示模型当前没有证据
    assert "没有检索到可用的文档证据" in user_content

    # 系统规则要求证据不足时明确说明
    assert NO_EVIDENCE_RESPONSE in SYSTEM_PROMPT


def test_build_prompt_truncated_context(sample_context):
    """测试证据截断时增加提示。"""

    data = copy.deepcopy(sample_context)

    # 模拟 Context Builder 发生长度截断
    data["truncated"] = True

    result = build_prompt(
        query="什么是线程？",
        context_result=data
    )

    user_content = result["messages"][1]["content"]

    assert result["context_truncated"] is True

    # 提醒模型不要推断缺失内容
    assert "已被截断" in user_content
    assert "请勿推断缺失内容" in user_content


def test_build_prompt_without_truncation(sample_context):
    """测试完整证据不会附加截断提示。"""

    result = build_prompt(
        query="什么是线程？",
        context_result=sample_context
    )

    user_content = result["messages"][1]["content"]

    assert result["context_truncated"] is False
    assert "请勿推断缺失内容" not in user_content


def test_build_prompt_default_truncated(sample_context):
    """测试缺少截断标记时默认视为未截断。"""

    data = copy.deepcopy(sample_context)

    # 移除可选字段
    data.pop("truncated")

    result = build_prompt(
        query="什么是进程？",
        context_result=data
    )

    assert result["context_truncated"] is False


@pytest.mark.parametrize(
    "invalid_value",
    [None, 0, 1, "True", []]
)
def test_build_prompt_invalid_truncated(
    sample_context,
    invalid_value
):
    """测试截断标记必须是布尔值。"""

    data = copy.deepcopy(sample_context)

    data["truncated"] = invalid_value

    with pytest.raises(ValueError):
        build_prompt(
            query="什么是进程？",
            context_result=data
        )


@pytest.mark.parametrize(
    "invalid_query",
    ["", "   ", None, 123, []]
)
def test_build_prompt_invalid_query(
    sample_context,
    invalid_query
):
    """测试无效用户问题会触发异常。"""

    with pytest.raises(ValueError):
        build_prompt(
            query=invalid_query,
            context_result=sample_context
        )


def test_build_prompt_does_not_modify_context(sample_context):
    """测试构建 Prompt 不会修改原始证据。"""

    original = copy.deepcopy(sample_context)

    build_prompt(
        query="进程与线程的区别？",
        context_result=sample_context
    )

    assert sample_context == original


def test_context_builder_integration(sample_results):
    """测试 Context Builder 与 Prompt Builder 的数据衔接。"""

    # 第一步：将检索结果整理为证据上下文
    context_result = build_context(
        retrieval_results=sample_results,
        max_chars=2000,
        max_chunks=2
    )

    # 第二步：使用上下文生成模型输入
    prompt_result = build_prompt(
        query="进程和线程有什么区别？",
        context_result=context_result
    )

    # 两个模块使用相同的证据编号
    context_ids = [
        item["evidence_id"]
        for item in context_result["evidences"]
    ]

    assert prompt_result["evidence_ids"] == context_ids

    # Prompt 包含 Context Builder 生成的内容
    assert context_result["context"] in (
        prompt_result["messages"][1]["content"]
    )
