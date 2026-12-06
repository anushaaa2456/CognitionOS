import os
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs from Neon/Vercel use the installed psycopg v3 SQLAlchemy driver."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CognitionOS API"
    api_v1_prefix: str = "/api/v1"
    # Defaults to local PostgreSQL; override via DATABASE_URL (e.g. Neon Postgres or sqlite)
    database_url: str = (
        os.environ.get("DATABASE_URL")
        or os.environ.get("POSTGRES_URL")
        or "postgresql+psycopg://cognition:cognition@localhost:5432/cognitionos"
    )
    jwt_secret_key: str = "dev-cognitionos-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    upload_dir: Path = (
        Path("/tmp/cognitionos_uploads") if os.environ.get("VERCEL") else Path("./uploads")
    )
    chroma_persist_dir: Path = (
        Path("/tmp/cognitionos_chroma") if os.environ.get("VERCEL") else Path("./chroma_db")
    )
    max_upload_mb: int = 25
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Optional LLM & RAG integrations (free-tier Groq / Gemini, OpenAI-compatible, and Tavily)
    llm_provider: str = "auto"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    tavily_api_key: str = ""

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        return normalize_database_url(value) if isinstance(value, str) else value


settings = Settings()
