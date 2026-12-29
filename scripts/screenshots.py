"""Regenerates the README screenshots of Olibilo into assets/ (same file names the README uses).

Run (once before: `uv run --project backend --with playwright playwright install chromium`):

    uv run --project backend --with playwright python scripts/screenshots.py

SHOTS_OUT=/some/dir writes there instead of assets/ (to try changes without touching the README images).

How it works
- screenshots_stack.py starts the backend (uvicorn) and the frontend (`next dev`) on a TEMPORARY database
  and random ports, so the real data is never touched. It restarts `next dev` if it exits by itself.
- seed() loads demo/seed.py (demo@demo.com / demo1234, dates relative to today) through the app's API.
- check_data() stops the run before any image unless this month has overdue, today, upcoming and paid.
- steps() drives the browser (desktop window 1208x1440, English): log in, then one shot() per image:
  dashboard, bills (a draft open for editing), settings (theme + language lists open), notifications, and payments in
  the light, dark and vesperfall themes.

After a run: LOOK at every PNG (cut-off content, error toasts, empty states, a theme caught mid-fade),
`git checkout -- frontend/AGENTS.md` (`next dev` rewrites it on every start), stage the images.

Changing a screenshot: edit steps() below. Use get_by_role / get_by_label / get_by_text (the visible
texts are in frontend/messages/en.json), never CSS selectors, and wait for state with expect(...),
not for time. To add an image, also add it to the README's gallery.

Quirks this file already handles (keep them):
- `next dev` draws an issues badge over the page (hidden by the init script in steps()), may exit once
  at the start with an "upgrade Next.js" notice (ignore it; the stack restarts it and the first goto retries),
  and its pages are served under a CSP that forbids eval, so wait_for_function fails: poll with evaluate().
- Switching a theme fades colours: set_theme() waits until no CSS transition is running before a shot.
- Docker usually holds ports like 8010/8011, hence random free ports for both servers.
- `httpx2` is the HTTP client in backend's dev dependencies (imported as httpx).
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx2 as httpx
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent

# ===== A. CONFIG (edit) ==================================================================================
OUT_DIR = Path(os.environ.get("SHOTS_OUT", ROOT / "assets"))  # SHOTS_OUT=/tmp/x to try it out first
VIEWPORT = {"width": 1208, "height": 1440}  # the size of the window the existing README images show
LOCALE = "en-US"  # the app picks its language from the browser
COLOR_SCHEME = "light"  # the theme itself is switched in the sidebar (see set_theme)
EMAIL = "demo@demo.com"  # the account demo/seed.py creates
PASSWORD = "demo1234"  # pragma: allowlist secret
HEALTH_PATH = "/login"  # the frontend answers 200 here once it is up


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


API_PORT = free_port()  # the browser calls the backend directly, and seed() needs to know where it is
START_CMD = [sys.executable, str(ROOT / "scripts" / "screenshots_stack.py"), "{port}", str(API_PORT)]


def env(data_dir: str) -> dict[str, str]:
    """Environment for the app: a TEMPORARY data location (`data_dir` is a fresh temp folder)."""
    return {**os.environ, "SHOTS_DATA_DIR": data_dir}


# ===== B. seed (edit): put the app in a good-looking state ================================================
def seed(url: str) -> None:
    """Runs once after the app is up and before the browser opens. Loads demo/seed.py's data."""
    api = f"http://127.0.0.1:{API_PORT}"
    for _ in range(150):  # the backend starts before the frontend, but be sure
        try:
            if httpx.get(api + "/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.2)
    else:
        raise RuntimeError("the backend never answered /health")
    result = subprocess.run(
        ["uv", "run", "--project", str(ROOT / "backend"), "--with", "requests", "python", str(ROOT / "demo" / "seed.py")],
        env={**os.environ, "SEED_BASE_URL": api},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def check_data() -> None:
    """No screenshots of dull data: this month must show every payment status."""
    api = f"http://127.0.0.1:{API_PORT}"
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date().isoformat()  # the demo account's zone
    with httpx.Client(base_url=api) as client:
        login = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        token = login.raise_for_status().cookies["access_token"]
        response = client.get("/bills/payments", headers={"Authorization": f"Bearer {token}"})
        payments = response.raise_for_status().json()
    mix = Counter(
        "today" if p["status"] == "upcoming" and p["due_date"] == today else p["status"]
        for p in payments
    )
    print("demo data this month:", dict(mix))
    good = 2 <= mix["overdue"] <= 3 and 1 <= mix["today"] <= 2 and 2 <= mix["upcoming"] <= 3 and mix["paid"] >= 5
    if not good:
        raise RuntimeError(
            f"demo data is not mixed enough for screenshots: {dict(mix)}. Fix UNPAID in demo/seed.py "
            "(on the first and last day of a month run it another day)."
        )


# ===== C. steps (edit): the screenshots ====================================================================
def set_theme(page: Page, theme: str) -> None:
    """Switch the theme from the sidebar, like a user does."""
    toggle = page.get_by_role("button", name="Change theme")
    toggle.click()
    page.get_by_role("option", name=theme, exact=True).click()
    toggle.click()  # close the list again
    expect(page.get_by_role("option", name=theme)).to_have_count(0)
    # the colours fade between themes: shoot only when no CSS transition is still running
    # (polled with evaluate: the page's CSP forbids the eval that wait_for_function uses)
    for _ in range(100):
        if page.evaluate("() => document.getAnimations().every(a => a.playState !== 'running')"):
            break
        time.sleep(0.1)


def steps(page: Page, url: str) -> None:
    """`page` is a fresh browser page. Log in, drive the UI, call shot(page, "name") for each image."""
    # `next dev` draws an issues badge over the page: hide it, on every page we open
    page.context.add_init_script(
        "document.addEventListener('DOMContentLoaded', () => {"
        "const s = document.createElement('style'); s.textContent = 'nextjs-portal{display:none !important}';"
        "document.head.appendChild(s); });"
    )
    for attempt in range(30):  # `next dev` may restart itself once at the start (see screenshots_stack.py)
        try:
            page.goto("/login")
            break
        except PlaywrightError:
            if attempt == 29:
                raise
            time.sleep(1)
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Welcome to Olibilo")).to_be_visible()

    # overview of the month
    expect(page.get_by_text("By category")).to_be_visible()
    page.get_by_role("button", name="Hide", exact=True).click()  # the "get started" checklist
    expect(page.get_by_text("Get started in 3 steps")).to_have_count(0)
    shot(page, "dashboard")

    # bills: a draft opened for editing
    page.goto("/dashboard/bills")
    tile = page.get_by_test_id("bill-tile").filter(has_text="Dentist Visits")
    tile.get_by_role("button", name="Edit", exact=True).click()
    expect(page.get_by_role("region", name="Summary")).to_be_visible()
    shot(page, "bills")

    # settings
    page.goto("/dashboard/settings")
    page.get_by_role("heading", name="Settings", level=1).wait_for()
    page.get_by_role("button", name="Change theme").click()  # leave both sidebar lists open, as a user would see them
    page.get_by_role("button", name="Switch language").click()
    expect(page.get_by_role("option", name="Vesperfall")).to_be_visible()
    shot(page, "settings")
    page.get_by_role("button", name="Change theme").click()
    page.get_by_role("button", name="Switch language").click()

    # reminders (used by the landing page in site/, not by the README)
    page.get_by_role("tab", name="Notifications").click()
    expect(page.get_by_text("Mail server", exact=True)).to_be_visible()
    shot(page, "notifications")

    # payments of the month, in each theme
    page.goto("/dashboard/payments")
    page.get_by_role("heading", level=2).first.wait_for()
    for theme in ("Light", "Dark", "Vesperfall"):
        set_theme(page, theme)
        shot(page, f"payments_{theme.lower()}")


# ===== runner: starts the app, seeds it, opens the browser, always stops the app ========================
def shot(page: Page, name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=OUT_DIR / f"{name}.png")
    print("saved", name)


def main() -> None:
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [a.replace("{port}", str(port)) for a in START_CMD],
        env=env(tempfile.mkdtemp()),
        cwd=ROOT,
    )
    try:
        for _ in range(300):  # up to ~60 s (a dev server compiles on first request)
            if server.poll() is not None:
                raise RuntimeError("the app exited before it was ready")
            try:
                if httpx.get(url + HEALTH_PATH, timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise RuntimeError(f"{url}{HEALTH_PATH} never answered 200")
        seed(url)
        check_data()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                base_url=url,
                viewport=VIEWPORT,
                locale=LOCALE,
                color_scheme=COLOR_SCHEME,
                reduced_motion="reduce",
            )
            steps(context.new_page(), url)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
