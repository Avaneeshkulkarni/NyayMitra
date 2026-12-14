"""Application settings and sources.yaml loader for NyayaMitra."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class DatasetEntry(BaseModel):
    """Single dataset link within a source definition."""

    name: str
    url: str


class SourceEntry(BaseModel):
    """Metadata and compliance details for a single data source."""

    id: str
    name: str
    category: Literal["statute", "judgment", "scheme", "dataset", "state_gr"]
    base_url: str
    datasets: list[DatasetEntry] = Field(default_factory=list)
    s3_bucket: str | None = None
    s3_region: str | None = None
    license_terms: str
    robots_notes: str
    last_fetched: str | None = None
    enabled: bool = True


class SourcesRegistry(BaseModel):
    """Validated representation of sources.yaml."""

    version: int
    sources: list[SourceEntry]

    def get(self, source_id: str) -> SourceEntry | None:
        """Return a source entry by its ID."""
        for source in self.sources:
            if source.id == source_id:
                return source
        return None


class Settings(BaseSettings):
    """Environment-driven settings for NyayaMitra."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = "INFO"

    # Database
    database_url: str = (
        "postgresql+psycopg://nyayamitra:nyayamitra@localhost:5432/nyayamitra"
    )

    # Provider-agnostic LLM settings (default: gemini)
    llm_provider: Literal["gemini", "claude", "openai", "ollama"] = "gemini"
    llm_model: str = "gemini-3-flash-preview"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048

    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Retrieval & Reranker
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    retrieval_confidence_threshold: float = 0.25
    live_search_fallback_enabled: bool = True

    # MCP & API
    mcp_transport: Literal["stdio", "streamable-http"] = "streamable-http"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8001
    mcp_api_key: str = "change-me-in-production"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    rate_limit_per_minute: int = 60
    auth_secret_key: str = "nyayamitra-dev-auth-secret-change-in-prod"
    admin_email: str = "admin@nyayamitra.in"
    admin_password: str = "Admin@Nyaya2026"

    # Observability
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    langfuse_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Paths
    sources_file: Path = ROOT_DIR / "sources.yaml"
    data_dir: Path = ROOT_DIR / "data"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def load_sources_registry(path: Path | None = None) -> SourcesRegistry:
    """Load and validate sources.yaml."""
    target = path or get_settings().sources_file
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return SourcesRegistry.model_validate(raw)
