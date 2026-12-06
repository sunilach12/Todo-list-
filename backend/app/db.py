from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_compatible_schema():
    """Additive SQLite/Postgres schema updates; existing task/auth rows are retained."""
    additions = {
        "tasks": {"ringtone_id": "VARCHAR(80)"},
        "user_preferences": {
            "default_ringtone_id": "VARCHAR(80) NOT NULL DEFAULT 'gentle-chime'",
            "sound_enabled": "BOOLEAN NOT NULL DEFAULT TRUE",
            "sound_volume": "INTEGER NOT NULL DEFAULT 65",
            "ring_duration_seconds": "INTEGER NOT NULL DEFAULT 120",
        },
    }
    with engine.begin() as conn:
        inspector = inspect(conn)
        for table, columns in additions.items():
            if table not in inspector.get_table_names():
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
