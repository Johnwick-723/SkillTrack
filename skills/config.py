"""Approved skill formula. Values are the agreed V1 defaults; change them here, not in the engine."""
from fractions import Fraction

SKILL_CONFIG = {
    "difficulty_weight": {"easy": 1, "medium": 2, "hard": 3},
    "pass_threshold": 60,
    "points_per_attempt_scale": 10,
    "course_ceiling": 60,
    "lab_credit": 8,
    "lab_cap": 40,
    "levels": [
        {"name": "Beginner", "min_ratio": Fraction(0), "min_practical": 0},
        {"name": "Developing", "min_ratio": Fraction(3, 10), "min_practical": 0},
        {"name": "Proficient", "min_ratio": Fraction(3, 5), "min_practical": 16},
        {"name": "Advanced", "min_ratio": Fraction(17, 20), "min_practical": 32},
    ],
}

LEVEL_NAMES = [level["name"] for level in SKILL_CONFIG["levels"]]
