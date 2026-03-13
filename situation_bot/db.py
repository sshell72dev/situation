from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from situation_bot import constants


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS daily_situations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    type TEXT NOT NULL,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    situation_id INTEGER NOT NULL,
                    session_uid TEXT NOT NULL UNIQUE,
                    status INTEGER NOT NULL DEFAULT 0,
                    questions_json TEXT NOT NULL,
                    current_index INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    session_uid TEXT NOT NULL,
                    question_index INTEGER NOT NULL,
                    question_text TEXT NOT NULL,
                    answer_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(session_uid, question_index)
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    chat_id INTEGER PRIMARY KEY,
                    timezone TEXT,
                    utc_offset_minutes INTEGER,
                    my_personality TEXT,
                    my_personality_collect_enabled INTEGER NOT NULL DEFAULT 0,
                    name TEXT,
                    birth_year INTEGER,
                    location TEXT,
                    recovery_program TEXT,
                    about_me TEXT
                );

                CREATE TABLE IF NOT EXISTS ai_cache (
                    cache_key TEXT PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    request_type TEXT NOT NULL,
                    response_text TEXT,
                    lock_until TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    request_type TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._ensure_column(conn, "user_settings", "utc_offset_minutes", "INTEGER")
            self._ensure_column(conn, "user_settings", "birth_year", "INTEGER")
            self._ensure_column(conn, "user_settings", "location", "TEXT")
            self._ensure_column(conn, "user_settings", "recovery_program", "TEXT")
            self._ensure_column(conn, "user_settings", "about_me", "TEXT")

    def _ensure_column(
        self,
        conn: sqlite3.Connection,
        table_name: str,
        column_name: str,
        column_type: str,
    ) -> None:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        existing_columns = {row["name"] for row in rows}
        if column_name in existing_columns:
            return
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")

    def _row_to_dict(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def ensure_user_settings(self, chat_id: int, *, name: str | None = None) -> dict[str, Any]:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM user_settings WHERE chat_id = ?",
                (chat_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO user_settings (
                        chat_id,
                        timezone,
                        utc_offset_minutes,
                        my_personality,
                        my_personality_collect_enabled,
                        name,
                        birth_year,
                        location,
                        recovery_program,
                        about_me
                    )
                    VALUES (?, NULL, NULL, '', 0, ?, NULL, NULL, NULL, NULL)
                    """,
                    (chat_id, name),
                )
                row = conn.execute(
                    "SELECT * FROM user_settings WHERE chat_id = ?",
                    (chat_id,),
                ).fetchone()

        result = self._row_to_dict(row)
        assert result is not None
        return result

    def get_user_settings(self, chat_id: int) -> dict[str, Any]:
        settings = self.ensure_user_settings(chat_id)
        return settings

    def update_user_settings(self, chat_id: int, **fields: Any) -> dict[str, Any]:
        if not fields:
            return self.get_user_settings(chat_id)

        self.ensure_user_settings(chat_id)
        columns = ", ".join(f"{key} = ?" for key in fields)
        values = list(fields.values()) + [chat_id]
        with self.connection() as conn:
            conn.execute(
                f"UPDATE user_settings SET {columns} WHERE chat_id = ?",
                values,
            )
            row = conn.execute(
                "SELECT * FROM user_settings WHERE chat_id = ?",
                (chat_id,),
            ).fetchone()

        result = self._row_to_dict(row)
        assert result is not None
        return result

    def create_situation(self, chat_id: int, entry_type: str, text: str) -> dict[str, Any]:
        created_at = utc_now_iso()
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO daily_situations (chat_id, type, text, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (chat_id, entry_type, text, created_at),
            )
            row = conn.execute(
                "SELECT * FROM daily_situations WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        result = self._row_to_dict(row)
        assert result is not None
        return result

    def get_situation(self, situation_id: int) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM daily_situations WHERE id = ?",
                (situation_id,),
            ).fetchone()
        return self._row_to_dict(row)

    def get_latest_open_session_for_situation(
        self, chat_id: int, situation_id: int
    ) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM sessions
                WHERE chat_id = ? AND situation_id = ? AND status IN (?, ?)
                ORDER BY id DESC
                LIMIT 1
                """,
                (
                    chat_id,
                    situation_id,
                    constants.SESSION_STATUS_NEW,
                    constants.SESSION_STATUS_IN_PROGRESS,
                ),
            ).fetchone()
        return self._row_to_dict(row)

    def create_session(
        self,
        chat_id: int,
        situation_id: int,
        questions: list[str],
        *,
        status: int = constants.SESSION_STATUS_NEW,
        current_index: int = 0,
    ) -> dict[str, Any]:
        created_at = utc_now_iso()
        session_uid = uuid.uuid4().hex[:16]
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sessions (
                    chat_id,
                    situation_id,
                    session_uid,
                    status,
                    questions_json,
                    current_index,
                    created_at,
                    completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    chat_id,
                    situation_id,
                    session_uid,
                    status,
                    json.dumps(questions, ensure_ascii=False),
                    current_index,
                    created_at,
                ),
            )
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()

        result = self._row_to_dict(row)
        assert result is not None
        return self._inflate_session(result)

    def get_session(self, session_uid: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_uid = ?",
                (session_uid,),
            ).fetchone()
        data = self._row_to_dict(row)
        return self._inflate_session(data) if data else None

    def _inflate_session(self, data: dict[str, Any]) -> dict[str, Any]:
        questions_json = data.get("questions_json") or "[]"
        try:
            data["questions"] = json.loads(questions_json)
        except json.JSONDecodeError:
            data["questions"] = []
        return data

    def update_session(
        self,
        session_uid: str,
        *,
        status: int | None = None,
        current_index: int | None = None,
        completed_at: str | None = None,
    ) -> dict[str, Any]:
        fields: list[str] = []
        values: list[Any] = []
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if current_index is not None:
            fields.append("current_index = ?")
            values.append(current_index)
        if completed_at is not None:
            fields.append("completed_at = ?")
            values.append(completed_at)
        if not fields:
            session = self.get_session(session_uid)
            assert session is not None
            return session

        values.append(session_uid)
        with self.connection() as conn:
            conn.execute(
                f"UPDATE sessions SET {', '.join(fields)} WHERE session_uid = ?",
                values,
            )
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_uid = ?",
                (session_uid,),
            ).fetchone()
        result = self._row_to_dict(row)
        assert result is not None
        return self._inflate_session(result)

    def save_answer(
        self,
        chat_id: int,
        session_uid: str,
        question_index: int,
        question_text: str,
        answer_text: str,
    ) -> dict[str, Any]:
        created_at = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO answers (
                    chat_id,
                    session_uid,
                    question_index,
                    question_text,
                    answer_text,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_uid, question_index)
                DO UPDATE SET answer_text = excluded.answer_text, created_at = excluded.created_at
                """,
                (chat_id, session_uid, question_index, question_text, answer_text, created_at),
            )
            row = conn.execute(
                """
                SELECT * FROM answers
                WHERE session_uid = ? AND question_index = ?
                """,
                (session_uid, question_index),
            ).fetchone()
        result = self._row_to_dict(row)
        assert result is not None
        return result

    def list_answers(self, session_uid: str) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM answers
                WHERE session_uid = ?
                ORDER BY question_index ASC
                """,
                (session_uid,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_sessions(
        self,
        chat_id: int,
        statuses: tuple[int, ...],
        *,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        placeholders = ", ".join("?" for _ in statuses)
        with self.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT s.*, ds.text AS situation_text
                FROM sessions s
                JOIN daily_situations ds ON ds.id = s.situation_id
                WHERE s.chat_id = ? AND s.status IN ({placeholders})
                ORDER BY s.created_at DESC
                LIMIT ?
                """,
                (chat_id, *statuses, limit),
            ).fetchall()
        result = []
        for row in rows:
            item = self._inflate_session(dict(row))
            result.append(item)
        return result

    def get_session_bundle(self, session_uid: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]] | None:
        session = self.get_session(session_uid)
        if not session:
            return None
        situation = self.get_situation(session["situation_id"])
        if not situation:
            return None
        answers = self.list_answers(session_uid)
        return session, situation, answers

    def get_ai_cache(self, cache_key: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM ai_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        return self._row_to_dict(row)

    def acquire_ai_lock(
        self,
        cache_key: str,
        *,
        chat_id: int,
        request_type: str,
        ttl_seconds: int,
    ) -> bool:
        lock_until = (datetime.now(UTC) + timedelta(seconds=ttl_seconds)).isoformat()
        now = datetime.now(UTC)
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM ai_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row:
                current_lock = parse_iso(row["lock_until"])
                if row["response_text"]:
                    return False
                if current_lock and current_lock > now:
                    return False
                conn.execute(
                    """
                    UPDATE ai_cache
                    SET chat_id = ?, request_type = ?, lock_until = ?, created_at = ?
                    WHERE cache_key = ?
                    """,
                    (chat_id, request_type, lock_until, utc_now_iso(), cache_key),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO ai_cache (
                        cache_key,
                        chat_id,
                        request_type,
                        response_text,
                        lock_until,
                        created_at
                    )
                    VALUES (?, ?, ?, NULL, ?, ?)
                    """,
                    (cache_key, chat_id, request_type, lock_until, utc_now_iso()),
                )
        return True

    def release_ai_lock(self, cache_key: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE ai_cache SET lock_until = NULL WHERE cache_key = ?",
                (cache_key,),
            )

    def save_ai_response(
        self,
        cache_key: str,
        *,
        chat_id: int,
        request_type: str,
        response_text: str,
    ) -> None:
        created_at = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO ai_cache (
                    cache_key,
                    chat_id,
                    request_type,
                    response_text,
                    lock_until,
                    created_at
                )
                VALUES (?, ?, ?, ?, NULL, ?)
                ON CONFLICT(cache_key)
                DO UPDATE SET
                    chat_id = excluded.chat_id,
                    request_type = excluded.request_type,
                    response_text = excluded.response_text,
                    lock_until = NULL,
                    created_at = excluded.created_at
                """,
                (cache_key, chat_id, request_type, response_text, created_at),
            )

    def log_ai_usage(self, chat_id: int, request_type: str) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO ai_usage (chat_id, request_type, created_at)
                VALUES (?, ?, ?)
                """,
                (chat_id, request_type, utc_now_iso()),
            )

    def count_ai_usage_today(self, chat_id: int) -> int:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM ai_usage
                WHERE chat_id = ? AND date(created_at) = date('now')
                """,
                (chat_id,),
            ).fetchone()
        return int(row["total"]) if row else 0
