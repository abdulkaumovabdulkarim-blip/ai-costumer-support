import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_database_url() -> str:
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        return "sqlite+aiosqlite:////tmp/support_demo.db"
    return "sqlite+aiosqlite:///./support_demo.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = Field(default_factory=_default_database_url)

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url

    telegram_bot_token: str = ""
    manager_chat_id: str = ""

    llm_provider: Literal["auto", "openai", "gemini", "mock"] = "auto"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 20.0

    admin_api_key: str = ""
    log_level: str = "INFO"

    store_name: str = "Acme Sneakers"
    app_version: str = "1.0.0"

    @property
    def effective_llm_provider(self) -> Literal["openai", "gemini", "mock"]:
        if self.llm_provider == "mock":
            return "mock"
        if self.llm_provider == "gemini":
            return "gemini" if self.llm_api_key.strip() else "mock"
        if self.llm_provider == "openai":
            return "openai" if self.llm_api_key.strip() else "mock"
        # auto mode
        if not self.llm_api_key.strip():
            return "mock"
        if self.llm_model.lower().startswith("gemini"):
            return "gemini"
        return "openai"

    @property
    def is_demo_mode(self) -> bool:
        return self.effective_llm_provider == "mock"

    @property
    def is_telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
