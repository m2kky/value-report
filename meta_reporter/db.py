from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("META_REPORTER_DB_PATH", str(BASE_DIR / "meta_reporter.db"))).expanduser()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_loads(value: str | None, default: Any = None) -> Any:
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS client_tokens (
                client_id INTEGER PRIMARY KEY,
                token TEXT NOT NULL,
                token_type TEXT NOT NULL DEFAULT 'user',
                expires_at TEXT,
                token_owner_id TEXT,
                token_owner_name TEXT,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                last_validated_at TEXT,
                validation_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                platform TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                meta_id TEXT NOT NULL,
                name TEXT NOT NULL,
                selected INTEGER NOT NULL DEFAULT 1,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                discovered_at TEXT NOT NULL,
                UNIQUE(client_id, platform, asset_type, meta_id),
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sync_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                date_from TEXT NOT NULL,
                date_to TEXT NOT NULL,
                data_types_json TEXT NOT NULL,
                status TEXT NOT NULL,
                progress TEXT NOT NULL DEFAULT '',
                summary_json TEXT NOT NULL DEFAULT '{}',
                error TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS raw_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                client_id INTEGER NOT NULL,
                source TEXT NOT NULL,
                meta_id TEXT,
                endpoint TEXT NOT NULL,
                file_path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES sync_jobs(id) ON DELETE CASCADE,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS result_rows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                client_id INTEGER NOT NULL,
                source TEXT NOT NULL,
                group_type TEXT NOT NULL,
                meta_id TEXT,
                name TEXT,
                date_start TEXT,
                date_stop TEXT,
                row_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES sync_jobs(id) ON DELETE CASCADE,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS job_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL,
                context_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES sync_jobs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_job_logs_job_id_id ON job_logs(job_id, id);

            CREATE TABLE IF NOT EXISTS webhook_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                object_type TEXT NOT NULL,
                event_type TEXT NOT NULL,
                meta_id TEXT,
                sender_id TEXT,
                recipient_id TEXT,
                message_id TEXT,
                message_text TEXT,
                event_time TEXT,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_webhook_events_platform_time ON webhook_events(platform, event_time);
            CREATE INDEX IF NOT EXISTS idx_webhook_events_message_id ON webhook_events(message_id);

            CREATE TABLE IF NOT EXISTS ai_chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                job_id INTEGER NOT NULL,
                date_from TEXT NOT NULL,
                date_to TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
                FOREIGN KEY (job_id) REFERENCES sync_jobs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_ai_chats_period
            ON ai_chats(client_id, date_from, date_to, updated_at);

            CREATE TABLE IF NOT EXISTS ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model TEXT NOT NULL DEFAULT '',
                sources_json TEXT NOT NULL DEFAULT '[]',
                include_raw INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (chat_id) REFERENCES ai_chats(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_ai_messages_chat
            ON ai_messages(chat_id, id);
            """
        )
        _migrate_client_tokens(conn)


def _migrate_client_tokens(conn: sqlite3.Connection) -> None:
    info = conn.execute("PRAGMA table_info(client_tokens)").fetchall()
    columns = [row["name"] for row in info]
    pk_columns = [row["name"] for row in info if row["pk"]]
    if pk_columns == ["client_id"]:
        conn.executescript(
            """
            ALTER TABLE client_tokens RENAME TO client_tokens_legacy;

            CREATE TABLE client_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                label TEXT NOT NULL DEFAULT '',
                token TEXT NOT NULL,
                token_type TEXT NOT NULL DEFAULT 'user',
                is_primary INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                token_owner_id TEXT,
                token_owner_name TEXT,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                last_validated_at TEXT,
                validation_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            INSERT INTO client_tokens(
                client_id, label, token, token_type, is_primary, expires_at,
                token_owner_id, token_owner_name, scopes_json, last_validated_at,
                validation_json, created_at
            )
            SELECT
                client_id, token_type || ' token', token, token_type, 1, expires_at,
                token_owner_id, token_owner_name, scopes_json, last_validated_at,
                validation_json, COALESCE(last_validated_at, datetime('now'))
            FROM client_tokens_legacy;

            DROP TABLE client_tokens_legacy;
            """
        )
        return

    if "id" not in columns:
        return
    if "label" not in columns:
        conn.execute("ALTER TABLE client_tokens ADD COLUMN label TEXT NOT NULL DEFAULT ''")
    if "is_primary" not in columns:
        conn.execute("ALTER TABLE client_tokens ADD COLUMN is_primary INTEGER NOT NULL DEFAULT 0")
    if "created_at" not in columns:
        conn.execute("ALTER TABLE client_tokens ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]
