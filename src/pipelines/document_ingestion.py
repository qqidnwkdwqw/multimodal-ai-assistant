"""统一编排 PDF 解析、清洗、分块和 Embedding 流程。"""

import hashlib
import json
import re
import shutil
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.config import DEFAULT_CONFIG
from src.document_parser.pdf_parser import parse_pdf
from src.document_parser.text_cleaner import clean_document
from src.document_parser.text_chunker import chunk_document
from src.retrieval.embedding import (
    BATCH_SIZE,
    DEVICE,
    MODEL_NAME,
    embed_chunks,
    load_embedding_model,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_RAW_ROOT = PROJECT_ROOT / "data" / "raw"

DEFAULT_PROCESSED_ROOT = (
    PROJECT_ROOT / "data" / "processed" / "documents"
)

DEFAULT_CHUNK_SIZE = DEFAULT_CONFIG.chunking.chunk_size
DEFAULT_OVERLAP = DEFAULT_CONFIG.chunking.overlap


def calculate_sha256(file_path: str | Path) -> str:
    """计算文件 SHA-256。

    使用分块读取，避免一次性将整个 PDF 加载到内存。
    """

    digest = hashlib.sha256()

    with Path(file_path).open("rb") as file_handle:
        for block in iter(
            lambda: file_handle.read(1024 * 1024),
            b"",
        ):
            digest.update(block)

    return digest.hexdigest()


def _calculate_sha256(file_path: Path) -> str:
    """兼容旧内部函数调用。"""

    return calculate_sha256(file_path)


def _save_json(path: Path, data: dict[str, Any]) -> None:
    """将字典保存为 UTF-8 JSON 文件。"""

    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _emit(
    callback: Callable[[dict[str, Any]], None] | None,
    stage: str,
    event_type: str,
    message: str | None = None,
    data: dict[str, Any] | None = None,
    stage_instance_id: str | None = None,
) -> None:
    """调用可选事件回调；未提供回调时不产生任何行为。

    事件字典结构（观测约定）：
        stage：阶段名，如 parse / clean / chunk / embed。
        event_type：started / progress / completed / failed / skipped。
        message：可选的人类可读说明。
        data：可选的阶段摘要数据（保持小体积）。
        stage_instance_id：批量任务中的实例标识（如文件名）。

    该回调与任何 Web 对象无关，传入普通 Python 函数即可。
    """

    if callback is None:
        return

    callback({
        "stage": stage,
        "event_type": event_type,
        "message": message,
        "data": data,
        "stage_instance_id": stage_instance_id,
    })


def ingest_pdf(
    pdf_path: str | Path,
    model: Any | None = None,
    model_name: str = MODEL_NAME,
    device: str = DEVICE,
    batch_size: int = BATCH_SIZE,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
    header_texts: set[str] | None = None,
    raw_root: str | Path = DEFAULT_RAW_ROOT,
    processed_root: str | Path = DEFAULT_PROCESSED_ROOT,
    sha256: str | None = None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """导入一份 PDF：解析、清洗、分块、向量化并保存全部产物。

    参数：
        pdf_path：待导入的 PDF 文件路径。
        model：已加载的 Embedding 模型；不传时自动加载，
            便于批量导入时复用同一个模型。
        model_name：Embedding 模型名称。
        device：模型运行设备。
        batch_size：向量化的批处理数量。
        chunk_size：文本块最大字符数。
        overlap：相邻文本块重叠字符数。
        header_texts：需要清理的页眉集合；默认空集合，
            避免误删新 PDF 中的正常正文。
        raw_root：原始 PDF 归档目录。
        processed_root：处理产物保存目录。
        sha256：预计算的文件摘要（可复用上层计算结果）。
        event_callback：可选事件回调，接收包含 stage、
            event_type、message、data、stage_instance_id 的字典；
            默认 None 时行为与旧版本完全一致。

    返回：
        包含文档 ID、文件摘要、归档路径、产物路径和
        运行配置的导入结果字典。
    """

    # 检查输入文件，避免后续步骤无意义执行
    source_path = Path(pdf_path).expanduser().resolve()

    if not source_path.is_file():
        raise FileNotFoundError(
            f"PDF 文件不存在：{source_path}"
        )

    if source_path.suffix.lower() != ".pdf":
        raise ValueError(f"文件不是 PDF：{source_path}")

    raw_dir = Path(raw_root).expanduser().resolve()
    processed_root_path = (
        Path(processed_root).expanduser().resolve()
    )

    # 每次导入生成独立 UUID，同名 PDF 也不会发生 ID 冲突
    document_id = uuid4().hex

    # 优先复用上层已经计算的 SHA-256。
    # 直接调用 ingest_pdf() 时仍然自动计算。
    if sha256 is None:
        sha256_hex = calculate_sha256(source_path)
    else:
        if (
            not isinstance(sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", sha256)
        ):
            raise ValueError(
                "sha256 必须是 64 位小写十六进制字符串。"
            )

        sha256_hex = sha256

    # 输入检查与摘要计算完成
    _emit(
        event_callback,
        "validate",
        "completed",
        message="输入检查与 SHA-256 计算完成。",
        data={
            "filename": source_path.name,
            "size_bytes": source_path.stat().st_size,
            "sha256": sha256_hex,
            "document_id": document_id,
        },
    )

    # 第一步：解析 PDF
    _emit(
        event_callback,
        "parse",
        "started",
        message="开始解析 PDF 文本。",
    )

    parsed_result = parse_pdf(source_path)

    # 拒绝没有任何可提取文本的 PDF（空 PDF 或纯扫描件）
    if not parsed_result["pages"] or all(
        page["is_empty"] for page in parsed_result["pages"]
    ):
        raise ValueError("PDF 不包含任何可提取的文本。")

    _emit(
        event_callback,
        "parse",
        "completed",
        message="PDF 解析完成。",
        data={
            "page_count": len(parsed_result["pages"]),
            "total_chars": sum(
                page["char_count"]
                for page in parsed_result["pages"]
            ),
        },
    )

    # 第二步：清理页眉页脚
    # 新流水线默认传入空页眉集合，不误删正文；
    # 需要清理特定页眉时由调用方通过参数传入
    if header_texts is None:
        header_texts = set()

    _emit(
        event_callback,
        "clean",
        "started",
        message="开始清理页眉页脚与多余空白。",
    )

    cleaned_result = clean_document(
        parsed_result,
        header_texts=header_texts,
    )

    _emit(
        event_callback,
        "clean",
        "completed",
        message="文本清理完成。",
        data={
            "chars_before": sum(
                page["char_count"]
                for page in parsed_result["pages"]
            ),
            "chars_after": sum(
                page["char_count"]
                for page in cleaned_result["pages"]
            ),
        },
    )

    # 第三步：使用本次导入的文档 ID 分块
    _emit(
        event_callback,
        "chunk",
        "started",
        message="开始文本分块。",
    )

    chunk_result = chunk_document(
        cleaned_result,
        chunk_size=chunk_size,
        overlap=overlap,
        document_id=document_id,
    )

    # 清洗后可能没有任何可用文本块
    if chunk_result["chunk_count"] == 0:
        raise ValueError("PDF 清洗分块后没有可用文本。")

    _emit(
        event_callback,
        "chunk",
        "completed",
        message="文本分块完成。",
        data={
            "chunk_count": chunk_result["chunk_count"],
            "chunk_size": chunk_size,
            "overlap": overlap,
        },
    )

    # 第四步：向量化文本块
    # 支持复用外部已加载的模型，避免每次导入都重新加载 BGE
    _emit(
        event_callback,
        "embed",
        "started",
        message="开始文本块向量化。",
    )

    if model is None:
        model = load_embedding_model(
            model_name=model_name,
            device=device,
        )

    embedding_result = embed_chunks(
        chunk_result=chunk_result,
        model=model,
        model_name=model_name,
        batch_size=batch_size,
    )

    _emit(
        event_callback,
        "embed",
        "completed",
        message="向量化完成。",
        data={
            "model_name": embedding_result["embedding_info"][
                "model_name"
            ],
            "embedding_dimension": embedding_result[
                "embedding_info"
            ]["embedding_dimension"],
            "batch_size": batch_size,
            "chunk_count": embedding_result["chunk_count"],
        },
    )

    # 第五步：保存原始文件和全部处理产物
    _emit(
        event_callback,
        "archive",
        "started",
        message="开始归档原始文件与处理产物。",
    )

    raw_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{document_id}_{source_path.name}"
    stored_path = shutil.copy2(
        source_path,
        raw_dir / stored_name,
    )

    document_dir = processed_root_path / document_id
    document_dir.mkdir(parents=True, exist_ok=True)

    artifact_paths = {
        "parsed.json": document_dir / "parsed.json",
        "cleaned.json": document_dir / "cleaned.json",
        "chunks.json": document_dir / "chunks.json",
        "embeddings.json": document_dir / "embeddings.json",
        "manifest.json": document_dir / "manifest.json",
    }

    _save_json(artifact_paths["parsed.json"], parsed_result)
    _save_json(artifact_paths["cleaned.json"], cleaned_result)
    _save_json(artifact_paths["chunks.json"], chunk_result)
    _save_json(artifact_paths["embeddings.json"], embedding_result)

    imported_at = datetime.now(timezone.utc).isoformat()

    manifest = {
        "document_id": document_id,
        "original_filename": source_path.name,
        "stored_filename": stored_name,
        "source_path": str(source_path),
        "sha256": sha256_hex,
        "imported_at": imported_at,
        "status": "completed",
        "settings": {
            "chunk_size": chunk_size,
            "overlap": overlap,
            "model_name": model_name,
            "device": str(model.device),
            "batch_size": batch_size,
        },
        "artifact_files": sorted(
            path.name for path in artifact_paths.values()
        ),
        "page_count": len(cleaned_result["pages"]),
        "chunk_count": embedding_result["chunk_count"],
    }

    # 清单最后写入，前面步骤全部成功后才有成功标记
    _save_json(artifact_paths["manifest.json"], manifest)

    _emit(
        event_callback,
        "archive",
        "completed",
        message="归档完成，Manifest 已写入。",
        data={
            "document_id": document_id,
            "stored_filename": stored_name,
            "artifact_count": len(artifact_paths),
        },
    )

    return {
        "status": "completed",
        "document_id": document_id,
        "original_filename": source_path.name,
        "stored_filename": stored_name,
        "raw_file_path": str(stored_path),
        "processed_dir": str(document_dir),
        "artifact_paths": {
            name: str(path)
            for name, path in artifact_paths.items()
        },
        "sha256": sha256_hex,
        "imported_at": imported_at,
        "chunk_count": embedding_result["chunk_count"],
        "embedding_info": embedding_result["embedding_info"],
    }
