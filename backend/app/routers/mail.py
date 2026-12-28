"""The signed-in account's own mail server."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import current_user
from app.core.i18n import BRAND
from app.models.user import User
from app.schemas.mail import SmtpIn, SmtpOut
from app.services import mail
from app.services.notify import NotificationError, send, smtp_url

router = APIRouter(prefix="/auth/smtp", tags=["auth"])

Me = Annotated[User, Depends(current_user)]
Db = Annotated[Session, Depends(get_db)]


def _out(user: User) -> SmtpOut:
    return SmtpOut(
        host=user.smtp_host or "",
        port=user.smtp_port,
        user=user.smtp_user or "",
        use_tls=user.smtp_use_tls,
        from_addr=user.smtp_from or "",
        has_password=user.smtp_password is not None,
    )


def _release(db: Session) -> None:
    """No transaction while the Keychain or a mail server keeps us waiting."""
    db.expire_on_commit = False
    db.commit()


@router.get("", response_model=SmtpOut)
def get_smtp(user: Me):
    return _out(user)


@router.put("", response_model=SmtpOut)
def put_smtp(body: SmtpIn, user: Me, db: Db):
    if not mail.port_allowed(body.host, body.port):
        raise HTTPException(422, "Use a mail port: 25, 465, 587 or 2525")
    stored = user.smtp_password
    moved = (user.smtp_host or "", user.smtp_port, user.smtp_user or "") != (
        body.host,
        body.port,
        body.user,
    ) or user.smtp_use_tls != body.use_tls
    if body.host and not body.password and stored and moved:
        # A stored password is only ever sent where its owner typed it for.
        raise HTTPException(400, "Enter the password again for this server")
    _release(db)
    secret = None
    if body.host and body.password:
        try:
            secret = mail.store(body.password)
        except Exception:  # KeyringError: locked or denied
            raise HTTPException(503, "Password vault unavailable") from None
    dropped = mail.apply_server(user, body)
    if secret:
        dropped, user.smtp_password = stored, secret
    db.commit()
    mail.forget(dropped)
    return _out(user)


@router.post("/test", status_code=204)
def test_smtp(user: Me, db: Db):
    config = mail.config_for(user)
    if config is None:
        raise HTTPException(400, "SMTP not configured")
    recipient = user.email
    _release(db)
    try:
        url = smtp_url(
            host=config.host,
            port=config.port,
            user=config.user,
            password=config.password(),
            use_tls=config.use_tls,
            from_addr=config.from_addr,
            to_addr=recipient,
        )
        send(url, BRAND["name"], "✅ E-mail notifications are working.")
    except NotificationError:
        raise HTTPException(502, "E-mail delivery failed") from None
