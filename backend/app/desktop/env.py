"""Runs before app.core.config is imported: stdlib only at module level."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

PORT = 47615
BASE_URL = f"http://127.0.0.1:{PORT}"


def instance_token(secret: str) -> str:
    """Tells this user's running copy apart from anyone else's on the port."""
    return hmac.new(secret.encode(), b"olibilo-show", hashlib.sha256).hexdigest()


def data_dir() -> Path:
    if override := os.environ.get("OLIBILO_DATA_DIR"):
        return Path(override)
    return Path.home() / "Library" / "Application Support" / "Olibilo"


def configure_env(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    key = data / "secret.key"
    if not key.exists() or not key.read_text().strip():
        # written aside and renamed: a power cut never leaves a half-made key
        draft = data / "secret.key.tmp"
        draft.touch(mode=0o600)
        draft.write_text(secrets.token_hex(32))
        draft.replace(key)
    os.environ.update(
        ENVIRONMENT="desktop",
        DESKTOP_MODE="true",
        JWT_SECRET=key.read_text().strip(),
        DATABASE_URL=f"sqlite:///{data / 'olibilo.db'}",
        ACCESS_TOKEN_EXPIRE_MINUTES="43200",
        APP_BASE_URL=BASE_URL,
        ALLOWED_ORIGINS="[]",
    )
    # Settings reads "../.env" relative to the cwd: keep it away from a developer's file.
    os.chdir(data)


def _config(script_location: Path):
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(script_location))
    return cfg


def backup_if_outdated(db: Path, script_location: Path) -> Path | None:
    """Copy the database before an upgrade changes it."""
    if not db.exists():
        return None
    from alembic.script import ScriptDirectory

    con = sqlite3.connect(db)
    try:
        try:
            row = con.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.OperationalError:
            return None
        head = ScriptDirectory.from_config(_config(script_location)).get_current_head()
        if not row or row[0] == head:
            return None
        # A new name every time: after a failed upgrade the database may be half
        # changed under the same version, and the earlier copy is the good one.
        target = db.with_name(
            f"{db.name}.bak-{row[0]}-{datetime.now():%Y%m%d-%H%M%S-%f}"
        )
        draft = db.with_name(f"{db.name}.bak-tmp")
        draft.unlink(missing_ok=True)
        copy = sqlite3.connect(draft)
        try:
            con.backup(copy)
        finally:
            copy.close()
        draft.replace(target)
        return target
    finally:
        con.close()


def migrate(db: Path, script_location: Path) -> None:
    from alembic import command

    backup_if_outdated(db, script_location)
    command.upgrade(_config(script_location), "head")
