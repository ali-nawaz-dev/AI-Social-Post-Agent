"""LinkedIn OAuth2 flow and token management."""

from __future__ import annotations

import logging
import secrets
from urllib.parse import urlencode

import httpx

from proxy.config import proxy_settings
from proxy.store import TokenStore

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
SCOPES = "openid profile w_member_social"

_store = TokenStore()
_state_cache: dict[str, bool] = {}


def get_auth_url() -> str:
    """Generate the LinkedIn OAuth2 authorization URL."""
    state = secrets.token_urlsafe(32)
    _state_cache[state] = True
    params = {
        "response_type": "code",
        "client_id": proxy_settings.linkedin_client_id,
        "redirect_uri": proxy_settings.linkedin_redirect_uri,
        "scope": SCOPES,
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def exchange_code(code: str, state: str) -> dict:
    """Exchange the authorization code for access and refresh tokens."""
    if state not in _state_cache:
        raise ValueError("Invalid OAuth state")
    del _state_cache[state]

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": proxy_settings.linkedin_redirect_uri,
                "client_id": proxy_settings.linkedin_client_id,
                "client_secret": proxy_settings.linkedin_client_secret,
            },
        )
        resp.raise_for_status()
        token_data = resp.json()

    _store.store_tokens("linkedin", token_data)
    logger.info("LinkedIn tokens stored successfully")
    return token_data


async def refresh_access_token() -> dict | None:
    """Refresh the LinkedIn access token using the refresh token."""
    tokens = _store.get_tokens("linkedin")
    if not tokens or "refresh_token" not in tokens:
        return None

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": tokens["refresh_token"],
                "client_id": proxy_settings.linkedin_client_id,
                "client_secret": proxy_settings.linkedin_client_secret,
            },
        )
        if resp.status_code != 200:
            logger.error("LinkedIn token refresh failed: %s", resp.text)
            return None
        new_tokens = resp.json()

    _store.store_tokens("linkedin", new_tokens)
    return new_tokens


def get_access_token() -> str | None:
    """Get the current access token from the store."""
    tokens = _store.get_tokens("linkedin")
    if tokens:
        return tokens.get("access_token")
    return None
