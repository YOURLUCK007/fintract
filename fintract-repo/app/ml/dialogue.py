"""Local intent matching with a bounded, client-supplied previous turn."""
import re
from functools import lru_cache
from sklearn.feature_extraction.text import TfidfVectorizer

from ..models import CATEGORIES

EXAMPLES = {
    "Food": ["dining out", "groceries", "restaurants", "lunch", "swiggy", "zomato", "meals", "pizza"],
    "Travel": ["commute", "cabs", "metro", "transport", "uber", "flights"],
    "Shopping": ["clothes", "amazon", "online purchases"],
    "Bills": ["rent", "electricity", "utilities"],
    "Education": ["tuition", "college fees", "school"],
    "Entertainment": ["movies", "streaming", "netflix"],
    "Healthcare": ["medical", "medicines", "hospital"],
    "spend": ["how much did I spend", "what did I pay", "expenses", "money went", "total outflow", "spending"],
    "forecast": ["future savings", "predict savings", "project my savings"],
    "health": ["financial wellbeing", "how am I doing financially", "financial fitness"],
    "goal": ["progress towards my target", "how far from my goal"],
}
PERIODS = {"previous week": "last week", "past week": "last 7 days", "past month": "last 30 days",
           "previous month": "last month", "current month": "this month", "current week": "this week"}
for period in ("last week", "this week", "last month", "this month", "last 30 days", "last 7 days", "yesterday", "today"):
    PERIODS[period] = period


@lru_cache(maxsize=1)
def _index():
    samples = [(key, phrase) for key, phrases in EXAMPLES.items() for phrase in phrases]
    samples.extend((c, c.lower()) for c in CATEGORIES)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    return vec, vec.fit_transform([s for _,s in samples]), [k for k,_ in samples]


def interpret(message, previous=None):
    text = message.lower().strip()
    period = next((v for k,v in PERIODS.items() if k in text), None)
    vec, matrix, labels = _index()
    scores = (matrix @ vec.transform([text]).T).toarray().ravel()
    def best(category):
        choices = [(score, label) for label,score in zip(labels,scores) if (label in CATEGORIES) == category]
        score, label = max(choices)
        return label if score >= .29 else None
    category = best(True)
    intent = best(False)
    if re.search(r"\b(afford|buy|reduce|invest|budget|goal|health|score|forecast|save)\b", text):
        return message, None
    if intent in ("forecast", "health", "goal") and not category:
        return intent, None
    follow = bool(re.match(r"(and|what about|how about|only|same|just|instead|then)\b", text))
    if previous and (follow or period or category):
        if previous.get("period") in PERIODS:
            period = period or previous["period"]
        if (follow or not intent) and "all" not in text and previous.get("category") in CATEGORIES:
            category = category or previous["category"]
    if not (category or period or intent == "spend"):
        return message, None
    if re.search(r"\b(year|years|weeks|months|days|since|between|compare|versus|vs)\b", text) and not period:
        return "clarify-period", None
    period = period or "last 30 days"
    return f"{category or ''} spending {period}", {"period": period, "category": category}
