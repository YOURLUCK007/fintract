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


from app.routers.budget import income, limit, get_budget, Limit, Income
from app.routers.expenses import statement
from app.ml.dialogue import interpret
from app.ml.forecast import backtest
from app.money import paise
from app.ml.aggregate import daily


def test_limits_and_income(account):
    db, user = account
    user.monthly_income = 30000
    db.add_all([item(user,0,1000.10), item(user,1,999.90), item(user,30,30000)])
    db.commit()
    income(Income(source="Tutoring", amount="5000.10", recurring=True), db, user)
    income(Income(source="Bonus", amount="2000.20", recurring=False), db, user)
    income(Income(source="Past", amount="2000", recurring=False, received=date.today()-timedelta(days=30)), db, user)
    assert user.recurring_income == 35000.10
    assert user.monthly_income == 37000.30
    assert get_budget(db,user)["current_spend"] == 2000
    def adherence():
        return {x["label"]:x["pct"] for x in overview(db,user)["health"]["breakdown"]}.get("Budget adherence")
    assert adherence() is None
    for amount, expected in [(2000,100),(1000,50),(0,0),(None,None)]:
        limit("Food", Limit(amount=amount), db, user)
        assert adherence() == expected
        assert overview(db,user)["health"]["score"] == _build_report(db,user)["health_score"]


def test_bank(account):
    db, user = account
    def load(confirm, text="01/01/2024,Swiggy,100.20,\n01/01/2024,Swiggy,100.20,\n02/01/2024,Refund,,200"):
        raw = ("Txn Date,Narration,Debit,Credit\n"+text).encode()
        return statement(UploadFile(BytesIO(raw),filename="bank.csv"),confirm,db,user)
    assert [r["status"] for r in load(False)["rows"]] == ["new","match","credit"]
    assert not db.query(Expense).count()
    assert load(True)["added"] == 1
    assert load(True)["added"] == 0
    with pytest.raises(HTTPException):
        load(True,"31/02/2024,Tea,12.10,")
    assert db.query(Expense).count() == 1


def test_conversation():
    _, ctx = interpret("How much did I spend on restaurants last week?")
    assert ctx == {"category":"Food", "period":"last week"}
    _, ctx = interpret("And this month?",ctx)
    assert ctx == {"category":"Food", "period":"this month"}
    assert interpret("What about cabs?",ctx)[1]["category"] == "Travel"


def test_backtest(account):
    db,user=account
    rows = [item(user,30*n,v) for n,v in enumerate([450,300,200,100])]
    assert backtest(rows) == {"mae":50, "rmse":50, "windows":1}
    assert backtest([])["mae"] is None


def test_paise(account):
    db,user=account
    db.add_all([item(user,0,.1),item(user,0,.2)])
    db.commit()
    assert daily(db,user)[0].amount == .3
    assert paise("0.29") == 29


def test_income_shock_and_stress(account):
    from app.ml.health_score import compute_health
    from app.models import Goal
    db, user = account
    rows = [item(user, 1, 18000)]
    reserve = [Goal(name="Emergency fund", target_amount=100000, saved_amount=100000)]
    healthy = compute_health(50000, rows, reserve, limits={"Food": 20000})
    stressed = compute_health(12000, rows, [], [Liability(balance=250000, monthly_payment=9000)],
                              {"Food": 12000})
    assert 0 <= stressed["score"] < healthy["score"] <= 100
    assert stressed["savings_rate"] == -50
    assert compute_health(0, rows, [])["savings_rate"] is None


def test_signed_statement_and_cross_account(account):
    from app.routers.expenses import _bank_row
    from app.routers.budget import remove_income
    db, user = account
    assert _bank_row({"Date":"2024-01-02","Description":"Tea","Amount":"-15.10"})[2] > 0
    income(Income(source="Tuition", amount="50.00", recurring=False), db, user)
    other = User(email="other@example.org", hashed_password="unused")
    db.add(other)
    db.commit()
    with pytest.raises(HTTPException) as error:
        remove_income(user.income_entries[0].id, db, other)
    assert error.value.status_code == 404
    assert user.monthly_income == 50
