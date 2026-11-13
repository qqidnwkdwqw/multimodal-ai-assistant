
# 证据引用验证测试：检查引用提取、合法性和异常处理

import pytest

from src.rag.citation_validator import validate_citations


@pytest.fixture
def sample_evidences():
    """提供三条模拟证据。"""

    return [
        {"evidence_id": "E1", "text": "进程是资源分配的基本单位。"},
        {"evidence_id": "E2", "text": "线程是处理机调度的基本单位。"},
        {"evidence_id": "E3", "text": "同一进程内的线程共享地址空间。"}
    ]


def test_valid_citations(sample_evidences):
    """测试所有引用均合法的情况。"""

    answer = "进程是资源分配单位。[E1] 线程是调度单位。[E2]"

    result = validate_citations(answer, sample_evidences)

    assert result["status"] == "valid"
    assert result["has_citations"] is True
    assert result["all_citations_valid"] is True

    assert result["cited_ids"] == ["E1", "E2"]
    assert result["invalid_ids"] == []
    assert result["uncited_evidence_ids"] == ["E3"]


def test_invalid_citation(sample_evidences):
    """测试引用不存在的证据编号。"""

    answer = "进程是资源分配单位。[E1][E5]"

    result = validate_citations(answer, sample_evidences)

    assert result["status"] == "invalid"
    assert result["valid_ids"] == ["E1"]
    assert result["invalid_ids"] == ["E5"]
    assert result["all_citations_valid"] is False


def test_missing_citations(sample_evidences):
    """测试回答没有包含任何引用。"""

    answer = "进程是资源分配的基本单位。"

    result = validate_citations(answer, sample_evidences)

    assert result["status"] == "missing"
    assert result["has_citations"] is False
    assert result["all_citations_valid"] is False
    assert result["cited_ids"] == []


def test_duplicate_citations(sample_evidences):
    """测试重复引用的提取和计数。"""

    answer = "进程是资源分配单位。[E1] 线程是调度单位。[E2] 进程管理资源。[E1]"

    result = validate_citations(answer, sample_evidences)

    # 总次数包含重复引用
    assert result["citation_count"] == 3

    # 引用编号只保留一次
    assert result["cited_ids"] == ["E1", "E2"]


def test_all_evidences_cited(sample_evidences):
    """测试所有证据均被引用的情况。"""

    answer = "进程分配资源。[E1] 线程负责调度。[E2] 线程共享地址空间。[E3]"

    result = validate_citations(answer, sample_evidences)

    assert result["status"] == "valid"
    assert result["uncited_evidence_ids"] == []


def test_multiple_invalid_citations(sample_evidences):
    """测试存在多个无效引用。"""

    answer = "回答内容。[E4][E5][E1]"

    result = validate_citations(answer, sample_evidences)

    assert result["invalid_ids"] == ["E4", "E5"]
    assert result["valid_ids"] == ["E1"]


def test_no_evidences():
    """测试没有可用证据时的引用检查。"""

    result = validate_citations(
        answer="这是一个回答。",
        evidences=[]
    )

    assert result["status"] == "missing"
    assert result["available_evidence_ids"] == []
    assert result["uncited_evidence_ids"] == []


def test_invalid_answer(sample_evidences):
    """测试非法回答输入。"""

    with pytest.raises(ValueError):
        validate_citations("", sample_evidences)

    with pytest.raises(ValueError):
        validate_citations(None, sample_evidences)


def test_invalid_evidences():
    """测试非法证据输入。"""

    with pytest.raises(ValueError):
        validate_citations("回答内容。[E1]", None)

    with pytest.raises(ValueError):
        validate_citations("回答内容。[E1]", ["E1"])

    with pytest.raises(ValueError):
        validate_citations(
            "回答内容。[E1]",
            [{"text": "缺少证据编号"}]
        )


def test_duplicate_evidence_ids():
    """测试证据编号重复时拒绝验证。"""

    evidences = [
        {"evidence_id": "E1"},
        {"evidence_id": "E1"}
    ]

    with pytest.raises(ValueError, match="重复"):
        validate_citations("回答内容。[E1]", evidences)


def test_citation_order(sample_evidences):
    """测试引用编号按照回答中的出现顺序保存。"""

    answer = "线程是调度单位。[E2] 进程负责资源分配。[E1]"

    result = validate_citations(answer, sample_evidences)

    assert result["cited_ids"] == ["E2", "E1"]
    assert result["valid_ids"] == ["E2", "E1"]
