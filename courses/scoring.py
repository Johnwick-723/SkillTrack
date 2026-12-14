"""Server-side grading. The client never supplies scores, pass flags or correctness."""
from decimal import ROUND_HALF_UP, Decimal

PASS_THRESHOLD = Decimal("60")
PERCENT_PLACES = Decimal("0.01")


def score_percent(correct_count, question_count):
    """Percentage rounded to two places, half up. Always uses the same rounding as the database."""
    raw = Decimal(correct_count) * Decimal("100") / Decimal(question_count)
    return raw.quantize(PERCENT_PLACES, rounding=ROUND_HALF_UP)


def is_passed(score):
    return score >= PASS_THRESHOLD
