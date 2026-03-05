"""X/Twitter OAuth2 PKCE flow and token management."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from urllib.parse import urlencode

import httpx

from proxy.config import proxy_settings
from proxy.store import TokenStore

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://twitter.com/i/oauth2/authorize"
TOKEN_URL = "https://api.twitter.com/2/oauth2/token"
SCOPES = "tweet.read tweet.write users.read offline.access"

_store = TokenStore()
_pkce_cache: dict[str, str] = {}


def get_auth_url() -> str:
    """Generate the X/Twitter OAuth2 PKCE authorization URL."""
    state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    _pkce_cache[state] = code_verifier

    params = {
        "response_type": "code",
        "client_id": proxy_settings.twitter_client_id,
        "redirect_uri": proxy_settings.twitter_redirect_uri,
        "scope": SCOPES,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def exchange_code(code: str, state: str) -> dict:
    """Exchange the authorization code for tokens using PKCE."""
    code_verifier = _pkce_cache.pop(state, None)
    if not code_verifier:
        raise ValueError("Invalid OAuth state or expired PKCE verifier")

    auth = base64.b64encode(
        f"{proxy_settings.twitter_client_id}:{proxy_settings.twitter_client_secret}".encode()
    ).decode()

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            TOKEN_URL,
            headers={
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": proxy_settings.twitter_redirect_uri,
                "code_verifier": code_verifier,
            },
        )
        resp.raise_for_status()
        token_data = resp.json()

    _store.store_tokens("twitter", token_data)
    logger.info("Twitter tokens stored successfully")
    return token_data


async def refresh_access_token() -> dict | None:
    """Refresh the X/Twitter access token."""
    tokens = _store.get_tokens("twitter")
    if not tokens or "refresh_token" not in tokens:
        return None

    auth = base64.b64encode(
        f"{proxy_settings.twitter_client_id}:{proxy_settings.twitter_client_secret}".encode()
    ).decode()

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            TOKEN_URL,
            headers={
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": tokens["refresh_token"],
            },
        )
        if resp.status_code != 200:
            logger.error("Twitter token refresh failed: %s", resp.text)
            return None
        new_tokens = resp.json()

    _store.store_tokens("twitter", new_tokens)
    return new_tokens


def get_access_token() -> str | None:
    """Get the current access token from the store."""
    tokens = _store.get_tokens("twitter")
    if tokens:
        return tokens.get("access_token")
    return None
