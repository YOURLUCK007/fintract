"""Forecast endpoints: savings projection, cash flow, recommendations."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..ml.aggregate import recorded, daily
from ..auth import get_current_user
from ..database import get_db
from ..ml.forecast import backtest, cashflow_forecast, savings_forecast
from ..ml.recommender import recommendations
from ..models import Expense, User

router = APIRouter(prefix="/api/forecast", tags=["forecast"])


@router.get("/savings")
def savings(
    plan: str = Query("balanced", pattern="^(conservative|balanced|aggressive)$"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    expenses = daily(db, current, 540)
    return {**savings_forecast(current.recurring_income, expenses, plan), "backtest": backtest(expenses)}


@router.get("/cashflow")
def cashflow(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return cashflow_forecast(current.recurring_income, daily(db, current))


@router.get("/recommendations")
def recs(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    expenses = recorded(db, current)
    return {"recommendations": recommendations(expenses)}
