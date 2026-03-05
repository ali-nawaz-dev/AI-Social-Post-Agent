"""Encrypted SQLite token store using Fernet symmetric encryption."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import sqlite3
from typing import Optional

from cryptography.fernet import Fernet

from proxy.config import proxy_settings

logger = logging.getLogger(__name__)


def _derive_key(passphrase: str) -> bytes:
    """Derive a Fernet key from a passphrase using SHA-256."""
    digest = hashlib.sha256(passphrase.encode()).digest()
    return base64.urlsafe_b64encode(digest)


class TokenStore:
    def __init__(self) -> None:
        self._db_path = proxy_settings.db_path
        self._fernet = Fernet(_derive_key(proxy_settings.encryption_passphrase))
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self._db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tokens (
                platform TEXT PRIMARY KEY,
                encrypted_data BLOB NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        conn.close()

    def store_tokens(self, platform: str, token_data: dict) -> None:
        """Encrypt and store tokens for a platform."""
        raw = json.dumps(token_data).encode()
        encrypted = self._fernet.encrypt(raw)

        conn = sqlite3.connect(self._db_path)
        conn.execute(
            """
            INSERT INTO tokens (platform, encrypted_data, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(platform)
            DO UPDATE SET encrypted_data = excluded.encrypted_data,
                          updated_at = CURRENT_TIMESTAMP
            """,
            (platform, encrypted),
        )
        conn.commit()
        conn.close()
        logger.info("Stored tokens for %s", platform)

    def get_tokens(self, platform: str) -> Optional[dict]:
        """Retrieve and decrypt tokens for a platform."""
        conn = sqlite3.connect(self._db_path)
        row = conn.execute(
            "SELECT encrypted_data FROM tokens WHERE platform = ?", (platform,)
        ).fetchone()
        conn.close()

        if not row:
            return None

        try:
            decrypted = self._fernet.decrypt(row[0])
            return json.loads(decrypted)
        except Exception:
            logger.exception("Failed to decrypt tokens for %s", platform)
            return None

    def delete_tokens(self, platform: str) -> None:
        """Remove tokens for a platform."""
        conn = sqlite3.connect(self._db_path)
        conn.execute("DELETE FROM tokens WHERE platform = ?", (platform,))
        conn.commit()
        conn.close()
        logger.info("Deleted tokens for %s", platform)

    def list_platforms(self) -> list[str]:
        """List all platforms with stored tokens."""
        conn = sqlite3.connect(self._db_path)
        rows = conn.execute("SELECT platform FROM tokens").fetchall()
        conn.close()
        return [r[0] for r in rows]
