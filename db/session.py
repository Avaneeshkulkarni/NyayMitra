"""Database engine, session management, and migration execution."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import get_settings
from db.models import Base

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def get_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine for the configured database URL."""
    url = database_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args, future=True)


@contextmanager
def get_session(database_url: str | None = None) -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session scope."""
    engine = get_engine(database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(database_url: str | None = None) -> None:
    """Initialize schema via SQL migrations (PostgreSQL) or ORM metadata (SQLite local dev)."""
    engine = get_engine(database_url)
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
        return
    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    with engine.begin() as conn:
        for sql_file in sql_files:
            sql_content = sql_file.read_text(encoding="utf-8")
            conn.execute(text(sql_content))
