"""Investment advisor endpoints: allocation, growth simulation, suitability."""
from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..ml.aggregate import daily
from ..money import paise
from ..auth import get_current_user
from ..database import get_db
from ..ml.invest import allocation, growth_simulation, suitability_score
from ..models import Expense, User

router = APIRouter(prefix="/api/invest", tags=["investments"])


def _investable_monthly(user: User, expenses: list[Expense]) -> float:
    return max(0, paise(user.recurring_income) - sum(paise(e.amount) for e in expenses)) / 100


@router.get("/advice")
def advice(
    risk: int | None = Query(None, ge=1, le=5),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    expenses = daily(db, current, 30)
    r = risk or current.risk_tolerance
    investable = _investable_monthly(current, expenses)
    savings_rate = (investable / current.recurring_income * 100) if current.recurring_income else 0.0
    return {
        "risk": r,
        "investable_monthly": round(investable),
        "suitability": suitability_score(current.recurring_income, savings_rate, r),
        "allocation": allocation(r, investable),
        "growth": growth_simulation(investable, r),
        "disclaimer": "Educational simulation only — not guaranteed financial advice.",
    }
