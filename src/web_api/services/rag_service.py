"""RAG 问答服务：复用 RAGPipeline 与两个评估器，记录阶段事件。"""

import json
import os
from typing import Any

from src.web_api.dependencies import AppResources
from src.web_api.errors import ApiError, not_found
from src.web_api.observability.models import (
    TASK_TYPE_RAG_ASK,
    TASK_TYPE_RAG_EVALUATE,
)
from src.web_api.services.job_manager import JobRunContext
from src.web_api.services.session_store import SessionStore

# RAG 生成模型默认配置（与 experiments 保持一致）
DEFAULT_LLM_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"
GENERATION_KEY_ENV = "DEEPSEEK_API_KEY"

# 评估模型环境变量
EVALUATOR_KEY_ENV = "OPENAI_API_KEY"
EVALUATOR_MODEL_ENV = "OPENAI_EVALUATOR_MODEL"
EVALUATOR_EFFORT_ENV = "OPENAI_EVALUATOR_REASONING_EFFORT"

# RAG 结果产物的固定标识
RAG_RESULT_REF_ID = "rag_result"


def build_generation_client(
    llm_model: str,
    base_url: str | None,
) -> Any:
    """构建 RAG 生成模型客户端；缺少密钥时返回明确错误。"""

    api_key = os.getenv(GENERATION_KEY_ENV)

    if not api_key:
        raise ApiError(
            503,
            "llm_not_configured",
            f"未配置环境变量 {GENERATION_KEY_ENV}，"
            "无法调用生成模型。",
        )

    from src.rag.llm_client import LLMClient

    return LLMClient(
        model_name=llm_model,
        api_key=api_key,
        base_url=base_url or DEFAULT_BASE_URL,
    )


def build_evaluator_client() -> Any | None:
    """构建评估模型客户端；环境不完整时返回 None。"""

    api_key = os.getenv(EVALUATOR_KEY_ENV)
    model_name = os.getenv(EVALUATOR_MODEL_ENV)

    if not api_key or not model_name:
        return None

    from src.rag.llm_client import LLMClient

    return LLMClient(
        model_name=model_name,
        api_key=api_key,
    )


class RagService:
    """RAG 问答、评估与会话关联的业务服务。"""

    def __init__(
        self,
        resources: AppResources,
        sessions: SessionStore,
        store: Any = None,
    ):
        self._resources = resources
        self._sessions = sessions
        self._store = store

    def validate_document_ids(
        self,
        document_ids: list[str] | None,
    ) -> None:
        """预先校验文档范围。"""

        if not document_ids:
            return

        manager = self._resources.get_document_manager()

        missing = [
            document_id
            for document_id in document_ids
            if manager.get_document(document_id) is None
        ]

        if missing:
            raise ApiError(
                400,
                "document_not_found",
                "以下文档不存在：",
                detail={"document_ids": missing},
            )

    def run_rag_ask(
        self,
        ctx: JobRunContext,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """执行完整 RAG 问答任务（在工作线程中运行）。"""

        query = params["query"]

        self.validate_document_ids(params.get("document_ids"))

        # 知识库为空时无需调用模型，直接返回固定提示。
        manager = self._resources.get_document_manager()

        if manager.list_documents(limit=1)["total"] == 0:
            ctx.emit({
                "stage": "retrieval",
                "event_type": "skipped",
                "message": "知识库中没有可供检索的文档。",
                "data": {"reason": "empty_knowledge_base"},
            })

            ctx.emit({
                "stage": "llm_generation",
                "event_type": "skipped",
                "message": "知识库为空，跳过 LLM 生成。",
            })

            from src.rag.prompt_builder import NO_EVIDENCE_RESPONSE

            return {
                "status": "no_evidence",
                "answer_preview": NO_EVIDENCE_RESPONSE,
                "evidence_count": 0,
                "context_used_chars": None,
                "context_truncated": None,
                "citation_check": {
                    "status": "not_applicable",
                    "reason": "no_usable_evidence",
                },
                "model": None,
                "finish_reason": None,
                "faithfulness": None,
                "answer_relevance": None,
            }

        generation_client = build_generation_client(
            params.get("llm_model") or DEFAULT_LLM_MODEL,
            params.get("base_url"),
        )

        from src.rag.rag_pipeline import RAGPipeline

        # 未显式指定时使用统一配置默认值。
        from src.config import DEFAULT_CONFIG

        pipeline = RAGPipeline(
            retriever=self._resources.get_retriever(),
            llm_client=generation_client,
        )

        result = pipeline.ask(
            query=query,
            method=params.get("method", "hybrid_rrf"),
            top_k=params.get("top_k", 5),
            candidate_k=(
                params.get("candidate_k")
                if params.get("candidate_k") is not None
                else DEFAULT_CONFIG.retrieval.candidate_k
            ),
            rrf_k=(
                params.get("rrf_k")
                if params.get("rrf_k") is not None
                else DEFAULT_CONFIG.retrieval.rrf_k
            ),
            max_context_chars=params.get("max_context_chars", 4000),
            max_context_chunks=params.get("max_context_chunks", 5),
            min_overlap=params.get("min_overlap", 30),
            temperature=params.get("temperature"),
            max_tokens=params.get("max_tokens"),
            document_ids=params.get("document_ids"),
            event_callback=ctx.emit,
        )

        evaluate = params.get("evaluate") or {}

        if (
            evaluate.get("faithfulness")
            and result["status"] == "generated"
        ):
            result["faithfulness_evaluation"] = self._run_faithfulness(
                ctx,
                query,
                result,
            )

        if (
            evaluate.get("answer_relevance")
            and result["status"] == "generated"
        ):
            result["answer_relevance_evaluation"] = (
                self._run_answer_relevance(ctx, query, result)
            )

        # 保存完整结果供后续查看与补评估。
        ctx.save_json_artifact(
            ref_id=RAG_RESULT_REF_ID,
            filename="rag_result.json",
            data=result,
            description="RAG 问答完整结果（含检索证据与评估）。",
        )

        # 关联会话：任务完成后追加用户消息与助手消息。
        session_id = params.get("session_id")

        if session_id and self._sessions.get_session(session_id):
            self._sessions.append_message(
                session_id,
                "user",
                query,
            )

            self._sessions.append_message(
                session_id,
                "assistant",
                result.get("answer", ""),
                job_id=ctx.job_id,
            )

        summary = {
            "status": result["status"],
            "answer_preview": (
                result.get("answer", "")[:200]
            ),
            "evidence_count": len(result.get("evidences", [])),
            "context_used_chars": result.get("context_used_chars"),
            "context_truncated": result.get("context_truncated"),
            "citation_check": result.get("citation_check"),
            "model": result.get("model"),
            "finish_reason": result.get("finish_reason"),
            "faithfulness": _evaluation_summary(
                result.get("faithfulness_evaluation")
            ),
            "answer_relevance": _evaluation_summary(
                result.get("answer_relevance_evaluation")
            ),
        }

        return summary

    def _run_faithfulness(
        self,
        ctx: JobRunContext,
        query: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """执行忠实度评估，未配置评估模型时如实记录 skipped。"""

        ctx.emit({
            "stage": "faithfulness_evaluation",
            "event_type": "started",
            "message": "开始忠实度评估。",
        })

        evaluator = build_evaluator_client()

        if evaluator is None:
            ctx.emit({
                "stage": "faithfulness_evaluation",
                "event_type": "skipped",
                "message": "未配置评估模型环境变量，跳过评估。",
                "data": {
                    "required_env": [
                        EVALUATOR_KEY_ENV,
                        EVALUATOR_MODEL_ENV,
                    ]
                },
            })

            return {
                "status": "skipped",
                "reason": "evaluator_not_configured",
            }

        try:
            from src.rag.faithfulness_evaluator import (
                evaluate_faithfulness,
            )

            evaluation = evaluate_faithfulness(
                answer=result["answer"],
                evidences=result["evidences"],
                llm_client=evaluator,
                reasoning_effort=_evaluator_effort(),
            )

        finally:
            evaluator.close()

        ctx.emit({
            "stage": "faithfulness_evaluation",
            "event_type": "completed",
            "message": "忠实度评估完成。",
            "data": _evaluation_summary(evaluation),
        })

        return evaluation

    def _run_answer_relevance(
        self,
        ctx: JobRunContext,
        query: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        """执行回答相关性评估。"""

        ctx.emit({
            "stage": "answer_relevance_evaluation",
            "event_type": "started",
            "message": "开始回答相关性评估。",
        })

        evaluator = build_evaluator_client()

        if evaluator is None:
            ctx.emit({
                "stage": "answer_relevance_evaluation",
                "event_type": "skipped",
                "message": "未配置评估模型环境变量，跳过评估。",
                "data": {
                    "required_env": [
                        EVALUATOR_KEY_ENV,
                        EVALUATOR_MODEL_ENV,
                    ]
                },
            })

            return {
                "status": "skipped",
                "reason": "evaluator_not_configured",
            }

        try:
            from src.rag.answer_relevance_evaluator import (
                evaluate_answer_relevance,
            )

            evaluation = evaluate_answer_relevance(
                query=query,
                answer=result["answer"],
                llm_client=evaluator,
                reasoning_effort=_evaluator_effort(),
            )

        finally:
            evaluator.close()

        ctx.emit({
            "stage": "answer_relevance_evaluation",
            "event_type": "completed",
            "message": "回答相关性评估完成。",
            "data": _evaluation_summary(evaluation),
        })

        return evaluation

    def run_rag_evaluate(
        self,
        ctx: JobRunContext,
        job_id: str,
        kind: str,
    ) -> dict[str, Any]:
        """对已完成的 RAG 任务补做评估。"""

        result = self.load_rag_result(job_id)

        if result is None:
            raise not_found(
                "rag_result_not_found",
                f"任务 {job_id} 没有可评估的 RAG 结果。",
            )

        if result.get("status") != "generated":
            raise ApiError(
                409,
                "not_generated",
                "该任务的回答未成功生成，无法评估。",
            )

        query = result.get("query", "")
        updated: dict[str, Any] = {}

        if kind in ("faithfulness", "both"):
            updated["faithfulness_evaluation"] = self._run_faithfulness(
                ctx,
                query,
                result,
            )

        if kind in ("answer_relevance", "both"):
            updated["answer_relevance_evaluation"] = (
                self._run_answer_relevance(ctx, query, result)
            )

        result.update(updated)

        # 把更新后的结果写回源任务产物目录（补评估更新原结果）。
        if self._store is not None:
            source_dir = (
                self._store.db_path.parent / "jobs" / job_id
            )
            source_dir.mkdir(parents=True, exist_ok=True)

            (source_dir / "rag_result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        # 同时在评估任务自身登记一份副本，便于观测查看。
        ctx.save_json_artifact(
            ref_id=RAG_RESULT_REF_ID,
            filename="rag_result.json",
            data=result,
            description="RAG 问答完整结果（含检索证据与评估）。",
        )

        return {
            "status": "completed",
            "faithfulness": _evaluation_summary(
                updated.get("faithfulness_evaluation")
            ),
            "answer_relevance": _evaluation_summary(
                updated.get("answer_relevance_evaluation")
            ),
        }

    def load_rag_result(self, job_id: str) -> dict[str, Any] | None:
        """读取任务的 RAG 完整结果产物。"""

        import json

        store = self._store

        if store is None:
            return None

        job = store.get_job(job_id)

        if job is None:
            return None

        refs = job.get("artifact_refs") or []

        target = next(
            (
                ref for ref in refs
                if ref.get("ref_id") == RAG_RESULT_REF_ID
            ),
            None,
        )

        if target is None:
            return None

        artifact_dir = (
            store.db_path.parent / "jobs" / job_id
        )
        path = artifact_dir / target["filename"]

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return None

        return data if isinstance(data, dict) else None


def _evaluation_summary(evaluation: dict[str, Any] | None) -> Any:
    """提取评估结果摘要，避免把完整 claims 放进任务摘要。"""

    if not isinstance(evaluation, dict):
        return None

    return {
        "status": evaluation.get("status"),
        "faithfulness_score": evaluation.get("faithfulness_score"),
        "answer_relevance_score": evaluation.get(
            "answer_relevance_score"
        ),
        "raw_score": evaluation.get("raw_score"),
        "claim_count": evaluation.get("claim_count"),
        "reason": evaluation.get("reason"),
    }


def _evaluator_effort() -> str | None:
    """读取评估模型推理强度配置。"""

    return os.getenv(EVALUATOR_EFFORT_ENV) or None
