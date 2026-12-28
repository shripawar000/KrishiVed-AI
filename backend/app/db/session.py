from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

_ENGINE: Engine | None = None
_ENGINE_URL: str | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None


def is_database_configured() -> bool:
    return bool(settings.database_url and settings.database_url.strip())


def get_engine() -> Engine:
    global _ENGINE, _ENGINE_URL, _SESSION_FACTORY
    url = settings.database_url.strip()
    if not url:
        raise RuntimeError(
            "Database is not configured. Set KRISHIVED_DATABASE_URL (PostgreSQL or SQLite file path)."
        )
    if _ENGINE is None or _ENGINE_URL != url:
        is_sqlite = url.startswith("sqlite")
        connect_args = {"check_same_thread": False} if is_sqlite else {}
        engine = create_engine(
            url,
            pool_pre_ping=not is_sqlite,
            future=True,
            connect_args=connect_args,
        )
        if is_sqlite:
            @event.listens_for(engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
        _ENGINE = engine
        _ENGINE_URL = url
        _SESSION_FACTORY = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _ENGINE


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _SESSION_FACTORY is not None
    return _SESSION_FACTORY


def reset_engine_cache() -> None:
    """Disposes cached engine (used by isolated test fixtures)."""
    global _ENGINE, _ENGINE_URL, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _ENGINE_URL = None
    _SESSION_FACTORY = None
