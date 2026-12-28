import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI

import desktop
from app.core.config import settings
from app.desktop import api, autostart

APP = "/Applications/Olibilo.app/Contents/MacOS/Olibilo"


def test_port_free_or_taken_by_a_stranger():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert desktop.port_state(port) == "free"
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        assert desktop.port_state(other.getsockname()[1]) == "taken"


def test_second_launch_brings_the_running_copy_forward(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", settings.jwt_secret)
    shown: list = []
    monkeypatch.setattr(api, "show_window", lambda: shown.append(True))
    app = FastAPI()
    app.include_router(api.router)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    try:
        port = server.servers[0].sockets[0].getsockname()[1]
        assert desktop.port_state(port) == "ours"
        assert shown == [True]
        monkeypatch.setenv("JWT_SECRET", "another macOS user" * 3)
        assert desktop.port_state(port) == "other-user"
        assert shown == [True]  # neither a stranger nor a web page can raise it
    finally:
        server.should_exit = True
        thread.join(5)


@pytest.fixture()
def login_item(tmp_path, monkeypatch):
    plist = tmp_path / "olibilo.plist"
    monkeypatch.setattr(autostart, "_PLIST", plist)
    monkeypatch.setattr(autostart.sys, "frozen", True, raising=False)
    monkeypatch.setattr(autostart.sys, "executable", APP)
    return plist


def test_first_run_enables_autostart_once(login_item, tmp_path):
    marker = tmp_path / "autostart-set"
    autostart.sync(marker)
    assert autostart.is_enabled()
    autostart.set_enabled(False, [])
    autostart.sync(marker)
    assert not autostart.is_enabled()  # the user's choice survives


def test_moved_app_updates_the_login_item(login_item, tmp_path):
    autostart.set_enabled(True, ["/old/place", "--hidden"])
    autostart.sync(tmp_path / "autostart-set")
    assert APP.encode() in login_item.read_bytes()


@pytest.mark.parametrize(
    "path",
    [
        "/Volumes/Olibilo/Olibilo.app/x",
        "/private/var/folders/a/AppTranslocation/B/d/Olibilo.app/x",
    ],
)
def test_temporary_locations_are_not_registered(
    login_item, tmp_path, monkeypatch, path
):
    monkeypatch.setattr(autostart.sys, "executable", path)
    marker = tmp_path / "autostart-set"
    autostart.sync(marker)
    assert not autostart.is_enabled() and not marker.exists()


def test_running_from_source_installs_nothing(login_item, tmp_path, monkeypatch):
    monkeypatch.setattr(autostart.sys, "frozen", False)
    autostart.sync(tmp_path / "autostart-set")
    assert not autostart.is_enabled()


def test_port_taken_by_a_non_http_program():
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()

        def banner():
            conn, _ = other.accept()  # the connect probe
            conn.close()
            conn, _ = other.accept()
            conn.sendall(b"SSH-2.0-something\r\n")
            conn.close()

        threading.Thread(target=banner, daemon=True).start()
        assert desktop.port_state(other.getsockname()[1]) == "taken"


def test_unusable_data_folder_shows_a_message(tmp_path, monkeypatch):
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("OLIBILO_DATA_DIR", str(tmp_path / "file" / "sub"))
    shown: list = []
    monkeypatch.setattr(desktop, "_alert", shown.append)
    assert desktop.main([]) == 1
    assert shown
