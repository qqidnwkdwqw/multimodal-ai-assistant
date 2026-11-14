
"""管理 PDF 原始文件及其 JSON 处理产物。"""

import json
import re
import shutil
from pathlib import Path
from typing import Any


DOCUMENT_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

ALLOWED_ARTIFACTS = {
    "parsed.json",
    "cleaned.json",
    "chunks.json",
    "embeddings.json",
    "manifest.json",
}


class DocumentStore:
    """统一管理文档在文件系统中的存储位置。"""

    def __init__(
        self,
        raw_root: str | Path,
        processed_root: str | Path,
    ):
        """初始化文件存储目录。

        参数：
            raw_root：原始 PDF 存储目录。
            processed_root：处理产物存储目录。
        """

        self.raw_root = Path(raw_root).expanduser().resolve()
        self.processed_root = (
            Path(processed_root).expanduser().resolve()
        )

    @staticmethod
    def _validate_document_id(document_id: str) -> None:
        """验证文档 ID，避免路径遍历。"""

        if (
            not isinstance(document_id, str)
            or not DOCUMENT_ID_PATTERN.fullmatch(document_id)
        ):
            raise ValueError("无效的 document_id。")

    @staticmethod
    def _safe_child(
        root: Path,
        relative_path: str | Path,
    ) -> Path:
        """解析子路径，并确保目标始终位于指定根目录内。"""

        relative = Path(relative_path)

        if relative.is_absolute():
            raise ValueError("不允许使用绝对路径。")

        candidate = root / relative
        resolved = candidate.resolve()

        try:
            resolved.relative_to(root)
        except ValueError as error:
            raise ValueError("目标路径超出了允许的存储目录。") from error

        # 不允许通过符号链接改变文件实际操作位置。
        if candidate.is_symlink():
            raise ValueError("不允许操作符号链接。")

        return candidate

    @staticmethod
    def _validate_stored_filename(
        document_id: str,
        stored_filename: str,
    ) -> None:
        """验证归档 PDF 文件名。"""

        if (
            not isinstance(stored_filename, str)
            or not stored_filename
            or Path(stored_filename).name != stored_filename
            or "/" in stored_filename
            or "\\" in stored_filename
            or not stored_filename.startswith(f"{document_id}_")
            or Path(stored_filename).suffix.lower() != ".pdf"
        ):
            raise ValueError("归档文件名不合法。")

    def get_document_dir(self, document_id: str) -> Path:
        """获取指定文档的处理产物目录。"""

        self._validate_document_id(document_id)

        return self._safe_child(
            self.processed_root,
            document_id,
        )

    def read_manifest(
        self,
        document_id: str,
    ) -> dict[str, Any]:
        """读取指定文档的 Manifest。"""

        self._validate_document_id(document_id)

        manifest_path = self._safe_child(
            self.processed_root,
            Path(document_id) / "manifest.json",
        )

        if not manifest_path.is_file():
            raise FileNotFoundError(
                f"Manifest 不存在：{manifest_path}"
            )

        try:
            manifest = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
        except json.JSONDecodeError as error:
            raise ValueError("Manifest JSON 格式错误。") from error

        if not isinstance(manifest, dict):
            raise ValueError("Manifest 顶层必须是字典。")

        if manifest.get("document_id") != document_id:
            raise ValueError("Manifest 中的 document_id 不匹配。")

        return manifest

    def load_artifact(
        self,
        document_id: str,
        artifact_name: str,
    ) -> dict[str, Any]:
        """读取指定文档的 JSON 处理产物。

        参数：
            document_id：文档 ID。
            artifact_name：JSON 文件名。

        返回：
            解析后的 Python 字典。
        """

        self._validate_document_id(document_id)

        if artifact_name not in ALLOWED_ARTIFACTS:
            raise ValueError(
                f"不支持的产物类型：{artifact_name}"
            )

        artifact_path = self._safe_child(
            self.processed_root,
            Path(document_id) / artifact_name,
        )

        if not artifact_path.is_file():
            raise FileNotFoundError(
                f"处理产物不存在：{artifact_path}"
            )

        try:
            result = json.loads(
                artifact_path.read_text(encoding="utf-8")
            )
        except json.JSONDecodeError as error:
            raise ValueError(
                f"JSON 文件格式错误：{artifact_name}"
            ) from error

        if not isinstance(result, dict):
            raise ValueError("JSON 文件顶层必须是字典。")

        return result

    def list_manifests(self) -> list[dict[str, Any]]:
        """扫描处理目录，获取所有有效 Manifest。"""

        if not self.processed_root.exists():
            return []

        manifests = []

        for directory in sorted(self.processed_root.iterdir()):
            if (
                not directory.is_dir()
                or directory.is_symlink()
                or not DOCUMENT_ID_PATTERN.fullmatch(directory.name)
            ):
                continue

            try:
                manifest = self.read_manifest(directory.name)
            except FileNotFoundError:
                # 不把尚未完成导入、没有 Manifest 的目录登记为文档。
                continue

            manifests.append(manifest)

        return manifests

    def delete_document(
        self,
        document_id: str,
        stored_filename: str,
    ) -> dict[str, bool]:
        """删除指定文档的原始 PDF 和全部处理产物。

        参数：
            document_id：文档 ID。
            stored_filename：Manifest 或数据库中记录的归档文件名。

        返回：
            原始文件和处理目录的删除结果。
        """

        self._validate_document_id(document_id)

        self._validate_stored_filename(
            document_id,
            stored_filename,
        )

        raw_file = self._safe_child(
            self.raw_root,
            stored_filename,
        )

        processed_dir = self.get_document_dir(document_id)

        # 先检查两个目标的类型，再执行删除。
        if raw_file.exists() and not raw_file.is_file():
            raise ValueError("原始 PDF 路径不是普通文件。")

        if processed_dir.exists() and not processed_dir.is_dir():
            raise ValueError("处理产物路径不是目录。")

        raw_deleted = False
        processed_deleted = False

        if raw_file.exists():
            raw_file.unlink()
            raw_deleted = True

        if processed_dir.exists():
            shutil.rmtree(processed_dir)
            processed_deleted = True

        return {
            "raw_file_deleted": raw_deleted,
            "processed_dir_deleted": processed_deleted,
        }
