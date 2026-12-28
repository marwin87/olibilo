# Olibilo Desktop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Olibilo installs and runs as a standalone app on macOS (Apple Silicon), without Docker, Python or Node.

**Architecture:** One process: uvicorn in a thread serves the FastAPI API plus the statically exported frontend on `127.0.0.1:47615`, shown in a pywebview window, packaged with PyInstaller. All desktop code lives in `backend/app/desktop/` and `backend/desktop.py`; the server (Docker) build behaves as before.

**Tech Stack:** FastAPI, Next.js 16 static export, pywebview, keyring, PyInstaller, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-28-desktop-app-design.md`

## Global Constraints

- Address `127.0.0.1`, fixed port `47615`; `Host` header other than `127.0.0.1` is rejected.
- Data dir: `~/Library/Application Support/Olibilo`.
- Session 30 days (`ACCESS_TOKEN_EXPIRE_MINUTES=43200`); cookies without `Secure`; `/docs` off.
- SMTP password only in Keychain; never returned by the API, never written as plain text.
- Catch-up of today's reminders every 15 minutes.
- macOS only; no Windows or Linux desktop build.
- Docker version and its PWA unchanged: desktop endpoints do not exist there, desktop dependencies are not in the image.
- Artifact: `Olibilo-<version>-macos-arm64.dmg`; push to `main` → version `dev-<sha>`, Actions artifacts, 7 days; release → Releases page.
- **Never `git commit`.** Each task ends with `git add`, a proposed Conventional Commit message (copied with `pbcopy`), and waiting for approval (project CLAUDE.md overrides any skill).
- Frontend: read `frontend/AGENTS.md` first (Next.js 16). No `any`, no `pages/`. Strings only in `frontend/messages/*.json` (strict JSON, all 9 languages). Help stays current.
- Run `unset VIRTUAL_ENV` before any `uv` command: the shell has one pointing at the root `.venv`.
- Backend checks per task: `cd backend && uv run black --check . && uv run mypy app && uv run pytest tests/ -q`.

## Review Focus

1. Wrong SMTP password (Gmail without an app password): **Send test** shows a failure; nothing is marked as sent. → Task 3
2. Keychain access denied or unavailable: saving reports an error, the app still starts, e-mail is off. → Task 3
3. Damaged `smtp.json` (power cut): the app starts, e-mail is off, the form can be saved again. → Task 3
4. User folder with spaces or Polish letters (`/Users/Łukasz Żak`): database opens and migrates. → Task 1
5. Port 47615 taken by another program: readable message, not a silent exit. → Task 6

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/desktop/env.py` | data dir, environment variables, migration with backup (stdlib-only at import) |
| `backend/app/desktop/web.py` | static frontend, security headers, Host check, router mounting |
| `backend/app/desktop/smtp.py` | SMTP config file + keyring, applied to `settings` |
| `backend/app/desktop/api.py` | `/desktop/*` endpoints |
| `backend/app/desktop/autostart.py` | login item (LaunchAgent) |
| `backend/app/desktop/notify.py` | native "due today" notifications |
| `backend/app/desktop/shell.py` | window, Dock, quit/reopen (macOS glue, checked by hand) |
| `backend/desktop.py` | entry point, `--smoke`, `--hidden` |
| `scripts/build_desktop.py` | export frontend, run PyInstaller, make `.dmg` |
| `.github/workflows/desktop.yml` | build and publish artifacts |

---

### Task 1: Desktop settings, data directory, safe migration

**Files:**
- Create: `backend/app/desktop/__init__.py` (empty), `backend/app/desktop/env.py`, `backend/tests/test_desktop_env.py`
- Modify: `backend/app/core/config.py`, `backend/app/routers/auth.py` (`_set_auth_cookie`), `backend/pyproject.toml`

**Interfaces — Produces:**
- `Settings.desktop_mode: bool`, `Settings.cookie_secure: bool`
- `env.PORT = 47615`, `env.BASE_URL = "http://127.0.0.1:47615"`
- `env.data_dir() -> Path` (override with `OLIBILO_DATA_DIR`), `env.configure_env(data: Path) -> None`
- `env.migrate(db: Path, script_location: Path) -> None`

- [ ] **Step 1: Dependencies.** In `backend/pyproject.toml` add under `[dependency-groups]` a `desktop` group and include it in `dev`; add mypy override. Then `uv lock && uv sync --group dev`.

```toml
desktop = [
    "keyring>=25",
    "pywebview>=6.2",
    "pillow>=11",
    "pyinstaller>=6.22",
]
# add to the existing dev list:
#     { include-group = "desktop" },

[[tool.mypy.overrides]]
module = ["webview.*", "AppKit", "Foundation", "objc"]
ignore_missing_imports = true
```

- [ ] **Step 2: Failing tests** — `backend/tests/test_desktop_env.py`

```python
import sqlite3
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
    monkeypatch.setattr(env.os, "environ", {})
    data = tmp_path / "Łukasz Żak" / "Olibilo"
    env.configure_env(data)
    first = env.os.environ["JWT_SECRET"]
    env.configure_env(data)
    assert env.os.environ["JWT_SECRET"] == first and len(first) == 64
    assert env.os.environ["DATABASE_URL"] == f"sqlite:///{data / 'olibilo.db'}"
    assert env.os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] == "43200"


def test_backup_only_when_schema_is_behind(tmp_path):
    db = tmp_path / "Łukasz Żak.db"
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE alembic_version (version_num TEXT)")
        con.execute("INSERT INTO alembic_version VALUES ('old')")
    assert env.backup_if_outdated(db, ALEMBIC) == db.with_suffix(".db.bak-old")
    assert db.with_suffix(".db.bak-old").exists()
    assert env.backup_if_outdated(tmp_path / "missing.db", ALEMBIC) is None
```

Run: `uv run pytest tests/test_desktop_env.py -q` → FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement.** `config.py`: add the field next to `environment` and the property next to `docs_enabled`:

```python
    # Set by the desktop launcher: http on loopback, single machine.
    desktop_mode: bool = False

    @property
    def cookie_secure(self) -> bool:
        return self.environment != "development" and not self.desktop_mode
```

`auth.py`, in `_set_auth_cookie`: `secure = settings.cookie_secure`.

`backend/app/desktop/env.py`:

```python
"""Runs before app.core.config is imported: stdlib only at module level."""

import os
import secrets
import sqlite3
from pathlib import Path

PORT = 47615
BASE_URL = f"http://127.0.0.1:{PORT}"


def data_dir() -> Path:
    if override := os.environ.get("OLIBILO_DATA_DIR"):
        return Path(override)
    return Path.home() / "Library" / "Application Support" / "Olibilo"


def configure_env(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    key = data / "secret.key"
    if not key.exists():
        key.write_text(secrets.token_hex(32))
        key.chmod(0o600)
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
        target = db.with_suffix(f".db.bak-{row[0]}")
        copy = sqlite3.connect(target)
        try:
            con.backup(copy)
        finally:
            copy.close()
        return target
    finally:
        con.close()


def migrate(db: Path, script_location: Path) -> None:
    from alembic import command

    backup_if_outdated(db, script_location)
    command.upgrade(_config(script_location), "head")
```

Note: the test changes no cwd permanently only if it restores it — add `monkeypatch.chdir(tmp_path)` as the first line of `test_configure_env_keeps_secret_and_handles_odd_path`.

- [ ] **Step 4:** Run backend checks → PASS.
- [ ] **Step 5:** Stage; message `feat(desktop): data directory, desktop settings and safe migration`; wait.

---

### Task 2: Serve the frontend from FastAPI

**Files:** Create `backend/app/desktop/web.py`, `backend/tests/test_desktop_web.py`

**Interfaces — Produces:** `web.mount_desktop(app: FastAPI, web_dir: Path, routers: Sequence[APIRouter] = ()) -> None` — call once, before the first request.

- [ ] **Step 1: Failing test**

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.desktop.web import mount_desktop


def _client(tmp_path) -> TestClient:
    web = tmp_path / "web"
    (web / "dashboard").mkdir(parents=True)
    for name in ("index.html", "login.html", "404.html", "dashboard.html"):
        (web / name).write_text(name)
    (web / "dashboard" / "bills.html").write_text("bills")
    (tmp_path / "secret").write_text("nope")
    app = FastAPI()
    mount_desktop(app, web)
    return TestClient(app, base_url="http://127.0.0.1:47615")


def test_clean_urls_headers_and_404(tmp_path):
    c = _client(tmp_path)
    assert c.get("/").text == "index.html"
    assert c.get("/login?session_expired=1").text == "login.html"
    assert c.get("/dashboard").text == "dashboard.html"
    assert c.get("/dashboard/bills").text == "bills"
    assert c.get("/nope").status_code == 404
    assert "default-src 'self'" in c.get("/login").headers["content-security-policy"]


def test_no_escape_from_web_dir(tmp_path):
    c = _client(tmp_path)
    assert c.get("/..%2Fsecret").status_code == 404


def test_foreign_host_rejected(tmp_path):
    c = _client(tmp_path)
    assert c.get("/login", headers={"host": "evil.example"}).status_code == 400
```

Run → FAIL (module missing).

- [ ] **Step 2: Implement** `web.py`

```python
"""Desktop only: what Next's server and proxy.ts do in the Docker version."""

from collections.abc import Sequence
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
_HEADERS = {
    "Content-Security-Policy": _CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


def mount_desktop(
    app: FastAPI, web_dir: Path, routers: Sequence[APIRouter] = ()
) -> None:
    root = web_dir.resolve()
    for router in routers:
        app.include_router(router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(_HEADERS)
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/{path:path}", include_in_schema=False)  # last: API routes win
    def frontend(path: str):
        for candidate in (root / path, root / f"{path or 'index'}.html"):
            if candidate.resolve().is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(root / "404.html", status_code=404)
```

- [ ] **Step 3:** Backend checks → PASS. Stage; `feat(desktop): serve exported frontend from the backend`; wait.

---

### Task 3: SMTP settings (store + API)

**Files:** Create `backend/app/desktop/smtp.py`, `backend/app/desktop/api.py`, `backend/tests/test_desktop_smtp.py`

**Interfaces — Produces:**
- `smtp.SmtpConfig(host, port, user, use_tls, from_addr)`; `smtp.load(data) -> SmtpConfig`; `smtp.save(data, cfg, password: str | None)` (`None` keeps the stored password, `""` removes it); `smtp.apply(data) -> None`
- `api.router` with `GET/PUT /desktop/smtp`, `POST /desktop/smtp/test`
- `GET` → `{host, port, user, use_tls, from_addr, has_password}`; `PUT` body: same minus `has_password` plus `password: str | null`

- [ ] **Step 1: Failing tests**

```python
import keyring
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.deps import current_user
from app.desktop import api, smtp
from app.services.notify import NotificationError

PASSWORD = "app-pass-123"  # pragma: allowlist secret


@pytest.fixture()
def vault(monkeypatch, tmp_path):
    store: dict = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: store.update({u: p}))
    monkeypatch.setattr(keyring, "get_password", lambda s, u: store.get(u))
    monkeypatch.setattr(keyring, "delete_password", lambda s, u: store.pop(u, None))
    monkeypatch.setenv("OLIBILO_DATA_DIR", str(tmp_path))
    for name in ("smtp_host", "smtp_user", "smtp_password", "reminder_from"):
        monkeypatch.setattr(settings, name, None)
    return store


@pytest.fixture()
def http(vault):
    class Me:
        email = "me@home.pl"

    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[current_user] = lambda: Me()
    return TestClient(app)


BODY = {"host": "smtp.x.pl", "port": 587, "user": "u@x.pl", "use_tls": True, "from_addr": ""}


def test_save_applies_and_never_returns_password(http, vault, tmp_path):
    r = http.put("/desktop/smtp", json={**BODY, "password": PASSWORD})
    assert r.status_code == 200 and r.json()["has_password"] is True
    assert PASSWORD not in r.text + (tmp_path / "smtp.json").read_text()
    assert settings.smtp_host == "smtp.x.pl" and settings.reminder_from == "u@x.pl"
    assert settings.smtp_password.get_secret_value() == PASSWORD
    http.put("/desktop/smtp", json={**BODY, "password": None})
    assert vault["password"] == PASSWORD


def test_test_mail_reports_failure(http, monkeypatch):
    http.put("/desktop/smtp", json={**BODY, "password": PASSWORD})

    def boom(*a, **k):
        raise NotificationError("auth failed")

    monkeypatch.setattr(api, "send", boom)
    assert http.post("/desktop/smtp/test").status_code == 502


def test_locked_vault(http, monkeypatch, tmp_path):
    def denied(*a, **k):
        raise keyring.errors.KeyringError("denied")

    monkeypatch.setattr(keyring, "set_password", denied)
    monkeypatch.setattr(keyring, "get_password", denied)
    r = http.put("/desktop/smtp", json={**BODY, "password": PASSWORD})
    assert r.status_code == 503
    assert not (tmp_path / "smtp.json").exists()
    smtp.apply(tmp_path)  # must not raise
    assert settings.smtp_host is None


def test_damaged_file_means_email_off(vault, tmp_path):
    (tmp_path / "smtp.json").write_text('{"host": "sm')
    smtp.apply(tmp_path)
    assert settings.smtp_host is None


def test_server_app_has_no_desktop_routes(client):
    assert client.get("/desktop/smtp").status_code == 404
```

Run → FAIL.

- [ ] **Step 2: Implement** `smtp.py`

```python
"""SMTP settings for the desktop app: a file for the plain fields, the OS vault for the password."""

import logging
from pathlib import Path

import keyring
from keyring.errors import KeyringError
from pydantic import BaseModel, Field, SecretStr, ValidationError

from app.core.config import settings

logger = logging.getLogger(__name__)
_SERVICE = "Olibilo SMTP"
_ACCOUNT = "password"


class SmtpConfig(BaseModel):
    host: str = ""
    port: int = Field(587, ge=1, le=65535)
    user: str = ""
    use_tls: bool = True
    from_addr: str = ""


def load(data: Path) -> SmtpConfig:
    try:
        return SmtpConfig.model_validate_json((data / "smtp.json").read_text("utf-8"))
    except FileNotFoundError:
        return SmtpConfig()
    except (ValidationError, UnicodeDecodeError):
        logger.exception("smtp.json is damaged; e-mail stays off until saved again")
        return SmtpConfig()


def password() -> str | None:
    try:
        return keyring.get_password(_SERVICE, _ACCOUNT)
    except KeyringError:
        logger.exception("Cannot read the SMTP password from the system vault")
        return None


def save(data: Path, cfg: SmtpConfig, new_password: str | None) -> None:
    # Vault first: if it refuses, nothing is changed.
    if new_password:
        keyring.set_password(_SERVICE, _ACCOUNT, new_password)
    elif new_password == "" and password() is not None:
        keyring.delete_password(_SERVICE, _ACCOUNT)
    (data / "smtp.json").write_text(cfg.model_dump_json(), "utf-8")


def apply(data: Path) -> None:
    """Feed the existing mail code, which reads `settings`."""
    cfg = load(data)
    secret = password() if cfg.host and cfg.user else None
    settings.smtp_host = cfg.host or None
    settings.smtp_port = cfg.port
    settings.smtp_user = cfg.user or None
    settings.smtp_password = SecretStr(secret) if secret else None
    settings.smtp_use_tls = cfg.use_tls
    settings.reminder_from = cfg.from_addr or cfg.user or None
```

`api.py`

```python
"""Endpoints that exist only in the desktop app (mounted by desktop.py)."""

from fastapi import APIRouter, Depends, HTTPException
from keyring.errors import KeyringError

from app.core.config import settings
from app.core.deps import current_user
from app.core.i18n import BRAND
from app.desktop import env, smtp
from app.models.user import User
from app.services.notify import NotificationError, send, smtp_url

router = APIRouter(prefix="/desktop", tags=["desktop"])


class SmtpOut(smtp.SmtpConfig):
    has_password: bool


class SmtpIn(smtp.SmtpConfig):
    password: str | None = None


def _out() -> SmtpOut:
    cfg = smtp.load(env.data_dir())
    return SmtpOut(**cfg.model_dump(), has_password=smtp.password() is not None)


@router.get("/smtp", response_model=SmtpOut)
def get_smtp(_: User = Depends(current_user)):
    return _out()


@router.put("/smtp", response_model=SmtpOut)
def put_smtp(body: SmtpIn, _: User = Depends(current_user)):
    data = env.data_dir()
    cfg = smtp.SmtpConfig(**body.model_dump(exclude={"password"}))
    try:
        smtp.save(data, cfg, body.password)
    except KeyringError:
        raise HTTPException(503, "Password vault unavailable") from None
    smtp.apply(data)
    return _out()


@router.post("/smtp/test", status_code=204)
def test_smtp(user: User = Depends(current_user)):
    if settings.smtp_host is None:
        raise HTTPException(400, "SMTP not configured")
    url = smtp_url(
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=(
            settings.smtp_password.get_secret_value() if settings.smtp_password else None
        ),
        use_tls=settings.smtp_use_tls,
        from_addr=settings.reminder_from or "",
        to_addr=user.email,
    )
    try:
        send(url, BRAND["name"], "✅ E-mail notifications are working.")
    except NotificationError:
        raise HTTPException(502, "E-mail delivery failed") from None
```

- [ ] **Step 3:** Backend checks → PASS. Stage; `feat(desktop): smtp settings stored in the system vault`; wait.

---

### Task 4: Catch-up, autostart, native notifications

**Files:** Modify `backend/app/services/reminder_job.py`, `backend/app/main.py`, `backend/app/desktop/api.py`; create `backend/app/desktop/autostart.py`, `backend/app/desktop/notify.py`, `backend/tests/test_desktop_background.py`

**Interfaces — Produces:**
- `reminder_job.send_desktop_reminders(SessionLocal, now: datetime | None = None) -> None`
- `autostart.is_enabled() -> bool`, `autostart.set_enabled(on: bool, command: list[str]) -> None`, `autostart.command() -> list[str]`
- `GET /desktop/autostart` → `{enabled}`; `PUT` body `{enabled}`
- `notify.notify_due_today(SessionLocal, show: Callable[[str, str], None], seen: set[tuple[int, date]]) -> None`

One job, not two: two overlapping senders could mail the same reminder twice.

- [ ] **Step 1: Failing tests**

```python
import plistlib
from datetime import UTC, datetime

from app.desktop import autostart, notify
from app.services import reminder_job
from tests.test_reminder_job import _make_bill, _make_instance, _make_user


def test_desktop_job_catches_up_each_quarter(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(reminder_job, "send_daily_reminders", lambda s: calls.append("tick"))
    monkeypatch.setattr(reminder_job, "send_catchup_reminders", lambda s: calls.append("catchup"))
    for minute in (14, 15, 16, 30):
        reminder_job.send_desktop_reminders(None, datetime(2026, 1, 1, 8, minute, tzinfo=UTC))
    assert calls == ["tick", "catchup", "tick", "catchup"]


def test_autostart_roundtrip(tmp_path, monkeypatch):
    plist = tmp_path / "olibilo.plist"
    monkeypatch.setattr(autostart, "_PLIST", plist)
    autostart.set_enabled(True, ["/Applications/Olibilo.app/x", "--hidden"])
    assert autostart.is_enabled()
    assert plistlib.loads(plist.read_bytes())["ProgramArguments"][-1] == "--hidden"
    autostart.set_enabled(False, [])
    assert not autostart.is_enabled()


def test_notifies_once_and_only_when_opted_in(db_sessionmaker):
    db = db_sessionmaker()
    user = _make_user(db)
    bill = _make_bill(db, user.id)
    _make_instance(db, bill.id, datetime.now(UTC).date())
    db.commit()
    shown: list = []
    seen: set = set()
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert shown == []
    user.browser_notifications_enabled = True
    db.commit()
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert len(shown) == 1 and "Internet" in shown[0]
    db.close()
```

Run → FAIL.

- [ ] **Step 2: Implement.** Append to `reminder_job.py`:

```python
def send_desktop_reminders(
    SessionLocal: sessionmaker, now: datetime | None = None
) -> None:
    """Desktop's per-minute job. A sleeping computer misses ticks, so every quarter
    hour it catches up on everything already due today (sent flags stop repeats)."""
    if (now or tz._utcnow()).minute % 15 == 0:
        send_catchup_reminders(SessionLocal)
    else:
        send_daily_reminders(SessionLocal)
```

In `main.py` import it and replace the first `add_job` target:

```python
    scheduler.add_job(
        send_desktop_reminders if settings.desktop_mode else send_daily_reminders,
        "cron",
        minute="*",
        args=[SessionLocal],
    )
```

`autostart.py`

```python
"""Start Olibilo (hidden) when the user logs in."""

import plistlib
import sys
from pathlib import Path

_PLIST = Path.home() / "Library" / "LaunchAgents" / "pl.olibilo.app.plist"


def command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--hidden"]
    return [sys.executable, str(Path(__file__).parents[2] / "desktop.py"), "--hidden"]


def is_enabled() -> bool:
    return _PLIST.exists()


def set_enabled(on: bool, args: list[str]) -> None:
    if on:
        _PLIST.parent.mkdir(parents=True, exist_ok=True)
        _PLIST.write_bytes(
            plistlib.dumps(
                {"Label": "pl.olibilo.app", "ProgramArguments": args, "RunAtLoad": True}
            )
        )
    else:
        _PLIST.unlink(missing_ok=True)
```

Add to `api.py`:

```python
class Autostart(BaseModel):
    enabled: bool


@router.get("/autostart", response_model=Autostart)
def get_autostart(_: User = Depends(current_user)):
    return Autostart(enabled=autostart.is_enabled())


@router.put("/autostart", response_model=Autostart)
def put_autostart(body: Autostart, _: User = Depends(current_user)):
    autostart.set_enabled(body.enabled, autostart.command())
    return Autostart(enabled=autostart.is_enabled())
```
(imports: `from pydantic import BaseModel`, `from app.desktop import autostart, env, smtp`)

`notify.py`

```python
"""Native "payment due today" notifications (the webview cannot show browser ones)."""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import sessionmaker

from app.core import tz
from app.core.i18n import t
from app.models.bill import BillTemplate, PaymentInstance, PaymentStatus
from app.models.user import User


def notify_due_today(
    SessionLocal: sessionmaker,
    show: Callable[[str, str], None],
    seen: set[tuple[int, date]],
) -> None:
    # ponytail: `seen` lives in memory, so a restart notifies once more; persist if that annoys.
    with SessionLocal() as db:
        users = db.query(User).filter(
            User.is_active.is_(True), User.browser_notifications_enabled.is_(True)
        )
        for user in users:
            today = tz.today_for(user)
            rows = (
                db.query(PaymentInstance.id, BillTemplate.name)
                .join(BillTemplate, PaymentInstance.bill_id == BillTemplate.id)
                .filter(
                    BillTemplate.user_id == user.id,
                    PaymentInstance.due_date == today,
                    PaymentInstance.status != PaymentStatus.paid,
                    PaymentInstance.hidden.is_(None),
                )
            )
            for instance_id, name in rows:
                if (instance_id, today) in seen:
                    continue
                title = t(
                    user.language_preference or "en", "NotificationToggle.paymentIncoming"
                )
                show(title, f"{name} — {today.isoformat()}")
                seen.add((instance_id, today))
```

- [ ] **Step 3:** Backend checks → PASS. Stage; `feat(desktop): reminder catch-up, autostart and native notifications`; wait.

---

### Task 5: Frontend desktop variant

**Files:**
- Modify: `frontend/next.config.ts`, `frontend/src/app/manifest.ts`, `frontend/src/components/pwa-register.tsx`, `frontend/src/components/settings/BrowserNotificationsTile.tsx`, `frontend/src/app/dashboard/settings/page.tsx`, `frontend/src/components/help/HelpContent.tsx`, `frontend/messages/*.json`
- Create: `frontend/src/lib/desktop.ts`, `frontend/src/components/settings/SmtpServerTile.tsx`, `frontend/src/components/settings/AutostartTile.tsx`

**Interfaces — Consumes:** `/desktop/smtp`, `/desktop/smtp/test`, `/desktop/autostart`. **Produces:** build flags `DESKTOP_BUILD=1` (export), `NEXT_PUBLIC_DESKTOP=1` (UI), `NEXT_PUBLIC_API_URL=""`.

- [ ] **Step 1: Build config.** `next.config.ts`:

```ts
const desktop = process.env.DESKTOP_BUILD === "1";

const nextConfig: NextConfig = {
  output: desktop ? "export" : "standalone",
  images: { unoptimized: true },
  // A static export has no server to set headers; the desktop backend does that.
  ...(desktop ? {} : { headers: serverHeaders }),
};
```
where `serverHeaders` is the current `async headers()` body moved into `async function serverHeaders() { ... }` above, unchanged. In `manifest.ts` add `export const dynamic = "force-static";`.

`src/lib/desktop.ts`:

```ts
export const IS_DESKTOP = process.env.NEXT_PUBLIC_DESKTOP === "1";
```

`pwa-register.tsx`: first line of the effect becomes `if (IS_DESKTOP) return;`.

- [ ] **Step 2: Notifications tile.** In `BrowserNotificationsTile.tsx`: in desktop the switch needs no browser permission. Add `const [desktopOn, setDesktopOn] = useState(profile.browser_notifications_enabled);` and, as the first branch of the tile body:

```tsx
{IS_DESKTOP ? (
  <Switch
    checked={desktopOn}
    label={tp("browserNotifications.toggle")}
    onChange={(v) => {
      setDesktopOn(v);
      updateMe({ browser_notifications_enabled: v }).then(
        () => showToast(tp("settingsSaved")),
        () => setDesktopOn(!v),
      );
    }}
  />
) : permission === "denied" ? (
```

- [ ] **Step 3: `SmtpServerTile.tsx`**

```tsx
"use client";

import { useEffect, useState } from "react";
import { Server } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch } from "@/lib/api";
import { useToast } from "@/context/toast-context";
import { Switch } from "@/components/ui/Switch";
import { Tile } from "./Tile";

interface Smtp {
  host: string;
  port: number;
  user: string;
  use_tls: boolean;
  from_addr: string;
  has_password: boolean;
}

const INPUT =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100";

export function SmtpServerTile({
  t,
  onDirtyChange,
  isCollapsed,
  onToggle,
}: {
  t: ReturnType<typeof useTranslations>;
  onDirtyChange: (dirty: boolean) => void;
  isCollapsed?: boolean;
  onToggle?: () => void;
}) {
  const tp = useTranslations("SettingsPage");
  const showToast = useToast();
  const [saved, setSaved] = useState<Smtp | null>(null);
  const [form, setForm] = useState<Smtp | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Smtp>("/desktop/smtp").then(
      (s) => {
        setSaved(s);
        setForm(s);
      },
      () => setError(tp("smtp.loadFailed")),
    );
  }, [tp]);

  const dirty = password !== "" || JSON.stringify(form) !== JSON.stringify(saved);
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

  async function save() {
    if (!form) return;
    setBusy(true);
    setError(null);
    try {
      const next = await apiFetch<Smtp>("/desktop/smtp", {
        method: "PUT",
        body: JSON.stringify({ ...form, password: password || null }),
      });
      setSaved(next);
      setForm(next);
      setPassword("");
      showToast(tp("settingsSaved"));
    } catch {
      setError(tp("smtp.saveFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function sendTest() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/desktop/smtp/test", { method: "POST" });
      showToast(tp("smtp.testSent"));
    } catch {
      setError(tp("smtp.testFailed"));
    } finally {
      setBusy(false);
    }
  }

  const field = (key: "host" | "port" | "user" | "from_addr", type = "text") =>
    form && (
      <label className="block space-y-1 text-sm text-slate-600 dark:text-slate-300">
        <span>{tp(`smtp.${key}`)}</span>
        <input
          className={INPUT}
          type={type}
          value={form[key]}
          onChange={(e) =>
            setForm({ ...form, [key]: key === "port" ? Number(e.target.value) : e.target.value })
          }
        />
      </label>
    );

  return (
    <Tile
      color="yellow"
      icon={Server}
      title={tp("smtp.title")}
      description={tp("smtp.description")}
      t={t}
      isCollapsed={isCollapsed}
      onToggle={onToggle}
      isDirty={dirty}
      isSaving={busy}
      saveError={error}
      onSave={save}
      onCancel={() => {
        setForm(saved);
        setPassword("");
        setError(null);
      }}
    >
      {field("host")}
      {field("port", "number")}
      {field("user")}
      <label className="block space-y-1 text-sm text-slate-600 dark:text-slate-300">
        <span>{tp("smtp.password")}</span>
        <input
          className={INPUT}
          type="password"
          autoComplete="off"
          value={password}
          placeholder={form?.has_password ? tp("smtp.passwordSaved") : ""}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {field("from_addr")}
      {form && (
        <Switch checked={form.use_tls} onChange={(v) => setForm({ ...form, use_tls: v })} label={tp("smtp.useTls")} />
      )}
      <button
        type="button"
        onClick={sendTest}
        disabled={busy || dirty || !saved?.host}
        className="rounded-lg border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium text-slate-600 shadow-sm disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
      >
        {tp("smtp.sendTest")}
      </button>
    </Tile>
  );
}
```

`AutostartTile.tsx`

```tsx
"use client";

import { useEffect, useState } from "react";
import { Power } from "lucide-react";
import { useTranslations } from "next-intl";
import { apiFetch } from "@/lib/api";
import { useToast } from "@/context/toast-context";
import { Switch } from "@/components/ui/Switch";
import { Tile } from "./Tile";

export function AutostartTile({
  t,
  isCollapsed,
  onToggle,
}: {
  t: ReturnType<typeof useTranslations>;
  isCollapsed?: boolean;
  onToggle?: () => void;
}) {
  const tp = useTranslations("SettingsPage");
  const showToast = useToast();
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    apiFetch<{ enabled: boolean }>("/desktop/autostart").then((r) => setEnabled(r.enabled), () => {});
  }, []);

  return (
    <Tile
      color="purple"
      icon={Power}
      title={tp("autostart.title")}
      description={tp("autostart.description")}
      t={t}
      isCollapsed={isCollapsed}
      onToggle={onToggle}
    >
      <Switch
        checked={enabled}
        label={tp("autostart.toggle")}
        onChange={(v) =>
          apiFetch<{ enabled: boolean }>("/desktop/autostart", {
            method: "PUT",
            body: JSON.stringify({ enabled: v }),
          }).then((r) => {
            setEnabled(r.enabled);
            showToast(tp("settingsSaved"));
          }, () => {})
        }
      />
    </Tile>
  );
}
```

- [ ] **Step 4: Settings page.** Import both tiles and `IS_DESKTOP`. In `TILES_BY_TAB`:

```ts
  preferences: ["currency", "timeZone", "decimalSeparator", "languages", ...(IS_DESKTOP ? ["autostart"] : [])],
  notifications: [...(IS_DESKTOP ? ["smtp"] : []), "email", "telegram", "browser"],
```
Add `const [smtpDirty, setSmtpDirty] = useState(false);` and `const onSmtpDirty = useCallback((d: boolean) => setSmtpDirty(d), []);` beside `onTelegramDirty`, and include `smtpDirty` everywhere `telegramDirty` is read (unsaved-changes guard). Render `{IS_DESKTOP && <SmtpServerTile {...tileFold("smtp")} t={t} onDirtyChange={onSmtpDirty} />}` before `EmailNotificationsTile`, and `{IS_DESKTOP && <AutostartTile {...tileFold("autostart")} t={t} />}` after the languages tile.

- [ ] **Step 5: Strings.** Add to `SettingsPage` in all 9 `frontend/messages/*.json`. English:

```jsonc
"smtp": {
  "title": "Mail server",
  "description": "The account Olibilo sends your e-mail reminders from.",
  "host": "Server address", "port": "Port", "user": "Login", "password": "Password",  // pragma: allowlist secret
  "passwordSaved": "Saved. Type to replace", "from_addr": "Sender address (optional)",  // pragma: allowlist secret
  "useTls": "Encrypted connection (STARTTLS)", "sendTest": "Send test",
  "testSent": "Test e-mail sent", "testFailed": "The test e-mail could not be sent. Check the address, login and password.",
  "saveFailed": "Could not save. The system password store may be locked.",
  "loadFailed": "Could not load the mail settings."
},
"autostart": {
  "title": "Start with the computer",
  "description": "Reminders are sent only while Olibilo is running.",
  "toggle": "Start Olibilo when I log in"
}
```
Polish:

```jsonc
"smtp": {
  "title": "Serwer poczty",
  "description": "Konto, z którego Olibilo wysyła przypomnienia e-mail.",
  "host": "Adres serwera", "port": "Port", "user": "Login", "password": "Hasło",  // pragma: allowlist secret
  "passwordSaved": "Zapisane. Wpisz, aby zmienić", "from_addr": "Adres nadawcy (opcjonalnie)",  // pragma: allowlist secret
  "useTls": "Szyfrowane połączenie (STARTTLS)", "sendTest": "Wyślij test",
  "testSent": "Testowy e-mail wysłany", "testFailed": "Nie udało się wysłać testu. Sprawdź adres, login i hasło.",
  "saveFailed": "Nie udało się zapisać. Magazyn haseł systemu może być zablokowany.",
  "loadFailed": "Nie udało się wczytać ustawień poczty."
},
"autostart": {
  "title": "Uruchamiaj z komputerem",
  "description": "Przypomnienia wychodzą tylko, gdy Olibilo działa.",
  "toggle": "Uruchamiaj Olibilo po zalogowaniu"
}
```
Translate the English block into `de es fr it nl pt zh` with the same keys.

- [ ] **Step 6: Help.** In `HelpContent.tsx` replace the `settings` section of `SECTIONS`:

```ts
  { key: "settings", items: ["reminders", ...(IS_DESKTOP ? ["mailServer", "keepRunning"] : []), "backup", "restore", "categories", "language", "account", ...(IS_DESKTOP ? [] : ["install"])] },
```
Add labels `mailServer: tSettings("smtp.title")`, `sendTest: tSettings("smtp.sendTest")`. Add under `Help.items` in all 9 files; English and Polish:

```json
"mailServer": { "q": "How is e-mail set up?", "s1": "Open <b>{settings}</b> → <b>{tabNotifications}</b> → <b>{mailServer}</b> and fill in the server, login and password.", "s2": "Gmail and similar services need an “app password”, created in the mail account’s security settings.", "s3": "Save, then press <b>{sendTest}</b>." },
"keepRunning": { "q": "Why did no reminder arrive?", "s1": "Reminders are sent only while the computer is on and Olibilo is running. Closing the window keeps it running.", "s2": "If the computer was off for a whole day, that day’s reminders are not sent later." }
```
```json
"mailServer": { "q": "Jak ustawić e-mail?", "s1": "Otwórz <b>{settings}</b> → <b>{tabNotifications}</b> → <b>{mailServer}</b> i wpisz serwer, login i hasło.", "s2": "Gmail i podobne usługi wymagają „hasła aplikacji”, tworzonego w ustawieniach bezpieczeństwa konta pocztowego.", "s3": "Zapisz, a potem naciśnij <b>{sendTest}</b>." },
"keepRunning": { "q": "Dlaczego nie przyszło przypomnienie?", "s1": "Przypomnienia wychodzą tylko, gdy komputer jest włączony, a Olibilo działa. Zamknięcie okna go nie wyłącza.", "s2": "Jeśli komputer był wyłączony przez cały dzień, przypomnienia z tego dnia nie są wysyłane później." }
```

- [ ] **Step 7: Verify.** `cd frontend && npm run lint && npm run build` → PASS (server build). `for f in messages/*.json; do python3 -m json.tool "$f" >/dev/null || echo BAD $f; done` → no output. The export build is verified in Task 7.
- [ ] **Step 8:** Stage; `feat(desktop): mail server and autostart settings in the desktop build`; wait.

---

### Task 6: Entry point and window shell

**Files:** Create `backend/desktop.py`, `backend/app/desktop/shell.py`, `backend/tests/test_desktop_entry.py`; modify `backend/app/desktop/api.py`

**Interfaces — Consumes:** everything above. **Produces:** `python desktop.py [--hidden|--smoke]`; `desktop.port_state() -> str` (`"free"`, `"ours"`, `"taken"`); `POST /desktop/show` (no auth; shows the window); `api.show_window: Callable[[], None]`; `shell.run(url, data, hidden, on_ready)`.

- [ ] **Step 1: Failing test**

```python
import socket

import desktop


def test_port_states():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert desktop.port_state(port) == "free"
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        assert desktop.port_state(other.getsockname()[1]) == "taken"
```

- [ ] **Step 2: Implement.** In `api.py`:

```python
show_window: Callable[[], None] = lambda: None  # set by desktop.py


@router.post("/show")
def show():
    """A second launch asks the running copy to come forward."""
    show_window()
    return {"app": "olibilo"}
```

`backend/desktop.py`:

```python
"""Desktop entry point: `python desktop.py [--hidden|--smoke]`."""

import logging
import os
import socket
import sys
import threading
import time
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.desktop import env

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def port_state(port: int = env.PORT) -> str:
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return "free"
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/desktop/show", method="POST")
        with urllib.request.urlopen(req, timeout=2) as r:
            return "ours" if b"olibilo" in r.read() else "taken"
    except OSError:
        return "taken"


def _logging(data: Path) -> None:
    handler = RotatingFileHandler(data / "olibilo.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def _web_dir() -> Path:
    bundled = ROOT / "web"
    return bundled if bundled.is_dir() else ROOT.parent / "build" / "desktop" / "frontend" / "out"


def _serve(data: Path):
    """Migrate, mount and start the server; returns once it accepts requests."""
    env.migrate(data / "olibilo.db", ROOT / "alembic")

    import uvicorn

    from app.desktop import api, smtp
    from app.desktop.web import mount_desktop
    from app.main import app

    smtp.apply(data)
    mount_desktop(app, _web_dir(), [api.router])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=env.PORT, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    return server


def main(argv: list[str]) -> int:
    data = env.data_dir().resolve()
    version = ROOT / "version.txt"
    if version.is_file():
        os.environ["APP_VERSION"] = version.read_text().strip()
    env.configure_env(data)
    _logging(data)
    from app.desktop import shell

    state = port_state()
    if state == "ours":
        return 0
    if state == "taken":
        shell.error(f"Port {env.PORT} is used by another program. Close it and start Olibilo again.")
        return 1
    try:
        _serve(data)
    except Exception:
        logging.getLogger("app").exception("Startup failed")
        if "--smoke" not in argv:
            shell.error(f"Olibilo could not start. Details: {data / 'olibilo.log'}")
        return 1
    if "--smoke" in argv:
        for path in ("/health", "/login"):
            urllib.request.urlopen(env.BASE_URL + path, timeout=5).close()
        return 0
    shell.run(env.BASE_URL + "/dashboard", data, hidden="--hidden" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

The window opens `/dashboard`: the dashboard layout already redirects a signed-out user to `/login`, which replaces what `proxy.ts` did.

`shell.py`:

```python
"""macOS glue: window and background running. Checked by hand (see Task 6)."""

import subprocess
from datetime import date
from pathlib import Path

import webview
from apscheduler.schedulers.background import BackgroundScheduler

from app.core.database import SessionLocal
from app.desktop import api, autostart, notify

_quitting = False


def error(message: str) -> None:
    webview.create_window("Olibilo", html=f"<p style='font:16px sans-serif;padding:24px'>{message}</p>", width=520, height=200)
    webview.start()


def _mac_notify(title: str, body: str) -> None:
    # argv, not string formatting: a bill name must not become AppleScript.
    script = "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
    subprocess.run(["osascript", "-e", script, title, body], check=False)


def _mac_hooks(window) -> None:
    import Foundation
    import objc
    from webview.platforms import cocoa

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        window.show()
        return True

    def applicationShouldTerminate_(self, app):  # Cmd+Q, Dock "Quit", log out
        global _quitting
        _quitting = True
        return Foundation.YES

    objc.classAddMethods(
        cocoa.BrowserView.AppDelegate,
        [applicationShouldHandleReopen_hasVisibleWindows_, applicationShouldTerminate_],
    )
    # App Nap would throttle the scheduler while the window is hidden.
    global _activity
    _activity = Foundation.NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
        0x00FFFFFF, "Payment reminders"
    )


def run(url: str, data: Path, *, hidden: bool) -> None:
    first_run = data / "first-run-done"
    if not first_run.exists():
        autostart.set_enabled(True, autostart.command())
        first_run.touch()

    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window("Olibilo", url, width=1200, height=800, hidden=hidden)

    def on_closing():
        if _quitting:
            return True
        window.hide()
        return False

    window.events.closing += on_closing
    api.show_window = window.show

    _mac_hooks(window)
    show = _mac_notify

    seen: set[tuple[int, date]] = set()
    scheduler = BackgroundScheduler()
    scheduler.add_job(notify.notify_due_today, "interval", minutes=15, args=[SessionLocal, show, seen])
    scheduler.start()
    # private_mode=False keeps cookies and localStorage between launches.
    webview.start(
        lambda: notify.notify_due_today(SessionLocal, show, seen),
        private_mode=False,
        storage_path=str(data / "webview"),
    )
```

- [ ] **Step 3:** In `backend/pyproject.toml` add `"app/desktop/shell.py"` to `[tool.coverage.run] omit` (GUI glue, checked by hand; otherwise it counts against the 80% threshold). Backend checks → PASS.
- [ ] **Step 4: Check by hand on macOS** (export first: run Task 7 Step 1, or `--skip-package` once Task 7 exists): `uv run python desktop.py`. Verify: sign-in; close window → Dock icon reopens it; Cmd+Q quits; second launch does not open a second copy; a bill due today with notifications on shows a system notification. **If the notification does not appear**, hide `BrowserNotificationsTile` when `IS_DESKTOP`, delete `notify.py`, its test and the scheduler lines, and tell the user (spec allows this).
- [ ] **Step 5:** Stage; `feat(desktop): window, background running and entry point`; wait.

---

### Task 7: Build script and package

**Files:** Create `scripts/build_desktop.py`; modify `.gitignore` (add `build/`)

**Interfaces — Produces:** `uv run --project backend python scripts/build_desktop.py [--version X] [--skip-package]` → `build/desktop/dist/…`, `build/desktop/Olibilo-X-macos-arm64.dmg`.

- [ ] **Step 1: `scripts/build_desktop.py`**

```python
"""Build the macOS desktop app."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "desktop"


def run(*cmd: str, cwd: Path = ROOT, env: dict | None = None) -> None:
    subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=cwd, env=env, check=True)


def build_frontend(version: str) -> Path:
    # A copy without proxy.ts: a static export cannot run it (desktop/web.py does its job).
    shutil.rmtree(OUT, ignore_errors=True)
    frontend = OUT / "frontend"
    skip = shutil.ignore_patterns("node_modules", ".next", "out", "tests", ".env*", "test-results", "playwright-report")
    shutil.copytree(ROOT / "frontend", frontend, ignore=skip)
    shutil.copytree(ROOT / "assets", OUT / "assets")
    (frontend / "src" / "proxy.ts").unlink()
    env = {**os.environ, "DESKTOP_BUILD": "1", "NEXT_PUBLIC_DESKTOP": "1", "NEXT_PUBLIC_API_URL": "", "NEXT_PUBLIC_APP_VERSION": version}
    run("npm", "ci", cwd=frontend, env=env)
    run("npm", "run", "build", cwd=frontend, env=env)
    return frontend / "out"


def bundle(web: Path, version: str) -> None:
    (OUT / "version.txt").write_text(version)
    sep = os.pathsep
    icon = ROOT / "assets" / "olibilo-icon-1024.png"
    data = [
        (ROOT / "backend" / "alembic", "alembic"),
        (ROOT / "backend" / "app" / "assets", "app/assets"),
        (ROOT / "frontend" / "messages", "i18n"),
        (web, "web"),
        (OUT / "version.txt", "."),
    ]
    args = [a for src, dst in data for a in ("--add-data", f"{src}{sep}{dst}")]
    for name in ("app", "uvicorn", "keyring"):
        args += ["--collect-submodules", name]
    args += ["--collect-all", "apprise", "--collect-data", "tzdata", "--collect-data", "fpdf", "--copy-metadata", "keyring"]
    run(
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", "Olibilo",
        "--icon", str(icon), "--osx-bundle-identifier", "pl.olibilo.app",
        "--distpath", str(OUT / "dist"), "--workpath", str(OUT / "work"), "--specpath", str(OUT),
        *args, str(ROOT / "backend" / "desktop.py"),
    )


def package(version: str) -> None:
    stage = OUT / "dmg"
    stage.mkdir()
    run("cp", "-R", str(OUT / "dist" / "Olibilo.app"), str(stage))
    (stage / "Applications").symlink_to("/Applications")
    run("hdiutil", "create", "-volname", "Olibilo", "-srcfolder", str(stage), "-ov", "-format", "UDZO",
        str(OUT / f"Olibilo-{version}-macos-arm64.dmg"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", default="dev")
    p.add_argument("--skip-package", action="store_true")
    a = p.parse_args()
    bundle(build_frontend(a.version), a.version)
    if not a.skip_package:
        package(a.version)
```

- [ ] **Step 2: Build and smoke-test**

```bash
unset VIRTUAL_ENV
uv run --project backend python scripts/build_desktop.py --version local
OLIBILO_DATA_DIR=$(mktemp -d) build/desktop/dist/Olibilo.app/Contents/MacOS/Olibilo --smoke; echo $?
```
Expected: `.dmg` created, exit code `0`.

- [ ] **Step 3: Check by hand** in the built app: PDF export, XLSX export, backup download, Restore from a Docker backup (file picker), mail server save + **Send test** (real account, Keychain), autostart after logout/login, sleep past a send time.
- [ ] **Step 4:** Stage; `feat(desktop): build script and dmg`; wait.

---

### Task 8: CI artifacts and documentation

**Files:** Create `.github/workflows/desktop.yml`; modify `README.md`, `CHANGELOG.md`, `AGENTS.md`, `context/foundation/prd.md`

- [ ] **Step 1: Workflow**

```yaml
name: Desktop

on:
  push:
    branches: [ main ]
  release:
    types: [published]

permissions:
  contents: write

jobs:
  build:
    name: macOS (Apple Silicon)
    runs-on: macos-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-node@v7
        with:
          node-version: "24"
          cache: npm
          cache-dependency-path: frontend/package-lock.json
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - uses: astral-sh/setup-uv@v7
        with:
          enable-cache: true
          cache-dependency-glob: backend/uv.lock
      - run: uv sync --group dev
        working-directory: backend

      - name: Resolve version
        id: v
        shell: bash
        run: |
          if [ "$GITHUB_EVENT_NAME" = release ]; then echo "value=${GITHUB_REF_NAME#v}" >> "$GITHUB_OUTPUT"
          else echo "value=dev-${GITHUB_SHA::7}" >> "$GITHUB_OUTPUT"; fi

      - name: Build app and dmg
        run: uv run --project backend python scripts/build_desktop.py --version ${{ steps.v.outputs.value }}

      - name: Smoke test
        env:
          OLIBILO_DATA_DIR: ${{ runner.temp }}/olibilo-smoke
        run: build/desktop/dist/Olibilo.app/Contents/MacOS/Olibilo --smoke

      - uses: actions/upload-artifact@v7
        if: github.event_name == 'push'
        with:
          name: olibilo-macos
          path: build/desktop/*.dmg
          retention-days: 7
          if-no-files-found: error

      - name: Attach to release
        if: github.event_name == 'release'
        env:
          GH_TOKEN: ${{ github.token }}
        run: gh release upload "$GITHUB_REF_NAME" build/desktop/*.dmg --clobber
```

- [ ] **Step 2: Docs.**
  - `README.md`, new section before "Quick start without cloning": download from Releases; macOS needs Apple Silicon; unsigned: macOS → System Settings → Privacy & Security → **Open Anyway**; the data folder; reminders only while running; moving from Docker via Backup → Restore. State the minimum macOS version shown by `vtool -show-build build/desktop/dist/Olibilo.app/Contents/MacOS/Olibilo` (and verify on that version if available).
  - `CHANGELOG.md`, one line: `Desktop app for macOS — no Docker needed.`
  - `AGENTS.md`, under Hard Rules: `**Two frontends from one source.** The desktop build is a static export (no proxy.ts, no server features); guard desktop-only UI with IS_DESKTOP and keep desktop code in backend/app/desktop/.`
  - `context/foundation/prd.md`: replace the "No native mobile app" bullet with `**No native mobile app.** PWA is the mobile story. Desktop (macOS) ships as an installable app; no app store distribution.`
- [ ] **Step 3:** Stage; `feat(desktop): build the dmg in CI and document the desktop app`; wait.
- [ ] **Step 4: After the user pushes:** download the artifact from Actions, install it on the user's Mac and repeat the Task 7 hand checks on that copy. Confirm the Docker version still installs as a PWA.
