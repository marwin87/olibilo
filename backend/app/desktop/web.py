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
        if not request.url.path.startswith("/_next/static/"):
            # The webview profile survives updates: never show last version's pages.
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    # Registered last so API routes win. HEAD: Next checks a page before navigating.
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str):
        for candidate in (root / path, root / f"{path or 'index'}.html"):
            if candidate.resolve().is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(root / "404.html", status_code=404)
