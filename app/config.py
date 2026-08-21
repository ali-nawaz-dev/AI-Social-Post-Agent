from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class ImageProvider(str, Enum):
    OPENAI = "openai"
    STABILITY = "stability"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    llm_provider: LLMProvider = LLMProvider.OPENAI
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    openai_model: str = "gpt-4o"
    anthropic_model: str = "claude-sonnet-4-20250514"

    # Per-format model overrides (optional — defaults to smart selection)
    openai_model_text_only: str = "gpt-4o-mini"
    openai_model_text_image: str = "gpt-4o"
    openai_model_text_video: str = "gpt-4o"
    openai_model_slides: str = "gpt-4o"
    anthropic_model_text_only: str = "claude-haiku-3-20250331"
    anthropic_model_text_image: str = "claude-sonnet-4-20250514"
    anthropic_model_text_video: str = "claude-sonnet-4-20250514"
    anthropic_model_slides: str = "claude-sonnet-4-20250514"

    # Image generation
    image_provider: ImageProvider = ImageProvider.OPENAI
    stability_api_key: Optional[str] = None

    # Telegram
    telegram_bot_token: Optional[str] = None
    telegram_webhook_secret: Optional[str] = None

    # WhatsApp
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    whatsapp_verify_token: Optional[str] = None
    whatsapp_app_secret: Optional[str] = None

    # Slack
    slack_bot_token: Optional[str] = None
    slack_signing_secret: Optional[str] = None
    slack_app_token: Optional[str] = None

    # Local auth proxy
    proxy_base_url: Optional[str] = None
    proxy_auth_token: Optional[str] = None

    # Dashboard
    db_path: str = "agent.db"
    dashboard_secret_key: str = "change-me-in-production-use-a-random-string"

    # AWS
    aws_region: str = "us-east-1"


settings = Settings()
