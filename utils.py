from datetime import date
from decimal import Decimal, InvalidOperation


GENDERS = ("Boy", "Girl", "Other")
PAYMENT_MODES = ("Cash", "UPI", "Bank Transfer", "Cheque", "Online")


def current_academic_year(today: date | None = None) -> str:
    today = today or date.today()
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def parse_money(value, field_name="Amount") -> Decimal:
    try:
        amount = Decimal(str(value).strip() or "0").quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    if amount > Decimal("999999999.99"):
        raise ValueError(f"{field_name} is too large.")
    return amount


def format_inr(value) -> str:
    amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    text = f"{abs(amount):.2f}"
    integer, fraction = text.split(".")
    if len(integer) > 3:
        last_three = integer[-3:]
        other = integer[:-3]
        groups = []
        while len(other) > 2:
            groups.insert(0, other[-2:])
            other = other[:-2]
        if other:
            groups.insert(0, other)
        integer = ",".join(groups + [last_three])
    sign = "-" if amount < 0 else ""
    return f"{sign}₹{integer}.{fraction}"
