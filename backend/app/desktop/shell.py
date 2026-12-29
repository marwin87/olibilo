"""macOS glue: the window and running in the background. Checked by hand."""

import html
import logging
import subprocess
from datetime import date
from pathlib import Path

import webview
from apscheduler.schedulers.background import BackgroundScheduler

from app.core.database import SessionLocal
from app.desktop import api, autostart, notify
from app.services.notify import footer_text

_quitting = False
_activity = None  # holds the App Nap opt-out for the life of the process


def error(message: str) -> None:
    webview.create_window(
        "Olibilo",
        html=f"<p style='font:16px sans-serif;padding:24px'>{html.escape(message)}</p>",
        width=520,
        height=200,
    )
    webview.start()


def _notify(title: str, body: str) -> None:
    # argv, not string formatting: a bill name must not become AppleScript.
    script = (
        "on run argv\n"
        "display notification (item 2 of argv) with title (item 1 of argv)\n"
        "end run"
    )
    try:
        subprocess.run(
            ["osascript", "-e", script, title, body], check=False, timeout=10
        )
    except subprocess.TimeoutExpired:
        logging.getLogger(__name__).warning("Notification timed out")


def _mac_hooks(window) -> None:
    global _activity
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

    # "About Olibilo" shows the same line as the footer. Set at start, not stamped at
    # build time, so the year is today's.
    info = Foundation.NSBundle.mainBundle().infoDictionary()
    info["NSHumanReadableCopyright"] = footer_text()
    # The footer already names the version; without these keys macOS adds no
    # "1.8.0 (1.8.0)" line of its own.
    info.pop("CFBundleShortVersionString", None)
    info.pop("CFBundleVersion", None)
    objc.classAddMethods(
        cocoa.BrowserView.AppDelegate,
        [applicationShouldHandleReopen_hasVisibleWindows_, applicationShouldTerminate_],
    )
    # App Nap would throttle the scheduler while the window is hidden.
    _activity = Foundation.NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
        0x00FFFFFF, "Payment reminders"
    )


def run(url: str, data: Path, *, hidden: bool) -> None:
    autostart.sync(data / "autostart-set")

    import AppKit

    webview.settings["ALLOW_DOWNLOADS"] = True
    # Capped to the screen minus the menu bar and Dock, for small displays.
    screen = AppKit.NSScreen.mainScreen().visibleFrame().size
    window = webview.create_window(
        "Olibilo",
        url,
        width=min(1440, int(screen.width)),
        height=min(960, int(screen.height)),
        hidden=hidden,
    )
    assert window is not None

    def on_closing():
        if _quitting:
            return True
        window.hide()  # reminders keep running; the Dock icon brings it back
        return False

    window.events.closing += on_closing
    api.show_window = window.show
    _mac_hooks(window)

    seen: set[tuple[int, date]] = set()
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        notify.notify_due_today,
        "interval",
        minutes=1,  # nobody is signed in yet at launch; `seen` stops repeats
        args=[SessionLocal, _notify, seen],
    )
    scheduler.start()
    # private_mode=False keeps cookies and localStorage between launches.
    webview.start(
        private_mode=False,
        storage_path=str(data / "webview"),
    )
