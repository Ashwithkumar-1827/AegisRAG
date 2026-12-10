"""Validated application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized Pydantic v2 configuration for API, DB, Cache, Vector, and LLM."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # PostgreSQL & PgBouncer
    postgres_user: str = "postgres"
    postgres_password: str = "postgres_dev_password"
    postgres_db: str = "enterprise_rag"
    postgres_host: str = "postgres"
    postgres_port: int = 5432

    readonly_db_user: str = "readonly_agent"
    readonly_db_password: str = "readonly_agent_password"

    pgbouncer_host: str = "pgbouncer"
    pgbouncer_port: int = 6432

    # Redis & Celery
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    # Qdrant
    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "enterprise_policies"
    qdrant_cache_collection: str = "semantic_cache"

    # LLM & Embeddings
    llm_provider: Literal["openai", "gemini", "ollama"] = "openai"
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_chat_model: str = "gemini-2.5-flash"
    gemini_embed_model: str = "gemini-embedding-001"

    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_chat_model: str = "llama3.1"
    ollama_embed_model: str = "nomic-embed-text"

    # Guardrails, Caching & Rate Limiting
    sql_statement_timeout_ms: int = Field(default=5000, ge=500, le=30000)
    sql_max_rows: int = Field(default=100, ge=1, le=1000)
    sql_max_retries: int = Field(default=2, ge=0, le=5)
    semantic_cache_threshold: float = Field(default=0.96, ge=0.5, le=1.0)
    semantic_cache_ttl_seconds: int = Field(default=3600, ge=60)
    exact_cache_ttl_seconds: int = Field(default=3600, ge=60)
    rate_limit_per_minute: int = Field(default=60, ge=1)

    # Async Ingestion
    staging_dir: str = "/app/data/staging"
    chunk_size: int = Field(default=800, ge=100)
    chunk_overlap: int = Field(default=120, ge=0)
    embedding_batch_size: int = Field(default=64, ge=1)

    @property
    def readonly_dsn(self) -> str:
        """Return asyncpg DSN routed through PgBouncer as the read-only agent."""
        return (
            f"postgresql://{self.readonly_db_user}:{self.readonly_db_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )

    @property
    def readonly_sqlalchemy_url(self) -> str:
        """Return SQLAlchemy asyncpg URL routed through PgBouncer."""
        return (
            f"postgresql+asyncpg://{self.readonly_db_user}:{self.readonly_db_password}"
            f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
