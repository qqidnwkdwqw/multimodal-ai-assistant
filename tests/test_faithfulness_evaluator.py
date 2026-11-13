
# RAG 忠实度评估测试：验证事实陈述提取和证据支持判断

import json

import pytest

from src.rag.faithfulness_evaluator import (
    evaluate_faithfulness
)


class FakeLLMClient:
    """模拟评估模型，不发送真实 API 请求。"""

    def __init__(self, response=None):
        # 保存模拟模型返回结果
        self.response = response

        # 记录模型调用参数
        self.calls = []

        # 用于模拟 API 异常
        self.error = None

    def generate(
        self,
        messages,
        temperature=None,
        max_tokens=None,
        max_completion_tokens=None,
        reasoning_effort=None
    ):
        """记录输入消息并返回模拟评估结果。"""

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
            "model": "mock-evaluator",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 200,
                "completion_tokens": 100,
                "total_tokens": 300
            }
        }


@pytest.fixture
def sample_evidences():
    """提供两条模拟文档证据。"""

    return [
        {
            "evidence_id": "E1",
            "document_filename": "document_a.pdf",
            "page_number": 2,
            "text": "进程是资源分配的基本单位。"
        },
        {
            "evidence_id": "E2",
            "document_filename": "document_a.pdf",
            "page_number": 3,
            "text": "线程是处理机调度的基本单位。"
        }
    ]


@pytest.fixture
def valid_response():
    """提供一条支持和一条不支持的模拟评估结果。"""

    return json.dumps({
        "claims": [
            {
                "claim": "进程是资源分配的基本单位。",
                "supported": True,
                "evidence_ids": ["E1"],
                "reason": "证据 E1 明确说明了这一点。"
            },
            {
                "claim": "线程是资源分配的基本单位。",
                "supported": False,
                "evidence_ids": [],
                "reason": "现有证据没有支持这一陈述。"
            }
        ]
    }, ensure_ascii=False)


@pytest.fixture
def evaluator_setup(sample_evidences, valid_response):
    """创建模拟模型和评估输入。"""

    client = FakeLLMClient(valid_response)

    return client, sample_evidences


def test_evaluate_faithfulness_basic(
    evaluator_setup
):
    """测试正常情况下的忠实度计算。"""

    client, evidences = evaluator_setup

    result = evaluate_faithfulness(
        answer="进程是资源分配单位。线程是资源分配单位。",
        evidences=evidences,
        llm_client=client
    )

    assert result["status"] == "evaluated"

    assert result["claim_count"] == 2
    assert result["supported_claim_count"] == 1
    assert result["unsupported_claim_count"] == 1

    assert result["faithfulness_score"] == 0.5


def test_all_claims_supported(
    sample_evidences
):
    """测试所有事实陈述均得到证据支持。"""

    response = json.dumps({
        "claims": [
            {
                "claim": "进程是资源分配的基本单位。",
                "supported": True,
                "evidence_ids": ["E1"],
                "reason": "证据明确支持。"
            },
            {
                "claim": "线程是处理机调度的基本单位。",
                "supported": True,
                "evidence_ids": ["E2"],
                "reason": "证据明确支持。"
            }
        ]
    }, ensure_ascii=False)

    client = FakeLLMClient(response)

    result = evaluate_faithfulness(
        answer="测试回答",
        evidences=sample_evidences,
        llm_client=client
    )

    assert result["faithfulness_score"] == 1.0
    assert result["supported_claim_count"] == 2
    assert result["unsupported_claim_count"] == 0


def test_no_claims(sample_evidences):
    """测试评估模型未提取到事实陈述。"""

    response = json.dumps({
        "claims": []
    })

    client = FakeLLMClient(response)

    result = evaluate_faithfulness(
        answer="好的，谢谢。",
        evidences=sample_evidences,
        llm_client=client
    )

    assert result["status"] == "no_claims"
    assert result["faithfulness_score"] is None
    assert result["claim_count"] == 0


def test_all_claims_unsupported(sample_evidences):
    """测试所有事实陈述均缺乏证据支持。"""

    response = json.dumps({
        "claims": [
            {
                "claim": "进程一定比线程运行更快。",
                "supported": False,
                "evidence_ids": [],
                "reason": "证据没有说明这一点。"
            }
        ]
    }, ensure_ascii=False)

    client = FakeLLMClient(response)

    result = evaluate_faithfulness(
        answer="进程一定比线程运行更快。",
        evidences=sample_evidences,
        llm_client=client
    )

    assert result["faithfulness_score"] == 0.0
    assert result["unsupported_claim_count"] == 1


def test_no_evidence():
    """测试没有证据时不调用评估模型。"""

    client = FakeLLMClient()

    result = evaluate_faithfulness(
        answer="进程是资源分配单位。",
        evidences=[],
        llm_client=client
    )

    assert result["status"] == "no_evidence"
    assert result["faithfulness_score"] is None
    assert client.calls == []


def test_markdown_json_response(sample_evidences):
    """测试模型使用 Markdown 代码块返回 JSON。"""

    response = """```json
{
    "claims": [
        {
            "claim": "进程是资源分配的基本单位。",
            "supported": true,
            "evidence_ids": ["E1"],
            "reason": "证据明确支持。"
        }
    ]
}
```"""

    client = FakeLLMClient(response)

    result = evaluate_faithfulness(
        answer="进程是资源分配的基本单位。",
        evidences=sample_evidences,
        llm_client=client
    )

    assert result["faithfulness_score"] == 1.0


def test_invalid_evidence_reference(sample_evidences):
    """测试评估模型返回不存在的证据编号。"""

    response = json.dumps({
        "claims": [
            {
                "claim": "进程是资源分配单位。",
                "supported": True,
                "evidence_ids": ["E99"],
                "reason": "测试无效编号。"
            }
        ]
    })

    client = FakeLLMClient(response)

    with pytest.raises(RuntimeError, match="无效证据编号"):
        evaluate_faithfulness(
            answer="进程是资源分配单位。",
            evidences=sample_evidences,
            llm_client=client
        )


def test_supported_claim_without_evidence(sample_evidences):
    """测试支持的陈述没有提供证据编号。"""

    response = json.dumps({
        "claims": [
            {
                "claim": "进程是资源分配单位。",
                "supported": True,
                "evidence_ids": [],
                "reason": "测试缺少证据。"
            }
        ]
    })

    client = FakeLLMClient(response)

    with pytest.raises(RuntimeError, match="缺少支持证据"):
        evaluate_faithfulness(
            answer="进程是资源分配单位。",
            evidences=sample_evidences,
            llm_client=client
        )


def test_invalid_json(sample_evidences):
    """测试模型返回无法解析的 JSON。"""

    client = FakeLLMClient("这不是合法 JSON")

    with pytest.raises(RuntimeError, match="JSON"):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client
        )


def test_invalid_claim_structure(sample_evidences):
    """测试模型返回不完整的事实陈述结构。"""

    response = json.dumps({
        "claims": [
            {
                "claim": "进程是资源分配单位。"
            }
        ]
    }, ensure_ascii=False)

    client = FakeLLMClient(response)

    with pytest.raises(RuntimeError):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client
        )


def test_duplicate_evidence_ids():
    """测试证据编号重复时拒绝评估。"""

    evidences = [
        {
            "evidence_id": "E1",
            "text": "第一条证据。"
        },
        {
            "evidence_id": "E1",
            "text": "第二条证据。"
        }
    ]

    client = FakeLLMClient()

    with pytest.raises(ValueError, match="重复"):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=evidences,
            llm_client=client
        )


def test_empty_answer(sample_evidences):
    """测试空回答被拒绝。"""

    client = FakeLLMClient()

    with pytest.raises(ValueError):
        evaluate_faithfulness(
            answer="",
            evidences=sample_evidences,
            llm_client=client
        )


def test_invalid_llm_client(sample_evidences):
    """测试未提供有效模型客户端。"""

    with pytest.raises(ValueError):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=object()
        )


def test_llm_failure(sample_evidences):
    """测试评估模型调用异常。"""

    client = FakeLLMClient()
    client.error = RuntimeError("模拟 API 调用失败")

    with pytest.raises(RuntimeError, match="模拟 API 调用失败"):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client
        )


def test_generation_parameters(sample_evidences):
    """测试评估模型参数正确传递。"""

    response = json.dumps({"claims": []})
    client = FakeLLMClient(response)

    evaluate_faithfulness(
        answer="测试回答",
        evidences=sample_evidences,
        llm_client=client,
        temperature=0.0,
        max_tokens=1000
    )

    call = client.calls[0]

    assert call["temperature"] == 0.0
    assert call["max_tokens"] == 1000

    # 检查评估 Prompt 包含回答和证据
    user_content = call["messages"][1]["content"]

    assert "测试回答" in user_content
    assert "进程是资源分配的基本单位" in user_content


def test_invalid_max_tokens(sample_evidences):
    """测试最大 Token 数必须为正整数。"""

    client = FakeLLMClient()

    with pytest.raises(ValueError):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client,
            max_tokens=0
        )


def test_max_completion_tokens_passed(sample_evidences):
    """测试 OpenAI Token 参数正确传递给评估模型。"""

    response = json.dumps({"claims": []})
    client = FakeLLMClient(response)

    evaluate_faithfulness(
        answer="测试回答",
        evidences=sample_evidences,
        llm_client=client,
        max_completion_tokens=3000
    )

    call = client.calls[0]

    assert call["max_tokens"] is None
    assert call["max_completion_tokens"] == 3000


def test_reasoning_effort_passed(sample_evidences):
    """测试推理强度参数正确传递给评估模型。"""

    response = json.dumps({"claims": []})
    client = FakeLLMClient(response)

    evaluate_faithfulness(
        answer="测试回答",
        evidences=sample_evidences,
        llm_client=client,
        reasoning_effort="medium"
    )

    call = client.calls[0]

    assert call["reasoning_effort"] == "medium"


def test_default_token_limit(sample_evidences):
    """测试未指定 Token 上限时使用默认值。"""

    response = json.dumps({"claims": []})
    client = FakeLLMClient(response)

    evaluate_faithfulness(
        answer="测试回答",
        evidences=sample_evidences,
        llm_client=client
    )

    call = client.calls[0]

    assert call["max_tokens"] is None
    assert call["max_completion_tokens"] == 2000


def test_token_params_conflict(sample_evidences):
    """测试两种 Token 上限不能同时设置。"""

    client = FakeLLMClient()

    with pytest.raises(ValueError, match="不能同时设置"):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client,
            max_tokens=1000,
            max_completion_tokens=2000
        )

    # 校验失败时不应调用评估模型
    assert client.calls == []


def test_invalid_max_completion_tokens(sample_evidences):
    """测试 OpenAI Token 上限必须为正整数。"""

    client = FakeLLMClient()

    with pytest.raises(ValueError):
        evaluate_faithfulness(
            answer="测试回答",
            evidences=sample_evidences,
            llm_client=client,
            max_completion_tokens=0
        )
