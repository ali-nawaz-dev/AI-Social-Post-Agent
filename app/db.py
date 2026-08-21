"""SQLite persistence layer using aiosqlite."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import aiosqlite

from app.config import settings

logger = logging.getLogger(__name__)

_DB_PATH = settings.db_path if hasattr(settings, "db_path") else "agent.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'client',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS post_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    source_url TEXT NOT NULL,
    article_title TEXT NOT NULL DEFAULT '',
    article_image TEXT,
    platform TEXT NOT NULL,
    content_format TEXT NOT NULL DEFAULT 'text_image',
    post_text TEXT NOT NULL,
    hashtags TEXT NOT NULL DEFAULT '[]',
    slide_images TEXT NOT NULL DEFAULT '[]',
    video_url TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    publish_url TEXT,
    publish_error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    platform TEXT,
    request_id TEXT,
    success INTEGER,
    details TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
"""


async def get_db() -> aiosqlite.Connection:
    db = await aiosqlite.connect(_DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


async def init_db() -> None:
    db = await get_db()
    try:
        await db.executescript(_SCHEMA)
        await db.commit()

        cursor = await db.execute("PRAGMA table_info(post_history)")
        columns = {row["name"] for row in await cursor.fetchall()}
        migrations = {
            "content_format": "ALTER TABLE post_history ADD COLUMN content_format TEXT NOT NULL DEFAULT 'text_image'",
            "slide_images": "ALTER TABLE post_history ADD COLUMN slide_images TEXT NOT NULL DEFAULT '[]'",
            "video_url": "ALTER TABLE post_history ADD COLUMN video_url TEXT",
            "publish_error": "ALTER TABLE post_history ADD COLUMN publish_error TEXT",
        }
        for col, sql in migrations.items():
            if col not in columns:
                await db.execute(sql)
                logger.info("Migrated: added column %s to post_history", col)
        await db.commit()

        logger.info("Database initialized at %s", _DB_PATH)
    finally:
        await db.close()


# ── Users ────────────────────────────────────────────────


async def create_user(email: str, password_hash: str, role: str = "client") -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, ?, ?)",
            (email, password_hash, role),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_user_by_email(email: str) -> Optional[dict]:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


async def get_user_by_id(user_id: int) -> Optional[dict]:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


# ── Post History ─────────────────────────────────────────


async def save_post(
    source_url: str,
    article_title: str,
    platform: str,
    post_text: str,
    hashtags: list[str] | None = None,
    article_image: str | None = None,
    user_id: int | None = None,
    status: str = "draft",
    content_format: str = "text_image",
    slide_images: list[str] | None = None,
    video_url: str | None = None,
) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            """INSERT INTO post_history
               (user_id, source_url, article_title, article_image, platform, content_format,
                post_text, hashtags, slide_images, video_url, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id,
                source_url,
                article_title,
                article_image,
                platform,
                content_format,
                post_text,
                json.dumps(hashtags or []),
                json.dumps(slide_images or []),
                video_url,
                status,
            ),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_post(post_id: int) -> Optional[dict]:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM post_history WHERE id = ?", (post_id,))
        row = await cursor.fetchone()
        if row:
            d = dict(row)
            d["hashtags"] = json.loads(d["hashtags"])
            d["slide_images"] = json.loads(d.get("slide_images") or "[]")
            return d
        return None
    finally:
        await db.close()


async def update_post_status(
    post_id: int,
    status: str,
    publish_url: str | None = None,
    error: str | None = None,
) -> None:
    db = await get_db()
    try:
        await db.execute(
            "UPDATE post_history SET status = ?, publish_url = ?, publish_error = ? WHERE id = ?",
            (status, publish_url, error, post_id),
        )
        await db.commit()
    finally:
        await db.close()


async def update_post_text(post_id: int, post_text: str) -> None:
    db = await get_db()
    try:
        await db.execute(
            "UPDATE post_history SET post_text = ? WHERE id = ?",
            (post_text, post_id),
        )
        await db.commit()
    finally:
        await db.close()


async def list_posts(
    user_id: int | None = None,
    platform: str | None = None,
    status: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    conditions: list[str] = []
    params: list[Any] = []

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(user_id)
    if platform:
        conditions.append("platform = ?")
        params.append(platform)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if search:
        conditions.append("(article_title LIKE ? OR source_url LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    query = f"SELECT * FROM post_history{where} ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    db = await get_db()
    try:
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        results = []
        for row in rows:
            d = dict(row)
            d["hashtags"] = json.loads(d["hashtags"])
            d["slide_images"] = json.loads(d.get("slide_images") or "[]")
            results.append(d)
        return results
    finally:
        await db.close()


async def count_posts(
    user_id: int | None = None,
    platform: str | None = None,
    status: str | None = None,
) -> int:
    conditions: list[str] = []
    params: list[Any] = []
    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(user_id)
    if platform:
        conditions.append("platform = ?")
        params.append(platform)
    if status:
        conditions.append("status = ?")
        params.append(status)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    db = await get_db()
    try:
        cursor = await db.execute(f"SELECT COUNT(*) as cnt FROM post_history{where}", params)
        row = await cursor.fetchone()
        return row["cnt"]
    finally:
        await db.close()


# ── Analytics Queries ────────────────────────────────────


async def posts_per_day(user_id: int | None = None, days: int = 30) -> list[dict]:
    cond = "AND user_id = ?" if user_id else ""
    params: list[Any] = [days]
    if user_id:
        params.append(user_id)
    db = await get_db()
    try:
        cursor = await db.execute(
            f"""SELECT date(created_at) as day, COUNT(*) as count
                FROM post_history
                WHERE created_at >= datetime('now', '-' || ? || ' days') {cond}
                GROUP BY day ORDER BY day""",
            params,
        )
        return [dict(r) for r in await cursor.fetchall()]
    finally:
        await db.close()


async def posts_by_platform(user_id: int | None = None) -> list[dict]:
    cond = " WHERE user_id = ?" if user_id else ""
    params: list[Any] = [user_id] if user_id else []
    db = await get_db()
    try:
        cursor = await db.execute(
            f"SELECT platform, COUNT(*) as count FROM post_history{cond} GROUP BY platform",
            params,
        )
        return [dict(r) for r in await cursor.fetchall()]
    finally:
        await db.close()


async def posts_by_status(user_id: int | None = None) -> list[dict]:
    cond = " WHERE user_id = ?" if user_id else ""
    params: list[Any] = [user_id] if user_id else []
    db = await get_db()
    try:
        cursor = await db.execute(
            f"SELECT status, COUNT(*) as count FROM post_history{cond} GROUP BY status",
            params,
        )
        return [dict(r) for r in await cursor.fetchall()]
    finally:
        await db.close()


async def top_domains(user_id: int | None = None, limit: int = 10) -> list[dict]:
    cond = " WHERE user_id = ?" if user_id else ""
    params: list[Any] = [user_id] if user_id else []
    params.append(limit)
    db = await get_db()
    try:
        cursor = await db.execute(
            f"""SELECT
                    REPLACE(REPLACE(REPLACE(source_url,
                        'https://', ''), 'http://', ''), 'www.', '') as raw_url,
                    COUNT(*) as count
                FROM post_history{cond}
                GROUP BY raw_url ORDER BY count DESC LIMIT ?""",
            params,
        )
        rows = [dict(r) for r in await cursor.fetchall()]
        for row in rows:
            row["domain"] = row["raw_url"].split("/")[0] if row.get("raw_url") else "unknown"
        return rows
    finally:
        await db.close()


# ── Audit Log ────────────────────────────────────────────


async def log_audit(
    action: str,
    platform: str | None = None,
    user_id: int | None = None,
    request_id: str | None = None,
    success: bool | None = None,
    details: str | None = None,
) -> None:
    db = await get_db()
    try:
        await db.execute(
            """INSERT INTO audit_log (user_id, action, platform, request_id, success, details)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, action, platform, request_id, 1 if success else 0 if success is not None else None, details),
        )
        await db.commit()
    finally:
        await db.close()


async def list_audit(user_id: int | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    cond = " WHERE audit_log.user_id = ?" if user_id else ""
    params: list[Any] = [user_id] if user_id else []
    params.extend([limit, offset])
    db = await get_db()
    try:
        cursor = await db.execute(
            f"""SELECT audit_log.*, users.email as user_email
                FROM audit_log
                LEFT JOIN users ON audit_log.user_id = users.id
                {cond}
                ORDER BY audit_log.created_at DESC LIMIT ? OFFSET ?""",
            params,
        )
        return [dict(r) for r in await cursor.fetchall()]
    finally:
        await db.close()
