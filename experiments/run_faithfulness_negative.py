# Faithfulness 负向测试：验证评估模型能否识别无证据支持的陈述

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from src.rag.llm_client import LLMClient
from src.rag.faithfulness_evaluator import (
    evaluate_faithfulness
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 读取RAG 实验报告，获取回答和检索证据，这里使用的是rag_api_report.json
def load_experiment_result():
    """读取上一次 RAG 实验报告，获取回答和检索证据。"""

    report_path = (
        PROJECT_ROOT
        / "outputs"
        / "rag_api_report.json"
    )

    if not report_path.exists():
        raise FileNotFoundError(
            f"实验报告不存在：{report_path}"
        )

    # 读取原始实验结果
    report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    result = report.get("result", {})

    answer = result.get("answer")
    evidences = result.get("evidences")

    if not answer:
        raise ValueError("实验报告中没有有效回答。")

    if not evidences:
        raise ValueError("实验报告中没有检索证据。")

    return answer, evidences


def main():
    """执行负向测试，并保存 GPT 的忠实度评估结果。"""

    # 加载项目环境变量
    load_dotenv(PROJECT_ROOT / ".env")

    api_key = os.environ.get("OPENAI_API_KEY")
    model_name = os.environ.get("OPENAI_EVALUATOR_MODEL")

    reasoning_effort = (
        os.environ.get(
            "OPENAI_EVALUATOR_REASONING_EFFORT"
        )
        or None
    )

    if not api_key:
        raise RuntimeError("未配置 OPENAI_API_KEY。")

    if not model_name:
        raise RuntimeError(
            "未配置 OPENAI_EVALUATOR_MODEL。"
        )

    # 读取原始回答和检索证据
    original_answer, evidences = load_experiment_result()

    # 人为添加一条没有文档依据的陈述
    unsupported_claim = (
        "操作系统规定，每个进程必须恰好包含 8 个线程。"
    )

    modified_answer = (
        original_answer
        + "\n\n"
        + unsupported_claim
    )

    print("========== 负向测试 ==========")
    print("原始证据数量：", len(evidences))
    print("评估模型：", model_name)
    print("新增无依据陈述：", unsupported_claim)

    # 初始化独立 GPT 评估客户端
    evaluator_client = LLMClient(
        model_name=model_name,
        api_key=api_key
    )

    try:
        # 使用原始证据评估修改后的回答
        evaluation = evaluate_faithfulness(
            answer=modified_answer,
            evidences=evidences,
            llm_client=evaluator_client,
            temperature=None,
            max_completion_tokens=4096,
            reasoning_effort=reasoning_effort
        )

    finally:
        evaluator_client.close()

    if evaluation["status"] != "evaluated":
        raise RuntimeError(
            f"评估未成功：{evaluation}"
        )

    # 检查 GPT 是否识别了人为添加的陈述
    related_claims = [
        item
        for item in evaluation["claims"]
        if "8" in item["claim"]
        or "八" in item["claim"]
    ]

    detected = any(
        not item["supported"]
        for item in related_claims
    )

    score = evaluation["faithfulness_score"]

    # 汇总测试结果
    test_result = {
        "target_claim_found": bool(related_claims),
        "target_claim_marked_unsupported": detected,
        "score_below_one": score < 1.0,
        "passed": detected and score < 1.0
    }

    print("\n========== Faithfulness 评估结果 ==========")

    print("Faithfulness Score：", score)
    print("事实陈述总数：", evaluation["claim_count"])
    print("得到支持：", evaluation["supported_claim_count"])
    print("缺乏支持：", evaluation["unsupported_claim_count"])

    print("\n========== 新增陈述判断 ==========")

    if related_claims:
        for item in related_claims:
            print("事实陈述：", item["claim"])
            print("是否支持：", item["supported"])
            print("支持证据：", item["evidence_ids"])
            print("判断理由：", item["reason"])
    else:
        print("未能在评估结果中定位新增陈述。")

    print("\n========== 测试结论 ==========")
    print("识别无依据陈述：", detected)
    print("Faithfulness 是否下降：", score < 1.0)
    print("负向测试：", "通过" if test_result["passed"] else "未通过")

    # 保存独立实验报告
    output_path = (
        PROJECT_ROOT
        / "outputs"
        / "faithfulness_negative_test.json"
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output_report = {
        "experiment_type": "faithfulness_negative_test",
        "evaluator_model": model_name,
        "original_answer": original_answer,
        "modified_answer": modified_answer,
        "injected_claim": unsupported_claim,
        "test_result": test_result,
        "evaluation": evaluation
    }

    output_path.write_text(
        json.dumps(
            output_report,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\n实验报告：", output_path)


if __name__ == "__main__":
    main()