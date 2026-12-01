"""上传处理：分块写入、大小/数量限制与真实 PDF 校验。"""

import shutil
import uuid
from pathlib import Path
from typing import Any

from src.web_api.config import WebConfig
from src.web_api.errors import ApiError, bad_request

# 上传暂存目录允许的最大文件名长度
MAX_FILENAME_LENGTH = 200

# 分块写入缓冲区大小（1 MB）
CHUNK_SIZE = 1024 * 1024

# 文件名中不允许的字符（路径分隔与控制字符）
_FORBIDDEN_CHARS = set('/\\\x00\n\r\t')


def sanitize_filename(name: str) -> str:
    """清理客户端文件名：去除路径成分，限制长度。"""

    name = Path(name).name
    name = "".join(
        char for char in name
        if char not in _FORBIDDEN_CHARS
    )
    name = name.strip().strip(".")

    if len(name) > MAX_FILENAME_LENGTH:
        name = name[:MAX_FILENAME_LENGTH]

    return name


class UploadHandler:
    """管理上传暂存目录：保存、校验与清理。"""

    def __init__(self, config: WebConfig):
        self.config = config
        self.max_bytes = config.max_upload_mb * 1024 * 1024

    def create_staging_dir(self) -> Path:
        """创建一次上传的暂存目录（UUID 命名）。"""

        staging_dir = self.config.upload_root / uuid.uuid4().hex
        staging_dir.mkdir(parents=True, exist_ok=True)

        return staging_dir

    def save_upload(
        self,
        upload_file: Any,
        staging_dir: Path,
    ) -> dict[str, Any]:
        """将单个上传文件分块写入暂存目录。

        参数：
            upload_file：FastAPI UploadFile。
            staging_dir：本次上传的暂存目录。

        返回：
            包含原始文件名、保存路径与大小的字典。
        """

        original_name = sanitize_filename(
            upload_file.filename or "upload.pdf"
        )

        if not original_name.lower().endswith(".pdf"):
            raise ApiError(
                415,
                "invalid_pdf",
                "只接受 PDF 文件。",
            )

        saved_path = staging_dir / original_name

        # 同名冲突时追加短后缀，避免相互覆盖。
        counter = 1

        while saved_path.exists():
            saved_path = staging_dir / (
                f"{Path(original_name).stem}_{counter}.pdf"
            )
            counter += 1

        size = 0

        with saved_path.open("wb") as target:
            while True:
                chunk = upload_file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                size += len(chunk)

                if size > self.max_bytes:
                    target.close()
                    saved_path.unlink(missing_ok=True)

                    raise ApiError(
                        413,
                        "upload_too_large",
                        f"文件超过大小限制"
                        f"（{self.config.max_upload_mb} MB）。",
                    )

                target.write(chunk)

        if size == 0:
            saved_path.unlink(missing_ok=True)
            raise bad_request(
                "empty_upload",
                "上传的文件内容为空。",
            )

        return {
            "original_name": original_name,
            "saved_path": saved_path,
            "size_bytes": size,
        }

    def validate_pdf_pages(self, pdf_path: Path) -> int:
        """校验真实 PDF 内容并检查页数限制，返回页数。"""

        try:
            import pymupdf

            with pymupdf.open(pdf_path) as doc:
                page_count = len(doc)

        except Exception as error:
            raise ApiError(
                415,
                "invalid_pdf",
                "文件不是有效的 PDF，无法解析。",
                detail={"reason": type(error).__name__},
            ) from error

        if page_count > self.config.max_pdf_pages:
            raise ApiError(
                413,
                "too_many_pages",
                f"PDF 页数（{page_count}）超过限制"
                f"（{self.config.max_pdf_pages} 页）。",
            )

        return page_count

    def cleanup_staging_dir(self, staging_dir: Path) -> None:
        """删除暂存目录（忽略不存在的情况）。"""

        shutil.rmtree(staging_dir, ignore_errors=True)
