"""模块架构注册表：三层架构图的统一元数据源。

新增 AI 能力（如 CV / OCR / Agent）时，在这里登记对应模块节点，
前端架构图即可自动展示，无需修改页面组件。
"""

LAYERS = ["frontend", "web_api", "ai_core"]

NODES = [
    # ---------- 前端层 ----------
    {
        "id": "web-overview",
        "name": "项目总览",
        "layer": "frontend",
        "description": "系统状态、核心指标与快捷入口。",
        "interfaces": ["GET /system/status", "GET /jobs"],
        "depends_on": ["web-api-system", "web-api-jobs"],
    },
    {
        "id": "web-workbench",
        "name": "AI 工作台",
        "layer": "frontend",
        "description": (
            "文档与知识库 / 检索与问答 / 实验与评估 / 结果中心。"
        ),
        "interfaces": [
            "POST /documents",
            "POST /search",
            "POST /rag/ask",
            "POST /evaluations/*",
        ],
        "depends_on": [
            "web-api-documents",
            "web-api-search",
            "web-api-rag",
            "web-api-evaluations",
        ],
    },
    {
        "id": "web-observatory",
        "name": "运行观测中心",
        "layer": "frontend",
        "description": "全局任务列表、阶段时间线与实时事件。",
        "interfaces": ["GET /jobs/{id}/stream"],
        "depends_on": ["web-api-jobs"],
    },
    {
        "id": "web-architecture",
        "name": "模块架构",
        "layer": "frontend",
        "description": "三层架构交互图（React Flow）。",
        "interfaces": ["GET /modules/architecture"],
        "depends_on": ["web-api-system"],
    },
    {
        "id": "web-settings",
        "name": "系统设置",
        "layer": "frontend",
        "description": "NLP 与 Web 配置只读展示。",
        "interfaces": ["GET /system/config"],
        "depends_on": ["web-api-system"],
    },
    # ---------- Web API 层 ----------
    {
        "id": "web-api-app",
        "name": "app.py（应用工厂）",
        "layer": "web_api",
        "description": "路由装配、中间件、异常处理与静态托管。",
        "interfaces": ["create_app()"],
        "depends_on": [
            "web-api-middleware",
            "web-api-system",
            "web-api-jobs",
        ],
    },
    {
        "id": "web-api-middleware",
        "name": "middleware.py",
        "layer": "web_api",
        "description": "请求 ID、访问令牌与 CORS 控制。",
        "interfaces": ["RequestContextMiddleware", "AccessTokenMiddleware"],
        "depends_on": [],
    },
    {
        "id": "web-api-system",
        "name": "routers/system.py",
        "layer": "web_api",
        "description": "系统状态、配置与模块架构接口。",
        "interfaces": [
            "GET /system/status",
            "GET /system/config",
            "GET /modules/architecture",
        ],
        "depends_on": ["web-api-dependencies", "core-config"],
    },
    {
        "id": "web-api-documents",
        "name": "routers/documents.py",
        "layer": "web_api",
        "description": "文档上传、导入、列表、详情与删除。",
        "interfaces": [
            "POST /documents",
            "GET /documents",
            "DELETE /documents/{id}",
        ],
        "depends_on": ["web-api-doc-service", "core-document-manager"],
    },
    {
        "id": "web-api-search",
        "name": "routers/search.py",
        "layer": "web_api",
        "description": "统一检索接口（BGE / BM25 / Hybrid）。",
        "interfaces": ["POST /search"],
        "depends_on": ["web-api-search-service", "core-retriever"],
    },
    {
        "id": "web-api-rag",
        "name": "routers/rag.py",
        "layer": "web_api",
        "description": "RAG 问答、补评估与会话管理。",
        "interfaces": ["POST /rag/ask", "GET /rag/sessions"],
        "depends_on": ["web-api-rag-service", "core-rag-pipeline"],
    },
    {
        "id": "web-api-evaluations",
        "name": "routers/evaluations.py",
        "layer": "web_api",
        "description": "数据集管理与实验运行接口。",
        "interfaces": ["POST /evaluations/retrieval/compare"],
        "depends_on": [
            "web-api-eval-service",
            "core-run-evaluation",
            "exp-rag-batch",
        ],
    },
    {
        "id": "web-api-jobs",
        "name": "routers/jobs.py",
        "layer": "web_api",
        "description": "任务查询、事件补发与 SSE 实时流。",
        "interfaces": ["GET /jobs", "GET /jobs/{id}/stream"],
        "depends_on": ["web-api-job-manager", "web-api-obs-store"],
    },
    {
        "id": "web-api-dependencies",
        "name": "dependencies.py",
        "layer": "web_api",
        "description": "模型与检索器的延迟加载单例（带锁）。",
        "interfaces": ["AppResources"],
        "depends_on": ["core-document-manager", "core-retriever"],
    },
    {
        "id": "web-api-doc-service",
        "name": "services/document_service.py",
        "layer": "web_api",
        "description": "文档导入任务、产物浏览与删除。",
        "interfaces": ["run_import_single", "run_import_batch"],
        "depends_on": ["core-document-manager"],
    },
    {
        "id": "web-api-search-service",
        "name": "services/search_service.py",
        "layer": "web_api",
        "description": "检索任务执行与文档范围校验。",
        "interfaces": ["run_search"],
        "depends_on": ["core-retriever"],
    },
    {
        "id": "web-api-rag-service",
        "name": "services/rag_service.py",
        "layer": "web_api",
        "description": "RAG 任务执行、双评估与结果产物。",
        "interfaces": ["run_rag_ask", "run_rag_evaluate"],
        "depends_on": [
            "core-rag-pipeline",
            "core-faithfulness",
            "core-answer-relevance",
        ],
    },
    {
        "id": "web-api-eval-service",
        "name": "services/evaluation_service.py",
        "layer": "web_api",
        "description": "数据集管理与实验任务复用现有入口。",
        "interfaces": ["run_retrieval_eval", "run_rag_batch_eval"],
        "depends_on": ["core-run-evaluation", "exp-rag-batch"],
    },
    {
        "id": "web-api-job-manager",
        "name": "services/job_manager.py",
        "layer": "web_api",
        "description": "任务生命周期、事件持久化与 SSE 推送。",
        "interfaces": ["submit", "emit", "subscribe"],
        "depends_on": ["web-api-executor", "web-api-obs-store"],
    },
    {
        "id": "web-api-executor",
        "name": "services/executor.py",
        "layer": "web_api",
        "description": "进程内线程池执行器（AI 池与 I/O 池）。",
        "interfaces": ["submit_ai", "submit_io"],
        "depends_on": [],
    },
    {
        "id": "web-api-obs-store",
        "name": "observability/store.py",
        "layer": "web_api",
        "description": "SQLite 观测存储（jobs / traces / stage_events）。",
        "interfaces": [
            "create_job",
            "insert_event",
            "list_events",
            "mark_interrupted",
        ],
        "depends_on": [],
    },
    # ---------- AI 核心层 ----------
    {
        "id": "core-config",
        "name": "src/config.py",
        "layer": "ai_core",
        "description": "四组冻结默认配置（Embedding / 分块 / 检索 / 上下文）。",
        "interfaces": ["DEFAULT_CONFIG"],
        "depends_on": [],
    },
    {
        "id": "core-document-manager",
        "name": "DocumentManager",
        "layer": "ai_core",
        "description": "文档导入（去重幂等）、查询、删除与注册同步。",
        "interfaces": [
            "import_pdf",
            "import_directory",
            "check_duplicate_pdf",
            "list_documents",
            "get_artifact",
            "delete_document",
            "sync_registry",
        ],
        "depends_on": ["core-document-registry", "core-ingestion"],
    },
    {
        "id": "core-document-registry",
        "name": "DocumentRegistry",
        "layer": "ai_core",
        "description": "SQLite 文档登记与原子查重。",
        "interfaces": ["register_document_if_new", "list_documents"],
        "depends_on": [],
    },
    {
        "id": "core-ingestion",
        "name": "document_ingestion / batch_ingestion",
        "layer": "ai_core",
        "description": "解析→清洗→分块→向量化→归档流水线（含事件回调）。",
        "interfaces": ["ingest_pdf", "ingest_pdf_directory"],
        "depends_on": [
            "core-document-parser",
            "core-embedding",
        ],
    },
    {
        "id": "core-document-parser",
        "name": "document_parser 包",
        "layer": "ai_core",
        "description": "PDF 解析、文本清理与固定窗口分块。",
        "interfaces": ["parse_pdf", "clean_document", "chunk_document"],
        "depends_on": [],
    },
    {
        "id": "core-embedding",
        "name": "embedding.py",
        "layer": "ai_core",
        "description": "BGE 模型加载与批量向量化（CPU）。",
        "interfaces": ["load_embedding_model", "embed_chunks"],
        "depends_on": [],
    },
    {
        "id": "core-retriever",
        "name": "MultiDocumentRetriever / UnifiedRetriever",
        "layer": "ai_core",
        "description": "多文档检索（document_ids、索引缓存、候选级事件）。",
        "interfaces": ["search", "refresh"],
        "depends_on": ["core-bm25", "core-similarity", "core-hybrid"],
    },
    {
        "id": "core-bm25",
        "name": "bm25.py",
        "layer": "ai_core",
        "description": "jieba 分词与 BM25 索引检索。",
        "interfaces": ["build_bm25_index", "search_chunks"],
        "depends_on": [],
    },
    {
        "id": "core-similarity",
        "name": "similarity.py",
        "layer": "ai_core",
        "description": "查询向量化与余弦相似度检索。",
        "interfaces": ["encode_query", "search_chunks"],
        "depends_on": ["core-embedding"],
    },
    {
        "id": "core-hybrid",
        "name": "hybrid.py",
        "layer": "ai_core",
        "description": "RRF 倒数排名融合。",
        "interfaces": ["reciprocal_rank_fusion", "search_chunks"],
        "depends_on": ["core-bm25", "core-similarity"],
    },
    {
        "id": "core-rag-pipeline",
        "name": "RAGPipeline",
        "layer": "ai_core",
        "description": "检索→上下文→Prompt→生成→引用校验（含事件回调）。",
        "interfaces": ["prepare", "ask"],
        "depends_on": [
            "core-retriever",
            "core-context-builder",
            "core-llm-client",
        ],
    },
    {
        "id": "core-context-builder",
        "name": "context_builder / prompt_builder",
        "layer": "ai_core",
        "description": "证据去重组织与引用约束 Prompt。",
        "interfaces": ["build_context", "build_prompt"],
        "depends_on": [],
    },
    {
        "id": "core-llm-client",
        "name": "LLMClient",
        "layer": "ai_core",
        "description": "OpenAI 兼容协议的 LLM 客户端。",
        "interfaces": ["generate"],
        "depends_on": [],
    },
    {
        "id": "core-faithfulness",
        "name": "faithfulness_evaluator.py",
        "layer": "ai_core",
        "description": "忠实度评估（独立评估模型）。",
        "interfaces": ["evaluate_faithfulness"],
        "depends_on": ["core-llm-client"],
    },
    {
        "id": "core-answer-relevance",
        "name": "answer_relevance_evaluator.py",
        "layer": "ai_core",
        "description": "回答相关性评估（0-4 归一化）。",
        "interfaces": ["evaluate_answer_relevance"],
        "depends_on": ["core-llm-client"],
    },
    {
        "id": "core-run-evaluation",
        "name": "run_evaluation / compare_retrieval",
        "layer": "ai_core",
        "description": "检索评估与三方法对比（含事件回调）。",
        "interfaces": ["run_evaluation", "run_comparison"],
        "depends_on": ["core-similarity", "core-evaluation"],
    },
    {
        "id": "core-evaluation",
        "name": "evaluation.py",
        "layer": "ai_core",
        "description": "Recall@K / MRR / nDCG@K 指标计算。",
        "interfaces": ["evaluate_dataset"],
        "depends_on": [],
    },
    {
        "id": "exp-rag-batch",
        "name": "experiments/run_rag_batch.py",
        "layer": "ai_core",
        "description": "批量 RAG 实验（execute_batch_experiment 库入口）。",
        "interfaces": ["execute_batch_experiment"],
        "depends_on": ["core-rag-pipeline", "core-evaluation"],
    },
]


def build_module_graph() -> dict:
    """根据注册表构建架构图数据（节点 + 依赖边）。"""

    node_ids = {node["id"] for node in NODES}

    edges = []

    for node in NODES:
        for dependency in node.get("depends_on", []):
            if dependency in node_ids:
                edges.append({
                    "source": node["id"],
                    "target": dependency,
                    "label": "调用",
                })

    return {
        "layers": list(LAYERS),
        "nodes": list(NODES),
        "edges": edges,
    }
