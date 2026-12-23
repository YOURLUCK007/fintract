from decimal import Decimal, ROUND_HALF_UP


def paise(amount):
    return int((Decimal(str(amount)) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def total(rows):
    return sum(paise(e.amount) for e in rows) / 100
