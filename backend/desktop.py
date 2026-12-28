"""Desktop entry point: `python desktop.py [--hidden|--smoke]`."""

import http.client
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.desktop import env

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def port_state(port: int = env.PORT) -> str:
    """ "free", "ours" (now brought forward), "other-user" or "taken"."""
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return "free"
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/desktop/show",
            method="POST",
            headers={
                "X-Olibilo-Instance": env.instance_token(os.environ["JWT_SECRET"])
            },
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            return "ours" if b"olibilo" in response.read() else "taken"
    except urllib.error.HTTPError as error:
        return "other-user" if b"another user" in error.read() else "taken"
    except (OSError, http.client.HTTPException):
        return "taken"


def _logging(data: Path) -> None:
    handler = RotatingFileHandler(
        data / "olibilo.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def _web_dir() -> Path:
    bundled = ROOT / "web"
    if bundled.is_dir():
        return bundled
    return ROOT.parent / "build" / "desktop" / "frontend" / "out"


def _serve(data: Path) -> None:
    """Migrate, mount and start the server; returns once it accepts requests."""
    env.migrate(data / "olibilo.db", ROOT / "alembic")

    import uvicorn

    from app.desktop import api
    from app.desktop.web import mount_desktop
    from app.main import app

    mount_desktop(app, _web_dir(), [api.router])
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=env.PORT, log_config=None)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("server did not start")
        time.sleep(0.05)


def _alert(message: str) -> None:
    """For failures before settings exist, when no window can be opened yet."""
    script = 'on run argv\ndisplay alert "Olibilo" message (item 1 of argv)\nend run'
    subprocess.run(["osascript", "-e", script, message], check=False)


def _prepare() -> Path:
    data = env.data_dir().resolve()
    version = ROOT / "version.txt"
    if version.is_file():
        os.environ["APP_VERSION"] = version.read_text().strip()
    env.configure_env(data)
    _logging(data)
    return data


def main(argv: list[str]) -> int:
    try:
        data = _prepare()
        from app.desktop import shell  # reads settings: only after configure_env
    except Exception as error:
        if "--smoke" not in argv:
            _alert(f"Olibilo could not start: {error}")
        return 1

    state = port_state()
    if state == "ours":
        return 0
    if state == "other-user":
        shell.error("Olibilo is already running in another user account on this Mac.")
        return 1
    if state == "taken":
        shell.error(
            f"Port {env.PORT} is used by another program. Close it and start Olibilo again."
        )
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
    # The dashboard sends a signed-out user to /login, which is what proxy.ts did.
    shell.run(env.BASE_URL + "/dashboard", data, hidden="--hidden" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
