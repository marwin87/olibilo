"""Endpoints that exist only in the desktop app (mounted by desktop.py)."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.core.deps import current_user
from app.desktop import autostart, env
from app.models.user import User

router = APIRouter(prefix="/desktop", tags=["desktop"])


class Autostart(BaseModel):
    enabled: bool


@router.get("/autostart", response_model=Autostart)
def get_autostart(_: User = Depends(current_user)):
    return Autostart(enabled=autostart.is_enabled())


@router.put("/autostart", response_model=Autostart)
def put_autostart(body: Autostart, _: User = Depends(current_user)):
    autostart.set_enabled(body.enabled, autostart.command())
    return Autostart(enabled=autostart.is_enabled())


def show_window() -> None:
    """Replaced by the window shell."""


@router.post("/show")
def show(x_olibilo_instance: str = Header("")):
    """A second launch asks the running copy to come forward."""
    mine = env.instance_token(settings.jwt_secret)
    if not hmac.compare_digest(x_olibilo_instance.encode(), mine.encode()):
        raise HTTPException(403, "Olibilo is running for another user")
    show_window()
    return {"app": "olibilo"}
