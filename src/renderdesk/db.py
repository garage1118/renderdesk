from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from renderdesk.config import settings


class Base(DeclarativeBase):
    pass


def _normalize_url(url: str) -> str:
    # A bare postgres:// or postgresql:// URL names no driver, so SQLAlchemy
    # would reach for psycopg2 (sync-only) and create_async_engine would
    # reject it. Point those at psycopg 3, which serves both the async engine
    # here and Alembic's sync one below.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def database_url() -> str:
    """The async engine URL in use: RENDERDESK_DATABASE_URL when set,
    otherwise the SQLite file from RENDERDESK_DATABASE_PATH."""
    if settings.database_url:
        return _normalize_url(settings.database_url)
    db_path = Path(settings.database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite+aiosqlite:///{db_path}"


def sqlalchemy_sync_url(url: str | None = None) -> str:
    """The same database as a URL Alembic can open synchronously. psycopg 3
    is sync-capable, so a Postgres URL is passed through unchanged; only
    aiosqlite has to be swapped for pysqlite."""
    url = url or database_url()
    if url.startswith("sqlite+aiosqlite://"):
        return "sqlite://" + url[len("sqlite+aiosqlite://") :]
    return url


def _set_sqlite_pragmas(dbapi_connection, connection_record) -> None:
    cursor = dbapi_connection.cursor()
    # Every ForeignKey in models.py is otherwise decorative at runtime —
    # SQLite doesn't enforce them unless told to on each connection.
    cursor.execute("PRAGMA foreign_keys=ON")
    # WAL + a busy timeout independently reduce the "database is locked"
    # errors app.py's _run_migrations already retries around (seen during a
    # deploy's brief old/new-container overlap).
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def _make_engine():
    url = database_url()
    # psycopg caches server-side prepared statements per connection; the test
    # suite drops and recreates every table (and the native enum type) between
    # tests, which invalidates those cached OIDs. Disable auto-prepare rather
    # than special-case the fixture.
    connect_args = {"prepare_threshold": None} if url.startswith("postgresql") else {}
    engine = create_async_engine(url, connect_args=connect_args)
    if url.startswith("sqlite"):
        event.listens_for(engine.sync_engine, "connect")(_set_sqlite_pragmas)
    return engine


engine = _make_engine()
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session
