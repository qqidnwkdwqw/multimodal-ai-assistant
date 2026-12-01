"""会话存储：SQLite 保存对话会话与消息（与观测库同文件不同表）。"""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from src.web_api.observability.models import now_utc_iso


class SessionStore:
    """管理 RAG 对话会话与消息。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path, timeout=30)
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
        """创建会话与消息表。"""

        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")

            connection.execute("""
                CREATE TABLE IF NOT EXISTS rag_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_sessions_updated
                ON rag_sessions(updated_at DESC)
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS rag_messages (
                    message_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    job_id TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_messages_session
                ON rag_messages(session_id, created_at ASC)
            """)

    def create_session(self, title: str = "新会话") -> dict[str, Any]:
        """创建会话。"""

        session_id = uuid.uuid4().hex
        now = now_utc_iso()

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO rag_sessions (
                    session_id, title, created_at, updated_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (session_id, title.strip() or "新会话", now, now),
            )

        return self.get_session(session_id)

    def list_sessions(
        self,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        """分页查询会话列表。"""

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT s.*, COUNT(m.message_id) AS message_count
                FROM rag_sessions AS s
                LEFT JOIN rag_messages AS m
                    ON m.session_id = s.session_id
                GROUP BY s.session_id
                ORDER BY s.updated_at DESC, s.session_id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()

            total = connection.execute(
                "SELECT COUNT(*) FROM rag_sessions"
            ).fetchone()[0]

        items = []

        for row in rows:
            item = dict(row)
            item["message_count"] = int(item["message_count"])
            items.append(item)

        return {
            "items": items,
            "total": int(total),
            "offset": offset,
            "limit": limit,
        }

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """查询会话详情（含消息）。"""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM rag_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()

            if row is None:
                return None

            message_rows = connection.execute(
                """
                SELECT * FROM rag_messages
                WHERE session_id = ?
                ORDER BY created_at ASC, message_id ASC
                """,
                (session_id,),
            ).fetchall()

        result = dict(row)
        result["messages"] = [dict(item) for item in message_rows]
        result["message_count"] = len(result["messages"])

        return result

    def update_title(self, session_id: str, title: str) -> bool:
        """更新会话标题。"""

        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE rag_sessions
                SET title = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (title.strip(), now_utc_iso(), session_id),
            )

            return cursor.rowcount > 0

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        job_id: str | None = None,
    ) -> dict[str, Any] | None:
        """向会话追加一条消息。"""

        session = self.get_session(session_id)

        if session is None:
            return None

        message_id = uuid.uuid4().hex
        now = now_utc_iso()

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO rag_messages (
                    message_id, session_id, role, content, job_id,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (message_id, session_id, role, content, job_id, now),
            )

            connection.execute(
                """
                UPDATE rag_sessions
                SET updated_at = ?
                WHERE session_id = ?
                """,
                (now, session_id),
            )

        return {
            "message_id": message_id,
            "session_id": session_id,
            "role": role,
            "content": content,
            "job_id": job_id,
            "created_at": now,
        }

    def delete_session(self, session_id: str) -> bool:
        """删除会话及其消息。"""

        with self._connection() as connection:
            connection.execute(
                "DELETE FROM rag_messages WHERE session_id = ?",
                (session_id,),
            )

            cursor = connection.execute(
                "DELETE FROM rag_sessions WHERE session_id = ?",
                (session_id,),
            )

            return cursor.rowcount > 0
