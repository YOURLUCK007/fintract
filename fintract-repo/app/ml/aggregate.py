"""Shared time-bucketing helpers.

Uses rolling 30-day windows ending today rather than calendar months, so the
"current month" is never a partial/sparse bucket regardless of today's date.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from ..models import Expense
from ..money import paise, total

WINDOW_DAYS = 30


def rolling_windows(expenses: list[Expense], months: int = 6) -> list[tuple[str, float]]:
    """Return [(label, total)] for ``months`` consecutive 30-day windows, oldest first."""
    today = date.today()
    buckets: list[float] = [0] * months
    for e in expenses:
        days_ago = (today - e.spent_on).days
        if days_ago < 0:
            continue
        idx = days_ago // WINDOW_DAYS
        if 0 <= idx < months:
            buckets[months - 1 - idx] += paise(e.amount)
    labels = []
    for i in range(months):
        end = today - timedelta(days=WINDOW_DAYS * (months - 1 - i))
        labels.append(end.strftime("%d %b"))
    return list(zip(labels, [b / 100 for b in buckets]))


def last_30_days(expenses: list[Expense]) -> list[Expense]:
    cutoff = date.today() - timedelta(days=WINDOW_DAYS)
    return [e for e in expenses if cutoff < e.spent_on <= date.today()]


def category_totals(expenses: list[Expense]) -> dict[str, float]:
    agg: dict[str, int] = defaultdict(int)
    for e in expenses:
        agg[e.category] += paise(e.amount)
    return {key: value / 100 for key, value in agg.items()}


def recorded(db, user):
    return db.query(Expense).filter(Expense.user_id == user.id, Expense.spent_on <= date.today()).all()


def summary(income, expenses):
    recent = last_30_days(expenses)
    spend = total(recent)
    left = (paise(income) - paise(spend)) / 100
    return recent, spend, left, round(100 * left / income) if income else None


def daily(db, user, days=180):
    """Bounded daily/category rollups, including days with zero activity implicitly."""
    from sqlalchemy import BigInteger, cast, func
    from types import SimpleNamespace
    cents = func.sum(cast(func.round(Expense.amount * 100), BigInteger))
    rows = db.query(Expense.spent_on, Expense.category, cents).filter(
        Expense.user_id == user.id,
        Expense.spent_on.between(date.today() - timedelta(days=days-1), date.today())
    ).group_by(Expense.spent_on, Expense.category).all()
    return [SimpleNamespace(spent_on=d, category=c, amount=int(n)/100) for d,c,n in rows]
