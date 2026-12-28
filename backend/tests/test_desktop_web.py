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
    assert c.get(f"/{tmp_path}/secret").status_code == 404


def test_foreign_host_rejected(tmp_path):
    c = _client(tmp_path)
    assert c.get("/login", headers={"host": "evil.example"}).status_code == 400


def test_head_is_answered(tmp_path):
    """Next's router sends HEAD before navigating in a static export."""
    assert _client(tmp_path).head("/dashboard/bills").status_code == 200


def test_pages_are_revalidated_after_an_update(tmp_path):
    c = _client(tmp_path)
    assert c.get("/login").headers["cache-control"] == "no-cache"
    static = tmp_path / "web" / "_next" / "static"
    static.mkdir(parents=True)
    (static / "a.js").write_text("x")
    assert "cache-control" not in c.get("/_next/static/a.js").headers
