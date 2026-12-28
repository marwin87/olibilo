"""Every account has its own mail server; nothing is shared between accounts."""

import json
from unittest.mock import patch

import keyring
import pytest
from keyring.backend import KeyringBackend

from app.core.config import settings
from app.models.user import User
from app.routers import mail as mail_router
from app.services import mail, reminder_job
from tests.conftest import register_and_login

_PASSWORD = "secret-password-1"  # pragma: allowlist secret
_SMTP_PASSWORD = "app-password-123"  # pragma: allowlist secret
BODY = {
    "host": "smtp.a.pl",
    "port": 587,
    "user": "a@a.pl",
    "use_tls": True,
    "from_addr": "",
}


class MemoryKeyring(KeyringBackend):
    priority = 1  # type: ignore[assignment]

    def __init__(self):
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        del self.items[(service, username)]


@pytest.fixture()
def vault():
    previous = keyring.get_keyring()
    memory = MemoryKeyring()
    keyring.set_keyring(memory)
    yield memory.items
    keyring.set_keyring(previous)


def _account(client, email):
    token = register_and_login(client, email, _PASSWORD)
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def _save(client, who, **changes):
    body = {**BODY, "password": _SMTP_PASSWORD, **changes}
    return client.put("/auth/smtp", json=body, headers=who)


def test_each_account_sees_and_changes_only_its_own(client):
    a, b = _account(client, "a@home.pl"), _account(client, "b@home.pl")
    assert _save(client, a).status_code == 200
    assert client.get("/auth/smtp", headers=b).json()["host"] == ""
    assert client.get("/auth/smtp", headers=b).json()["has_password"] is False
    assert _save(client, b, host="smtp.b.pl", user="b@b.pl").status_code == 200
    seen = client.get("/auth/smtp", headers=a).json()
    assert (seen["host"], seen["user"]) == ("smtp.a.pl", "a@a.pl")
    assert "password" not in seen


def test_needs_a_session(client):
    assert client.get("/auth/smtp").status_code == 401
    assert client.post("/auth/smtp/test").status_code == 401


def test_password_is_encrypted_in_the_database_on_a_server(client, db_sessionmaker):
    _save(client, _account(client, "a@home.pl"))
    with db_sessionmaker() as db:
        config = mail.config_for(db.query(User).one())
    assert config is not None and config.secret != _SMTP_PASSWORD
    assert config.password() == _SMTP_PASSWORD


def test_password_is_in_the_vault_on_the_desktop(
    client, db_sessionmaker, vault, monkeypatch
):
    monkeypatch.setattr(settings, "desktop_mode", True)
    a, b = _account(client, "a@home.pl"), _account(client, "b@home.pl")
    _save(client, a)
    _save(client, b, password="other-" + _SMTP_PASSWORD)  # pragma: allowlist secret
    assert sorted(vault.values()) == [_SMTP_PASSWORD, "other-" + _SMTP_PASSWORD]
    with db_sessionmaker() as db:
        assert _SMTP_PASSWORD not in (db.get(User, 1).smtp_password or "")
    assert _save(client, a, host="", password=None).status_code == 200
    assert list(vault.values()) == ["other-" + _SMTP_PASSWORD]
    client.request(
        "DELETE", "/auth/users/me", json={"current_password": _PASSWORD}, headers=b
    )
    assert vault == {}  # a deleted account leaves nothing behind


def test_stored_password_is_not_sent_to_another_server(client):
    a = _account(client, "a@home.pl")
    _save(client, a)
    moved = _save(client, a, host="evil.example", password=None)
    assert moved.status_code == 400
    renamed = _save(client, a, from_addr="x@a.pl", password=None)
    assert renamed.status_code == 200 and renamed.json()["has_password"]


def test_server_mode_allows_only_mail_ports(client, monkeypatch):
    a = _account(client, "a@home.pl")
    assert _save(client, a, port=6379).status_code == 422  # not a port scanner
    monkeypatch.setattr(settings, "desktop_mode", True)
    monkeypatch.setattr(mail, "_vault_set", lambda value: "vault:x")
    assert _save(client, a, port=1025).status_code == 200  # local mail bridge


def test_send_test_uses_the_callers_server(client, monkeypatch):
    a, b = _account(client, "a@home.pl"), _account(client, "b@home.pl")
    _save(client, a)
    sent: list[str] = []
    monkeypatch.setattr(mail_router, "send", lambda url, *x, **k: sent.append(url))
    assert client.post("/auth/smtp/test", headers=b).status_code == 400
    assert client.post("/auth/smtp/test", headers=a).status_code == 204
    assert "smtp.a.pl" in sent[0] and "a%40home.pl" in sent[0]


def test_reset_link_goes_through_the_accounts_own_server(client):
    a = _account(client, "a@home.pl")
    _account(client, "b@home.pl")
    _save(client, a)
    with patch("app.routers.auth.send_password_reset_email") as send:
        client.post("/auth/forgot-password", json={"email": "b@home.pl"})
        send.assert_not_called()  # never borrows a neighbour's server
        client.post("/auth/forgot-password", json={"email": "a@home.pl"})
    assert send.call_args.kwargs["smtp_host"] == "smtp.a.pl"


def test_reminders_use_each_accounts_server_only(client, db_sessionmaker):
    a = _account(client, "a@home.pl")
    _account(client, "b@home.pl")
    _save(client, a)
    with db_sessionmaker() as db:
        first, second = db.query(User).order_by(User.id)
        assert reminder_job.channel_available(first, reminder_job.EMAIL)
        assert not reminder_job.channel_available(second, reminder_job.EMAIL)


def _backup(client, who, sections="mail"):
    r = client.get("/export/json", params={"sections": sections}, headers=who)
    assert r.status_code == 200
    return r


def _restore(client, who, payload):
    files = {"file": ("b.json", json.dumps(payload).encode(), "application/json")}
    return client.post("/export/restore", files=files, headers=who)


def test_backup_carries_the_mail_server_but_never_the_password(client, db_sessionmaker):
    a, b = _account(client, "a@home.pl"), _account(client, "b@home.pl")
    _save(client, a, from_addr="rent@a.pl")
    r = _backup(client, a)
    assert r.json()["mail"] == {**BODY, "from_addr": "rent@a.pl"}
    with db_sessionmaker() as db:
        stored = db.get(User, 1).smtp_password
    assert _SMTP_PASSWORD not in r.text and stored not in r.text

    assert _restore(client, b, r.json()).status_code == 200
    seen = client.get("/auth/smtp", headers=b).json()
    assert (seen["host"], seen["from_addr"]) == ("smtp.a.pl", "rent@a.pl")
    assert seen["has_password"] is False


def test_restore_keeps_the_password_only_for_the_same_server(client):
    a = _account(client, "a@home.pl")
    _save(client, a)
    backup = _backup(client, a).json()
    _restore(client, a, backup)
    assert client.get("/auth/smtp", headers=a).json()["has_password"] is True

    backup["mail"]["host"] = "evil.example"  # a tampered or foreign file
    _restore(client, a, backup)
    seen = client.get("/auth/smtp", headers=a).json()
    assert seen["host"] == "evil.example" and seen["has_password"] is False


def test_backup_without_a_mail_server_leaves_the_current_one(client):
    a, b = _account(client, "a@home.pl"), _account(client, "b@home.pl")
    _save(client, b)
    empty = _backup(client, a).json()
    assert "mail" not in empty
    _restore(client, b, empty)
    assert client.get("/auth/smtp", headers=b).json()["host"] == "smtp.a.pl"


def test_restore_applies_the_server_port_rule(client):
    a = _account(client, "a@home.pl")
    payload = {"schema_version": 9, "mail": {**BODY, "port": 6379}}
    assert _restore(client, a, payload).status_code == 422
    assert client.get("/auth/smtp", headers=a).json()["host"] == ""
