import plistlib
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest

from app.core.database import engine
from app.core.deps import signed_in
from app.desktop import api, autostart, notify
from app.services import reminder_job
from tests.test_reminder_job import _make_bill, _make_instance, _make_user


def _write_elsewhere() -> None:
    path = engine.url.database
    assert path
    with closing(sqlite3.connect(path, timeout=0.1, isolation_level=None)) as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("ROLLBACK")


@pytest.fixture()
def plist(tmp_path, monkeypatch):
    """Never touch the real ~/Library/LaunchAgents."""
    path = tmp_path / "LaunchAgents" / "olibilo.plist"
    monkeypatch.setattr(autostart, "_PLIST", path)
    return path


def test_desktop_job_catches_up_each_quarter(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        reminder_job, "send_daily_reminders", lambda s: calls.append("tick")
    )
    monkeypatch.setattr(
        reminder_job, "send_catchup_reminders", lambda s: calls.append("catchup")
    )
    for minute in (14, 15, 16, 30):
        reminder_job.send_desktop_reminders(
            None, datetime(2026, 1, 1, 8, minute, tzinfo=UTC)
        )
    assert calls == ["tick", "catchup", "tick", "catchup"]


def test_autostart_roundtrip(plist):
    autostart.set_enabled(True, ["/Applications/Olibilo.app/x", "--hidden"])
    assert autostart.is_enabled()
    assert plistlib.loads(plist.read_bytes())["ProgramArguments"][-1] == "--hidden"
    autostart.set_enabled(False, [])
    assert not autostart.is_enabled()


def test_autostart_endpoints(plist):
    assert api.get_autostart(None).enabled is False
    assert api.put_autostart(api.Autostart(enabled=True), None).enabled is True
    assert plist.exists()
    assert api.put_autostart(api.Autostart(enabled=False), None).enabled is False


def test_notifies_once_and_only_when_opted_in(db_sessionmaker):
    db = db_sessionmaker()
    user = _make_user(db)
    bill = _make_bill(db, user.id)
    _make_instance(db, bill.id, datetime.now(UTC).date())
    db.commit()
    shown: list = []
    seen: set = set()
    signed_in.account = None
    uid = user.id
    db.commit()  # reading the id reopened a transaction
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert shown == []
    user.browser_notifications_enabled = True
    db.commit()
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert shown == []  # nobody signed in: nothing about anyone's bills
    signed_in.account = uid + 1
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert shown == []  # someone else signed in
    signed_in.account = uid
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    notify.notify_due_today(db_sessionmaker, lambda t, b: shown.append(b), seen)
    assert len(shown) == 1 and "Internet" in shown[0]
    db.close()


def test_database_is_free_while_mail_and_notifications_go_out(
    db_sessionmaker, monkeypatch
):
    today = datetime.now(UTC).date()
    with db_sessionmaker() as db:
        user = _make_user(db, notify_on_day=True)
        user.browser_notifications_enabled = True
        user.monthly_summary_enabled = True
        bill = _make_bill(db, user.id)
        _make_instance(db, bill.id, today)
        other = _make_bill(db, user.id)
        _make_instance(db, other.id, today)
        db.commit()
    free: list[bool] = []

    def slow(*a, **k):
        _write_elsewhere()
        free.append(True)

    monkeypatch.setattr(reminder_job.settings, "email_blocked_domains", [])
    monkeypatch.setattr(reminder_job, "send_reminder_email", slow)
    monkeypatch.setattr(reminder_job, "send_monthly_summary_email", slow)
    reminder_job.send_catchup_reminders(db_sessionmaker, send_minute=23 * 60)
    with db_sessionmaker() as db:
        user = db.query(reminder_job.User).one()
        assert reminder_job.send_monthly_summary_for_user(
            db, user, today.strftime("%Y-%m")
        )
    signed_in.account = 1
    notify.notify_due_today(db_sessionmaker, slow, set())
    assert len(free) >= 5  # two reminders, a summary, two notifications
