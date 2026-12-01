"""批量扫描 PDF 文件，并复用统一文档导入流程。"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from src.pipelines.document_ingestion import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP,
    _emit,
)
from src.retrieval.embedding import (
    BATCH_SIZE,
    DEVICE,
    MODEL_NAME,
    load_embedding_model,
)


def _validate_positive_integer(
    name: str,
    value: int,
) -> None:
    """检查参数是否为正整数。"""

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValueError(f"{name} 必须是正整数。")


def _discover_pdf_files(
    directory_path: Path,
    recursive: bool,
) -> list[Path]:
    """扫描目录并按路径排序 PDF 文件。"""

    candidates = (
        directory_path.rglob("*")
        if recursive
        else directory_path.iterdir()
    )

    pdf_paths: list[Path] = []

    for candidate in candidates:

        if candidate.is_symlink():
            continue

        if (
            candidate.is_file()
            and candidate.suffix.lower() == ".pdf"
        ):
            pdf_paths.append(candidate.resolve())

    return sorted(
        pdf_paths,
        key=lambda path: str(path).casefold(),
    )


def ingest_pdf_directory(
    directory_path: str | Path,
    document_manager: Any,
    model: Any | None = None,
    model_name: str = MODEL_NAME,
    device: str = DEVICE,
    batch_size: int = BATCH_SIZE,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
    recursive: bool = False,
    continue_on_error: bool = True,
    header_texts_by_filename: Mapping[str, set[str]] | None = None,
    event_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """批量导入目录中的 PDF，并自动跳过重复文件。

    event_callback：可选事件回调；批量层面会发出 scan 阶段事件，
    以及每个文件的 file_import 事件（携带 stage_instance_id=文件名）；
    单文件内部的阶段事件会统一附带对应文件的 stage_instance_id。
    默认 None 时行为与旧版本完全一致。
    """

    if not callable(
        getattr(document_manager, "import_pdf", None)
    ):
        raise ValueError(
            "document_manager 必须提供 import_pdf 方法。"
        )

    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("model_name 必须是非空字符串。")

    if not isinstance(device, str) or not device.strip():
        raise ValueError("device 必须是非空字符串。")

    _validate_positive_integer("batch_size", batch_size)
    _validate_positive_integer("chunk_size", chunk_size)

    if (
        isinstance(overlap, bool)
        or not isinstance(overlap, int)
        or overlap < 0
        or overlap >= chunk_size
    ):
        raise ValueError(
            "overlap 必须大于等于 0，且小于 chunk_size。"
        )

    if not isinstance(recursive, bool):
        raise ValueError("recursive 必须是布尔值。")

    if not isinstance(continue_on_error, bool):
        raise ValueError(
            "continue_on_error 必须是布尔值。"
        )

    if header_texts_by_filename is not None:

        if not isinstance(header_texts_by_filename, Mapping):
            raise ValueError(
                "header_texts_by_filename 必须是映射类型。"
            )

        for filename, headers in header_texts_by_filename.items():

            if not isinstance(filename, str) or not filename.strip():
                raise ValueError(
                    "页眉配置中的文件名必须是非空字符串。"
                )

            if (
                not isinstance(headers, set)
                or any(not isinstance(item, str) for item in headers)
            ):
                raise ValueError(
                    f"{filename} 对应的页眉配置必须是字符串集合。"
                )

    source_root = Path(directory_path).expanduser()

    if not source_root.exists():
        raise FileNotFoundError(
            f"PDF 目录不存在：{source_root}"
        )

    if not source_root.is_dir():
        raise NotADirectoryError(
            f"输入路径不是文件夹：{source_root}"
        )

    source_root = source_root.resolve()

    # 第一阶段：扫描文件。
    pdf_paths = _discover_pdf_files(
        directory_path=source_root,
        recursive=recursive,
    )

    _emit(
        event_callback,
        "scan",
        "completed",
        message="目录扫描完成。",
        data={
            "file_count": len(pdf_paths),
            "recursive": recursive,
        },
    )

    if not pdf_paths:
        return {
            "status": "completed",
            "message": "目录中没有发现 PDF 文件。",
            "source_dir": str(source_root),
            "recursive": recursive,
            "total_files": 0,
            "processed_count": 0,
            "success_count": 0,
            "skipped_count": 0,
            "failure_count": 0,
            "stopped_early": False,
            "model_info": None,
            "items": [],
        }

    # 第二阶段：准备重复检测接口。
    # 兼容没有实现 check_duplicate_pdf 的旧测试替身。
    duplicate_checker = getattr(
        document_manager,
        "check_duplicate_pdf",
        None,
    )

    if not callable(duplicate_checker):
        duplicate_checker = None

    # 不提前加载模型。
    # 只有发现真正需要导入的新文档时才加载。
    items: list[dict[str, Any]] = []
    stopped_early = False

    for index, pdf_path in enumerate(pdf_paths):

        # 单文件内部阶段事件统一附带当前文件的实例标识。
        def _make_file_callback(filename: str):
            """为单个文件包装事件回调，补充 stage_instance_id。"""

            if event_callback is None:
                return None

            def wrapped(event: dict[str, Any]) -> None:
                event_callback({
                    **event,
                    "stage_instance_id": (
                        event.get("stage_instance_id") or filename
                    ),
                })

            return wrapped

        file_callback = _make_file_callback(pdf_path.name)

        try:
            _emit(
                event_callback,
                "file_import",
                "started",
                message="开始处理文件。",
                data={"filename": pdf_path.name},
                stage_instance_id=pdf_path.name,
            )

            inspection = None

            # 第三阶段：导入前检查重复。
            if duplicate_checker is not None:

                inspection = duplicate_checker(pdf_path)

                if not isinstance(inspection, dict):
                    raise TypeError(
                        "check_duplicate_pdf 必须返回字典。"
                    )

                sha256 = inspection.get("sha256")

                if (
                    not isinstance(sha256, str)
                    or len(sha256) != 64
                ):
                    raise ValueError(
                        "重复检测没有返回合法 SHA-256。"
                    )

                existing_document = inspection.get(
                    "existing_document"
                )

                if inspection.get("duplicate"):

                    if not isinstance(existing_document, dict):
                        raise ValueError(
                            "重复检测结果缺少已有文档记录。"
                        )

                    document_id = existing_document["document_id"]

                    _emit(
                        event_callback,
                        "file_import",
                        "skipped",
                        message="内容重复，跳过导入。",
                        data={
                            "filename": pdf_path.name,
                            "document_id": document_id,
                        },
                        stage_instance_id=pdf_path.name,
                    )

                    items.append({
                        "source_path": str(pdf_path),
                        "status": "skipped",
                        "reason": "duplicate_content",
                        "document_id": document_id,
                        "duplicate_of": document_id,
                        "sha256": sha256,
                        "existing_document": existing_document,
                    })

                    continue

                if existing_document is not None:
                    raise ValueError(
                        "重复检测结果不一致。"
                    )

            # 第四阶段：只有真正需要导入时才加载模型。
            if model is None:
                model = load_embedding_model(
                    model_name=model_name,
                    device=device,
                )

            if model is None:
                raise RuntimeError(
                    "Embedding 模型加载失败。"
                )

            header_texts = set(
                (header_texts_by_filename or {}).get(
                    pdf_path.name,
                    set(),
                )
            )

            import_kwargs = {
                "pdf_path": pdf_path,
                "model": model,
                "model_name": model_name,
                "device": device,
                "batch_size": batch_size,
                "chunk_size": chunk_size,
                "overlap": overlap,
                "header_texts": header_texts,
                "event_callback": file_callback,
            }

            # 复用前面已经计算的摘要。
            if inspection is not None:
                import_kwargs["_precomputed_sha256"] = (
                    inspection["sha256"]
                )

            import_result = document_manager.import_pdf(
                **import_kwargs
            )

            if not isinstance(import_result, dict):
                raise TypeError(
                    "import_pdf 必须返回字典。"
                )

            import_status = import_result.get("status")

            if import_status == "skipped":

                _emit(
                    event_callback,
                    "file_import",
                    "skipped",
                    message="内容重复，跳过导入。",
                    data={
                        "filename": pdf_path.name,
                        "document_id": import_result.get("document_id"),
                    },
                    stage_instance_id=pdf_path.name,
                )

                items.append({
                    "source_path": str(pdf_path),
                    "status": "skipped",
                    "reason": "duplicate_content",
                    "document_id": import_result.get("document_id"),
                    "duplicate_of": import_result.get("duplicate_of"),
                    "result": import_result,
                })

            elif import_status == "completed":

                _emit(
                    event_callback,
                    "file_import",
                    "completed",
                    message="文件导入完成。",
                    data={
                        "filename": pdf_path.name,
                        "document_id": import_result.get("document_id"),
                        "chunk_count": import_result.get("chunk_count"),
                    },
                    stage_instance_id=pdf_path.name,
                )

                items.append({
                    "source_path": str(pdf_path),
                    "status": "completed",
                    "document_id": import_result.get("document_id"),
                    "result": import_result,
                })

            else:
                raise ValueError(
                    f"未知的导入状态：{import_status}"
                )

        except Exception as error:

            _emit(
                event_callback,
                "file_import",
                "failed",
                message="文件导入失败。",
                data={
                    "filename": pdf_path.name,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                },
                stage_instance_id=pdf_path.name,
            )

            items.append({
                "source_path": str(pdf_path),
                "status": "failed",
                "error_type": type(error).__name__,
                "error_message": str(error),
            })

            if not continue_on_error:
                stopped_early = index < len(pdf_paths) - 1
                break

    # 第五阶段：统计结果。
    success_count = sum(
        item["status"] == "completed"
        for item in items
    )

    skipped_count = sum(
        item["status"] == "skipped"
        for item in items
    )

    failure_count = sum(
        item["status"] == "failed"
        for item in items
    )

    if failure_count == 0:
        status = "completed"

    elif success_count + skipped_count > 0:
        status = "partial"

    else:
        status = "failed"

    model_info = None

    if model is not None:
        model_info = {
            "model_name": model_name,
            "device": str(getattr(model, "device", device)),
            "batch_size": batch_size,
        }

    return {
        "status": status,
        "source_dir": str(source_root),
        "recursive": recursive,
        "total_files": len(pdf_paths),
        "processed_count": len(items),
        "success_count": success_count,
        "skipped_count": skipped_count,
        "failure_count": failure_count,
        "stopped_early": stopped_early,
        "model_info": model_info,
        "items": items,
    }
