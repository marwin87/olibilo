"""A break is end_period + resume_period: nothing is generated between them, payments
come back from resume_period, and unpaid payments inside the break are dropped."""

from datetime import date

from app.models.bill import PaymentInstance, PaymentStatus
from tests.conftest import auth, category_id, register_and_login, today_utc

_BILL = {
    "name": "Eleven Sports",
    "frequency": "monthly",
    "amount": "15.90",
    "currency": "PLN",
    "due_day": 8,
}


def _period(offset: int) -> str:
    t = today_utc()
    idx = t.year * 12 + (t.month - 1) + offset
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def _active_bill(client, token) -> int:
    payload = {
        **_BILL,
        "category_id": category_id(client, token),
        "start_period": _period(-1),
    }
    r = client.post("/bills", json=payload, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()["id"]  # the test client activates new bills


def _add(db, bill_id, offset, status=PaymentStatus.upcoming) -> None:
    period = _period(offset)
    y, m = map(int, period.split("-"))
    inst = (
        db.query(PaymentInstance)
        .filter_by(bill_id=bill_id, period=period, slot=0)
        .first()
    ) or PaymentInstance(bill_id=bill_id, period=period, slot=0)
    inst.due_date, inst.amount, inst.status = date(y, m, 8), "15.90", status
    db.add(inst)
    db.commit()


def _periods(db, bill_id) -> list[str]:
    db.expire_all()
    rows = (
        db.query(PaymentInstance.period)
        .filter_by(bill_id=bill_id)
        .order_by(PaymentInstance.period)
    )
    return [p for (p,) in rows]


def _patch(client, token, bill_id, **body):
    return client.patch(f"/bills/{bill_id}", json=body, headers=auth(token))


def test_break_drops_unpaid_payments_inside_it_and_keeps_the_rest(client_db):
    client, db = client_db
    token = register_and_login(client, "brk1@test.com")
    bill_id = _active_bill(client, token)
    _add(db, bill_id, -1, PaymentStatus.paid)
    for offset in (0, 1, 2, 3):
        _add(db, bill_id, offset)

    r = _patch(client, token, bill_id, end_period=_period(0), resume_period=_period(3))
    assert r.status_code == 200, r.text
    assert r.json()["resume_period"] == _period(3)
    # paid history, the last month before the break and the return month survive
    assert _periods(db, bill_id) == [_period(-1), _period(0), _period(3)]


def test_clearing_the_end_clears_the_return(client):
    token = register_and_login(client, "brk2@test.com")
    bill_id = _active_bill(client, token)
    _patch(client, token, bill_id, end_period=_period(1), resume_period=_period(4))

    r = _patch(client, token, bill_id, end_period=None)

    assert r.status_code == 200
    assert r.json()["end_period"] is None
    assert r.json()["resume_period"] is None


def test_return_must_come_after_the_end(client):
    token = register_and_login(client, "brk3@test.com")
    bill_id = _active_bill(client, token)

    same = _patch(
        client, token, bill_id, end_period=_period(2), resume_period=_period(2)
    )
    assert same.status_code == 422
    create = client.post(
        "/bills",
        json={
            **_BILL,
            "category_id": category_id(client, token),
            "resume_period": _period(3),
        },
        headers=auth(token),
    )
    assert create.status_code == 422  # a return without an end


def test_payments_come_back_from_the_return_month(client_db):
    client, db = client_db
    token = register_and_login(client, "brk4@test.com")
    bill_id = _active_bill(client, token)
    _patch(client, token, bill_id, end_period=_period(-1), resume_period=_period(2))

    for offset, expected in ((0, 0), (1, 0), (2, 1)):
        client.post(
            f"/bills/sync-instances?month={_period(offset)}", headers=auth(token)
        )
        db.expire_all()
        count = (
            db.query(PaymentInstance)
            .filter_by(bill_id=bill_id, period=_period(offset))
            .count()
        )
        assert count == expected, offset
