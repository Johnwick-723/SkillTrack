"""Skill calculation engine (approved formula).

Theory: for each linked course, the best passed attempt per difficulty contributes
    weight * (score / 100) * 10
Ceiling: 60 points per linked course. theory_ratio = theory / ceiling.
Practical: 8 points per distinct linked lab with at least one self-attested submission, capped at 40.
Level: highest level where theory_ratio >= min_ratio AND practical >= min_practical.

All arithmetic uses fractions.Fraction, so threshold comparisons are exact and never rounded.
Labs cannot lift a skill above Beginner without theory evidence, because theory_ratio is 0 without it.
"""
from dataclasses import dataclass
from fractions import Fraction

from django.db.models import Max

from courses.models import Assessment
from labs.models import LabSubmission

from .config import LEVEL_NAMES, SKILL_CONFIG
from .models import SkillLink


@dataclass(frozen=True)
class SkillResult:
    theory_points: Fraction
    ceiling: Fraction
    theory_ratio: Fraction
    practical_points: Fraction
    labs_counted: int
    linked_courses: int
    level: str
    level_index: int

    def theory_display(self):
        return float(self.theory_points)

    def practical_display(self):
        return float(self.practical_points)


def _points(difficulty, score_percent):
    weight = SKILL_CONFIG["difficulty_weight"][difficulty]
    scale = SKILL_CONFIG["points_per_attempt_scale"]
    return Fraction(weight) * Fraction(str(score_percent)) / 100 * scale


def theory_points_for(user, skill):
    total = Fraction(0)
    links = SkillLink.objects.filter(skill=skill, course__isnull=False)
    threshold = SKILL_CONFIG["pass_threshold"]
    for link in links:
        best = (
            Assessment.objects.filter(
                user=user, course=link.course, difficulty=link.difficulty, passed=True,
            )
            .aggregate(best=Max("score_percent"))["best"]
        )
        if best is not None and Fraction(str(best)) >= threshold:
            total += _points(link.difficulty, best)
    return total


def practical_points_for(user, skill):
    lab_ids = set(SkillLink.objects.filter(skill=skill, lab__isnull=False).values_list("lab_id", flat=True))
    if not lab_ids:
        return Fraction(0), 0
    submitted = set(
        LabSubmission.objects.filter(user=user, lab_id__in=lab_ids).values_list("lab_id", flat=True)
    )
    count = len(submitted)  # unique labs: resubmissions never add credit
    credit = min(count * SKILL_CONFIG["lab_credit"], SKILL_CONFIG["lab_cap"])
    return Fraction(credit), count


def compute(user, skill):
    linked_courses = SkillLink.objects.filter(skill=skill, course__isnull=False).values_list("course_id", flat=True).distinct().count()
    theory = theory_points_for(user, skill)
    practical, labs_counted = practical_points_for(user, skill)
    ceiling = Fraction(SKILL_CONFIG["course_ceiling"] * linked_courses)
    ratio = theory / ceiling if ceiling else Fraction(0)

    level_index = 0
    for index, level in enumerate(SKILL_CONFIG["levels"]):
        if ratio >= level["min_ratio"] and practical >= level["min_practical"]:
            level_index = index
    return SkillResult(
        theory_points=theory,
        ceiling=ceiling,
        theory_ratio=ratio,
        practical_points=practical,
        labs_counted=labs_counted,
        linked_courses=linked_courses,
        level=LEVEL_NAMES[level_index],
        level_index=level_index,
    )
