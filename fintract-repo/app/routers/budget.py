"""AI budget generator endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..ml.aggregate import daily
from ..auth import get_current_user
from ..database import get_db
from ..ml.budget import generate_budget
from ..models import BudgetLimit, IncomeEntry, CATEGORIES, User
from ..money import paise
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field
from fastapi import HTTPException

router = APIRouter(prefix="/api/budget", tags=["budget"])


@router.get("")
def get_budget(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    rows = daily(db, current, 30)
    plan = generate_budget(current.monthly_income, rows)
    plan["limits"] = [{"category": c, "amount": current.limits[c]/100 if c in current.limits else None,
                       "spent": sum(paise(e.amount) for e in rows if e.category == c)/100}
                      for c in CATEGORIES]
    return plan


class Limit(BaseModel):
    amount: Decimal | None = Field(default=None, ge=0, le=10**12, decimal_places=2)


@router.put("/limits/{category}")
def limit(category: str, data: Limit, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if category not in CATEGORIES:
        raise HTTPException(422, "Invalid category")
    key = (current.id, category)
    cap = db.get(BudgetLimit, key)
    if data.amount is None:
        if cap:
            db.delete(cap)
    else:
        db.merge(BudgetLimit(user_id=current.id, category=category, cents=paise(data.amount)))
    db.commit()
    return {"saved": True}


class Income(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(gt=0, le=10**12, decimal_places=2)
    recurring: bool
    received: date = Field(default_factory=date.today)


@router.post("/income")
def income(data: Income, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if not data.source.strip() or data.received > date.today():
        raise HTTPException(422, "Check income name and date")
    db.add(IncomeEntry(user_id=current.id, source=data.source.strip(), cents=paise(data.amount),
                       recurring=data.recurring, received=data.received))
    db.commit()
    return {"saved": True}


@router.delete("/income/{entry_id}")
def remove_income(entry_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if not db.query(IncomeEntry).filter_by(id=entry_id, user_id=current.id).delete():
        raise HTTPException(404, "Income not found")
    db.commit()
    return {"removed": True}
