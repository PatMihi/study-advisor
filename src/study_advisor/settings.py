"""API keys from .env and the choice of models. Keys are never printed: they are SecretStr."""

import os
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from study_advisor import config


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=config.ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    openai_api_key: SecretStr
    anthropic_api_key: SecretStr
    typesafe_api_key: SecretStr | None = None  # Jev, used only as a judge in the evaluation
    langsmith_api_key: SecretStr | None = None
    langsmith_endpoint: str | None = None  # needed only for accounts in the EU region
    langsmith_project: str = "study-advisor"

    embedding_model: str = "text-embedding-3-large"
    chat_model: str = "claude-haiku-5-5"
    judge_model: str = "claude-haiku-5-5"
    strong_judge_model: str = "claude-sonnet-5-6"
    qdrant_url: str = "http://localhost:6333"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def enable_tracing() -> bool:
    """Send LangChain runs to LangSmith. LangChain reads these from environment variables."""
    settings = get_settings()
    if not settings.langsmith_api_key:
        return False
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    if settings.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    return True
