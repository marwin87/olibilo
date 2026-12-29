"""Records a short narrated-by-captions demo video of Olibilo into assets/olibilo-demo.mp4 (silent, 1280x800).

    uv run --project backend --with playwright --with imageio-ffmpeg python scripts/demo_video.py

Same throwaway stack and demo data as scripts/screenshots.py, so real data is never touched.
To show another feature, edit film() below. After a run look at build/demo/sheet.jpg (one frame every
8 s), then watch the video. A failed run leaves build/demo/fail.png.
"""

import re
import subprocess
import tempfile
import time
from pathlib import Path
import httpx2 as httpx
import imageio_ffmpeg
from playwright.sync_api import expect, sync_playwright

import screenshots as s  # the stack, the seed and the demo account

SIZE = {"width": 1280, "height": 800}
OUT_DIR = s.ROOT / "build" / "demo"
OUT = s.ROOT / "assets" / "olibilo-demo.mp4"
# fake cursor + caption bar: a recording shows neither the mouse nor any explanation
OVERLAY = """document.addEventListener('DOMContentLoaded', () => {
  const st = document.createElement('style');
  st.textContent = `nextjs-portal{display:none!important}
   #cur{position:fixed;z-index:999999;width:18px;height:18px;margin:-9px;border-radius:50%;background:rgba(16,185,129,.55);border:2px solid #fff;box-shadow:0 0 6px #0008;pointer-events:none;left:-50px;top:-50px}
   #cap{position:fixed;z-index:999999;left:50%;bottom:22px;transform:translateX(-50%);background:#10231Aee;color:#fff;font:600 19px system-ui;padding:11px 22px;border-radius:999px;pointer-events:none;white-space:nowrap}
   #cap:empty{display:none}`;
  document.head.appendChild(st);
  const cur = document.createElement('div'); cur.id = 'cur';
  const cap = document.createElement('div'); cap.id = 'cap'; cap.textContent = sessionStorage.cap || '';
  document.body.append(cur, cap);
  addEventListener('mousemove', e => { cur.style.left = e.clientX + 'px'; cur.style.top = e.clientY + 'px'; }, true);
});"""


def wait(page, sec):
    page.wait_for_timeout(int(sec * 1000))


def caption(page, text, sec=1.5):
    page.evaluate(
        "t => { sessionStorage.cap = t; const c = document.getElementById('cap'); if (c) c.textContent = t; }", text
    )
    wait(page, sec)


def click(page, loc):
    loc.scroll_into_view_if_needed()
    box = loc.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=25)
    wait(page, 0.35)
    loc.click()
    wait(page, 0.8)


def type_in(page, label, text):
    field = (
        page.get_by_label(label, exact=True)
        if label in ("Email", "Password")
        else page.get_by_label(re.compile("^" + label)).first
    )
    click(page, field)
    field.press_sequentially(text, delay=70)
    wait(page, 0.4)


def nav(page, name):
    caption(page, "", 0)  # the previous caption does not belong on the next screen
    click(page, page.get_by_role("link", name=re.compile(f"^{name}")).first)


def scroll(page, total):
    for _ in range(30):
        page.mouse.wheel(0, total / 30)
        page.wait_for_timeout(40)


def login(page):
    page.get_by_label("Email").fill(s.EMAIL)
    page.get_by_label("Password").fill(s.PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Welcome to Olibilo")).to_be_visible(timeout=30000)


def pick(page, opener, option):
    """Open a dropdown and choose an option."""
    click(page, opener)
    click(page, page.get_by_role("option", name=re.compile(f"{option}$")))  # languages start with a flag


def film(page):
    page.goto("/login")
    caption(page, "Olibilo: a self-hosted household bill tracker", 1.5)
    type_in(page, "Email", s.EMAIL)
    type_in(page, "Password", s.PASSWORD)
    click(page, page.get_by_role("button", name="Sign in"))
    expect(page.get_by_role("heading", name="Welcome to Olibilo")).to_be_visible()
    hide = page.get_by_role("button", name="Hide", exact=True)
    if hide.count():
        click(page, hide)
    caption(page, "The month at a glance: what is paid, due and late", 2.5)
    caption(page, "Categories and a 12-month trend", 1)
    scroll(page, 500)
    wait(page, 1.5)
    scroll(page, -500)
    caption(page, "Every currency is tracked on its own", 0.5)
    click(page, page.get_by_text("PLN", exact=True).first)
    wait(page, 2)

    nav(page, "To pay")
    page.get_by_role("heading", level=2).first.wait_for()
    caption(page, "Overdue, due today, upcoming and paid, with a calendar", 3)
    scroll(page, 550)
    wait(page, 1.5)
    scroll(page, -550)
    caption(page, "Filter by status or category", 0.5)
    click(page, page.get_by_text("All statuses").first)
    click(page, page.get_by_text("Overdue", exact=True).last)  # the popup is last in body
    page.keyboard.press("Escape")
    wait(page, 1.5)
    click(page, page.get_by_role("button", name="Mark as Paid").first)
    dialog = page.get_by_role("dialog")
    caption(page, "Mark as paid, with the date, the amount and a note", 1.5)
    note = dialog.locator("textarea, input[type=text]").last
    click(page, note)
    note.press_sequentially("Paid by bank transfer", delay=50)
    click(page, dialog.get_by_role("button", name="Mark as Paid"))
    wait(page, 1.5)
    click(page, page.get_by_role("button").filter(has_text=re.compile("^(Overdue|All statuses)$")))
    click(page, page.get_by_text("Overdue", exact=True).last)  # the popup is last in body
    page.keyboard.press("Escape")
    caption(page, "Export a month or a whole year to Excel or PDF", 0.5)
    export = page.get_by_role("button", name=re.compile("XLSX|Excel"))
    click(page, export)
    wait(page, 1.5)
    click(page, export)

    nav(page, "Bills")
    caption(page, "Define a bill once, payments are generated automatically", 1.5)
    click(page, page.get_by_role("button", name="New Bill"))
    type_in(page, "Name", "Music lessons")
    type_in(page, "Amount", "45")
    click(page, page.get_by_label("Category"))
    click(page, page.get_by_role("option", name="Education"))
    click(page, page.get_by_role("button", name="Save"))
    wait(page, 1)
    click(page, page.get_by_role("button", name="Generate payments").first)
    click(page, page.get_by_role("dialog").get_by_role("button", name="Generate payments"))
    wait(page, 1.5)
    caption(page, "Finished bills keep their payment history", 0.5)
    click(page, page.get_by_role("button", name=re.compile("^Show ended")))
    scroll(page, 600)
    wait(page, 1.5)
    scroll(page, -600)

    nav(page, "Settings")
    page.get_by_role("heading", name="Settings", level=1).wait_for()
    for tab, text in (
        ("Notifications", "E-mail and Telegram reminders, per account"),
        ("Categories", "Your own categories and colors"),
        ("Backup", "Back up and restore all your data"),
    ):
        caption(page, "", 0)
        click(page, page.get_by_role("tab", name=tab))
        caption(page, text, 1.5)
        scroll(page, 350)
        wait(page, 0.8)
        scroll(page, -350)

    nav(page, "To pay")
    page.get_by_role("heading", level=2).first.wait_for()
    caption(page, "Light, dark and Vesperfall themes", 0.5)
    toggle = page.get_by_role("button", name="Change theme")
    for theme in ("Dark", "Vesperfall", "Light"):
        pick(page, toggle, theme)
        click(page, toggle)
        wait(page, 1.2)
    caption(page, "Nine languages", 0.5)
    pick(page, page.get_by_role("button", name="Switch language"), "Polski")
    wait(page, 2.5)
    click(page, page.get_by_role("option", name=re.compile("English$")))  # the list stays open
    click(page, page.get_by_role("button", name="Switch language"))
    nav(page, "Overview")
    caption(page, "Runs with Docker, installs as a PWA, or as a native macOS app", 3.5)


def main():
    port = s.free_port()
    url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [a.replace("{port}", str(port)) for a in s.START_CMD],
        env=s.env(tempfile.mkdtemp()),
        cwd=s.ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(300):
            try:
                if httpx.get(url + "/login", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        s.seed(url)
        s.check_data()
        videos = tempfile.mkdtemp()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            opts = dict(base_url=url, viewport=SIZE, locale="en-US", color_scheme="light")
            warm = browser.new_context(**opts)  # compile every page first, so the film has no dev-server delays
            w = warm.new_page()
            w.goto("/login")
            login(w)
            for path in ("payments", "bills", "settings"):
                w.goto(f"/dashboard/{path}")
                w.wait_for_load_state("networkidle")
            warm.close()
            ctx = browser.new_context(**opts, record_video_dir=videos, record_video_size=SIZE)
            ctx.add_init_script(OVERLAY)
            page = ctx.new_page()
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            try:
                film(page)
            except Exception:
                page.screenshot(path=OUT_DIR / "fail.png")
                raise
            finally:
                ctx.close()
            browser.close()
        src = next(Path(videos).glob("*.webm"))
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ff,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-vf",
                "setpts=PTS/1.5",  # the recording is ~2:20, the film should stay around 90 s
                "-c:v",
                "libx264",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(OUT),
            ],
            check=True,
        )
        info = subprocess.run([ff, "-i", str(OUT)], capture_output=True, text=True).stderr
        print([l.strip() for l in info.splitlines() if "Duration" in l], OUT, OUT.stat().st_size // 1024, "KB")
        # contact sheet, to check the film without watching it
        subprocess.run(
            [
                ff,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(OUT),
                "-vf",
                "fps=1/8,scale=426:-1,tile=3x6",
                "-frames:v",
                "1",
                "-update",
                "1",
                str(OUT_DIR / "sheet.jpg"),
            ],
            check=True,
        )
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
