from __future__ import annotations

from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class ProxySettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.proxy", env_file_encoding="utf-8", extra="ignore"
    )

    auth_token: Optional[str] = None
    encryption_passphrase: str = "change-me-in-production"
    db_path: str = "tokens.db"

    # LinkedIn OAuth
    linkedin_client_id: Optional[str] = None
    linkedin_client_secret: Optional[str] = None
    linkedin_redirect_uri: str = "http://localhost:9999/oauth/linkedin/callback"

    # X / Twitter OAuth
    twitter_client_id: Optional[str] = None
    twitter_client_secret: Optional[str] = None
    twitter_redirect_uri: str = "http://localhost:9999/oauth/twitter/callback"

    proxy_port: int = 9999


proxy_settings = ProxySettings()
