"""Phase 1 verification tests: repo scaffold, config, sources.yaml, DB schema, PII logging."""

from pathlib import Path

import yaml

from config.logging import pii_redaction_processor, redact_pii_text
from config.settings import Settings, load_sources_registry
from db.models import Base

ROOT_DIR = Path(__file__).resolve().parents[2]


def test_sources_yaml_registry_valid() -> None:
    registry = load_sources_registry(ROOT_DIR / "sources.yaml")
    assert registry.version == 1
    ids = {s.id for s in registry.sources}
    assert {"indiacode", "aws_sc_judgments", "aws_hc_judgments", "myscheme", "data_gov_in", "maharashtra_gr"} <= ids

    for source in registry.sources:
        assert source.base_url.startswith("https://")
        assert source.license_terms.strip()
        assert source.robots_notes.strip()
        # last_fetched is explicitly tracked (initially null before first run)
        assert hasattr(source, "last_fetched")


def test_settings_defaults_gemini_and_bge_m3() -> None:
    settings = Settings.model_validate({})
    assert settings.llm_provider == "gemini"
    assert "gemini" in settings.llm_model
    assert settings.embedding_model == "BAAI/bge-m3"
    assert settings.embedding_dim == 1024
    assert settings.reranker_model == "BAAI/bge-reranker-v2-m3"


def test_pii_redaction_in_text_and_logs() -> None:
    sample = "Aadhaar 1234 5678 9012, PAN ABCDE1234F, phone +91 9876543210, email user@example.com"
    redacted = redact_pii_text(sample)
    assert "1234 5678 9012" not in redacted
    assert "ABCDE1234F" not in redacted
    assert "9876543210" not in redacted
    assert "user@example.com" not in redacted

    event = pii_redaction_processor(
        None,
        "info",
        {
            "event": "check_eligibility",
            "income": 250000,
            "document": "Confidential agreement text",
            "note": "Call 9876543210",
        },
    )
    assert event["income"] == "[REDACTED]"
    assert event["document"] == "[REDACTED]"
    assert "9876543210" not in event["note"]


def test_sql_migration_and_orm_models_match() -> None:
    sql_path = ROOT_DIR / "db" / "migrations" / "001_initial_schema.sql"
    sql_text = sql_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in sql_text
    assert "vector(1024)" in sql_text
    assert "USING hnsw" in sql_text
    assert "GENERATED ALWAYS AS" in sql_text
    assert "content_hash TEXT NOT NULL" in sql_text

    expected_tables = {"sources", "documents", "chunks", "schemes", "case_citations"}
    assert expected_tables <= set(Base.metadata.tables.keys())


def test_docker_compose_structure() -> None:
    compose_path = ROOT_DIR / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    services = compose["services"]
    assert {"postgres", "seed-init", "api", "mcp-server", "ui"} <= set(services.keys())
    assert services["postgres"]["image"] == "pgvector/pgvector:pg16"
