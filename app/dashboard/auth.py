"""Session-based authentication with signed cookies."""

from __future__ import annotations

import asyncio
import getpass
import logging
import sys
from typing import Optional

import bcrypt as _bcrypt
from fastapi import Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import settings
from app.db import create_user, get_user_by_email, get_user_by_id, init_db

logger = logging.getLogger(__name__)

_SESSION_COOKIE = "session"
_MAX_AGE = 60 * 60 * 24 * 7  # 7 days


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.dashboard_secret_key)


def hash_password(password: str) -> str:
    return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return _bcrypt.checkpw(password.encode(), hashed.encode())


def create_session(response: Response, user_id: int) -> None:
    token = _serializer().dumps({"uid": user_id})
    response.set_cookie(
        _SESSION_COOKIE,
        token,
        max_age=_MAX_AGE,
        httponly=True,
        samesite="lax",
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(_SESSION_COOKIE)


async def get_current_user(request: Request) -> Optional[dict]:
    token = request.cookies.get(_SESSION_COOKIE)
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=_MAX_AGE)
        user = await get_user_by_id(data["uid"])
        return user
    except (BadSignature, KeyError):
        return None


def require_login(request: Request, user: dict | None) -> bool:
    return user is not None


def require_admin(user: dict | None) -> bool:
    return user is not None and user.get("role") == "admin"


# ── CLI: create admin user ───────────────────────────────


def _cli_create_admin() -> None:
    """Interactive CLI to create the first admin user."""
    print("Create admin user for the dashboard\n")
    email = input("Email: ").strip()
    if not email:
        print("Email cannot be empty")
        sys.exit(1)
    password = getpass.getpass("Password: ")
    if len(password) < 6:
        print("Password must be at least 6 characters")
        sys.exit(1)
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Passwords do not match")
        sys.exit(1)

    async def _create():
        await init_db()
        existing = await get_user_by_email(email)
        if existing:
            print(f"User {email} already exists")
            sys.exit(1)
        uid = await create_user(email, hash_password(password), role="admin")
        print(f"Admin user created: {email} (id={uid})")

    asyncio.run(_create())


if __name__ == "__main__":
    _cli_create_admin()
