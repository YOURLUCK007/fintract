"""Money Coach endpoint: a prioritized weekly plan from real financial data."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..ml.coach import build_coach
from ..models import Asset, Expense, Goal, User

router = APIRouter(prefix="/api/coach", tags=["coach"])


@router.get("")
def coach(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    expenses = db.query(Expense).filter(Expense.user_id == current.id).all()
    goals = db.query(Goal).filter(Goal.user_id == current.id).all()
    assets = db.query(Asset).filter(Asset.user_id == current.id).all()
    return build_coach(current, expenses, goals, assets)