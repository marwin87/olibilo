import sqlite3
from contextlib import closing
from pathlib import Path

from app.core.config import Settings
from app.desktop import env

ALEMBIC = Path(__file__).resolve().parents[1] / "alembic"


def test_cookie_secure_off_only_for_dev_and_desktop():
    secret = "s" * 40  # pragma: allowlist secret
    assert Settings(environment="production", jwt_secret=secret).cookie_secure
    assert not Settings(environment="development", jwt_secret=secret).cookie_secure
    desktop = Settings(environment="desktop", desktop_mode=True, jwt_secret=secret)
    assert not desktop.cookie_secure
    assert not desktop.docs_enabled


def test_configure_env_keeps_secret_and_handles_odd_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # configure_env changes directory
    monkeypatch.setattr(env.os, "environ", {})
    data = tmp_path / "Łukasz Żak" / "Olibilo"
    env.configure_env(data)
    first = env.os.environ["JWT_SECRET"]
    env.configure_env(data)
    assert env.os.environ["JWT_SECRET"] == first and len(first) == 64
    assert env.os.environ["DATABASE_URL"] == f"sqlite:///{data / 'olibilo.db'}"
    assert env.os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] == "43200"
    assert (data / "secret.key").stat().st_mode & 0o777 == 0o600


def test_backup_only_when_schema_is_behind(tmp_path):
    db = tmp_path / "Łukasz Żak.db"
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("CREATE TABLE alembic_version (version_num TEXT)")
        con.execute("INSERT INTO alembic_version VALUES ('old')")
    first = env.backup_if_outdated(db, ALEMBIC)
    assert first is not None and first.name.startswith(f"{db.name}.bak-old-")
    assert env.backup_if_outdated(tmp_path / "missing.db", ALEMBIC) is None


def test_migrate_creates_schema_in_odd_path(tmp_path, monkeypatch):
    db = tmp_path / "Łukasz Żak" / "olibilo.db"
    db.parent.mkdir()
    monkeypatch.setattr("app.core.config.settings.database_url", f"sqlite:///{db}")
    env.migrate(db, ALEMBIC)
    with closing(sqlite3.connect(db)) as con:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
    assert "alembic_version" in tables and "users" in tables


def test_retry_after_failed_upgrade_keeps_the_good_backup(tmp_path):
    db = tmp_path / "olibilo.db"
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("CREATE TABLE alembic_version (version_num TEXT)")
        con.execute("INSERT INTO alembic_version VALUES ('old')")
        con.execute("CREATE TABLE payments (x)")
    good = env.backup_if_outdated(db, ALEMBIC)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("DROP TABLE payments")  # half-applied migration, same version
    assert env.backup_if_outdated(db, ALEMBIC) != good
    with closing(sqlite3.connect(good)) as con:
        con.execute("SELECT * FROM payments")


def test_empty_secret_key_is_replaced(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(env.os, "environ", {})
    (tmp_path / "secret.key").write_text("")  # power cut while first writing it
    env.configure_env(tmp_path)
    assert len(env.os.environ["JWT_SECRET"]) == 64
