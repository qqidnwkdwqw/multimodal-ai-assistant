"""测试 run_rag_batch 库化重构：execute_batch_experiment 参数校验（不调用真实 API）。"""

import pytest

from experiments.run_rag_batch import execute_batch_experiment


def build_config(**overrides):
    """构建完整实验配置，测试可覆盖个别字段。"""

    config = {
        "chunks": "data/processed/not_exists_chunks.json",
        "embeddings": "data/processed/not_exists_embeddings.json",
        "evaluation": "data/evaluation/not_exists_eval.json",
        "methods": ["bm25"],
        "top_k": 5,
        "candidate_k": 20,
        "rrf_k": 60,
        "max_context_chars": 4000,
        "max_context_chunks": 3,
        "llm_model": "fake-llm",
        "base_url": "https://api.deepseek.com",
        "api_key_env": "DEEPSEEK_API_KEY",
        "api_key": "fake-key",
        "max_tokens": 4096,
        "evaluator_model": None,
        "evaluator_api_key_env": "OPENAI_API_KEY",
        "evaluator_api_key": None,
        "evaluator_reasoning_effort": None,
        "evaluator_max_completion_tokens": 4096,
        "skip_faithfulness": True,
        "skip_answer_relevance": True,
        "limit": None,
        "output": "outputs/not_exists_report.json",
        "checkpoint": "outputs/not_exists_checkpoint.json",
        "resume": False,
        "retry_errors": False,
        "overwrite_checkpoint": False,
    }

    config.update(overrides)

    return config


def test_invalid_top_k_rejected():
    """top_k 非法时在读取数据之前报错，不产生任何 API 调用。"""

    with pytest.raises(ValueError, match="top_k"):
        execute_batch_experiment(build_config(top_k=0))


def test_retry_requires_resume():
    """--retry-errors 必须与 --resume 一起使用的规则在库入口同样生效。"""

    with pytest.raises(ValueError, match="retry"):
        execute_batch_experiment(
            build_config(retry_errors=True, resume=False)
        )


def test_resume_conflicts_with_overwrite():
    """resume 与 overwrite_checkpoint 互斥。"""

    with pytest.raises(ValueError, match="resume"):
        execute_batch_experiment(
            build_config(resume=True, overwrite_checkpoint=True)
        )


def test_invalid_reasoning_effort_rejected():
    """评估模型推理强度取值校验。"""

    with pytest.raises(ValueError, match="推理强度"):
        execute_batch_experiment(
            build_config(
                skip_faithfulness=False,
                evaluator_reasoning_effort="super_max",
            )
        )


def test_missing_dataset_raises_before_api_calls(tmp_path):
    """校验通过但评估集不存在时，在发起任何 API 请求之前失败。"""

    with pytest.raises(FileNotFoundError):
        execute_batch_experiment(
            build_config(
                evaluation=str(tmp_path / "missing_eval.json"),
            )
        )


def test_output_checkpoint_same_path_rejected(tmp_path):
    """报告路径与断点路径相同时拒绝执行（数据集校验通过之后）。"""

    import json

    dataset_path = tmp_path / "eval_set.json"
    dataset_path.write_text(
        json.dumps(
            {
                "question_count": 1,
                "categories": {},
                "queries": [
                    {
                        "query_id": "Q001",
                        "query": "测试问题",
                        "relevant_chunks": {"c1": 1},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # 实验配置构建会记录输入文件特征，需要文件真实存在。
    chunks_path = tmp_path / "chunks.json"
    chunks_path.write_text(
        json.dumps({"chunks": []}, ensure_ascii=False),
        encoding="utf-8",
    )

    same = str(tmp_path / "same_path.json")

    with pytest.raises(ValueError, match="checkpoint"):
        execute_batch_experiment(
            build_config(
                chunks=str(chunks_path),
                evaluation=str(dataset_path),
                output=same,
                checkpoint=same,
            )
        )
