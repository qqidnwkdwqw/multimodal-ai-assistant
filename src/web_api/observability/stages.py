"""任务阶段注册表：定义各任务类型的阶段集合，供前端动态展示。

阶段集合只是展示辅助信息；观测系统允许未知 task_type 与未知
stage_name（动态扩展要求），注册表缺失时前端按通用方式渲染。
"""

from src.web_api.observability.models import (
    TASK_TYPE_BATCH_IMPORT,
    TASK_TYPE_DIRECTORY_IMPORT,
    TASK_TYPE_IMPORT,
    TASK_TYPE_RAG_ASK,
    TASK_TYPE_RAG_BATCH_EVAL,
    TASK_TYPE_RAG_EVALUATE,
    TASK_TYPE_REGISTRY_SYNC,
    TASK_TYPE_RETRIEVAL_COMPARE,
    TASK_TYPE_RETRIEVAL_EVAL,
    TASK_TYPE_SEARCH,
)

# 每个阶段：label（中文展示名）、description（职责说明）
STAGE_REGISTRY: dict[str, dict[str, dict[str, str]]] = {
    TASK_TYPE_IMPORT: {
        "validate": {
            "label": "输入校验",
            "description": "检查文件格式、计算 SHA-256 摘要。",
        },
        "duplicate_check": {
            "label": "重复检测",
            "description": "按文件内容摘要查询是否已经导入。",
        },
        "parse": {
            "label": "PDF 解析",
            "description": "提取逐页文本与文档元数据。",
        },
        "clean": {
            "label": "文本清理",
            "description": "删除页眉页脚与多余空白。",
        },
        "chunk": {
            "label": "文本分块",
            "description": "按固定窗口切分文本块并生成溯源 ID。",
        },
        "embed": {
            "label": "向量化",
            "description": "使用 Embedding 模型生成文本块向量。",
        },
        "archive": {
            "label": "归档落盘",
            "description": "保存原始 PDF 与五种 JSON 产物。",
        },
        "register": {
            "label": "SQLite 登记",
            "description": "原子登记文档元数据。",
        },
    },
    TASK_TYPE_BATCH_IMPORT: {
        "scan": {
            "label": "目录扫描",
            "description": "扫描暂存目录中的 PDF 文件。",
        },
        "file_import": {
            "label": "逐文件导入",
            "description": "每个文件一次导入，重复内容自动跳过。",
        },
    },
    TASK_TYPE_DIRECTORY_IMPORT: {
        "scan": {
            "label": "目录扫描",
            "description": "扫描服务器端目录中的 PDF 文件。",
        },
        "file_import": {
            "label": "逐文件导入",
            "description": "每个文件一次导入，重复内容自动跳过。",
        },
    },
    TASK_TYPE_SEARCH: {
        "retrieval": {
            "label": "检索",
            "description": "执行所选检索方法并返回统一结果。",
        },
        "dense_retrieval": {
            "label": "BGE 语义检索",
            "description": "查询向量化与余弦相似度计算。",
        },
        "bm25_retrieval": {
            "label": "BM25 关键词检索",
            "description": "jieba 分词与 BM25 打分。",
        },
        "rrf_fusion": {
            "label": "RRF 融合",
            "description": "对两路候选进行倒数排名融合。",
        },
    },
    TASK_TYPE_RAG_ASK: {
        "retrieval": {
            "label": "检索",
            "description": "执行所选检索方法获取证据候选。",
        },
        "context_building": {
            "label": "上下文构建",
            "description": "证据去重、编号与长度控制。",
        },
        "prompt_building": {
            "label": "Prompt 构建",
            "description": "组织回答规则与证据内容。",
        },
        "llm_generation": {
            "label": "LLM 生成",
            "description": "调用大模型生成带引用的回答。",
        },
        "citation_validation": {
            "label": "引用校验",
            "description": "检查回答中的 [E1] 引用是否合法。",
        },
        "faithfulness_evaluation": {
            "label": "忠实度评估",
            "description": "独立模型评判事实陈述是否被证据支持。",
        },
        "answer_relevance_evaluation": {
            "label": "相关性评估",
            "description": "独立模型评判回答是否解决用户问题。",
        },
    },
    TASK_TYPE_RAG_EVALUATE: {
        "faithfulness_evaluation": {
            "label": "忠实度评估",
            "description": "对已生成回答补做忠实度评估。",
        },
        "answer_relevance_evaluation": {
            "label": "相关性评估",
            "description": "对已生成回答补做相关性评估。",
        },
    },
    TASK_TYPE_RETRIEVAL_EVAL: {
        "dataset_validation": {
            "label": "数据集校验",
            "description": "检查评估集标注与语料文本块。",
        },
        "query_batch": {
            "label": "逐题检索",
            "description": "对每道题执行 BGE 检索。",
        },
        "summarize": {
            "label": "指标汇总",
            "description": "计算 Recall / MRR / nDCG 与失败分析。",
        },
        "report_export": {
            "label": "报告导出",
            "description": "保存评估报告 JSON。",
        },
    },
    TASK_TYPE_RETRIEVAL_COMPARE: {
        "dataset_validation": {
            "label": "数据集校验",
            "description": "检查评估集标注与语料一致性。",
        },
        "query_batch": {
            "label": "逐题检索",
            "description": "对每道题执行三种检索方法。",
        },
        "summarize": {
            "label": "指标汇总",
            "description": "分别汇总三种方法的评估指标。",
        },
        "report_export": {
            "label": "报告导出",
            "description": "保存对比实验报告 JSON。",
        },
    },
    TASK_TYPE_RAG_BATCH_EVAL: {
        "config_check": {
            "label": "配置校验",
            "description": "校验实验参数并生成断点配置。",
        },
        "runs_progress": {
            "label": "运行进度",
            "description": "方法 × 题目组合的完成进度。",
        },
        "summarize": {
            "label": "报告汇总",
            "description": "汇总检索、忠实度与相关性指标。",
        },
        "report_export": {
            "label": "报告导出",
            "description": "保存批量实验报告 JSON。",
        },
    },
    TASK_TYPE_REGISTRY_SYNC: {
        "scan": {
            "label": "扫描产物",
            "description": "扫描已存在 Manifest 的文档目录。",
        },
        "register": {
            "label": "登记同步",
            "description": "将未登记文档同步到 SQLite。",
        },
    },
}

# 任务类型的中文展示名
TASK_TYPE_LABELS: dict[str, str] = {
    TASK_TYPE_IMPORT: "文档导入",
    TASK_TYPE_BATCH_IMPORT: "批量导入",
    TASK_TYPE_DIRECTORY_IMPORT: "目录导入",
    TASK_TYPE_SEARCH: "检索",
    TASK_TYPE_RAG_ASK: "RAG 问答",
    TASK_TYPE_RAG_EVALUATE: "回答评估",
    TASK_TYPE_RETRIEVAL_EVAL: "检索评估",
    TASK_TYPE_RETRIEVAL_COMPARE: "检索方法对比",
    TASK_TYPE_RAG_BATCH_EVAL: "RAG 批量实验",
    TASK_TYPE_REGISTRY_SYNC: "注册库同步",
}


def get_stage_label(task_type: str, stage_name: str) -> str | None:
    """查询阶段的中文展示名，未知阶段返回 None。"""

    return STAGE_REGISTRY.get(task_type, {}).get(stage_name, {}).get(
        "label"
    )


def get_task_type_label(task_type: str) -> str | None:
    """查询任务类型的中文展示名，未知类型返回 None。"""

    return TASK_TYPE_LABELS.get(task_type)
