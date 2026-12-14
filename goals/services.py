"""Goal progress (approved calculation rules).

Course target: passed Easy, Medium and Hard tiers / 3. Complete when all three are passed.
Lab target: 0 or 1. Complete when at least one self-attested submission exists.
Skill target: min(theory progress, practical progress) for the chosen level, using exact fractions.
    Complete only when theory_ratio >= required ratio AND practical >= required practical.
Goal progress: weight-averaged target progress. Complete only when every target is complete.
Display: complete goals show 100.0. Incomplete goals show min(round(progress, 1), 99.9).
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from courses.models import Assessment, Difficulty
from labs.models import LabSubmission
from skills.config import SKILL_CONFIG
from skills.engine import compute as compute_skill

DISPLAY_CAP = Decimal("99.9")


@dataclass
class TargetResult:
    target: object
    kind: str
    label: str
    progress: Fraction
    complete: bool
    detail: str = ""


@dataclass
class GoalResult:
    targets: list = field(default_factory=list)
    progress: Fraction = Fraction(0)
    complete: bool = False
    display: str = "0.0"


def _course_target(user, course):
    passed = set(
        Assessment.objects.filter(user=user, course=course, passed=True).values_list("difficulty", flat=True)
    )
    tiers = [value for value, _ in Difficulty.choices]
    done = sum(1 for tier in tiers if tier in passed)
    progress = Fraction(done, len(tiers))
    return progress, done == len(tiers), f"{done} of {len(tiers)} levels passed"


def _lab_target(user, lab):
    done = LabSubmission.objects.filter(user=user, lab=lab).exists()
    return Fraction(1 if done else 0), done, "Submitted" if done else "Not yet submitted"


def _skill_target(user, skill, level_name):
    result = compute_skill(user, skill)
    required = next(level for level in SKILL_CONFIG["levels"] if level["name"] == level_name)
    req_ratio = required["min_ratio"]
    req_practical = Fraction(required["min_practical"])

    theory_progress = Fraction(1) if req_ratio == 0 else min(result.theory_ratio / req_ratio, Fraction(1))
    practical_progress = Fraction(1) if req_practical == 0 else min(result.practical_points / req_practical, Fraction(1))
    progress = min(theory_progress, practical_progress)
    complete = result.theory_ratio >= req_ratio and result.practical_points >= req_practical
    detail = f"Current level: {result.level}"
    return progress, complete, detail


def evaluate_target(user, link):
    if link.course_id:
        progress, complete, detail = _course_target(user, link.course)
        return TargetResult(link, "course", link.course.name, progress, complete, detail)
    if link.lab_id:
        progress, complete, detail = _lab_target(user, link.lab)
        return TargetResult(link, "lab", link.lab.title, progress, complete, detail)
    progress, complete, detail = _skill_target(user, link.skill, link.skill_level)
    return TargetResult(link, "skill", f"{link.skill.name} · {link.skill_level}", progress, complete, detail)


def format_display(progress, complete):
    if complete:
        return "100.0"
    value = (Decimal(progress.numerator) * 100 / Decimal(progress.denominator)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    return str(min(value, DISPLAY_CAP))


def evaluate_goal(goal, user=None):
    user = user or goal.user
    links = list(goal.targets.select_related("course", "lab", "skill"))
    if not links:
        return GoalResult(targets=[], progress=Fraction(0), complete=False, display="0.0")

    results = [evaluate_target(user, link) for link in links]
    total_weight = sum(link.weight for link in links)
    weighted = sum((Fraction(link.weight) * result.progress for link, result in zip(links, results)), Fraction(0))
    progress = weighted / total_weight
    complete = all(result.complete for result in results)
    if complete:
        progress = Fraction(1)
    return GoalResult(
        targets=results,
        progress=progress,
        complete=complete,
        display=format_display(progress, complete),
    )
