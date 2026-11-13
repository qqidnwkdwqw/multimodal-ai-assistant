# 回答相关性评估测试：验证评分、参数传递和异常处理

import json

import pytest

from src.rag.answer_relevance_evaluator import (
    evaluate_answer_relevance
)


class FakeLLMClient:
    """模拟评估模型，不发送真实 API 请求。"""

    def __init__(self, response=None):
        self.response = response
        self.calls = []
        self.error = None

    def generate(
        self,
        messages,
        temperature=None,
        max_tokens=None,
        max_completion_tokens=None,
        reasoning_effort=None
    ):
        """记录调用参数并返回模拟结果。"""

        self.calls.append({
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "max_completion_tokens": max_completion_tokens,
            "reasoning_effort": reasoning_effort
        })

        if self.error is not None:
            raise self.error

        return {
            "answer": self.response,
            "model": "mock-gpt",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 80,
                "total_tokens": 180
            }
        }


def make_response(
    score=4,
    reason="回答完整解决了用户问题。",
    covered_aspects=None,
    missing_aspects=None,
    off_topic_content=None
):
    """构造模拟 GPT 评估结果。"""

    return json.dumps({
        "score": score,
        "reason": reason,
        "covered_aspects": (
            covered_aspects
            if covered_aspects is not None
            else ["进程定义", "线程定义", "主要区别"]
        ),
        "missing_aspects": (
            missing_aspects
            if missing_aspects is not None
            else []
        ),
        "off_topic_content": (
            off_topic_content
            if off_topic_content is not None
            else []
        )
    }, ensure_ascii=False)


def test_evaluate_answer_relevance_success():
    """测试完整回答获得最高相关性评分。"""

    client = FakeLLMClient(
        response=make_response(score=4)
    )

    result = evaluate_answer_relevance(
        query="进程和线程有什么区别？",
        answer="进程是资源分配单位，线程是调度单位。",
        llm_client=client
    )

    assert result["status"] == "evaluated"
    assert result["raw_score"] == 4
    assert result["answer_relevance_score"] == 1.0
    assert result["model"] == "mock-gpt"
    assert result["usage"]["total_tokens"] == 180


def test_partial_relevance_score():
    """测试部分回答对应的归一化评分。"""

    client = FakeLLMClient(
        response=make_response(
            score=2,
            missing_aspects=["没有比较通信方式"]
        )
    )

    result = evaluate_answer_relevance(
        query="比较进程和线程的资源占用及通信方式。",
        answer="进程拥有独立资源，线程共享资源。",
        llm_client=client
    )

    assert result["raw_score"] == 2
    assert result["answer_relevance_score"] == 0.5
    assert result["missing_aspects"] == ["没有比较通信方式"]


def test_evaluation_parameters_passed():
    """测试模型调用参数正确传递。"""

    client = FakeLLMClient(
        response=make_response()
    )

    evaluate_answer_relevance(
        query="什么是进程？",
        answer="进程是程序的一次执行过程。",
        llm_client=client,
        temperature=None,
        max_completion_tokens=800,
        reasoning_effort="medium"
    )

    call = client.calls[0]

    assert call["temperature"] is None
    assert call["max_completion_tokens"] == 800
    assert call["reasoning_effort"] == "medium"


def test_default_token_limit():
    """测试未指定 Token 上限时使用默认值。"""

    client = FakeLLMClient(
        response=make_response()
    )

    evaluate_answer_relevance(
        query="什么是进程？",
        answer="进程是程序的一次执行过程。",
        llm_client=client
    )

    call = client.calls[0]

    assert call["max_completion_tokens"] == 1200
    assert call["max_tokens"] is None


def test_max_tokens_backward_compatible():
    """测试旧版 max_tokens 参数仍然可用。"""

    client = FakeLLMClient(
        response=make_response()
    )

    evaluate_answer_relevance(
        query="什么是进程？",
        answer="进程是程序的一次执行过程。",
        llm_client=client,
        max_tokens=1000
    )

    call = client.calls[0]

    assert call["max_tokens"] == 1000
    assert call["max_completion_tokens"] is None


def test_token_parameters_conflict():
    """测试两种 Token 上限不能同时设置。"""

    client = FakeLLMClient(
        response=make_response()
    )

    with pytest.raises(ValueError, match="不能同时设置"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client,
            max_tokens=1000,
            max_completion_tokens=1000
        )

    assert client.calls == []


@pytest.mark.parametrize(
    "invalid_limit",
    [0, -1, True, 1.5, "100"]
)
def test_invalid_token_limit(invalid_limit):
    """测试无效 Token 上限被拒绝。"""

    client = FakeLLMClient(
        response=make_response()
    )

    with pytest.raises(ValueError, match="正整数"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client,
            max_completion_tokens=invalid_limit
        )

    assert client.calls == []


def test_empty_query():
    """测试不允许空问题。"""

    client = FakeLLMClient(
        response=make_response()
    )

    with pytest.raises(ValueError, match="query"):
        evaluate_answer_relevance(
            query=" ",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )


def test_empty_answer():
    """测试不允许空回答。"""

    client = FakeLLMClient(
        response=make_response()
    )

    with pytest.raises(ValueError, match="answer"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer=" ",
            llm_client=client
        )


def test_invalid_client():
    """测试模型客户端必须提供 generate 方法。"""

    with pytest.raises(ValueError, match="generate"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=object()
        )


def test_invalid_json_response():
    """测试模型返回无效 JSON 时抛出异常。"""

    client = FakeLLMClient(
        response="这不是合法 JSON。"
    )

    with pytest.raises(RuntimeError, match="JSON"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )


def test_markdown_json_response():
    """测试兼容 GPT 返回 Markdown JSON 代码块。"""

    response = (
        "```json\n"
        + make_response(score=3)
        + "\n```"
    )

    client = FakeLLMClient(response=response)

    result = evaluate_answer_relevance(
        query="什么是进程？",
        answer="进程是程序的一次执行过程。",
        llm_client=client
    )

    assert result["raw_score"] == 3
    assert result["answer_relevance_score"] == 0.75


@pytest.mark.parametrize(
    "invalid_score",
    [True, -1, 5, 1.5, "4"]
)
def test_invalid_score(invalid_score):
    """测试不合法评分被拒绝。"""

    client = FakeLLMClient(
        response=make_response(score=invalid_score)
    )

    # 匹配实际评估模块抛出的异常信息
    with pytest.raises(RuntimeError, match="评估分数"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )


def test_invalid_analysis_fields():
    """测试分析字段结构不正确时抛出异常。"""

    data = json.loads(make_response())
    data["covered_aspects"] = "不是列表"

    client = FakeLLMClient(
        response=json.dumps(data, ensure_ascii=False)
    )

    with pytest.raises(RuntimeError, match="covered_aspects"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )


def test_invalid_analysis_item():
    """测试分析列表中不能包含非字符串元素。"""

    data = json.loads(make_response())
    data["missing_aspects"] = [123]

    client = FakeLLMClient(
        response=json.dumps(data, ensure_ascii=False)
    )

    with pytest.raises(RuntimeError, match="元素必须是字符串"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )


def test_api_error_propagated():
    """测试模型调用异常正常向上抛出。"""

    client = FakeLLMClient()
    client.error = RuntimeError("模拟 API 错误")

    with pytest.raises(RuntimeError, match="模拟 API 错误"):
        evaluate_answer_relevance(
            query="什么是进程？",
            answer="进程是程序的一次执行过程。",
            llm_client=client
        )