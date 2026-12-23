"""AI chat assistant — intent matching grounded in the user's real financial data."""
import re
from html import escape
from ..ml.dialogue import interpret
from ..ml.aggregate import daily, category_totals
from ..money import total as money_total
from datetime import date, timedelta
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..ml.aggregate import recorded
from ..auth import get_current_user
from ..database import get_db
from ..ml.forecast import savings_forecast
from ..ml.health_score import compute_health
from ..ml.invest import allocation
from ..ml.recommender import recommendations
from ..models import Expense, Goal, User
from ..schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _answer(user: User, expenses: list[Expense], goals: list[Goal], q: str) -> str:
    s = q.lower()
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    periods = {
        "last week": (monday - timedelta(days=7), monday - timedelta(days=1)),
        "this week": (monday, today),
        "last month": ((today.replace(day=1) - timedelta(days=1)).replace(day=1), today.replace(day=1) - timedelta(days=1)),
        "this month": (today.replace(day=1), today),
        "last 30 days": (today - timedelta(days=29), today),
        "last 7 days": (today - timedelta(days=6), today),
        "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "today": (today, today),
    }
    if re.search(r"afford|can i.*buy|health|score|goal|forecast", s):
        periods = {}
    for period, (start, end) in periods.items():
        if period not in s.replace("last week's", "last week").replace("previous week", "last week"):
            continue
        from ..models import CATEGORIES
        category = next((c for c in CATEGORIES if re.search(r"\b"+c.lower()+r"\b", s)), None)
        rows = [e for e in expenses if start <= e.spent_on <= end and (not category or e.category == category)]
        label = f"{start:%d %b %Y} – {end:%d %b %Y}"
        if not rows:
            return f"No {category + ' ' if category else ''}expenses recorded for {label}."
        totals = category_totals(rows)
        top = max(totals, key=totals.get)
        return (f"{label} · {category or 'Total'} spending <strong>₹{money_total(rows):,.2f}</strong>. "
                f"Largest category: {top} (₹{totals[top]:,.2f}).")
    totals = category_totals(expenses)
    total = sum(totals.values()) or 1.0
    top = max(totals.items(), key=lambda kv: kv[1]) if totals else ("Others", 0)

    # affordability: "can i afford a ₹50,000 purchase"
    amt_match = re.search(r"(\d[\d,]{2,})", s.replace("₹", ""))

    if re.search(r"most|highest|where.*spend|top categ|biggest", s):
        pct = top[1] / total * 100
        return (f"Your biggest category is <strong>{top[0]}</strong> at ₹{top[1]:,.0f} "
                f"(~{pct:.0f}% of tracked spend).")

    if re.search(r"save.*\d|how.*save|reduce", s):
        recs = recommendations(expenses)
        total_save = sum(r["save"] for r in recs[:3])
        lines = "; ".join(f"{r['title']} (₹{r['save']:,.0f})" for r in recs[:3])
        return f"Top ways to save: {lines}. That's about <strong>₹{total_save:,.0f}/mo</strong> combined."

    if re.search(r"afford|can i.*buy", s) and amt_match:
        target = float(amt_match.group(1).replace(",", ""))
        fc = savings_forecast(user.recurring_income, expenses, "balanced")
        monthly = fc["monthly"]
        if not monthly:
            return "There is no projected monthly surplus to fund this purchase."
        months = target / monthly
        verdict = "✅ Affordable" if months <= 3 else "⚠️ Stretch — plan ahead"
        return (f"A ₹{target:,.0f} purchase ≈ {months:.1f} months of your current savings "
                f"(₹{monthly:,.0f}/mo). {verdict}.")

    if re.search(r"invest|portfolio|allocat|plan based", s):
        alloc = allocation(user.risk_tolerance, user.monthly_income * 0.25)
        parts = ", ".join(f"{a['percent']}% {a['name']}" for a in alloc[:5])
        return (f"For your risk level {user.risk_tolerance}, a suggested split: {parts}. "
                f"<em>Educational only, not guaranteed advice.</em>")

    if re.search(r"year|forecast|how much.*save", s):
        fc = savings_forecast(user.recurring_income, expenses, "balanced")
        agg = savings_forecast(user.recurring_income, expenses, "aggressive")
        return (f"Balanced plan → about <strong>₹{fc['yearly']:,.0f}</strong> in 12 months. "
                f"Aggressive plan → <strong>₹{agg['yearly']:,.0f}</strong>.")

    if re.search(r"health|score", s):
        h = compute_health(user.monthly_income, expenses, goals, user.liabilities, user.limits)
        return f"Your financial health score is <strong>{h['score']}/100</strong>. {h['tips'][0] if h['tips'] else ''}"

    if re.search(r"goal", s):
        if not goals:
            return "You have no goals yet — add one and I'll compute its completion date."
        g = goals[0]
        pct = g.saved_amount / g.target_amount * 100 if g.target_amount else 0
        return f"Your goal '<strong>{escape(g.name)}</strong>' is {pct:.0f}% funded (₹{g.saved_amount:,.0f}/₹{g.target_amount:,.0f})."

    fc = savings_forecast(user.recurring_income, expenses, "balanced")
    return (f"Here's a snapshot: monthly savings ≈ <strong>₹{fc['monthly']:,.0f}</strong>, "
            f"top category <strong>{top[0]}</strong>. Ask me about saving, affording a purchase, "
            f"or an investment plan.")


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    question, context = interpret(payload.message, payload.context)
    if question == "clarify-period":
        return ChatResponse(reply="Try this week, last week, this month, last month or the last 30 days.")
    expenses = daily(db, current) if context else recorded(db, current)
    goals = db.query(Goal).filter(Goal.user_id == current.id).all()
    return ChatResponse(reply=_answer(current, expenses, goals, question), context=context)
