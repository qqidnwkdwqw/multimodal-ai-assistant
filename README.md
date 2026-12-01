# Multimodal AI Assistant

面向学习与科研场景的多模态 AI 助手项目。当前阶段聚焦**复杂文档中的可靠证据检索与引用**：从 PDF 解析、文本分块、多路检索（BM25 / BGE / 混合）、检索评估，到带证据引用的 RAG 问答与回答质量评估（引用校验、Faithfulness、Answer Relevance），已形成一条可复现、可评估的完整链路，并具备统一配置、可编辑安装与 544 项 pytest 测试。**Web 前后端平台已落地**（FastAPI 适配层 + React 前端 + 统一任务观测），支持文档导入、检索问答、实验评估与运行观测的图形化操作；OCR、CV、多模态融合、Agent 等属于后续规划方向，尚未实现。

## 核心能力

| 能力 | 说明 |
|---|---|
| 文档解析 | PyMuPDF 提取 PDF 文本，清理页眉页脚，固定窗口分块（500 字符 / 80 重叠），每块保留文件名、页码等溯源信息 |
| 文档管理 | 统一导入流水线：每次导入生成独立 document_id，保存五种 JSON 产物与归档 PDF，SQLite 登记元数据；基于文件 SHA-256 的重复检测与幂等导入（重复文件直接返回已有 document_id，不重复解析与向量化） |
| 批量导入 | 扫描目录批量导入 PDF：支持递归扫描、按文件名配置页眉、单份失败继续处理；Embedding 模型按需只加载一次；自动跳过库内重复与批内重复文件并输出 skipped 统计 |
| 多文档检索 | `MultiDocumentRetriever` 汇总已登记文档，支持 `document_ids` 限定检索范围、跨文档 BGE/BM25/Hybrid 检索与检索索引缓存 |
| 多路检索 | BM25 关键词检索、BGE 语义检索、RRF 混合检索，由 `UnifiedRetriever` 提供统一调用接口 |
| 统一配置 | `src/config.py` 集中管理模型、分块、检索、上下文四组默认参数（冻结 dataclass），各模块公开常量与函数默认值统一从配置读取，显式传参仍然优先 |
| 包管理与安装 | `pyproject.toml` 声明依赖与包发现（src + experiments），支持 `pip install -e ".[dev]"`；项目目录外也可导入 `src` 与 `experiments` |
| 检索评估 | 基于人工标注的三级相关性评估集，计算 Recall@K、MRR、nDCG@K，支持分类统计、失败分析与多方法对比报告 |
| RAG 问答 | 证据去重与上下文组织、强制引用约束的 Prompt、OpenAI 兼容协议调用 LLM，回答附带 `[E1]` 形式证据引用，自动校验引用合法性 |
| 回答质量评估 | 独立 LLM 评判回答中的事实陈述是否被证据支持，计算 Faithfulness 分数，并通过负向测试验证评估可靠性；另有独立的回答相关性评估（Answer Relevance，0～4 评分归一化到 0～1） |
| 自动化测试 | pytest 单元测试覆盖文档解析、文档管理、批量导入与去重、检索、评估、RAG 与回答质量评估各模块 |
| Web 平台 | FastAPI Web API 层（REST + SSE + 线程池任务 + SQLite 观测）与 React 前端（5 个一级页面、AI 工作台 4 功能区、统一运行观测中心），详见下文「Web 平台」 |

## 系统流程

```mermaid
flowchart TD
    subgraph A[文档导入与登记]
        direction LR
        A1[PDF 文件 / 文件夹] --> A2[import_pdf / import_directory<br/>SHA-256 查重] --> A3[ingest_pdf<br/>解析→清洗→分块→向量化] --> A4[五种 JSON 产物 + Manifest] --> A5[SQLite 原子登记]
    end

    A4 --> B1
    A4 --> B2

    subgraph B[检索 · 三选一]
        direction LR
        B1[embed_chunks<br/>向量化] --> C1[BGE 语义检索]
        B2[构建 BM25 索引] --> C2[BM25 关键词检索]
        C1 --> C3[RRF 混合检索]
        C2 --> C3
    end

    C1 --> D1
    C2 --> D1
    C3 --> D1

    subgraph C[生成回答与质量评估]
        direction LR
        D1[build_context<br/>证据组织去重] --> D2[build_prompt<br/>引用约束] --> D3[LLM 生成] --> D4[validate_citations<br/>引用校验] --> D5[带 #91;E1#93; 引用的回答] --> D6[evaluate_faithfulness<br/>忠实度评估]
    end
```

## 环境配置

- Python 3.11（`environment.yml` 定义；本地开发测试环境亦使用项目 `.venv`，Python 3.13）
- 检索与向量化当前以 CPU 运行（BAAI/bge-small-zh-v1.5）

```bash
conda env create -f environment.yml
conda activate multimodal-ai-assistant

# 以可编辑方式安装项目与全部依赖（依赖声明以 pyproject.toml 为准）
pip install -e ".[dev]"
```

- 依赖声明统一以 `pyproject.toml` 为准（`requires-python >= 3.11`；runtime 依赖 7 项，dev 依赖 pytest）。
- 检索与向量化默认以 CPU 运行（`src/config.py` 的 `embedding.device = "cpu"`）；首次运行自动下载 BGE 模型（BAAI/bge-small-zh-v1.5），之后使用本地缓存。
- 运行测试：`pytest -q` 或 `python -m pytest -q`（两种入口等价，共 544 项，含 Web API 测试）。

主要依赖：

| 依赖 | 用途 |
|---|---|
| pymupdf / pdfplumber | PDF 文本解析与测试用 PDF 生成 |
| sentence-transformers | 加载 BGE 中文 Embedding 模型（首次运行自动下载） |
| jieba | BM25 的中文分词 |
| openai | LLM 调用（OpenAI 兼容协议；RAG 生成默认 DeepSeek，忠实度评估使用 OpenAI 评估模型） |
| python-dotenv | 读取 `.env` 环境变量 |
| pytest | 单元测试 |

### API Key 配置

RAG 生成与忠实度评估使用两套独立的 LLM 服务。复制 `.env.example` 为 `.env` 并填入密钥：

```bash
# DeepSeek：RAG 生成模型（OpenAI 兼容协议，可通过 --base-url 更换服务）
DEEPSEEK_API_KEY=your_api_key_here

# OpenAI：忠实度评估模型
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_EVALUATOR_MODEL=your_gpt_model_id_here

# 可选：评估模型推理强度（low / medium / high / xhigh / max），留空使用模型默认值
OPENAI_EVALUATOR_REASONING_EFFORT=
```

- 评估模型与生成模型分离：回答由 DeepSeek 生成，忠实度由独立的 OpenAI 模型评判，避免「自评自答」。
- 仅做问答、不评估质量时，可用 `--skip-faithfulness` 跳过，无需配置 OpenAI 相关变量。

## 项目结构

```
multimodal-ai-assistant/
├── configs/                      # 配置目录
├── data/                         # 内容均不入库（仅评估集例外）
│   ├── raw/                      # 原始 PDF 归档（<document_id>_原名.pdf）
│   ├── processed/
│   │   ├── documents/            # 统一导入产物（<document_id>/ 五种 JSON）
│   │   └── 历史样本 JSON         # 解析/分块/向量化中间数据（仅本地）
│   └── evaluation/               # 人工标注的检索评估集
├── docs/
│   └── API_REFERENCE.md          # 完整 Python API 接口文档（33 章）
├── project_knowledge/            # Obsidian 结构化知识图谱（总览/主干/目录节点/文件节点/规范）
├── experiments/
│   ├── run_rag_api.py               # 真实 LLM 的 RAG 问答实验入口（含双评估）
│   ├── run_rag_batch.py             # 批量 RAG 对比实验（断点续跑、多方法×多查询）
│   └── run_faithfulness_negative.py # 忠实度负向测试：验证评估模型识别无依据陈述
├── outputs/                      # 实验报告（内容不入库，本地生成）
├── src/
│   ├── __init__.py               # src 包根（常规包声明）
│   ├── config.py                 # 统一配置：模型、分块、检索、上下文默认参数
│   ├── document_parser/          # 文档解析：PDF 解析、文本清理、分块、流水线编排
│   ├── document_store/           # 文档管理：文件存储、SQLite 登记、统一管理接口
│   ├── pipelines/                # 导入流水线：单文档导入、批量导入
│   ├── retrieval/                # 检索：Embedding、BM25、混合检索、多文档检索、评估与对比实验
│   ├── rag/                      # RAG：上下文构建、Prompt、引用验证、LLM 客户端、主流程、双评估器
│   └── web_api/                  # Web API 适配层：routers / schemas / services / observability / middleware
├── web/                          # 前端 React 项目（TypeScript + Vite + Tailwind v4 + shadcn/ui）
├── tests/                        # pytest 单元测试（27 个文件，494 项 + Web API 测试）
├── test_parser.py                # 根目录调试脚本（非正式测试）
├── README.md
├── pyproject.toml                # 构建与依赖声明（pip install -e ".[dev,web]"）
├── environment.yml               # Conda 环境定义（python=3.11）
├── .env.example                  # 环境变量示例
└── .gitignore
```

各模块职责：

| 模块 | 主要文件 | 职责 |
|---|---|---|
| `src/` | `config.py` | 统一配置入口 `DEFAULT_CONFIG`：四组冻结配置（Embedding / 分块 / 检索 / 上下文），各模块公开常量与函数默认值统一读取 |
| `src/document_parser/` | `pdf_parser.py` | 提取 PDF 文本与元数据，输出 `{document, pages}` 结构 |
| | `text_cleaner.py` | 删除重复页眉、页脚页码，压缩空行，保留文档结构 |
| | `text_chunker.py` | 按页切分固定长度、带重叠的文本块，生成 `chunk_id` 溯源信息（支持 document_id 前缀） |
| | `process_document.py` | 编排「清理 → 分块 → 落盘」的文档处理流水线 |
| `src/document_store/` | `document_registry.py` | SQLite 文档登记：分页查询、SHA-256 查询（`find_document_by_sha256`）、原子登记（`register_document_if_new`，BEGIN IMMEDIATE） |
| | `document_store.py` | 文件存储管理：产物定位、Manifest 读取、路径越界防护、文档删除 |
| | `document_manager.py` | 统一业务接口：`import_pdf`（去重+幂等登记）、`import_directory`（批量）、`check_duplicate_pdf`、列表/详情/产物/删除/同步 |
| `src/pipelines/` | `document_ingestion.py` | 单文档导入流水线 `ingest_pdf`：解析→清洗→分块→向量化→归档→五种 JSON 产物；`calculate_sha256` |
| | `batch_ingestion.py` | 批量导入 `ingest_pdf_directory`：目录扫描、查重跳过、模型按需加载、逐文档统计 |
| `src/retrieval/` | `embedding.py` | BGE 模型加载与批量向量化，输出归一化向量 |
| | `bm25.py` | jieba 分词 + BM25 索引构建与关键词检索 |
| | `hybrid.py` | BGE 与 BM25 的 RRF（Reciprocal Rank Fusion）排名融合 |
| | `retriever.py` | `UnifiedRetriever` 统一封装三种检索方法，复用模型与索引 |
| | `multi_document_retriever.py` | `MultiDocumentRetriever` 多文档检索适配层：document_ids 筛选、跨文档索引缓存、模型复用 |
| | `evaluation.py` | Recall@K、MRR、nDCG@K 指标计算 |
| | `run_evaluation.py` | BGE 检索评估入口：数据校验、真实检索、分类统计、失败分析 |
| | `compare_retrieval.py` | 三方法对比实验：统一评估、逐题 nDCG 对比、生成报告 |
| `src/rag/` | `context_builder.py` | 证据组织：编号、去重（重叠检测）、上下文长度控制 |
| | `prompt_builder.py` | 系统提示词与引用规则，无证据时的固定回答 |
| | `llm_client.py` | LLM 客户端：消息校验、请求与异常处理（OpenAI 兼容协议） |
| | `rag_pipeline.py` | `prepare()` 准备检索与 Prompt，`ask()` 执行完整 RAG 问答（支持 document_ids 文档筛选） |
| | `citation_validator.py` | 校验回答中的证据引用编号（如 `[E1]`）是否合法 |
| | `faithfulness_evaluator.py` | LLM 评判回答的事实陈述是否被证据支持，计算 Faithfulness 分数 |
| | `answer_relevance_evaluator.py` | LLM 评判回答与用户问题的相关性：0～4 原始评分归一化到 0～1，含评分理由与覆盖/遗漏/无关内容分析 |
| `src/web_api/` | `app.py` | FastAPI 应用工厂：路由装配、中间件、统一异常处理与前端静态托管 |
| | `config.py` | Web 配置（WEB_* 环境变量：监听地址、访问令牌、上传限制、目录白名单） |
| | `services/job_manager.py` | 任务生命周期、阶段事件持久化与 SSE 实时推送（含幂等提交与重启恢复） |
| | `services/executor.py` | 进程内线程池执行器（AI 池与 I/O 池；不具备分布式能力，如实声明） |
| | `observability/store.py` | SQLite（WAL）观测存储：jobs / traces / stage_events 三表 |
| | `routers/` | system / documents / search / rag / evaluations / jobs 六组 REST 接口 |

## 快速开始

以下命令均在项目根目录执行。文档处理、向量化、单路检索为交互式命令，评估与对比实验使用固定路径；文档导入与检索推荐以代码方式调用。

### 1. 文档导入（代码方式）

```python
from src.document_store.document_manager import DocumentManager

# 指定数据目录（默认 data/raw 与 data/processed/documents）
manager = DocumentManager(
    registry_path="data/document_registry.sqlite3",
    raw_root="data/raw",
    processed_root="data/processed/documents",
)

# 单文档导入：首次导入返回 status=completed 与新 document_id；
# 内容重复（SHA-256 相同）时返回 status=skipped 与已有 document_id，不重复解析/向量化
result = manager.import_pdf("path/to/sample.pdf")
print(result["status"], result["document_id"])

# 批量导入目录：支持 recursive、continue_on_error、按文件名配置页眉；
# 自动跳过库内重复与批内重复文件，模型只加载一次
batch = manager.import_directory(
    directory_path="path/to/pdf_folder",
    recursive=True,
)
print(batch["success_count"], batch["skipped_count"], batch["failure_count"])

# 导入前重复检测（不解析、不加载模型）
inspection = manager.check_duplicate_pdf("path/to/sample.pdf")
print(inspection["duplicate"], inspection["sha256"])

# 查询与产物读取
documents = manager.list_documents()
chunks = manager.get_artifact(documents["items"][0]["document_id"], "chunks.json")
```

### 2. 多文档检索与 RAG（代码方式）

```python
from src.document_store.document_manager import DocumentManager
from src.retrieval.embedding import load_embedding_model
from src.retrieval.multi_document_retriever import MultiDocumentRetriever
from src.rag.rag_pipeline import RAGPipeline

manager = DocumentManager()
model = load_embedding_model()

# 多文档检索器：汇总全部已登记文档；document_ids 可限定检索范围
retriever = MultiDocumentRetriever(document_manager=manager, model=model)

pipeline = RAGPipeline(retriever=retriever)

prepared = pipeline.prepare(
    query="操作系统有哪些主要功能？",
    document_ids=[doc["document_id"] for doc in manager.list_documents()["items"]],
)
for evidence in prepared["context_result"]["evidences"]:
    print(evidence["evidence_id"], evidence["document_filename"], evidence["page_number"])
```

- `prepare()` 只执行检索、证据组织与 Prompt 构建，不调用 LLM，便于单独调试检索环节。
- `ask()` 在 `prepare()` 基础上调用 LLM 生成回答；无可用证据时直接返回固定提示，不调用模型。
- 使用旧检索器（`UnifiedRetriever`）时不传 `document_ids`，接口完全兼容。

### 3. 文档处理（交互式命令）

```bash
# 解析 PDF 并保存为 JSON（交互式输入路径）
python -m src.document_parser.save_parsed_pdf

# 对已解析结果执行「清理 → 分块」并落盘
python -m src.document_parser.process_document
```

### 4. 向量化与检索（交互式命令）

```bash
# 对分块结果生成 Embedding 向量（交互式输入路径，首次运行下载模型）
python -m src.retrieval.embedding

# 语义检索：输入向量文件与问题，返回 Top-K 文本块及相似度
python -m src.retrieval.similarity
```

### 5. 检索评估

```bash
# BGE 单方法评估：使用默认评估集，输出报告 JSON
python -m src.retrieval.run_evaluation

# BM25 / BGE / Hybrid 三方法对比：输出整体、分类指标与逐题 nDCG 比较
python -m src.retrieval.compare_retrieval
```

> 数据准备说明：以上命令依赖本地样本数据 `data/processed/operating_systems_sample*.json` 与 `data/evaluation/operating_systems_retrieval_eval.json`，这些文件**未随仓库提供**。新克隆仓库需自备 PDF，先用第 3、4 节的命令生成解析/分块/向量化 JSON（或改用统一导入接口 `manager.import_pdf()`），再运行评估；评估集可自行按 `data/evaluation/` 下格式标注。

### 6. RAG 问答（实验入口）

```bash
python experiments/run_rag_api.py \
  --query "操作系统在计算机系统中处于什么位置？" \
  --method hybrid_rrf \
  --top-k 3 \
  --llm-model deepseek-flash \
  --output outputs/rag_answer.json
```

主要参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--chunks` / `--embeddings` | 操作系统样本数据 | 分块数据与向量数据路径 |
| `--method` | `bm25` | 检索方法：`bge` / `bm25` / `hybrid_rrf` |
| `--query` | 交互输入 | 用户问题 |
| `--top-k` | `3` | 检索结果数量 |
| `--candidate-k` | `20` | 混合检索中每个检索器的候选数量（仅 `hybrid_rrf` 生效） |
| `--max-context-chars` / `--max-context-chunks` | `4000` / `3` | 上下文长度与证据数量上限 |
| `--llm-model` / `--base-url` | `deepseek-flash` / DeepSeek 官方地址 | LLM 模型与服务地址 |
| `--max-tokens` | `4096` | 生成回答的最大 Token 数 |
| `--skip-faithfulness` | 不跳过 | 关闭忠实度评估（无需 OpenAI 配置） |
| `--evaluator-model` | 取 `OPENAI_EVALUATOR_MODEL` | 评估模型 ID |
| `--evaluator-api-key-env` | `OPENAI_API_KEY` | 评估模型密钥的环境变量名 |
| `--evaluator-reasoning-effort` | 取环境变量或模型默认 | 评估模型推理强度：`low` / `medium` / `high` / `xhigh` / `max` |
| `--evaluator-max-completion-tokens` | `4096` | 评估结果的最大 Token 数 |
| `--output` | 不保存 | 指定路径时保存实验报告 JSON |

默认在生成回答后执行忠实度评估，需要 `.env` 中配置 `OPENAI_API_KEY` 与 `OPENAI_EVALUATOR_MODEL`；只做问答可添加 `--skip-faithfulness`。

程序输出最终回答、证据来源（文档、页码、文本块）、引用检查结果、忠实度评估（可关闭）与运行信息（状态、模型、Token 用量、耗时）。

### 7. 批量 RAG 实验

```bash
python -m experiments.run_rag_batch \
  --chunks data/processed/operating_systems_sample_chunks.json \
  --embeddings data/processed/operating_systems_sample_chunks_embeddings.json \
  --evaluation data/evaluation/operating_systems_retrieval_eval.json \
  --methods bm25 bge hybrid_rrf \
  --output outputs/rag_batch_comparison.json
```

对多个检索方法 × 全部评估查询执行 RAG 问答与双评估（Faithfulness + Answer Relevance），支持断点续跑（检查点文件）与失败重试，输出汇总报告。同样依赖本地样本数据，需先按第 5 节说明准备。

### 8. 单元测试

```bash
pytest -q          # 或 python -m pytest -q，两种入口等价
```

共 494 项测试，覆盖文档处理、文档管理（登记/去重/幂等）、批量导入、多文档检索、统一配置、BM25/Hybrid/检索器、评估指标、上下文构建、Prompt、引用验证、LLM 客户端、两个评估器与 RAG 主流程。

Web 平台测试：

```bash
pytest -q                          # 原有 494 项 + Web API 测试（应用启动、任务生命周期、SSE、上传安全、文档/检索/RAG/实验接口、局域网认证）
cd web && npm run typecheck        # 前端 TypeScript 类型检查
cd web && npm test                 # 前端组件测试（Vitest + Testing Library）
cd web && npm run build            # 生产构建（tsc + vite build）
```

Web API 测试全部使用 Mock 模型与 Mock LLM 客户端，不调用真实收费 API，不下载大型模型。

## Web 平台

Web 平台由三层组成：**AI 核心层**（原 src 模块，零改动复用）、**Web API 层**（`src/web_api/`，FastAPI 适配）与**前端层**（`web/`，React 19 + TypeScript + Vite + Tailwind v4 + shadcn/ui）。

```
前端（web/）── REST /api/v1/* + SSE ──▶ Web API（src/web_api/）── 公开接口复用 ──▶ AI 核心（src/）
```

核心能力：

- **AI 工作台**：文档与知识库（拖拽上传/批量导入/重复检测/详情与分块浏览）、检索与问答（三方法选择、文档范围、证据面板、引用跳转、Faithfulness/Answer Relevance 双评估、会话历史）、实验与评估（数据集管理、检索评估、方法对比、RAG 批量实验、指标图表与报告导出）、结果中心（统一聚合历史结果）。
- **运行观测中心**：所有任务统一建模为 Job / Trace / Stage Event，SQLite 持久化；SSE 实时推送（支持 Last-Event-ID 断线重连与历史补发）；阶段时间线展示真实耗时、输入输出摘要、指标与中间产物。
- **模块架构页**：基于注册表的三层架构交互图（React Flow），新增模块登记即可扩展。

### 安装与启动（本地开发）

```bash
# 后端依赖（Web 可选组）与前端依赖
pip install -e ".[dev,web]"
cd web && npm install && cd ..

# 终端 1：后端（默认 127.0.0.1:8000）
python -m uvicorn src.web_api.app:app --reload --port 8000

# 终端 2：前端开发服务器（默认 5173，/api 自动代理到 8000）
cd web && npm run dev
```

访问 `http://127.0.0.1:5173`。首次使用需在 `.env` 中配置 LLM 密钥（见上文 API Key 配置）；只做文档导入与检索无需密钥。

### 局域网部署

```bash
cd web && npm run build && cd ..
set WEB_HOST=0.0.0.0
set WEB_ACCESS_TOKEN=<自定令牌>          # 局域网模式必须配置
python -m uvicorn src.web_api.app:app --host 0.0.0.0 --port 8000
```

构建产物由 FastAPI 静态托管，浏览器访问 `http://<局域网IP>:8000`；首次打开后在「系统设置」页填入与 `WEB_ACCESS_TOKEN` 一致的访问令牌（令牌经请求头传递，不进入 URL）。默认仅允许同源访问，跨域需显式配置 `WEB_CORS_ORIGINS`。

### Web 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `WEB_HOST` | `127.0.0.1` | 监听地址；局域网模式设为 `0.0.0.0` |
| `WEB_PORT` | `8000` | 服务端口 |
| `WEB_ACCESS_TOKEN` | 空（不校验） | 访问令牌；配置后除健康状态外全部接口需携带 |
| `WEB_CORS_ORIGINS` | 空（仅同源） | 逗号分隔的跨域来源白名单 |
| `WEB_MAX_UPLOAD_MB` | `100` | 单文件大小上限 |
| `WEB_MAX_UPLOAD_FILES` | `50` | 单次批量上传数量上限 |
| `WEB_MAX_PDF_PAGES` | `2000` | 单文件页数上限 |
| `WEB_AI_WORKERS` | `2` | AI 任务线程池规模 |
| `WEB_ALLOWED_IMPORT_DIRS` | 空（禁止） | 服务器端目录导入白名单（分号分隔） |
| `WEB_REGISTRY_PATH` | 默认路径 | 文档注册库路径（缺省用 DocumentManager 默认值） |

安全说明：AI 阻塞操作全部在线程池执行，不阻塞事件循环；上传文件经大小/数量/页数/真实 PDF 内容校验，暂存于 UUID 目录并在任务结束后清理；产物读取仅允许登记引用且防路径越界；API Key 永不通过接口返回；任务执行器为进程内线程池，服务重启后未完成任务会如实标记 `interrupted`（不具备分布式恢复能力）。



## 统一配置

`src/config.py` 集中管理项目核心默认参数（A4）。四组冻结配置，导出全局单例 `DEFAULT_CONFIG`：

| 分组 | 字段（默认值） |
|---|---|
| `embedding` | `model_name="BAAI/bge-small-zh-v1.5"`、`device="cpu"`、`batch_size=8`、`normalize_embeddings=True` |
| `chunking` | `chunk_size=500`、`overlap=80` |
| `retrieval` | `method="hybrid_rrf"`、`top_k=5`、`candidate_k=20`、`rrf_k=60`、`bm25_k1=1.5`、`bm25_b=0.75`、`query_instruction="为这个句子生成表示以用于检索相关文章："` |
| `context` | `max_chars=4000`、`max_chunks=5`、`min_overlap=30` |

- 各模块在 import 时读取配置作为函数签名默认值，历史公开常量（`MODEL_NAME`、`DEVICE`、`BATCH_SIZE`、`DEFAULT_K1`、`DEFAULT_B`、`DEFAULT_RRF_K`、`DEFAULT_CANDIDATE_K`、`DEFAULT_MAX_CHARS` 等）全部保留并指向同一配置，旧导入方式继续有效。
- 配置对象为冻结 dataclass（赋值抛 `FrozenInstanceError`），不可被意外修改；显式传入的函数参数仍然优先于默认配置。
- 修改默认值只需改 `src/config.py` 一处；`src/config.py` 仅依赖标准库，无循环依赖。

## 文档重复检测与幂等导入

- 每份 PDF 导入时记录文件二进制内容的 SHA-256（Manifest 与 SQLite 均保存）。
- `DocumentManager.import_pdf()` 在解析前先按 SHA-256 查询：内容相同（哪怕文件名不同）直接返回 `status="skipped"`、`duplicate_of=已有 document_id`，不重复解析、清洗、分块、Embedding、落盘与登记。
- SQLite 登记使用 `register_document_if_new()`（`BEGIN IMMEDIATE` 原子「检查+插入」），并发导入同一文件时最多产生一次登记，冗余临时产物自动清理。
- 批量导入自动跳过库内重复与批内重复文件（`skipped_count` 统计）；全部文件均重复时不加载 Embedding 模型。
- 注意：去重基于文件字节内容，非文本语义相似度——显示内容相同但字节不同的 PDF 不会被判为重复。

## 检索评估

### 评估集

- `operating_systems_retrieval_eval.json`：基于《操作系统基础教程》样本 PDF（40 个文本块）构建，共 30 道题，覆盖概念定义、原理解释、方法步骤、比较辨析、条件应用 5 类问题（每类 6 题）。
- 相关性标注采用三级体系：`2` 高度相关（核心证据）、`1` 部分相关（辅助信息）、`0` 不相关，标注均基于真实解析分块后的 `chunk_id`。
- `svm_retrieval_eval.json`：SVM 公式密集型挑战集，用于检验检索对公式密集文档的鲁棒性（建设中）。

### 评估指标

| 指标 | 含义 |
|---|---|
| Recall@K | 前 K 个结果命中相关块的比例，衡量找回内容的完整度 |
| MRR | 第一个相关块排名的倒数均值，衡量首个相关结果的位置 |
| nDCG@K | 归一化折损累计增益，区分高相关与部分相关的排序质量 |

### 当前实验结果

> 数据来源说明：以下数字为历史实验的实测记录，出自本地报告 `outputs/evaluation/retrieval_comparison_report.json`——该文件与样本数据均**未随仓库提供**，以下数字不代表新克隆仓库开箱可复现；复现需先按第 5 节准备数据并运行 `compare_retrieval`。

操作系统评估集上三种方法的对比（本地历史报告）：

| 方法 | Recall@5 | MRR | nDCG@5 |
|---|---|---|---|
| BGE 向量检索 | 0.9167 | 0.8667 | 0.8601 |
| BM25 关键词检索 | 0.9500 | 0.9500 | 0.9279 |
| Hybrid（RRF 融合） | **0.9667** | 0.9444 | **0.9288** |

Hybrid 与两个基线的逐题 nDCG 比较（30 题）：

| 对比 | 胜 | 平 | 负 |
|---|---|---|---|
| Hybrid vs BGE | 7 | 22 | 1 |
| Hybrid vs BM25 | 5 | 20 | 5 |

## 回答质量评估

### 引用验证

RAG 主流程在生成回答后自动执行引用验证（`citation_validator.py`）：检查回答中出现的 `[E1]` 形式引用编号是否都对应真实检索证据，结果记录在 `ask()` 返回的 `citation_check` 字段中：

| 状态 | 含义 |
|---|---|
| `valid` | 回答包含引用且编号全部合法 |
| `invalid` | 存在不存在的证据编号 |
| `missing` | 回答未包含任何引用 |
| `not_applicable` | 无可用证据、未生成回答 |

引用验证只检查编号合法性，不判断引用内容是否真正支持结论（该任务由忠实度评估完成）。

### 忠实度评估

`faithfulness_evaluator.py` 使用独立的 LLM 评判模型：将回答拆分为可独立核验的事实陈述（claims），逐条对照检索证据判断是否支持，计算：

```text
Faithfulness Score = 得到证据支持的事实陈述数 / 事实陈述总数
```

- 评估模型与生成模型分离（生成用 DeepSeek，评估用 OpenAI 兼容模型），避免自评自答。
- 评估模型必须只返回 JSON（`claim` / `supported` / `evidence_ids` / `reason`），解析器会校验字段类型与证据编号真实性。
- 无证据时不调用评估模型；回答中没有事实陈述时不计算分数。

### 负向测试

为验证评估模型的可靠性，提供负向测试脚本：读取一次 RAG 实验报告，在回答末尾人为注入一条没有文档依据的陈述，检查评估模型能否识别：

```bash
# 第一步：运行一次 RAG 问答并保存报告
python experiments/run_rag_api.py \
  --query "操作系统有哪些主要功能？" \
  --skip-faithfulness \
  --output outputs/rag_api_report.json

# 第二步：注入无依据陈述（如「每个进程必须恰好包含 8 个线程」）并重新评估
python experiments/run_faithfulness_negative.py
```

测试通过的条件：注入的陈述被标记为「不支持」，且 Faithfulness 分数低于 1.0。评估结果保存到 `outputs/faithfulness_negative_test.json`。

## 测试

```bash
pytest -q          # 或 python -m pytest -q，两种入口等价
```

共 544 项测试，覆盖文档解析、文本清理、分块、文档管理（登记、去重、幂等导入）、批量导入、多文档检索、统一配置、BM25、混合检索、评估指标、上下文构建、Prompt 构建、引用验证、LLM 客户端、忠实度评估、回答相关性评估、RAG 主流程，以及 Web API（任务生命周期、SSE、上传安全、局域网认证等）。

## 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| 一、文档处理与工程基础 | PDF 解析、文本清理、分块、JSON 数据传递、单元测试 | 已完成 |
| 二、Embedding 与语义检索 | BGE 向量化、余弦相似度、Top-K 检索 | 已完成 |
| 三、检索评估与算法对比 | 人工标注评估集、BM25/BGE/混合对比、多指标报告 | 已完成 |
| 四、RAG 与可靠问答 | 证据组织、引用约束 Prompt、LLM 回答生成、引用验证与回答质量评估 | 已完成 |
| 五、NLP 后端工程化（A1～A6） | 多文档检索、批量导入、SHA-256 去重与幂等导入、统一配置、文档同步、包结构与可编辑安装 | 已完成 |
| 六、Web 前后端工程化（W1～W8） | FastAPI Web API 层（REST/SSE/线程池任务/SQLite 观测）、React 前端平台（AI 工作台 + 运行观测中心）、局域网部署与访问认证 | 已完成 |
| 七、复杂文档理解增强 | 版面分析、OCR、表格与公式识别 | 规划中 |
| 八、计算机视觉与多模态扩展 | 图像理解、跨模态检索、多模态 RAG | 规划中 |
| 九、Agent 与高级研究 | 工具调用、自动化工作流、个性化推荐 | 规划中 |

## 开发约定

- 代码注释使用简体中文，标识符使用英文。
- 修改功能后运行相关 pytest 测试。
- 提交信息使用前缀：`feat:` / `fix:` / `test:` / `docs:` / `refactor:`。
- `data/raw`、`data/processed`、`outputs` 中的文件与 `.env` 不入库，仅保留评估集与实验代码。
