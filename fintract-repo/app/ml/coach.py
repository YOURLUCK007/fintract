"""Personalized money-coach recommendations built from a user's real data."""
from __future__ import annotations

from ..models import Asset, Expense, Goal, User
from .aggregate import summary
from .health_score import compute_health
from .planner import emergency_plan


DISCRETIONARY = {"Food", "Shopping", "Entertainment", "Travel"}


def build_coach(
    user: User,
    expenses: list[Expense],
    goals: list[Goal],
    assets: list[Asset],
) -> dict:
    health = compute_health(user.monthly_income, expenses, goals, user.liabilities, user.limits)
    breakdown = {item["label"]: item["pct"] for item in health["breakdown"]}
    weakest = min(breakdown.items(), key=lambda item: item[1])[0]
    category_totals: dict[str, float] = {}
    recent, monthly_spend, _, _ = summary(user.monthly_income, expenses)
    for expense in recent:
        category_totals[expense.category] = category_totals.get(expense.category, 0.0) + expense.amount

    monthly_room = max(user.recurring_income - monthly_spend, 0.0)
    emergency = emergency_plan(user.monthly_income, expenses, goals, assets)
    emergency_goal = next((g for g in goals if "emergency" in g.name.lower()), None)
    top_discretionary = max(
        ((category, amount) for category, amount in category_totals.items() if category in DISCRETIONARY),
        key=lambda item: item[1],
        default=("your flexible spending", 0.0),
    )

    actions: list[dict] = []

    if weakest == "Emergency fund":
        impact = emergency["suggested_monthly_contribution"]
        actions.append({
            "id": "emergency-fund",
            "title": "Build your safety net",
            "why": f"Your emergency fund is at {breakdown[weakest]:.0f}/100. Automate a monthly transfer before discretionary spending.",
            "impact": round(impact),
            "label": f"Set aside ₹{impact:,.0f}/month",
            "kind": "emergency",
        })
    elif weakest == "Spending discipline":
        impact = round(top_discretionary[1] * 0.10)
        actions.append({
            "id": "flex-cut",
            "title": f"Trim {top_discretionary[0].lower()} by 10%",
            "why": f"{top_discretionary[0]} is your biggest flexible category. A small cap change is easier to sustain than a full lifestyle reset.",
            "impact": impact,
            "label": f"Save ₹{impact:,.0f}/month",
            "kind": "spending",
        })
    elif weakest == "Investment habits":
        impact = round(min(monthly_room * 0.10, 10000))
        actions.append({
            "id": "invest-automatic",
            "title": "Start an automatic investing habit",
            "why": "Your spending leaves room to put a small, repeatable amount to work for long-term goals.",
            "impact": impact,
            "label": f"Invest ₹{impact:,.0f}/month",
            "kind": "investing",
        })
    else:
        impact = round(min(monthly_room * 0.10, 10000))
        actions.append({
            "id": "savings-transfer",
            "title": "Lock in your next saving win",
            "why": f"{weakest} is the score area with the most room to improve. Make the next payday automatic.",
            "impact": impact,
            "label": f"Move ₹{impact:,.0f}/month",
            "kind": "savings",
        })

    category_impact = round(top_discretionary[1] * 0.05)
    if category_impact and actions[0]["id"] != "flex-cut":
        actions.append({
            "id": "category-cap",
            "title": f"Put a soft cap on {top_discretionary[0].lower()}",
            "why": f"A 5% reduction in your biggest flexible category creates breathing room without cutting essentials.",
            "impact": category_impact,
            "label": f"Free up ₹{category_impact:,.0f}/month",
            "kind": "spending",
        })

    if not goals:
        actions.append({
            "id": "first-goal",
            "title": "Give your money a destination",
            "why": "People save more consistently when the next milestone is visible and measurable.",
            "impact": round(min(monthly_room * 0.15, 15000)),
            "label": "Create your first goal",
            "kind": "goal",
        })
    elif not emergency_goal:
        actions.append({
            "id": "emergency-goal",
            "title": "Create an emergency-fund milestone",
            "why": f"Your recommended safety net is ₹{emergency['target']:,.0f}, or six months of typical spending.",
            "impact": emergency["suggested_monthly_contribution"],
            "label": "Add emergency goal",
            "kind": "emergency",
        })
    else:
        next_goal = min(
            (g for g in goals if g.saved_amount < g.target_amount),
            key=lambda g: g.target_amount - g.saved_amount,
            default=None,
        )
        if next_goal:
            actions.append({
                "id": f"goal-{next_goal.id}",
                "title": f"Keep {next_goal.name} moving",
                "why": f"You are {min(next_goal.saved_amount / next_goal.target_amount * 100, 100):.0f}% of the way there. Consistency beats a one-time sprint.",
                "impact": round(next_goal.monthly_contribution),
                "label": f"Continue ₹{next_goal.monthly_contribution:,.0f}/month",
                "kind": "goal",
            })

    while len(actions) < 3:
        actions.append({
            "id": f"review-{len(actions)}",
            "title": "Review your plan this Sunday",
            "why": "A ten-minute weekly check-in keeps small leaks from becoming expensive habits.",
            "impact": 0,
            "label": "10-minute review",
            "kind": "review",
        })

    impact = sum(item["impact"] for item in actions)
    return {
        "score": health["score"],
        "score_label": "Strong foundation" if health["score"] >= 70 else "Good next step",
        "headline": (
            f"Your next best move is improving {weakest.lower()}."
            if weakest else "Your money has momentum."
        ),
        "summary": f"Based on your income, {len(expenses)} tracked expenses, and {len(goals)} goals, here is a plan you can act on this week.",
        "focus": {"label": weakest, "score": breakdown[weakest]},
        "monthly_upside": impact,
        "actions": actions[:3],
        "emergency": {
            "target": emergency["target"],
            "current": emergency["current"],
            "progress_pct": emergency["progress_pct"],
            "suggested_monthly_contribution": emergency["suggested_monthly_contribution"],
            "has_goal": bool(emergency_goal),
        },
    }