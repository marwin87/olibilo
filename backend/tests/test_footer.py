"""E-mails, Telegram and exports carry the same notice as the app footer."""

from datetime import date

import pytest

from app.core.i18n import BRAND
from app.services import notify


@pytest.mark.parametrize(("year", "span"), [(2026, "2026"), (2027, "2026–2027")])
def test_footer_year_follows_the_date(year, span):
    assert notify.footer_text(date(year, 1, 1)).startswith(
        f"© {span} {BRAND['holder']} · {BRAND['name']} · "
    )
