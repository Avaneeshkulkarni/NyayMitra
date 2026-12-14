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


def _ensure_sqlite_columns(engine: Engine) -> None:
    """Idempotently add new columns to existing SQLite tables and make matter_events.matter_id nullable."""
    column_specs: dict[str, list[tuple[str, str]]] = {
        "users": [
            ("phone", "TEXT"),
            ("designation", "TEXT"),
            ("years_experience", "INTEGER"),
            ("specialization", "TEXT"),
            ("office_address", "TEXT"),
            ("bio", "TEXT"),
            ("avatar_filename", "TEXT"),
            ("avatar_path", "TEXT"),
            ("preferences_json", "JSON NOT NULL DEFAULT '{}'"),
            ("updated_at", "DATETIME"),
        ],
        "matters": [
            ("category", "TEXT NOT NULL DEFAULT 'Civil'"),
            ("case_type", "TEXT NOT NULL DEFAULT 'Litigation'"),
            ("court_name", "TEXT NOT NULL DEFAULT ''"),
            ("filing_date", "TEXT"),
            ("next_hearing_date", "TEXT"),
            ("client_email", "TEXT NOT NULL DEFAULT ''"),
            ("client_phone", "TEXT NOT NULL DEFAULT ''"),
            ("important_notes", "TEXT NOT NULL DEFAULT ''"),
        ],
        "matter_events": [
            ("owner_user_id", "CHAR(32)"),
            ("end_date", "DATETIME"),
            ("description", "TEXT NOT NULL DEFAULT ''"),
            ("meeting_link", "TEXT NOT NULL DEFAULT ''"),
            ("reminder_minutes", "INTEGER NOT NULL DEFAULT 60"),
        ],
    }

    with engine.begin() as conn:
        for table, cols in column_specs.items():
            pragma_rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            existing_cols = {row[1] for row in pragma_rows}
            for col_name, col_ddl in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))

            if table == "matter_events":
                matter_col = next((r for r in pragma_rows if r[1] == "matter_id"), None)
                if matter_col is not None and matter_col[3] == 1:
                    conn.execute(
                        text(
                            """
                            CREATE TABLE matter_events_migrated (
                                id CHAR(32) NOT NULL PRIMARY KEY,
                                matter_id CHAR(32) REFERENCES matters(id) ON DELETE CASCADE,
                                owner_user_id CHAR(32) REFERENCES users(id) ON DELETE CASCADE,
                                title TEXT NOT NULL,
                                event_type TEXT NOT NULL DEFAULT 'hearing',
                                event_date DATETIME NOT NULL,
                                end_date DATETIME,
                                court_or_location TEXT NOT NULL DEFAULT '',
                                meeting_link TEXT NOT NULL DEFAULT '',
                                description TEXT NOT NULL DEFAULT '',
                                reminder_minutes INTEGER NOT NULL DEFAULT 60,
                                reminder_sent BOOLEAN NOT NULL DEFAULT 0,
                                auto_drafted_email TEXT NOT NULL DEFAULT '',
                                created_at DATETIME NOT NULL
                            )
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO matter_events_migrated (
                                id, matter_id, owner_user_id, title, event_type, event_date,
                                end_date, court_or_location, meeting_link, description,
                                reminder_minutes, reminder_sent, auto_drafted_email, created_at
                            )
                            SELECT
                                e.id, e.matter_id,
                                COALESCE(e.owner_user_id, (SELECT m.owner_user_id FROM matters m WHERE m.id = e.matter_id)),
                                e.title, e.event_type, e.event_date,
                                e.end_date, e.court_or_location, COALESCE(e.meeting_link, ''),
                                COALESCE(e.description, ''), COALESCE(e.reminder_minutes, 60),
                                e.reminder_sent, e.auto_drafted_email, e.created_at
                            FROM matter_events e
                            """
                        )
                    )
                    conn.execute(text("DROP TABLE matter_events"))
                    conn.execute(text("ALTER TABLE matter_events_migrated RENAME TO matter_events"))


def init_db(database_url: str | None = None) -> None:
    """Initialize schema via SQL migrations (PostgreSQL) or ORM metadata (SQLite local dev)."""
    engine = get_engine(database_url)
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
        _ensure_sqlite_columns(engine)
        return
    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    with engine.begin() as conn:
        for sql_file in sql_files:
            sql_content = sql_file.read_text(encoding="utf-8")
            conn.execute(text(sql_content))
