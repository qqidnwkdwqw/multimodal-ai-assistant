"""实验与评估服务：数据集管理、检索评估、方法对比与 RAG 批量实验。"""

import json
import os
from pathlib import Path
from typing import Any

from src.web_api.config import WebConfig
from src.web_api.dependencies import AppResources
from src.web_api.errors import (
    ApiError,
    bad_request,
    conflict,
    not_found,
)
from src.web_api.observability.models import (
    TASK_TYPE_RAG_BATCH_EVAL,
    TASK_TYPE_RETRIEVAL_COMPARE,
    TASK_TYPE_RETRIEVAL_EVAL,
)
from src.web_api.observability.store import ObservabilityStore
from src.web_api.services.job_manager import JobRunContext

# 数据集文件名允许的字符
_DATASET_NAME_PATTERN = set(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "0123456789_-."
)


def _validate_dataset_structure(data: dict[str, Any]) -> dict[str, Any]:
    """校验数据集 JSON 结构（与 run_evaluation 的校验规则一致）。"""

    if not isinstance(data, dict):
        raise bad_request("invalid_dataset", "数据集顶层必须是字典。")

    queries = data.get("queries")

    if not isinstance(queries, list) or not queries:
        raise bad_request(
            "invalid_dataset",
            "数据集必须包含非空 queries 列表。",
        )

    categories = data.get("categories", {})

    if not isinstance(categories, dict):
        raise bad_request("invalid_dataset", "categories 必须是字典。")

    seen_ids = set()

    for index, item in enumerate(queries):
        if not isinstance(item, dict):
            raise bad_request(
                "invalid_dataset",
                f"第 {index + 1} 道题必须是字典。",
            )

        query_id = item.get("query_id")
        query = item.get("query")

        if not isinstance(query_id, str) or not query_id.strip():
            raise bad_request(
                "invalid_dataset",
                f"第 {index + 1} 道题缺少有效 query_id。",
            )

        if query_id in seen_ids:
            raise bad_request(
                "invalid_dataset",
                f"存在重复 query_id：{query_id}",
            )

        seen_ids.add(query_id)

        if not isinstance(query, str) or not query.strip():
            raise bad_request(
                "invalid_dataset",
                f"问题 {query_id} 缺少有效 query。",
            )

        category = item.get("category")

        if category is not None and category not in categories:
            raise bad_request(
                "invalid_dataset",
                f"问题 {query_id} 的分类无效：{category}",
            )

        # 兼容 relevance_judgments / relevant_chunks 两种标注字段。
        judgments = (
            item.get("relevance_judgments")
            or item.get("relevant_chunks")
        )

        if not isinstance(judgments, dict) or not judgments:
            raise bad_request(
                "invalid_dataset",
                f"问题 {query_id} 缺少相关性标注。",
            )

        for chunk_id, grade in judgments.items():
            if not isinstance(chunk_id, str) or not chunk_id.strip():
                raise bad_request(
                    "invalid_dataset",
                    f"问题 {query_id} 包含无效文本块 ID。",
                )

            if (
                isinstance(grade, bool)
                or not isinstance(grade, int)
                or grade not in (1, 2)
            ):
                raise bad_request(
                    "invalid_dataset",
                    f"问题 {query_id} 的相关性等级"
                    f"必须是整数 1 或 2：{chunk_id}={grade!r}",
                )

    declared = data.get("question_count")

    if declared is not None and declared != len(queries):
        raise bad_request(
            "invalid_dataset",
            f"question_count 声明 {declared}，"
            f"实际 {len(queries)}，不一致。",
        )

    return data


class EvaluationService:
    """数据集管理与实验运行服务。"""

    def __init__(
        self,
        config: WebConfig,
        resources: AppResources,
        store: ObservabilityStore,
    ):
        self._config = config
        self._resources = resources
        self._store = store

    # ---------- 路径安全 ----------

    @property
    def evaluation_dir(self) -> Path:
        """评估集目录（data/evaluation）。"""

        return self._config.project_root / "data" / "evaluation"

    @property
    def processed_dir(self) -> Path:
        """语料数据目录（data/processed）。"""

        return self._config.project_root / "data" / "processed"

    @property
    def local_reports_dir(self) -> Path:
        """本地历史报告目录（outputs/evaluation）。"""

        return self._config.project_root / "outputs" / "evaluation"

    def _safe_dataset_path(self, name: str) -> Path:
        """将数据集名解析为评估目录内的安全路径。"""

        if (
            not name
            or len(name) > 120
            or any(char not in _DATASET_NAME_PATTERN for char in name)
        ):
            raise bad_request("invalid_dataset_name", "数据集名称不合法。")

        path = (self.evaluation_dir / name).resolve()

        if not path.name.endswith(".json"):
            path = self.evaluation_dir / f"{name}.json"

        if not str(path).startswith(
            str(self.evaluation_dir.resolve())
        ):
            raise bad_request("invalid_dataset_name", "数据集名称不合法。")

        return path

    def _safe_data_file(self, relative: str) -> Path:
        """将语料文件路径解析为 data/processed 内的安全路径。"""

        if not relative or not relative.strip():
            raise bad_request(
                "invalid_data_file",
                "语料文件路径不能为空。",
            )

        base = self.processed_dir.resolve()
        candidate = (base / relative).resolve()

        if not str(candidate).startswith(str(base)):
            raise bad_request(
                "invalid_data_file",
                "语料文件必须位于 data/processed 目录内。",
            )

        if candidate.suffix.lower() != ".json":
            raise bad_request(
                "invalid_data_file",
                "语料文件必须是 JSON 文件。",
            )

        if not candidate.is_file():
            raise not_found(
                "data_file_not_found",
                f"语料文件不存在：{relative}",
            )

        return candidate

    # ---------- 数据集管理 ----------

    def _is_web_dataset(self, name: str) -> bool:
        """查询数据集是否由 Web 上传。"""

        with self._store._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS web_datasets (
                    name TEXT PRIMARY KEY,
                    source TEXT NOT NULL
                )
            """)

            row = connection.execute(
                """
                SELECT source FROM web_datasets WHERE name = ?
                """,
                (name,),
            ).fetchone()

        return row is not None and row["source"] == "web"

    def list_datasets(self) -> dict[str, Any]:
        """扫描评估目录，返回数据集元信息。"""

        if not self.evaluation_dir.exists():
            return {"items": []}

        items = []

        for path in sorted(self.evaluation_dir.glob("*.json")):
            try:
                data = json.loads(
                    path.read_text(encoding="utf-8")
                )
            except (json.JSONDecodeError, OSError):
                continue

            if not isinstance(data, dict):
                continue

            queries = data.get("queries")

            items.append({
                "name": path.name,
                "dataset_name": data.get("dataset_name"),
                "dataset_version": data.get("dataset_version"),
                "description": data.get("description"),
                "question_count": (
                    len(queries)
                    if isinstance(queries, list)
                    else data.get("question_count")
                ),
                "categories": (
                    data.get("categories")
                    if isinstance(data.get("categories"), dict)
                    else None
                ),
                "source": (
                    "web" if self._is_web_dataset(path.name)
                    else "local"
                ),
                "size_bytes": path.stat().st_size,
            })

        return {"items": items}

    def get_dataset(
        self,
        name: str,
        offset: int = 0,
        limit: int = 20,
    ) -> dict[str, Any]:
        """读取数据集元信息与分页题目。"""

        path = self._safe_dataset_path(name)

        if not path.is_file():
            raise not_found(
                "dataset_not_found",
                f"数据集不存在：{name}",
            )

        data = json.loads(path.read_text(encoding="utf-8"))

        queries = data.get("queries", [])

        items = []

        for item in queries[offset:offset + limit]:
            items.append({
                "query_id": item.get("query_id"),
                "query": item.get("query"),
                "category": item.get("category"),
                "relevant_chunks": (
                    item.get("relevance_judgments")
                    or item.get("relevant_chunks")
                    or {}
                ),
            })

        return {
            "name": path.name,
            "meta": {
                "name": path.name,
                "dataset_name": data.get("dataset_name"),
                "dataset_version": data.get("dataset_version"),
                "description": data.get("description"),
                "question_count": len(queries),
                "categories": data.get("categories"),
                "source": (
                    "web" if self._is_web_dataset(path.name)
                    else "local"
                ),
                "size_bytes": path.stat().st_size,
            },
            "items": items,
            "total": len(queries),
            "offset": offset,
            "limit": limit,
        }

    def upload_dataset(
        self,
        name: str,
        content: dict[str, Any],
    ) -> dict[str, Any]:
        """校验并保存 Web 上传的数据集。"""

        _validate_dataset_structure(content)

        path = self._safe_dataset_path(name)

        if path.exists() and not self._is_web_dataset(path.name):
            raise conflict(
                "dataset_exists",
                "同名本地数据集已存在，不能覆盖。",
            )

        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(content, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # 记录 Web 来源，允许后续覆盖与删除。
        with self._store._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS web_datasets (
                    name TEXT PRIMARY KEY,
                    source TEXT NOT NULL
                )
            """)
            connection.execute(
                """
                INSERT INTO web_datasets (name, source)
                VALUES (?, 'web')
                ON CONFLICT(name) DO UPDATE SET source = 'web'
                """,
                (path.name,),
            )

        return {
            "name": path.name,
            "question_count": len(content.get("queries", [])),
        }

    def delete_dataset(self, name: str) -> dict[str, Any]:
        """删除 Web 上传的数据集；本地数据集禁止删除。"""

        path = self._safe_dataset_path(name)

        if not path.is_file():
            raise not_found(
                "dataset_not_found",
                f"数据集不存在：{name}",
            )

        if not self._is_web_dataset(path.name):
            raise ApiError(
                403,
                "protected_dataset",
                "本地维护的数据集不允许通过 Web 删除。",
            )

        path.unlink()

        with self._store._connection() as connection:
            connection.execute(
                "DELETE FROM web_datasets WHERE name = ?",
                (path.name,),
            )

        return {"name": path.name, "deleted": True}

    # ---------- 检索评估 ----------

    def _resolve_corpus_files(
        self,
        dataset_path: Path,
        chunks_file: str | None,
        embeddings_file: str | None,
    ) -> tuple[Path, Path]:
        """解析语料文件路径；未指定时按数据集 source_document 推导。"""

        data = json.loads(dataset_path.read_text(encoding="utf-8"))

        source_document = data.get("source_document") or ""
        stem = Path(source_document).stem if source_document else None

        if chunks_file:
            chunks_path = self._safe_data_file(chunks_file)
        elif stem:
            candidate = self._safe_data_file(
                f"{stem}_chunks.json"
            )

            if not candidate.is_file():
                raise not_found(
                    "data_file_not_found",
                    f"无法从数据集推导分块文件，请显式指定"
                    f" chunks_file（尝试了 {candidate.name}）。",
                )

            chunks_path = candidate
        else:
            raise bad_request(
                "missing_data_file",
                "数据集未声明 source_document，请显式指定"
                " chunks_file 与 embeddings_file。",
            )

        if embeddings_file:
            embeddings_path = self._safe_data_file(embeddings_file)
        elif stem:
            candidate = self._safe_data_file(
                f"{stem}_chunks_embeddings.json"
            )

            if not candidate.is_file():
                raise not_found(
                    "data_file_not_found",
                    f"无法从数据集推导向量文件，请显式指定"
                    f" embeddings_file（尝试了 {candidate.name}）。",
                )

            embeddings_path = candidate
        else:
            raise bad_request(
                "missing_data_file",
                "请显式指定 embeddings_file。",
            )

        return chunks_path, embeddings_path

    def run_retrieval_eval(
        self,
        ctx: JobRunContext,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """执行 BGE 检索评估任务（复用 run_evaluation）。"""

        dataset_path = self._safe_dataset_path(params["dataset"])

        if not dataset_path.is_file():
            raise not_found(
                "dataset_not_found",
                f"数据集不存在：{params['dataset']}",
            )

        _, embeddings_path = self._resolve_corpus_files(
            dataset_path,
            chunks_file=None,
            embeddings_file=params.get("embeddings_file"),
        )

        output_path = ctx.artifact_dir / "retrieval_eval_report.json"

        from src.retrieval.run_evaluation import run_evaluation

        report = run_evaluation(
            embedding_path=embeddings_path,
            evaluation_path=dataset_path,
            top_k=params.get("top_k", 5),
            output_path=output_path,
            event_callback=ctx.emit,
        )

        ctx.save_json_artifact(
            ref_id="evaluation_report",
            filename="retrieval_eval_report.json",
            data=report,
            description="BGE 检索评估报告。",
            kind="report",
        )

        return {
            "status": "completed",
            "overall_metrics": report.get("overall_metrics"),
            "report_path": str(output_path),
        }

    def run_retrieval_compare(
        self,
        ctx: JobRunContext,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """执行三种检索方法对比任务（复用 run_comparison）。"""

        dataset_path = self._safe_dataset_path(params["dataset"])

        if not dataset_path.is_file():
            raise not_found(
                "dataset_not_found",
                f"数据集不存在：{params['dataset']}",
            )

        chunks_path, embeddings_path = self._resolve_corpus_files(
            dataset_path,
            chunks_file=params.get("chunks_file"),
            embeddings_file=params.get("embeddings_file"),
        )

        output_path = ctx.artifact_dir / "retrieval_compare_report.json"

        from src.retrieval.compare_retrieval import run_comparison

        report = run_comparison(
            chunk_path=chunks_path,
            embedding_path=embeddings_path,
            evaluation_path=dataset_path,
            top_k=params.get("top_k", 5),
            candidate_k=params.get("candidate_k", 20),
            rrf_k=params.get("rrf_k", 60),
            output_path=output_path,
            event_callback=ctx.emit,
        )

        ctx.save_json_artifact(
            ref_id="evaluation_report",
            filename="retrieval_compare_report.json",
            data=report,
            description="三种检索方法对比报告。",
            kind="report",
        )

        per_method = {}

        for method_name, method_report in report.get(
            "methods", {}
        ).items():
            per_method[method_name] = method_report.get(
                "overall_metrics"
            )

        return {
            "status": "completed",
            "overall_metrics": per_method,
            "pairwise_ndcg_comparison": report.get(
                "pairwise_ndcg_comparison"
            ),
            "report_path": str(output_path),
        }

    def run_rag_batch_eval(
        self,
        ctx: JobRunContext,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """执行 RAG 批量对比实验（复用 execute_batch_experiment）。"""

        dataset_path = self._safe_dataset_path(params["dataset"])

        if not dataset_path.is_file():
            raise not_found(
                "dataset_not_found",
                f"数据集不存在：{params['dataset']}",
            )

        chunks_path, embeddings_path = self._resolve_corpus_files(
            dataset_path,
            chunks_file=params.get("chunks_file"),
            embeddings_file=params.get("embeddings_file"),
        )

        evaluation_enabled = not (
            params.get("skip_faithfulness")
            and params.get("skip_answer_relevance")
        )

        evaluator_model = params.get("evaluator_model") or os.getenv(
            "OPENAI_EVALUATOR_MODEL"
        )

        if evaluation_enabled:
            evaluator_api_key = os.getenv("OPENAI_API_KEY")

            if not evaluator_api_key or not evaluator_model:
                raise ApiError(
                    503,
                    "evaluator_not_configured",
                    "启用评估需要配置 OPENAI_API_KEY 与"
                    " OPENAI_EVALUATOR_MODEL。",
                )
        else:
            evaluator_model = None

        from experiments.run_rag_batch import execute_batch_experiment

        config = {
            "chunks": str(chunks_path),
            "embeddings": str(embeddings_path),
            "evaluation": str(dataset_path),
            "methods": params.get(
                "methods", ["bm25", "bge", "hybrid_rrf"]
            ),
            "top_k": params.get("top_k", 5),
            "candidate_k": params.get("candidate_k", 20),
            "rrf_k": params.get("rrf_k", 60),
            "max_context_chars": params.get(
                "max_context_chars", 4000
            ),
            "max_context_chunks": params.get(
                "max_context_chunks", 3
            ),
            "llm_model": params.get("llm_model") or "deepseek-flash",
            "base_url": params.get("base_url")
            or "https://api.deepseek.com",
            "api_key_env": "DEEPSEEK_API_KEY",
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "max_tokens": params.get("max_tokens", 4096),
            "evaluator_model": evaluator_model,
            "evaluator_api_key_env": "OPENAI_API_KEY",
            "evaluator_api_key": os.getenv("OPENAI_API_KEY"),
            "evaluator_reasoning_effort": (
                params.get("evaluator_reasoning_effort")
                or os.getenv("OPENAI_EVALUATOR_REASONING_EFFORT")
                or None
            ),
            "evaluator_max_completion_tokens": params.get(
                "evaluator_max_completion_tokens", 4096
            ),
            "skip_faithfulness": params.get("skip_faithfulness", False),
            "skip_answer_relevance": params.get(
                "skip_answer_relevance", False
            ),
            "limit": params.get("limit"),
            "output": str(
                ctx.artifact_dir / "rag_batch_report.json"
            ),
            "checkpoint": str(
                ctx.artifact_dir / "rag_batch_checkpoint.json"
            ),
            "resume": False,
            "retry_errors": False,
            "overwrite_checkpoint": True,
        }

        if not config["api_key"]:
            raise ApiError(
                503,
                "llm_not_configured",
                "未配置环境变量 DEEPSEEK_API_KEY，无法运行 RAG"
                " 批量实验。",
            )

        report = execute_batch_experiment(
            config,
            event_callback=ctx.emit,
        )

        ctx.save_json_artifact(
            ref_id="evaluation_report",
            filename="rag_batch_report.json",
            data=report,
            description="RAG 批量对比实验报告。",
            kind="report",
        )

        return {
            "status": "completed",
            "experiment_status": report["experiment_info"]["status"],
            "report_path": str(config["output"]),
        }

    # ---------- 报告 ----------

    def list_reports(self) -> dict[str, Any]:
        """汇总本地历史报告与任务生成的实验报告。"""

        items = []

        # 本地历史报告（outputs/evaluation）
        if self.local_reports_dir.exists():
            for path in sorted(
                self.local_reports_dir.glob("*.json")
            ):
                items.append({
                    "report_id": f"local:{path.name}",
                    "name": path.name,
                    "source": "local",
                    "kind": _detect_report_kind(path),
                    "created_at": None,
                    "size_bytes": path.stat().st_size,
                })

        # 任务生成的实验报告（按任务类型筛选产物）
        for task_type in (
            TASK_TYPE_RETRIEVAL_EVAL,
            TASK_TYPE_RETRIEVAL_COMPARE,
            TASK_TYPE_RAG_BATCH_EVAL,
        ):
            jobs = self._store.list_jobs(
                task_type=task_type,
                status="completed",
                offset=0,
                limit=200,
            )

            for job in jobs:
                refs = job.get("artifact_refs") or []

                for ref in refs:
                    if ref.get("kind") != "report":
                        continue

                    path = (
                        self._store.db_path.parent
                        / "jobs" / job["job_id"] / ref["filename"]
                    )

                    items.append({
                        "report_id": (
                            f"job:{job['job_id']}:{ref['ref_id']}"
                        ),
                        "name": ref["filename"],
                        "source": "job",
                        "kind": _kind_from_task_type(task_type),
                        "created_at": job.get("finished_at"),
                        "size_bytes": (
                            path.stat().st_size
                            if path.is_file()
                            else 0
                        ),
                    })

        items.sort(
            key=lambda item: item.get("created_at") or "",
            reverse=True,
        )

        return {"items": items}

    def get_report(
        self,
        report_id: str,
        include_queries: bool = False,
        offset: int = 0,
        limit: int = 20,
        download: bool = False,
    ) -> dict[str, Any] | Path:
        """读取实验报告（摘要视图 + 按需分页题目）。"""

        path = self._resolve_report_path(report_id)

        if path is None or not path.is_file():
            raise not_found(
                "report_not_found",
                f"报告不存在：{report_id}",
            )

        if download:
            return path

        data = json.loads(path.read_text(encoding="utf-8"))

        summary = _build_report_summary(data)

        if not include_queries:
            return {
                "report_id": report_id,
                "name": path.name,
                "info": summary.get("info", {}),
                "summary": summary,
                "queries": None,
                "total_queries": None,
                "offset": None,
                "limit": None,
            }

        query_rows = _extract_query_rows(data)
        page = query_rows[offset:offset + limit]

        return {
            "report_id": report_id,
            "name": path.name,
            "info": summary.get("info", {}),
            "summary": summary,
            "queries": page,
            "total_queries": len(query_rows),
            "offset": offset,
            "limit": limit,
        }

    def _resolve_report_path(self, report_id: str) -> Path | None:
        """将报告 ID 解析为安全文件路径。"""

        if report_id.startswith("local:"):
            name = report_id[len("local:"):]

            if not name or "/" in name or "\\" in name:
                return None

            return (self.local_reports_dir / name).resolve()

        if report_id.startswith("job:"):
            parts = report_id.split(":")

            if len(parts) != 3:
                return None

            job_id = parts[1]

            job = self._store.get_job(job_id)

            if job is None:
                return None

            refs = job.get("artifact_refs") or []

            target = next(
                (
                    ref for ref in refs
                    if ref.get("ref_id") == parts[2]
                ),
                None,
            )

            if target is None:
                return None

            path = (
                self._store.db_path.parent
                / "jobs" / job_id / target["filename"]
            )

            return path.resolve()

        return None


def _detect_report_kind(path: Path) -> str:
    """识别本地报告类型。"""

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return "unknown"

    if "methods" in data:
        return "retrieval_compare"

    if "method_comparison" in data:
        return "rag_batch"

    if "overall_metrics" in data:
        return "retrieval_eval"

    return "unknown"


def _kind_from_task_type(task_type: str) -> str:
    """将任务类型映射为报告类型。"""

    return {
        TASK_TYPE_RETRIEVAL_EVAL: "retrieval_eval",
        TASK_TYPE_RETRIEVAL_COMPARE: "retrieval_compare",
        TASK_TYPE_RAG_BATCH_EVAL: "rag_batch",
    }.get(task_type, "unknown")


def _build_report_summary(data: dict[str, Any]) -> dict[str, Any]:
    """提取报告的轻量摘要视图。"""

    summary: dict[str, Any] = {}

    info = data.get("experiment_info")

    if isinstance(info, dict):
        summary["info"] = {
            key: value
            for key, value in info.items()
            if key != "experiment_config"
        }

    else:
        summary["info"] = {
            "top_level_keys": list(data.keys())
        }

    # 检索方法对比报告
    methods = data.get("methods")

    if isinstance(methods, dict):
        per_method = {}

        for method_name, method_report in methods.items():
            per_method[method_name] = {
                "overall_metrics": method_report.get(
                    "overall_metrics"
                ),
                "failure_analysis": method_report.get(
                    "failure_analysis"
                ),
            }

        summary["methods"] = per_method
        summary["pairwise_ndcg_comparison"] = data.get(
            "pairwise_ndcg_comparison"
        )

    # RAG 批量实验报告
    method_comparison = data.get("method_comparison")

    if isinstance(method_comparison, dict):
        per_method = {}

        for method_name, method_summary in method_comparison.items():
            overall = method_summary.get("overall", {})

            per_method[method_name] = {
                "retrieval": overall.get("retrieval"),
                "faithfulness": overall.get("faithfulness"),
                "answer_relevance": overall.get(
                    "answer_relevance"
                ),
                "run_count": overall.get("run_count"),
                "generated_count": overall.get("generated_count"),
                "timing": overall.get("timing"),
                "token_usage": overall.get("token_usage"),
            }

        summary["method_comparison"] = per_method

    # 单方法评估报告
    if (
        "overall_metrics" in data
        and "methods" not in data
        and "method_comparison" not in data
    ):
        summary["overall_metrics"] = data.get("overall_metrics")
        summary["category_metrics"] = data.get("category_metrics")
        summary["failure_analysis"] = data.get("failure_analysis")

    return summary


def _extract_query_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    """提取报告的逐题结果行（供分页浏览）。"""

    rows: list[dict[str, Any]] = []

    methods = data.get("methods")

    if isinstance(methods, dict):
        for method_name, method_report in methods.items():
            for item in method_report.get("query_results", []):
                row = {
                    "method": method_name,
                    "query_id": item.get("query_id"),
                    "query": item.get("query"),
                    "category": item.get("category"),
                    "recall": item.get("recall@5"),
                    "mrr": item.get("mrr"),
                    "ndcg": item.get("ndcg@5"),
                    "complete_miss": item.get("is_complete_miss"),
                }
                rows.append(row)

        return rows

    runs = data.get("runs")

    if isinstance(runs, list):
        for record in runs:
            rag_result = record.get("rag_result") or {}
            row = {
                "method": record.get("method"),
                "query_id": record.get("query_id"),
                "query": record.get("query"),
                "status": rag_result.get("status"),
                "citation_check": (
                    rag_result.get("citation_check") or {}
                ).get("status"),
                "faithfulness": (
                    record.get("faithfulness_evaluation") or {}
                ).get("faithfulness_score"),
                "answer_relevance": (
                    record.get("answer_relevance_evaluation") or {}
                ).get("answer_relevance_score"),
            }
            rows.append(row)

        return rows

    query_results = data.get("query_results")

    if isinstance(query_results, list):
        for item in query_results:
            rows.append({
                "method": "bge",
                "query_id": item.get("query_id"),
                "query": item.get("query"),
                "category": item.get("category"),
                "recall": item.get("recall@5"),
                "mrr": item.get("mrr"),
                "ndcg": item.get("ndcg@5"),
                "complete_miss": item.get("is_complete_miss"),
            })

    return rows
