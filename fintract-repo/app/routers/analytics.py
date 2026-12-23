"""Analytics/overview endpoints: KPIs, category & trend charts, insights, heatmap, anomalies."""
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..ml.aggregate import recorded, daily, category_totals
from ..auth import get_current_user
from ..database import get_db
from ..ml.aggregate import summary, rolling_windows
from ..ml.anomaly import anomaly_summary
from ..ml.health_score import compute_health
from ..models import Expense, Goal, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

CATEGORY_COLORS = {
    "Food": "#6c8cff", "Travel": "#8a6bff", "Shopping": "#18d4a0", "Bills": "#ffb23e",
    "Healthcare": "#ff6b81", "Entertainment": "#46c2ff", "Education": "#c98bff",
    "Investments": "#88e0c0", "Others": "#9aa6bd",
}


@router.get("/overview")
def overview(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    expenses = daily(db, current)
    goals = db.query(Goal).filter(Goal.user_id == current.id).all()

    # Rolling 30-day windows (stable regardless of the current calendar day).
    windows = rolling_windows(expenses, months=6)
    month_labels = [label for label, _ in windows]
    spending = [total for _, total in windows]
    income = [current.recurring_income] * len(windows)
    for entry in current.income_entries:
        age = (date.today() - entry.received).days
        if not entry.recurring and 0 <= age < 180:
            income[-1-age//30] = round(income[-1-age//30] + entry.cents/100, 2)

    recent, this_month_spend, monthly_savings, savings_rate = summary(current.monthly_income, expenses)
    avg_spend = sum(spending) / len(spending)
    rate_label = f"{savings_rate}%" if savings_rate is not None else "N/A"
    cat_totals = category_totals(recent)

    categories = [
        {"name": k, "value": round(v, 2), "color": CATEGORY_COLORS.get(k, "#9aa6bd")}
        for k, v in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    health = compute_health(current.monthly_income, expenses, goals, current.liabilities, current.limits)
    insights = _build_insights(current, recent, spending, cat_totals, savings_rate)
    heatmap = _build_heatmap(expenses)

    def money(v: float) -> str:
        return f"₹{v:,.0f}"

    kpis = [
        {"label": "Monthly income", "value": money(current.monthly_income), "delta": "profile", "dir": "up"},
        {"label": "Last 30 days", "value": money(this_month_spend),
         "delta": f"{'-' if (this_month_spend) <= avg_spend else '+'}vs avg", "dir": "up"},
        {"label": "30-day savings", "value": money(monthly_savings), "delta": rate_label, "dir": "up"},
        {"label": "Savings rate", "value": rate_label, "delta": "of income", "dir": "up"},
    ]

    return {
        "kpis": kpis,
        "base_income": current.base_income,
        "sources": [{"id": e.id, "source": e.source, "amount": e.cents/100,
                     "recurring": e.recurring, "received": e.received} for e in current.income_entries],
        "months": month_labels,
        "income": income,
        "spending": spending,
        "trend": spending,
        "categories": categories,
        "health": health,
        "insights": insights,
        "heatmap": heatmap,
    }


def _build_insights(user: User, expenses, spending: list[float], cat_totals, savings_rate) -> list[dict]:
    insights: list[dict] = []
    if cat_totals:
        top_cat = max(cat_totals.items(), key=lambda kv: kv[1])
        insights.append({"em": "📊", "text": f"Your biggest category is <strong>{top_cat[0]}</strong> at ₹{top_cat[1]:,.0f}."})

    if len(spending) >= 2 and spending[-2] > 0:
        prev, cur = spending[-2], spending[-1]
        change = (cur - prev) / prev * 100
        arrow = "dropped" if change < 0 else "rose"
        insights.append({"em": "📈", "text": f"Total spend <strong>{arrow} {abs(change):.0f}%</strong> vs the prior 30 days."})

    if savings_rate is not None:
        insights.append({"em": "💰", "text": f"Your savings rate over the last 30 days is <strong>{savings_rate}%</strong>."})

    recurring = [e for e in expenses if e.category == "Entertainment"]
    if recurring:
        insights.append({"em": "🔁", "text": f"{len(recurring)} entertainment/subscription charges detected — review for savings."})
    return insights[:4]


def _build_heatmap(expenses) -> list[float]:
    """Daily spend intensity for the last ~130 days, normalized 0..1."""
    today = date.today()
    daily: dict[date, float] = defaultdict(float)
    for e in expenses:
        daily[e.spent_on] += e.amount
    days = 130
    vals = [daily.get(today - timedelta(days=days - 1 - i), 0.0) for i in range(days)]
    mx = max(vals) or 1.0
    return [round(v / mx, 3) for v in vals]


@router.get("/anomalies")
def anomalies(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    expenses = recorded(db, current)
    return {"anomalies": anomaly_summary(expenses)}
