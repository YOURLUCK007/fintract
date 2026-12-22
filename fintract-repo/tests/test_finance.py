from datetime import date, timedelta
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Expense, User, Liability
from app.routers.analytics import overview
from app.routers.chat import _answer
from app.routers.expenses import list_expenses, import_file, edit_expense
from app.routers.reports import _build_report, _excel_bytes
from app.schemas import ExpenseCreate


@pytest.fixture
def account():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="example@example.org", hashed_password="unused")
        db.add(user)
        db.commit()
        yield db, user
    engine.dispose()


def item(user, days, amount, name="Dinner"):
    return Expense(user_id=user.id, spent_on=date.today() - timedelta(days=days),
                   description=name, category="Food", amount=amount)


def test_summary_and_debt(account):
    db, user = account
    assert user.monthly_income == 0
    assert overview(db, user)["health"]["savings_rate"] is None
    assert _excel_bytes(_build_report(db, user))
    user.monthly_income = 10000
    db.add_all([item(user, n, 500) for n in [-1, 0, 29, 30]])
    db.commit()
    dashboard = overview(db, user)
    report = _build_report(db, user)
    assert dashboard["spending"][-1] == report["monthly_spend"] == 1000
    assert dashboard["health"]["savings_rate"] == report["savings_rate"] == 90
    assert "90%" in str(dashboard["insights"])
    user.liabilities.append(Liability(name="Loan", kind="Loan", balance=1000000, monthly_payment=10000))
    db.commit()
    assert overview(db, user)["health"]["score"] < dashboard["health"]["score"]


@pytest.mark.parametrize("invalid", ["31/02/2024", "2099-01-01", "", "2024-02-30"])
def test_atomic_import(account, invalid):
    db, user = account
    csv = f"date,description,amount,category\n2024-02-29,Lunch,30,Food\n{invalid},Tea,20,Food\n"
    with pytest.raises(HTTPException) as error:
        import_file(UploadFile(BytesIO(csv.encode()), filename="test.csv"), db, user)
    assert "Row 3" in error.value.detail
    assert db.query(Expense).count() == 0


def test_history_and_edit(account):
    db, user = account
    db.add_all([item(user, 0, 10) for _ in range(201)] + [item(user, 90, 20, "Old receipt")])
    db.commit()
    old, = list_expenses(search="RECEIPT", db=db, current=user)
    assert list_expenses(offset=201, db=db, current=user) == [old]
    payload = ExpenseCreate(description="Tea", amount=12.50, category="Food")
    with pytest.raises(HTTPException) as error:
        edit_expense(old.id, payload, db, User(id=user.id + 1))
    assert error.value.status_code == 404
    assert edit_expense(old.id, payload, db, user).amount == 12.50
    assert old.spent_on == date.today() - timedelta(days=90)
    payload.spent_on = date.today() + timedelta(days=1)
    with pytest.raises(HTTPException):
        edit_expense(old.id, payload, db, user)


def test_last_week(account):
    db, user = account
    rows = [item(user, date.today().weekday() + n, 10) for n in (0, 1, 7, 8)]
    assert "20.00" in _answer(user, rows, [], "How much did I spend last week?")
    assert "No " in _answer(user, rows[:1], [], "last week")
