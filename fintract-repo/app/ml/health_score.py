"""Financial-health scoring (0–100) across six weighted dimensions."""
from __future__ import annotations

from ..models import Expense, Goal
from .aggregate import summary
from ..money import paise

WEIGHTS = {
    "Savings ratio": 0.25,
    "Spending discipline": 0.18,
    "Investment habits": 0.17,
    "Emergency fund": 0.15,
    "Debt levels": 0.10,
    "Budget adherence": 0.15,
}


def compute_health(monthly_income, expenses, goals, liabilities=(), limits=None) -> dict:
    expenses, _, _, rate = summary(monthly_income, expenses)
    savings_rate = max(rate or 0, 0) / 100
    # Illustrative score: balance relative to annual income plus monthly EMI burden.
    active = [loan for loan in liabilities if loan.balance > 0]
    burden = sum(loan.balance / 12 + loan.monthly_payment for loan in active)
    debt_score = 100 / (1 + burden / monthly_income) if monthly_income else (0 if active else 100)

    invest_total = sum(paise(e.amount) for e in expenses if e.category == "Investments")
    total_spend = sum(paise(e.amount) for e in expenses) or 1
    invest_ratio = invest_total / total_spend

    emergency_goal = next((g for g in goals if "emergency" in g.name.lower()), None)
    emergency_pct = (emergency_goal.saved_amount / emergency_goal.target_amount) if emergency_goal and emergency_goal.target_amount else 0.0

    discretionary = sum(paise(e.amount) for e in expenses if e.category in {"Shopping", "Entertainment", "Food"})
    discipline = max(1 - (discretionary / total_spend) / 0.6, 0.0)

    breakdown = {
        "Savings ratio": min(savings_rate / 0.35, 1.0) * 100,
        "Spending discipline": min(discipline, 1.0) * 100,
        "Investment habits": min(invest_ratio / 0.15, 1.0) * 100,
        "Emergency fund": min(emergency_pct, 1.0) * 100,
        "Debt levels": debt_score,
    }
    if limits:
        actual = {c: sum(paise(e.amount) for e in expenses if e.category == c) for c in limits}
        overspend = sum(max(0, actual[c] - cap) for c, cap in limits.items())
        # Spending below one cap cannot offset overspending another.
        breakdown["Budget adherence"] = 100 * (1 - overspend / max(1, sum(actual.values())))
    score = sum(v * WEIGHTS[k] for k,v in breakdown.items()) / sum(WEIGHTS[k] for k in breakdown)

    tips = []
    worst = sorted(breakdown.items(), key=lambda kv: kv[1])[:2]
    for name, val in worst:
        tips.append(f"Improve <strong>{name}</strong> (currently {val:.0f}/100) to raise your score most.")

    return {
        "score": round(score),
        "breakdown": [{"label": k, "pct": round(v)} for k, v in breakdown.items()],
        "tips": tips,
        "savings_rate": rate,
    }
