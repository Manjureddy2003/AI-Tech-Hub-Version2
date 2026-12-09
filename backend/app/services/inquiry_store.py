from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Generator

from backend.app.core.config import Settings

logger = logging.getLogger(__name__)

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS consultant_inquiries (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    user_name TEXT NOT NULL,
    user_email TEXT NOT NULL,
    contact_name TEXT NOT NULL DEFAULT '',
    contact_email TEXT NOT NULL DEFAULT '',
    contact_phone TEXT NOT NULL DEFAULT '',
    conversation_json TEXT NOT NULL,
    submitted_at TEXT NOT NULL
)
"""

_INSERT_SQL_SQLITE = """
INSERT INTO consultant_inquiries
    (id, user_id, user_name, user_email, contact_name, contact_email, contact_phone, conversation_json, submitted_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_INSERT_SQL_PG = """
INSERT INTO consultant_inquiries
    (id, user_id, user_name, user_email, contact_name, contact_email, contact_phone, conversation_json, submitted_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class InquiryStore:
    """Saves consultant inquiry submissions.
    Uses PostgreSQL (Supabase) when SUPABASE_DB_URL is configured, else SQLite.
    """

    def __init__(self, settings: Settings) -> None:
        self._supabase_db_url: str | None = settings.supabase_db_url
        self._db_path = Path(settings.auth_db_path)
        self._lock = threading.Lock()
        self._is_postgres = bool(self._supabase_db_url)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        if self._is_postgres:
            try:
                self._init_db()
                logger.info("InquiryStore initialized (PostgreSQL)")
            except Exception as exc:
                logger.warning("Supabase connection failed, falling back to SQLite: %s", exc)
                self._is_postgres = False
                self._init_db()
                logger.info("InquiryStore initialized (SQLite fallback)")
        else:
            self._init_db()
            logger.info("InquiryStore initialized (SQLite)")

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(_CREATE_TABLE_SQL)
            # Migrate: add columns that may be missing in older SQLite tables
            if not self._is_postgres:
                existing = {row[1] for row in conn.execute("PRAGMA table_info(consultant_inquiries)").fetchall()}
                for col, col_type in [
                    ("contact_name", "TEXT NOT NULL DEFAULT ''"),
                    ("contact_email", "TEXT NOT NULL DEFAULT ''"),
                    ("contact_phone", "TEXT NOT NULL DEFAULT ''"),
                ]:
                    if col not in existing:
                        conn.execute(f"ALTER TABLE consultant_inquiries ADD COLUMN {col} {col_type}")

    def save(
        self,
        user_id: int,
        user_name: str,
        user_email: str,
        contact_name: str,
        contact_email: str,
        contact_phone: str,
        messages: list[dict],
    ) -> str:
        inquiry_id = uuid.uuid4().hex
        submitted_at = datetime.now(UTC).isoformat()
        params = (inquiry_id, user_id, user_name, user_email, contact_name, contact_email, contact_phone, json.dumps(messages), submitted_at)
        with self._lock:
            with self._connect() as conn:
                sql = _INSERT_SQL_PG if self._is_postgres else _INSERT_SQL_SQLITE
                conn.execute(sql, params)
        return inquiry_id

    @contextmanager
    def _connect(self) -> Generator:
        if self._is_postgres:
            import psycopg2  # type: ignore[import-untyped]
            from urllib.parse import urlparse, unquote
            parsed = urlparse(self._supabase_db_url)
            conn = psycopg2.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                user=unquote(parsed.username or ""),
                password=unquote(parsed.password or ""),
                dbname=(parsed.path or "/postgres").lstrip("/"),
                connect_timeout=15,
                sslmode="require",
            )
            try:
                yield _PgConnectionWrapper(conn)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(str(self._db_path))
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()


class _PgConnectionWrapper:
    """Thin wrapper so psycopg2 connection exposes the same .execute() API as sqlite3."""

    def __init__(self, conn) -> None:  # type: ignore[no-untyped-def]
        self._conn = conn

    def execute(self, sql: str, params=()) -> None:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)


_store_cache: InquiryStore | None = None


def get_inquiry_store(settings: Settings) -> InquiryStore:
    global _store_cache
    if _store_cache is None:
        _store_cache = InquiryStore(settings)
    return _store_cache
