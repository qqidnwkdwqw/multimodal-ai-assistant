
# RAG 实验入口测试：验证独立评估模型配置和实验报告输出

import json
import sys

import pytest

from experiments import run_rag_api


class FakeLLMClient:
    """模拟模型客户端，记录初始化和关闭操作。"""

    instances = []

    # 配置后模拟 GPT 客户端初始化失败
    init_error = None

    def __init__(
        self,
        model_name,
        api_key=None,
        base_url=None
    ):
        # 只让评估客户端失败，保持 DeepSeek 客户端可用
        if (
            FakeLLMClient.init_error is not None
            and model_name == "mock-gpt-model"
        ):
            raise FakeLLMClient.init_error

        self.model_name = model_name
        self.api_key = api_key
        self.base_url = base_url
        self.closed = False

        FakeLLMClient.instances.append(self)

    def close(self):
        self.closed = True


class FailingPipeline:
    """模拟 RAG 主流程初始化失败。"""

    def __init__(self, retriever, llm_client):
        raise RuntimeError("RAG 主流程初始化失败")


class FakePipeline:
    """模拟 RAG 主流程，返回固定问答结果。"""

    def __init__(self, retriever, llm_client):
        self.retriever = retriever
        self.llm_client = llm_client

    def ask(self, **kwargs):
        return {
            "query": "什么是进程？",
            "retrieval_method": "bm25",
            "evidences": [
                {
                    "evidence_id": "E1",
                    "document_filename": "document_a.pdf",
                    "page_number": 2,
                    "chunk_id": "document_a:p2:c1"
                }
            ],
            "answer": "进程负责资源分配。[E1]",
            "status": "generated",
            "citation_check": {
                "status": "valid",
                "cited_evidence_ids": ["E1"]
            },
            "model": "deepseek-flash",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 20,
                "total_tokens": 120
            }
        }


@pytest.fixture
def mocked_runtime(monkeypatch, tmp_path):
    """替换网络、检索和模型依赖，准备模拟运行环境。"""

    FakeLLMClient.instances = []
    FakeLLMClient.init_error = None

    # 模拟两个模型所需的 API Key
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv(
        "OPENAI_EVALUATOR_MODEL",
        "mock-gpt-model"
    )

    # 隔离真实 .env 中的推理强度配置
    # 置空后 load_dotenv 不会覆盖，默认保持 None
    monkeypatch.setenv(
        "OPENAI_EVALUATOR_REASONING_EFFORT",
        ""
    )

    monkeypatch.setattr(
        run_rag_api,
        "LLMClient",
        FakeLLMClient
    )

    monkeypatch.setattr(
        run_rag_api,
        "RAGPipeline",
        FakePipeline
    )

    monkeypatch.setattr(
        run_rag_api,
        "create_retriever",
        lambda args: "fake-retriever"
    )

    # 记录评估调用，并支持配置模拟异常
    evaluation_state = {
        "calls": [],
        "error": None
    }

    answer_relevance_state = {
        "calls": [],
        "error": None
    }

    def fake_evaluate_faithfulness(**kwargs):
        evaluation_state["calls"].append(kwargs)

        if evaluation_state["error"] is not None:
            raise evaluation_state["error"]

        return {
            "status": "evaluated",
            "faithfulness_score": 1.0,
            "claim_count": 1,
            "supported_claim_count": 1,
            "unsupported_claim_count": 0,
            "claims": [],
            "model": "mock-gpt-model",
            "usage": {
                "prompt_tokens": 200,
                "completion_tokens": 100,
                "total_tokens": 300
            }
        }

    monkeypatch.setattr(
        run_rag_api,
        "evaluate_faithfulness",
        fake_evaluate_faithfulness
    )

    def fake_evaluate_answer_relevance(**kwargs):
        """模拟回答相关性评估。"""

        answer_relevance_state["calls"].append(kwargs)

        if answer_relevance_state["error"] is not None:
            raise answer_relevance_state["error"]

        return {
            "status": "evaluated",
            "answer_relevance_score": 1.0,
            "raw_score": 4,
            "max_score": 4,
            "reason": "回答完整解决了用户问题。",
            "covered_aspects": ["进程定义"],
            "missing_aspects": [],
            "off_topic_content": [],
            "model": "mock-gpt-model",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 80,
                "total_tokens": 180
            }
        }

    monkeypatch.setattr(
        run_rag_api,
        "evaluate_answer_relevance",
        fake_evaluate_answer_relevance
    )

    return {
        "evaluation_state": evaluation_state,
        "answer_relevance_state": answer_relevance_state,
        "tmp_path": tmp_path
    }


def run_main(
    monkeypatch,
    output_path,
    extra_args=None
):
    """以指定参数运行实验入口。"""

    argv = [
        "run_rag_api.py",
        "--method", "bm25",
        "--query", "什么是进程？",
        "--output", str(output_path)
    ]

    if extra_args:
        argv[1:1] = extra_args

    monkeypatch.setattr(sys, "argv", argv)

    run_rag_api.main()


def load_report(output_path):
    """读取 main 保存的实验报告。"""

    return json.loads(
        output_path.read_text(encoding="utf-8")
    )


def test_build_parser_evaluator_defaults():
    """测试评估模型命令行参数的默认值。"""

    args = run_rag_api.build_parser().parse_args([])

    assert args.evaluator_model is None
    assert args.evaluator_api_key_env == "OPENAI_API_KEY"
    assert args.evaluator_reasoning_effort is None
    assert args.evaluator_max_completion_tokens == 4096
    assert args.skip_faithfulness is False
    assert args.skip_answer_relevance is False


def test_gpt_evaluation_success(
    mocked_runtime,
    monkeypatch
):
    """测试 GPT 评估正常返回并写入实验报告。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(monkeypatch, output_path)

    report = load_report(output_path)

    # 评估结果加入原始 RAG 结果
    faithfulness = report["result"]["faithfulness_evaluation"]

    assert faithfulness["status"] == "evaluated"
    assert faithfulness["faithfulness_score"] == 1.0

    # 报告包含独立评估模型配置
    info = report["experiment_info"]

    assert info["evaluator_model"] == "mock-gpt-model"
    assert info["faithfulness_enabled"] is True

    # 检查评估调用参数
    call = mocked_runtime["evaluation_state"]["calls"][0]

    assert call["answer"] == "进程负责资源分配。[E1]"
    assert call["temperature"] is None
    assert call["max_completion_tokens"] == 4096
    assert call["reasoning_effort"] is None

    # 两个客户端相互独立
    deepseek_client, evaluator_client = (
        FakeLLMClient.instances
    )

    assert deepseek_client.model_name == "deepseek-flash"
    assert deepseek_client.base_url == "https://api.deepseek.com"

    # GPT 使用 OpenAI 官方 API 地址
    assert evaluator_client.model_name == "mock-gpt-model"
    assert evaluator_client.base_url is None

    # 评估使用的正是独立 GPT 客户端
    assert call["llm_client"] is evaluator_client

    # 回答相关性评估结果写入报告
    relevance = (
        report["result"]["answer_relevance_evaluation"]
    )

    assert relevance["status"] == "evaluated"
    assert relevance["answer_relevance_score"] == 1.0
    assert relevance["raw_score"] == 4

    relevance_call = (
        mocked_runtime["answer_relevance_state"]["calls"][0]
    )

    assert relevance_call["query"] == "什么是进程？"
    assert relevance_call["answer"] == "进程负责资源分配。[E1]"
    assert relevance_call["temperature"] is None
    assert relevance_call["max_completion_tokens"] == 4096
    assert relevance_call["reasoning_effort"] is None

    # 两个评估器共用同一个 GPT 客户端
    assert relevance_call["llm_client"] is evaluator_client


def test_evaluation_error_keeps_rag_answer(
    mocked_runtime,
    monkeypatch
):
    """测试评估失败时不丢失已经生成的 RAG 回答。"""

    mocked_runtime["evaluation_state"]["error"] = RuntimeError(
        "评估模型不可用"
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(monkeypatch, output_path)

    report = load_report(output_path)

    result = report["result"]

    # 保留已经生成的回答和引用检查
    assert result["answer"] == "进程负责资源分配。[E1]"
    assert result["status"] == "generated"
    assert result["citation_check"]["status"] == "valid"

    faithfulness = result["faithfulness_evaluation"]

    assert faithfulness["status"] == "error"
    assert faithfulness["error_type"] == "RuntimeError"
    assert faithfulness["error"] == "评估模型不可用"

    # 忠实度评估失败不影响回答相关性评估
    assert (
        report["result"]["answer_relevance_evaluation"]["status"]
        == "evaluated"
    )

    # 评估失败时两个客户端仍然正常关闭
    assert all(
        client.closed
        for client in FakeLLMClient.instances
    )


def test_skip_faithfulness(mocked_runtime, monkeypatch):
    """测试 --skip-faithfulness 只跳过忠实度评估。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(
        monkeypatch,
        output_path,
        extra_args=["--skip-faithfulness"]
    )

    report = load_report(output_path)

    assert (
        report["result"]["faithfulness_evaluation"]["status"]
        == "skipped"
    )

    assert (
        report["result"]["answer_relevance_evaluation"]["status"]
        == "evaluated"
    )

    info = report["experiment_info"]

    assert info["faithfulness_enabled"] is False
    assert info["answer_relevance_enabled"] is True

    # 回答相关性评估启用，因此评估模型正常解析
    assert info["evaluator_model"] == "mock-gpt-model"

    # 仍创建 GPT 客户端，但不调用忠实度评估
    assert len(FakeLLMClient.instances) == 2

    assert mocked_runtime["evaluation_state"]["calls"] == []

    assert len(
        mocked_runtime["answer_relevance_state"]["calls"]
    ) == 1

    # DeepSeek 客户端正常关闭
    assert FakeLLMClient.instances[0].closed is True


def test_clients_closed(mocked_runtime, monkeypatch):
    """测试运行结束后两个客户端均被关闭。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(monkeypatch, output_path)

    assert len(FakeLLMClient.instances) == 2
    assert all(
        client.closed
        for client in FakeLLMClient.instances
    )


def test_missing_evaluator_model(
    mocked_runtime,
    monkeypatch
):
    """测试未配置评估模型时拒绝运行。"""

    monkeypatch.delenv(
        "OPENAI_EVALUATOR_MODEL",
        raising=False
    )

    # 阻止加载真实 .env，保证测试环境隔离
    monkeypatch.setattr(
        run_rag_api,
        "load_dotenv",
        lambda path: None
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    with pytest.raises(
        RuntimeError,
        match="OPENAI_EVALUATOR_MODEL"
    ):
        run_main(monkeypatch, output_path)


def test_evaluator_init_error_closes_rag_client(
    mocked_runtime,
    monkeypatch
):
    """测试 GPT 客户端初始化失败时 DeepSeek 客户端仍被关闭。"""

    FakeLLMClient.init_error = RuntimeError(
        "GPT 客户端初始化失败"
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    with pytest.raises(
        RuntimeError,
        match="GPT 客户端初始化失败"
    ):
        run_main(monkeypatch, output_path)

    # DeepSeek 客户端已初始化，必须被 finally 关闭
    assert len(FakeLLMClient.instances) == 1
    assert FakeLLMClient.instances[0].closed is True


def test_pipeline_init_error_closes_clients(
    mocked_runtime,
    monkeypatch
):
    """测试 RAG 主流程初始化失败时两个客户端均被关闭。"""

    monkeypatch.setattr(
        run_rag_api,
        "RAGPipeline",
        FailingPipeline
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    with pytest.raises(
        RuntimeError,
        match="RAG 主流程初始化失败"
    ):
        run_main(monkeypatch, output_path)

    # 两个客户端都已初始化，必须被 finally 关闭
    assert len(FakeLLMClient.instances) == 2
    assert all(
        client.closed
        for client in FakeLLMClient.instances
    )


def test_evaluator_reasoning_effort_passed(
    mocked_runtime,
    monkeypatch
):
    """测试受支持的推理强度值正确传递并写入报告。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(
        monkeypatch,
        output_path,
        extra_args=[
            "--evaluator-reasoning-effort", "high"
        ]
    )

    report = load_report(output_path)

    info = report["experiment_info"]

    assert info["evaluator_reasoning_effort"] == "high"

    call = mocked_runtime["evaluation_state"]["calls"][0]

    assert call["reasoning_effort"] == "high"

    # 两个评估器使用相同的推理强度
    relevance_call = (
        mocked_runtime["answer_relevance_state"]["calls"][0]
    )

    assert relevance_call["reasoning_effort"] == "high"


@pytest.mark.parametrize(
    "invalid_effort",
    [
        "minimal",
        "none",
        "lowlow"
    ]
)
def test_invalid_evaluator_reasoning_effort(
    mocked_runtime,
    monkeypatch,
    invalid_effort
):
    """测试不受支持的推理强度值在运行前被拒绝。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    with pytest.raises(ValueError, match="reasoning_effort"):
        run_main(
            monkeypatch,
            output_path,
            extra_args=[
                "--evaluator-reasoning-effort",
                invalid_effort
            ]
        )

    # 校验失败时不应初始化任何客户端
    assert FakeLLMClient.instances == []


def test_skip_answer_relevance(
    mocked_runtime,
    monkeypatch
):
    """测试可以单独跳过回答相关性评估。"""

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(
        monkeypatch,
        output_path,
        extra_args=["--skip-answer-relevance"]
    )

    report = load_report(output_path)

    assert (
        report["result"]["faithfulness_evaluation"]["status"]
        == "evaluated"
    )

    assert (
        report["result"]["answer_relevance_evaluation"]["status"]
        == "skipped"
    )

    info = report["experiment_info"]

    assert info["faithfulness_enabled"] is True
    assert info["answer_relevance_enabled"] is False

    assert len(FakeLLMClient.instances) == 2

    assert (
        mocked_runtime["answer_relevance_state"]["calls"]
        == []
    )


def test_skip_both_evaluators(
    mocked_runtime,
    monkeypatch
):
    """测试同时跳过两个评估器时不初始化 GPT 客户端。"""

    monkeypatch.delenv(
        "OPENAI_API_KEY",
        raising=False
    )

    monkeypatch.delenv(
        "OPENAI_EVALUATOR_MODEL",
        raising=False
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(
        monkeypatch,
        output_path,
        extra_args=[
            "--skip-faithfulness",
            "--skip-answer-relevance"
        ]
    )

    report = load_report(output_path)

    assert (
        report["result"]["faithfulness_evaluation"]["status"]
        == "skipped"
    )

    assert (
        report["result"]["answer_relevance_evaluation"]["status"]
        == "skipped"
    )

    assert len(FakeLLMClient.instances) == 1

    assert mocked_runtime["evaluation_state"]["calls"] == []

    assert (
        mocked_runtime["answer_relevance_state"]["calls"]
        == []
    )


def test_answer_relevance_error_keeps_faithfulness(
    mocked_runtime,
    monkeypatch
):
    """测试相关性评估失败不影响忠实度评估。"""

    mocked_runtime["answer_relevance_state"]["error"] = (
        RuntimeError("相关性评估失败")
    )

    output_path = (
        mocked_runtime["tmp_path"] / "report.json"
    )

    run_main(monkeypatch, output_path)

    report = load_report(output_path)

    result = report["result"]

    assert result["status"] == "generated"

    assert (
        result["faithfulness_evaluation"]["status"]
        == "evaluated"
    )

    relevance = result["answer_relevance_evaluation"]

    assert relevance["status"] == "error"
    assert relevance["error_type"] == "RuntimeError"
    assert relevance["error"] == "相关性评估失败"

    assert all(
        client.closed
        for client in FakeLLMClient.instances
    )
