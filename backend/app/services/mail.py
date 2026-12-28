"""Each account's own mail server. There is no shared or server-wide one.

The password is encrypted in the database on a server; in the desktop app it goes to
the macOS Keychain and the database keeps only a reference to the entry.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from app.core.config import settings
from app.models.user import User
from app.schemas.mail import SmtpBase
from app.services.notify import NotificationError, decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)
_SERVICE = "Olibilo SMTP"
_VAULT = "vault:"

# Anyone who can register picks the host; on a server that must not turn
# "Send test" into a port scanner of the internal network.
SERVER_PORTS = {25, 465, 587, 2525}


def _vault_set(value: str) -> str:
    import keyring  # desktop dependency group only

    account = uuid.uuid4().hex  # never reused, so a new database finds no old secret
    keyring.set_password(_SERVICE, account, value)
    return _VAULT + account


def store(value: str) -> str:
    """What to put in users.smtp_password for this password."""
    return _vault_set(value) if settings.desktop_mode else encrypt_secret(value)


def forget(secret: str | None) -> None:
    """Drop the Keychain entry behind a stored secret, if there is one."""
    if not secret or not secret.startswith(_VAULT):
        return
    import keyring
    from keyring.errors import KeyringError

    try:
        keyring.delete_password(_SERVICE, secret.removeprefix(_VAULT))
    except KeyringError:
        logger.warning("Could not remove an old mail password from the system vault")


@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    user: str | None
    use_tls: bool
    from_addr: str
    secret: str | None

    def password(self) -> str | None:
        """May prompt (Keychain): call with no database transaction open."""
        if not self.user:
            return None
        value = None
        if self.secret and self.secret.startswith(_VAULT):
            import keyring
            from keyring.errors import KeyringError

            try:
                value = keyring.get_password(_SERVICE, self.secret.removeprefix(_VAULT))
            except KeyringError:
                logger.error("Cannot read a mail password from the system vault")
        elif self.secret:
            value = decrypt_secret(self.secret)
        if value is None:
            raise NotificationError("The mail password is missing or unreadable")
        return value

    def args(self) -> dict[str, Any]:
        """Keyword arguments for the app.services.email senders."""
        return dict(
            smtp_host=self.host,
            smtp_port=self.port,
            smtp_user=self.user,
            smtp_password=self.password(),
            smtp_use_tls=self.use_tls,
            from_addr=self.from_addr,
        )


def config_for(user: User) -> MailConfig | None:
    """This account's server, or None when it has not set one up."""
    if not user.smtp_host:
        return None
    return MailConfig(
        host=user.smtp_host,
        port=user.smtp_port,
        user=user.smtp_user,
        use_tls=user.smtp_use_tls,
        from_addr=user.smtp_from or user.smtp_user or user.email,
        secret=user.smtp_password,
    )


def port_allowed(host: str, port: int) -> bool:
    return not host or settings.desktop_mode or port in SERVER_PORTS


def apply_server(user: User, server: SmtpBase) -> str | None:
    """Put these server settings on the account. A stored password survives only if
    the server stays the same; returns the one that was dropped, to forget()
    once the change is committed."""
    same = (user.smtp_host or "", user.smtp_port, user.smtp_user or "") == (
        server.host,
        server.port,
        server.user,
    ) and user.smtp_use_tls == server.use_tls
    user.smtp_host = server.host or None
    user.smtp_port = server.port
    user.smtp_user = server.user or None
    user.smtp_from = server.from_addr or None
    user.smtp_use_tls = server.use_tls
    if same and server.host:
        return None
    dropped, user.smtp_password = user.smtp_password, None
    return dropped
