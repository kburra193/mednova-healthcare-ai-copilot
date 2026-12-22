from sqlalchemy.sql import Select

from app.constants import CENTS_PER_USD


def usd(cents: int | None) -> float | None:
    """Convert integer cents to a USD float rounded to 2 dp."""
    return None if cents is None else round(cents / CENTS_PER_USD, 2)


def usd0(cents: int | None) -> float:
    return round((cents or 0) / CENTS_PER_USD, 2)


def rate(num: int, den: int) -> float:
    return round(num / den, 4) if den else 0.0
