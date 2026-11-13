
# RAG 主流程测试：验证检索、证据组织、Prompt 构建、回答生成

import copy

import pytest

from src.rag.rag_pipeline import RAGPipeline
from src.rag.prompt_builder import NO_EVIDENCE_RESPONSE


class FakeRetriever:
    """模拟统一检索器，避免加载真实模型和索引。"""

    def __init__(self, results=None):
        # 保存模拟检索结果
        self.results = results if results is not None else []

        # 记录每次检索的参数
        self.calls = []

        # 可指定检索异常
        self.error = None

    def search(self, **kwargs):
        """返回模拟结果，并记录检索参数。"""

        self.calls.append(kwargs)

        # 模拟检索失败
        if self.error is not None:
            raise self.error

        # 返回副本，避免修改测试数据
        return copy.deepcopy(self.results)


class FakeLLMClient:
    """模拟 LLM 客户端，不发送 API 请求。"""

    def __init__(self):
        # 保存每次模型调用的参数
        self.calls = []

        # 默认返回带证据引用的回答
        self.response = {
            "answer": "进程负责资源分配。[E1]",
            "model": "mock-model",
            "finish_reason": "stop",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 20,
                "total_tokens": 120
            }
        }

        self.error = None

    def generate(
        self,
        messages,
        temperature=None,
        max_tokens=None
    ):
        """记录模型输入，并返回模拟回答。"""

        self.calls.append({
            "messages": copy.deepcopy(messages),
            "temperature": temperature,
            "max_tokens": max_tokens
        })

        # 模拟模型调用失败
        if self.error is not None:
            raise self.error

        return copy.deepcopy(self.response)


@pytest.fixture
def sample_results():
    """提供两条带来源信息的模拟检索结果。"""

    return [
        {
            "rank": 1,
            "chunk_id": "document_a:p2:c1",
            "document_filename": "document_a.pdf",
            "page_number": 2,
            "text": "进程是资源分配的基本单位。",
            "score": 8.5,
            "retrieval_method": "bm25"
        },
        {
            "rank": 2,
            "chunk_id": "document_b:p3:c1",
            "document_filename": "document_b.pdf",
            "page_number": 3,
            "text": "线程是处理机调度的基本单位。",
            "score": 6.2,
            "retrieval_method": "bm25"
        }
    ]


@pytest.fixture
def pipeline_components(sample_results):
    """创建模拟检索器、模拟 LLM 和 RAG 主流程。"""

    retriever = FakeRetriever(sample_results)
    llm_client = FakeLLMClient()

    pipeline = RAGPipeline(
        retriever=retriever,
        llm_client=llm_client
    )

    return pipeline, retriever, llm_client


def test_pipeline_initialization(sample_results):
    """测试检索器和 LLM 客户端正确保存。"""

    retriever = FakeRetriever(sample_results)
    llm_client = FakeLLMClient()

    pipeline = RAGPipeline(retriever, llm_client)

    assert pipeline.retriever is retriever
    assert pipeline.llm_client is llm_client


def test_pipeline_without_llm(sample_results):
    """测试不配置 LLM 时仍可执行准备流程。"""

    pipeline = RAGPipeline(
        retriever=FakeRetriever(sample_results)
    )

    result = pipeline.prepare(
        query="什么是进程？",
        method="bm25"
    )

    assert result["prompt_result"]["has_evidence"] is True
    assert result["prompt_result"]["evidence_ids"] == ["E1", "E2"]


def test_prepare_basic(pipeline_components):
    """测试检索、证据组织和 Prompt 构建的完整流程。"""

    pipeline, retriever, llm_client = pipeline_components

    result = pipeline.prepare(
        query="  进程和线程有什么区别？  ",
        method="bm25",
        top_k=2
    )

    # 问题两端的空白应被删除
    assert result["query"] == "进程和线程有什么区别？"

    # 检索方法和结果应正确保存
    assert result["retrieval_method"] == "bm25"
    assert len(result["retrieval_results"]) == 2

    # Context Builder 生成两条证据
    context = result["context_result"]
    assert len(context["evidences"]) == 2
    assert context["used_chars"] > 0

    # Prompt Builder 保留对应证据编号
    prompt = result["prompt_result"]
    assert prompt["evidence_ids"] == ["E1", "E2"]
    assert prompt["has_evidence"] is True

    # prepare 不应该调用 LLM
    assert llm_client.calls == []

    # 检索只执行一次
    assert len(retriever.calls) == 1


def test_prepare_retrieval_parameters(pipeline_components):
    """测试检索参数被正确传递到统一检索器。"""

    pipeline, retriever, _ = pipeline_components

    pipeline.prepare(
        query="测试问题",
        method="hybrid_rrf",
        top_k=2,
        candidate_k=10,
        rrf_k=50
    )

    call = retriever.calls[0]

    assert call["query"] == "测试问题"
    assert call["method"] == "hybrid_rrf"
    assert call["top_k"] == 2
    assert call["candidate_k"] == 10
    assert call["rrf_k"] == 50


def test_prepare_context_limit(pipeline_components):
    """测试上下文证据数量限制。"""

    pipeline, _, _ = pipeline_components

    result = pipeline.prepare(
        query="什么是线程？",
        method="bm25",
        max_context_chunks=1
    )

    # 虽然检索到两条，但仅采用一条证据
    assert len(result["retrieval_results"]) == 2
    assert len(result["context_result"]["evidences"]) == 1

    assert result["prompt_result"]["evidence_ids"] == ["E1"]


def test_prepare_message_structure(pipeline_components):
    """测试生成的 Prompt 包含问题和来源证据。"""

    pipeline, _, _ = pipeline_components

    result = pipeline.prepare(
        query="进程和线程的区别？",
        method="bm25"
    )

    messages = result["prompt_result"]["messages"]

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"

    content = messages[1]["content"]

    # 问题和两条证据均应存在
    assert "进程和线程的区别？" in content
    assert "[证据 E1]" in content
    assert "[证据 E2]" in content

    # 保留不同文档的来源信息
    assert "document_a.pdf" in content
    assert "document_b.pdf" in content


def test_ask_success(pipeline_components):
    """测试完整 RAG 问答的返回结构。"""

    pipeline, retriever, llm_client = pipeline_components

    result = pipeline.ask(
        query="什么是进程？",
        method="bm25",
        top_k=2
    )

    # 模型成功生成回答
    assert result["status"] == "generated"
    assert result["answer"] == "进程负责资源分配。[E1]"
    assert result["model"] == "mock-model"

    # 模型只调用一次
    assert len(llm_client.calls) == 1
    assert len(retriever.calls) == 1

    # 保留原始检索结果和证据
    assert len(result["retrieval_results"]) == 2
    assert len(result["evidences"]) == 2

    assert result["available_evidence_ids"] == ["E1", "E2"]

    # 回答校验测试
    assert result["citation_check"]["status"] == "valid"
    assert result["citation_check"]["all_citations_valid"] is True
    assert result["citation_check"]["valid_ids"] == ["E1"]
    assert result["citation_check"]["invalid_ids"] == []


def test_ask_generation_parameters(pipeline_components):
    """测试生成参数正确传递给 LLM。"""

    pipeline, _, llm_client = pipeline_components

    pipeline.ask(
        query="什么是线程？",
        method="bm25",
        temperature=0.2,
        max_tokens=256
    )

    call = llm_client.calls[0]

    assert call["temperature"] == pytest.approx(0.2)
    assert call["max_tokens"] == 256

    # 模型实际收到 system 和 user 两条消息
    assert [item["role"] for item in call["messages"]] == [
        "system",
        "user"
    ]


def test_ask_usage_metadata(pipeline_components):
    """测试回答保留模型用量和结束原因。"""

    pipeline, _, _ = pipeline_components

    result = pipeline.ask(
        query="什么是进程？",
        method="bm25"
    )

    assert result["finish_reason"] == "stop"

    assert result["usage"] == {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120
    }


def test_ask_no_evidence():
    """测试没有检索结果时直接返回预设回答。"""

    # 检索器返回空列表
    retriever = FakeRetriever([])
    llm_client = FakeLLMClient()

    pipeline = RAGPipeline(retriever, llm_client)

    result = pipeline.ask(
        query="文档中不存在的问题",
        method="bm25"
    )

    assert result["status"] == "no_evidence"
    assert result["answer"] == NO_EVIDENCE_RESPONSE

    assert result["evidences"] == []
    assert result["available_evidence_ids"] == []

    # 没有证据时不得调用模型
    assert llm_client.calls == []


def test_ask_no_usable_context(pipeline_components):
    """测试上下文空间不足时跳过 LLM。"""

    pipeline, retriever, llm_client = pipeline_components

    result = pipeline.ask(
        query="什么是进程？",
        method="bm25",
        max_context_chars=1
    )

    # 检索有结果，但空间不足以容纳证据
    assert len(retriever.calls) == 1
    assert result["status"] == "no_usable_context"

    assert result["answer"] == NO_EVIDENCE_RESPONSE
    assert result["evidences"] == []
    assert result["context_truncated"] is True

    # 避免发送没有实际证据的 Prompt
    assert llm_client.calls == []


def test_ask_without_llm(sample_results):
    """测试有证据但未配置 LLM 时触发异常。"""

    pipeline = RAGPipeline(
        retriever=FakeRetriever(sample_results)
    )

    with pytest.raises(RuntimeError, match="LLM"):
        pipeline.ask(
            query="什么是进程？",
            method="bm25"
        )


@pytest.mark.parametrize(
    "invalid_answer",
    ["", "   ", None]
)
def test_ask_invalid_answer(
    pipeline_components,
    invalid_answer
):
    """测试模型返回空回答时触发异常。"""

    pipeline, _, llm_client = pipeline_components

    # 修改模拟模型的回答
    llm_client.response["answer"] = invalid_answer

    with pytest.raises(RuntimeError, match="有效回答"):
        pipeline.ask(
            query="什么是线程？",
            method="bm25"
        )


def test_ask_invalid_generation_result(pipeline_components):
    """测试 LLM 返回错误数据结构。"""

    pipeline, _, llm_client = pipeline_components

    # 整个返回结果不是字典
    llm_client.response = None

    with pytest.raises(RuntimeError, match="数据格式"):
        pipeline.ask(
            query="什么是进程？",
            method="bm25"
        )


def test_ask_llm_failure(pipeline_components):
    """测试模型调用异常会向上层传递。"""

    pipeline, _, llm_client = pipeline_components

    llm_client.error = RuntimeError("模拟 API 调用失败")

    with pytest.raises(RuntimeError, match="模拟 API 调用失败"):
        pipeline.ask(
            query="什么是进程？",
            method="bm25"
        )


def test_prepare_retriever_failure(pipeline_components):
    """测试检索器异常不会被错误地忽略。"""

    pipeline, retriever, llm_client = pipeline_components

    retriever.error = ValueError("模拟检索失败")

    with pytest.raises(ValueError, match="模拟检索失败"):
        pipeline.prepare(
            query="什么是进程？",
            method="bm25"
        )

    # 检索失败后不应调用 LLM
    assert llm_client.calls == []


@pytest.mark.parametrize(
    "invalid_query",
    ["", "   ", None, 123, []]
)
def test_prepare_invalid_query(pipeline_components, invalid_query):
    """测试非法问题在检索前被拒绝。"""

    pipeline, retriever, _ = pipeline_components

    with pytest.raises(ValueError):
        pipeline.prepare(
            query=invalid_query,
            method="bm25"
        )

    assert retriever.calls == []


@pytest.mark.parametrize(
    "invalid_retriever",
    [None, object(), "invalid"]
)
def test_invalid_retriever(invalid_retriever):
    """测试初始化时必须提供有效检索器。"""

    with pytest.raises(ValueError):
        RAGPipeline(
            retriever=invalid_retriever
        )


def test_invalid_llm_client(sample_results):
    """测试 LLM 客户端必须具有 generate 方法。"""

    with pytest.raises(ValueError):
        RAGPipeline(
            retriever=FakeRetriever(sample_results),
            llm_client=object()
        )


def test_prepare_does_not_modify_results(sample_results):
    """测试主流程不会修改原始检索数据。"""

    original = copy.deepcopy(sample_results)

    pipeline = RAGPipeline(
        retriever=FakeRetriever(sample_results)
    )

    pipeline.prepare(
        query="什么是进程？",
        method="bm25"
    )

    assert sample_results == original


def test_ask_invalid_citation(pipeline_components):
    """测试模型引用不存在的证据编号。"""

    pipeline, _, llm_client = pipeline_components

    llm_client.response["answer"] = "进程负责资源分配。[E99]"

    result = pipeline.ask(
        query="什么是进程？",
        method="bm25"
    )

    assert result["status"] == "generated"
    assert result["citation_check"]["status"] == "invalid"
    assert result["citation_check"]["invalid_ids"] == ["E99"]


def test_ask_missing_citation(pipeline_components):
    """测试模型回答没有包含证据引用。"""

    pipeline, _, llm_client = pipeline_components

    llm_client.response["answer"] = "进程是资源分配的基本单位。"

    result = pipeline.ask(
        query="什么是进程？",
        method="bm25"
    )

    assert result["status"] == "generated"
    assert result["citation_check"]["status"] == "missing"
    assert result["citation_check"]["has_citations"] is False
