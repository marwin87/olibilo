"""Native "payment due today" notifications (the webview cannot show browser ones)."""

from collections.abc import Callable
from datetime import date

from sqlalchemy.orm import sessionmaker

from app.core import tz
from app.core.deps import signed_in
from app.core.i18n import t
from app.models.bill import BillTemplate, PaymentInstance, PaymentStatus
from app.models.user import User


def notify_due_today(
    SessionLocal: sessionmaker,
    show: Callable[[str, str], None],
    seen: set[tuple[int, date]],
) -> None:
    # ponytail: `seen` lives in memory, so a restart notifies once more; persist if that annoys.
    due: list[tuple[tuple[int, date], str, str]] = []
    with SessionLocal() as db:
        # only the account signed in here: the others' bills are none of its business
        users = db.query(User).filter(
            User.id == signed_in.account,
            User.is_active.is_(True),
            User.browser_notifications_enabled.is_(True),
        )
        for user in users:
            today = tz.today_for(user)
            rows = (
                db.query(PaymentInstance.id, BillTemplate.name)
                .join(BillTemplate, PaymentInstance.bill_id == BillTemplate.id)
                .filter(
                    BillTemplate.user_id == user.id,
                    PaymentInstance.due_date == today,
                    PaymentInstance.status != PaymentStatus.paid,
                    PaymentInstance.hidden.is_(None),
                )
            )
            title = t(
                user.language_preference or "en", "NotificationToggle.paymentIncoming"
            )
            for instance_id, name in rows:
                due.append(
                    ((instance_id, today), title, f"{name} — {today.isoformat()}")
                )
    # shown after the session closed: the database stays free meanwhile
    for key, title, body in due:
        if key not in seen:
            show(title, body)
            seen.add(key)
