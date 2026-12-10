from renderdesk import db
from renderdesk.config import settings


def test_database_url_defaults_to_the_sqlite_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "renderdesk.db"))

    assert db.database_url() == f"sqlite+aiosqlite:///{tmp_path / 'renderdesk.db'}"


def test_database_url_creates_the_sqlite_parent_directory(tmp_path, monkeypatch):
    db_path = tmp_path / "nested" / "data" / "renderdesk.db"
    monkeypatch.setattr(settings, "database_url", None)
    monkeypatch.setattr(settings, "database_path", str(db_path))

    db.database_url()

    assert db_path.parent.is_dir()


def test_database_url_wins_over_the_sqlite_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "ignored.db"))
    monkeypatch.setattr(settings, "database_url", "postgresql+psycopg://u:p@db:5432/renderdesk")

    assert db.database_url() == "postgresql+psycopg://u:p@db:5432/renderdesk"


def test_bare_postgres_urls_are_pointed_at_psycopg(monkeypatch):
    # SQLAlchemy would otherwise resolve these to psycopg2, which
    # create_async_engine refuses.
    monkeypatch.setattr(settings, "database_url", "postgresql://u:p@db:5432/renderdesk")
    assert db.database_url() == "postgresql+psycopg://u:p@db:5432/renderdesk"

    monkeypatch.setattr(settings, "database_url", "postgres://u:p@db:5432/renderdesk")
    assert db.database_url() == "postgresql+psycopg://u:p@db:5432/renderdesk"


def test_sync_url_swaps_aiosqlite_for_pysqlite():
    assert db.sqlalchemy_sync_url("sqlite+aiosqlite:///./data/renderdesk.db") == "sqlite:///./data/renderdesk.db"


def test_sync_url_leaves_postgres_alone():
    # psycopg 3 has a sync API, so the same URL works for Alembic.
    url = "postgresql+psycopg://u:p@db:5432/renderdesk"
    assert db.sqlalchemy_sync_url(url) == url


def test_sync_url_defaults_to_the_configured_database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "renderdesk.db"))

    assert db.sqlalchemy_sync_url() == f"sqlite:///{tmp_path / 'renderdesk.db'}"
