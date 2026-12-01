"""导入观测辅助：从已落盘的导入产物反推各阶段摘要。

正常导入路径中，阶段事件由 AI 核心的可选 event_callback 实时发出；
本模块用于构建任务 result_summary 与核对产物完整性，
不对事件时间做任何事后伪造。
"""

from typing import Any


def build_import_artifact_summary(
    document_manager: Any,
    document_id: str,
) -> dict[str, Any]:
    """读取一份已登记文档的产物，汇总各处理阶段的统计信息。

    参数：
        document_manager：DocumentManager 实例。
        document_id：文档 ID。

    返回：
        阶段摘要字典；某产物缺失时对应键为 None。
    """

    summary: dict[str, Any] = {}

    parsed = _try_load(document_manager, document_id, "parsed.json")
    cleaned = _try_load(document_manager, document_id, "cleaned.json")
    chunks = _try_load(document_manager, document_id, "chunks.json")
    embeddings = _try_load(document_manager, document_id, "embeddings.json")
    manifest = _try_load(document_manager, document_id, "manifest.json")

    summary["parse"] = (
        {
            "page_count": len(parsed["pages"]),
            "total_chars": sum(
                page["char_count"] for page in parsed["pages"]
            ),
        }
        if parsed is not None
        else None
    )

    summary["clean"] = (
        {
            "chars_before": sum(
                page["char_count"] for page in parsed["pages"]
            ),
            "chars_after": sum(
                page["char_count"] for page in cleaned["pages"]
            ),
        }
        if parsed is not None and cleaned is not None
        else None
    )

    if chunks is not None:
        chunk_lengths = [
            chunk["char_count"]
            for chunk in chunks.get("chunks", [])
        ]
        summary["chunk"] = {
            "chunk_count": chunks.get("chunk_count", 0),
            "chunk_settings": chunks.get("chunk_settings"),
            "min_chunk_chars": min(chunk_lengths) if chunk_lengths else 0,
            "max_chunk_chars": max(chunk_lengths) if chunk_lengths else 0,
        }
    else:
        summary["chunk"] = None

    summary["embed"] = (
        embeddings.get("embedding_info")
        if embeddings is not None
        else None
    )

    summary["archive"] = (
        {
            "stored_filename": manifest["stored_filename"],
            "artifact_files": manifest.get("artifact_files"),
            "sha256": manifest.get("sha256"),
            "status": manifest.get("status"),
        }
        if manifest is not None
        else None
    )

    return summary


def _try_load(
    document_manager: Any,
    document_id: str,
    artifact_name: str,
) -> dict[str, Any] | None:
    """尝试读取产物，缺失或损坏时返回 None。"""

    try:
        result = document_manager.get_artifact(
            document_id,
            artifact_name,
        )

        if not isinstance(result, dict):
            return None

        return result

    except (KeyError, FileNotFoundError, ValueError):
        return None
