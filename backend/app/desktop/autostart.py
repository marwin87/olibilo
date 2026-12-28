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


def sync(marker: Path) -> None:
    """At each start: enable on the first run, and follow the app if it was moved."""
    if not getattr(sys, "frozen", False):
        return
    path = command()[0]
    if path.startswith("/Volumes/") or "/AppTranslocation/" in path:
        return  # run from the dmg or quarantine: that path will disappear
    if is_enabled() or not marker.exists():
        set_enabled(True, command())
    marker.touch()
