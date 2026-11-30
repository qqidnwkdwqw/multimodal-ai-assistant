
"""使用 SQLite 管理已导入 PDF 文档的元数据。"""

import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


DOCUMENT_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class DocumentRegistry:
    """管理文档登记、查询、分页和删除。"""

    def __init__(self, db_path: str | Path):
        """初始化数据库。

        参数：
            db_path：SQLite 数据库文件路径。
        """

        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """创建数据库连接，并统一管理事务和连接关闭。"""

        connection = sqlite3.connect(
            self.db_path,
            timeout=30,
        )
        connection.row_factory = sqlite3.Row

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        """创建文档表和查询索引。"""

        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")

            connection.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    imported_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    settings_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_documents_imported_at
                ON documents(imported_at DESC)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_documents_sha256
                ON documents(sha256)
            """)

    @staticmethod
    def _validate_document_id(document_id: str) -> None:
        """检查文档 ID 格式。"""

        if (
            not isinstance(document_id, str)
            or not DOCUMENT_ID_PATTERN.fullmatch(document_id)
        ):
            raise ValueError("document_id 必须是 32 位小写十六进制字符串。")

    @staticmethod
    def _validate_sha256(sha256: str) -> None:
        """检查 SHA-256 是否为合法的 64 位十六进制字符串。"""

        if (
            not isinstance(sha256, str)
            or not SHA256_PATTERN.fullmatch(sha256)
        ):
            raise ValueError(
                "sha256 必须是 64 位小写十六进制字符串。"
            )

    @staticmethod
    def _validate_manifest(manifest: dict[str, Any]) -> None:
        """检查 Manifest 是否包含合法的登记信息。"""

        if not isinstance(manifest, dict):
            raise ValueError("manifest 必须是字典。")

        document_id = manifest.get("document_id")
        DocumentRegistry._validate_document_id(document_id)

        required_strings = (
            "original_filename",
            "stored_filename",
            "sha256",
            "imported_at",
        )

        for field in required_strings:
            value = manifest.get(field)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Manifest 缺少有效字段：{field}")

        stored_filename = manifest["stored_filename"]

        if (
            Path(stored_filename).name != stored_filename
            or "/" in stored_filename
            or "\\" in stored_filename
            or not stored_filename.startswith(f"{document_id}_")
            or Path(stored_filename).suffix.lower() != ".pdf"
        ):
            raise ValueError("stored_filename 格式不合法。")

        if not SHA256_PATTERN.fullmatch(manifest["sha256"]):
            raise ValueError("sha256 必须是 64 位十六进制字符串。")

        if manifest.get("status") != "completed":
            raise ValueError("当前只允许登记已完成的文档。")

        for field in ("page_count", "chunk_count"):
            value = manifest.get(field)

            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
            ):
                raise ValueError(f"{field} 必须是非负整数。")

        settings = manifest.get("settings", {})

        if not isinstance(settings, dict):
            raise ValueError("settings 必须是字典。")

    def register_document(self, manifest: dict[str, Any]) -> bool:
        """根据 Manifest 登记文档。

        参数：
            manifest：document_ingestion.py 生成的 Manifest。

        返回：
            True：新登记成功。
            False：该 document_id 已经存在。
        """

        self._validate_manifest(manifest)

        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO documents (
                    document_id,
                    original_filename,
                    stored_filename,
                    sha256,
                    imported_at,
                    status,
                    page_count,
                    chunk_count,
                    settings_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest["document_id"],
                    manifest["original_filename"],
                    manifest["stored_filename"],
                    manifest["sha256"],
                    manifest["imported_at"],
                    manifest["status"],
                    manifest["page_count"],
                    manifest["chunk_count"],
                    json.dumps(
                        manifest.get("settings", {}),
                        ensure_ascii=False,
                    ),
                ),
            )

            return cursor.rowcount == 1

    def register_document_if_new(
        self,
        manifest: dict[str, Any],
    ) -> dict[str, Any]:
        """原子检查 SHA-256 并登记新文档。

        参数：
            manifest：完整的文档 Manifest。

        返回：
            registered=True：
                新文档登记成功。

            registered=False：
                相同 SHA-256 的文档已经存在，
                existing_document 返回已有文档。

        使用 BEGIN IMMEDIATE 保证检查和插入过程
        在 SQLite 写事务中串行执行。
        """

        self._validate_manifest(manifest)

        with self._connection() as connection:

            # 先获取写事务锁，避免并发检查与登记产生竞争。
            connection.execute("BEGIN IMMEDIATE")

            # 在同一个事务中再次检查文件内容。
            existing_row = connection.execute(
                """
                SELECT *
                FROM documents
                WHERE sha256 = ?
                ORDER BY imported_at ASC, document_id ASC
                LIMIT 1
                """,
                (manifest["sha256"],),
            ).fetchone()

            if existing_row is not None:
                return {
                    "registered": False,
                    "existing_document": self._row_to_dict(
                        existing_row
                    ),
                }

            cursor = connection.execute(
                """
                INSERT INTO documents (
                    document_id,
                    original_filename,
                    stored_filename,
                    sha256,
                    imported_at,
                    status,
                    page_count,
                    chunk_count,
                    settings_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest["document_id"],
                    manifest["original_filename"],
                    manifest["stored_filename"],
                    manifest["sha256"],
                    manifest["imported_at"],
                    manifest["status"],
                    manifest["page_count"],
                    manifest["chunk_count"],
                    json.dumps(
                        manifest.get("settings", {}),
                        ensure_ascii=False,
                    ),
                ),
            )

            if cursor.rowcount != 1:
                raise RuntimeError(
                    "新文档登记失败，数据库没有插入记录。"
                )

            return {
                "registered": True,
                "existing_document": None,
            }

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        """将数据库记录转换为 Python 字典。"""

        result = dict(row)

        result["settings"] = json.loads(
            result.pop("settings_json")
        )

        return result

    def get_document(
        self,
        document_id: str,
    ) -> dict[str, Any] | None:
        """根据 ID 查询单份文档。"""

        self._validate_document_id(document_id)

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM documents
                WHERE document_id = ?
                """,
                (document_id,),
            ).fetchone()

        if row is None:
            return None

        return self._row_to_dict(row)

    def find_document_by_sha256(
        self,
        sha256: str,
    ) -> dict[str, Any] | None:
        """根据文件 SHA-256 查询已经登记的文档。

        参数：
            sha256：原始 PDF 文件的 SHA-256。

        返回：
            找到时返回文档记录；
            没有找到时返回 None。

        如果历史数据中已经存在多份相同 SHA-256 的文档，
        固定返回最早登记的一份，保证查询结果稳定。
        """

        self._validate_sha256(sha256)

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM documents
                WHERE sha256 = ?
                ORDER BY imported_at ASC, document_id ASC
                LIMIT 1
                """,
                (sha256,),
            ).fetchone()

        if row is None:
            return None

        return self._row_to_dict(row)

    def list_documents(
        self,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """分页查询文档列表。"""

        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit 必须是正整数。")

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset 必须是非负整数。")

        if status is not None and status != "completed":
            raise ValueError("当前支持的状态只有 completed。")

        sql = "SELECT * FROM documents"
        parameters: list[Any] = []

        if status is not None:
            sql += " WHERE status = ?"
            parameters.append(status)

        sql += """
            ORDER BY imported_at DESC, document_id DESC
            LIMIT ? OFFSET ?
        """

        parameters.extend([limit, offset])

        with self._connection() as connection:
            rows = connection.execute(
                sql,
                parameters,
            ).fetchall()

        return [
            self._row_to_dict(row)
            for row in rows
        ]

    def count_documents(
        self,
        status: str | None = None,
    ) -> int:
        """统计文档数量。"""

        if status is not None and status != "completed":
            raise ValueError("当前支持的状态只有 completed。")

        sql = "SELECT COUNT(*) FROM documents"
        parameters = ()

        if status is not None:
            sql += " WHERE status = ?"
            parameters = (status,)

        with self._connection() as connection:
            result = connection.execute(
                sql,
                parameters,
            ).fetchone()

        return int(result[0])

    def delete_document(self, document_id: str) -> bool:
        """删除文档登记记录，不直接删除磁盘文件。"""

        self._validate_document_id(document_id)

        with self._connection() as connection:
            cursor = connection.execute(
                """
                DELETE FROM documents
                WHERE document_id = ?
                """,
                (document_id,),
            )

            return cursor.rowcount > 0
