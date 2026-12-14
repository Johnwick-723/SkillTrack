from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import Profile
from courses.models import Assessment, Course
from labs.models import Lab, LabSubmission

from .config import LEVEL_NAMES, SKILL_CONFIG
from .engine import compute, practical_points_for, theory_points_for
from .models import Skill, SkillLink

User = get_user_model()


def _attempt(user, course, difficulty, score, passed=None, token=None):
    now = timezone.now()
    return Assessment.objects.create(
        user=user, course=course, difficulty=difficulty, question_count=4,
        correct_count=int(score) // 25, score_percent=Decimal(str(score)),
        passed=(score >= 60) if passed is None else passed,
        started_at=now - timedelta(minutes=5), finished_at=now,
        attempt_token=token or f"tok-{Assessment.objects.count()}-{score}-{difficulty}-{course.pk}",
    )


class SkillEngineBase(TestCase):
    def setUp(self):
        self.giri = User.objects.create_user(username="Giri", password="x")
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.net = Course.objects.create(name="Networks", slug="networks", order=2)
        self.skill = Skill.objects.create(name="Python")
        for d in ["easy", "medium", "hard"]:
            SkillLink.objects.create(skill=self.skill, course=self.core, difficulty=d)
        self.labs = [Lab.objects.create(course=self.core, title=f"Lab {i}", order=i, checklist=["a"]) for i in range(6)]

    def link_labs(self, n):
        for lab in self.labs[:n]:
            SkillLink.objects.get_or_create(skill=self.skill, lab=lab)

    def submit(self, lab, count=1):
        for i in range(count):
            LabSubmission.objects.create(
                user=self.giri, lab=lab, file_storage_key=f"{lab.pk:08x}{i:024x}"[:32], original_filename="f.txt",
                content_type="text/plain", size_bytes=10, checksum_sha256="0" * 64,
                checklist={"a": True}, implementation_notes="notes that are long enough", supersedes=None,
            )


class ApprovedConfigurationTests(TestCase):
    def test_weights_and_thresholds_match_approved_values(self):
        self.assertEqual(SKILL_CONFIG["difficulty_weight"], {"easy": 1, "medium": 2, "hard": 3})
        self.assertEqual(SKILL_CONFIG["pass_threshold"], 60)
        self.assertEqual(SKILL_CONFIG["course_ceiling"], 60)
        self.assertEqual(SKILL_CONFIG["lab_credit"], 8)
        self.assertEqual(SKILL_CONFIG["lab_cap"], 40)

    def test_level_thresholds_are_exact_fractions(self):
        levels = {l["name"]: (l["min_ratio"], l["min_practical"]) for l in SKILL_CONFIG["levels"]}
        self.assertEqual(levels["Beginner"], (Fraction(0), 0))
        self.assertEqual(levels["Developing"], (Fraction(3, 10), 0))
        self.assertEqual(levels["Proficient"], (Fraction(3, 5), 16))
        self.assertEqual(levels["Advanced"], (Fraction(17, 20), 32))
        self.assertEqual(LEVEL_NAMES, ["Beginner", "Developing", "Proficient", "Advanced"])


class TheoryPointTests(SkillEngineBase):
    def test_single_course_worked_example_core_python(self):
        # Easy 80, Medium 75, Hard 90 -> 8 + 15 + 27 = 50 points, ratio 50/60
        _attempt(self.giri, self.core, "easy", 80)
        _attempt(self.giri, self.core, "medium", 75)
        _attempt(self.giri, self.core, "hard", 90)
        result = compute(self.giri, self.skill)
        self.assertEqual(result.theory_points, Fraction(50))
        self.assertEqual(result.ceiling, Fraction(60))
        self.assertEqual(result.theory_ratio, Fraction(50, 60))
        self.assertEqual(result.level, "Developing")  # ratio 0.83, no practical evidence

    def test_only_best_passed_attempt_per_difficulty_counts(self):
        _attempt(self.giri, self.core, "hard", 70)
        _attempt(self.giri, self.core, "hard", 95)
        _attempt(self.giri, self.core, "hard", 88)
        self.assertEqual(theory_points_for(self.giri, self.skill), Fraction(3) * Fraction(95, 100) * 10)

    def test_failed_attempts_contribute_nothing(self):
        _attempt(self.giri, self.core, "easy", 59.99, passed=False)
        self.assertEqual(theory_points_for(self.giri, self.skill), 0)

    def test_pass_threshold_is_inclusive(self):
        _attempt(self.giri, self.core, "easy", 60)
        self.assertEqual(theory_points_for(self.giri, self.skill), Fraction(1) * Fraction(60, 100) * 10)

    def test_another_learner_attempts_are_ignored(self):
        other = User.objects.create_user(username="Other", password="x")
        _attempt(other, self.core, "hard", 100)
        self.assertEqual(compute(self.giri, self.skill).theory_points, 0)

    def test_multi_course_ceiling_doubles_with_two_courses(self):
        for d in ["easy", "medium", "hard"]:
            SkillLink.objects.create(skill=self.skill, course=self.net, difficulty=d)
        result = compute(self.giri, self.skill)
        self.assertEqual(result.linked_courses, 2)
        self.assertEqual(result.ceiling, Fraction(120))

    def test_skill_with_no_courses_has_zero_ratio_and_beginner_level(self):
        empty = Skill.objects.create(name="Empty")
        result = compute(self.giri, empty)
        self.assertEqual(result.ceiling, 0)
        self.assertEqual(result.theory_ratio, 0)
        self.assertEqual(result.level, "Beginner")


class PracticalPointTests(SkillEngineBase):
    def test_labs_alone_never_lift_skill_above_beginner(self):
        self.link_labs(5)
        for lab in self.labs[:5]:
            self.submit(lab)
        result = compute(self.giri, self.skill)
        self.assertEqual(result.practical_points, 40)
        self.assertEqual(result.theory_ratio, 0)
        self.assertEqual(result.level, "Beginner")

    def test_resubmission_does_not_increase_practical_credit(self):
        self.link_labs(1)
        self.submit(self.labs[0], count=3)
        self.assertEqual(practical_points_for(self.giri, self.skill), (8, 1))

    def test_credit_is_per_unique_lab(self):
        self.link_labs(3)
        for lab in self.labs[:3]:
            self.submit(lab)
        self.assertEqual(practical_points_for(self.giri, self.skill), (24, 3))

    def test_credit_is_capped_at_forty(self):
        self.link_labs(6)
        for lab in self.labs:
            self.submit(lab)
        self.assertEqual(practical_points_for(self.giri, self.skill)[0], 40)

    def test_unlinked_labs_do_not_count(self):
        self.submit(self.labs[5])
        self.assertEqual(practical_points_for(self.giri, self.skill), (0, 0))

    def test_practical_does_not_count_for_another_learner(self):
        self.link_labs(2)
        other = User.objects.create_user(username="Other", password="x")
        LabSubmission.objects.create(
            user=other, lab=self.labs[0], file_storage_key="f" * 32, original_filename="f", content_type="t",
            size_bytes=1, checksum_sha256="0" * 64, checklist={}, implementation_notes="notes notes notes ok",
        )
        self.assertEqual(practical_points_for(self.giri, self.skill)[1], 0)


class LevelBoundaryTests(SkillEngineBase):
    """Boundaries are built from scores a learner can actually achieve (passes only, max 100 per tier)."""

    def _tiers(self, **scores):
        for difficulty, score in scores.items():
            _attempt(self.giri, self.core, difficulty, score)

    def test_developing_exact_boundary_18_points(self):
        # Hard 60%: 3 * 0.60 * 10 = 18 points = exactly 3/10 of 60
        self._tiers(hard=60)
        result = compute(self.giri, self.skill)
        self.assertEqual(result.theory_points, 18)
        self.assertEqual(result.theory_ratio, Fraction(3, 10))
        self.assertEqual(result.level, "Developing")

    def test_proficient_exact_boundary_36_points_needs_practical(self):
        # Hard 100% (30) + Easy 60% (6) = 36 points = exactly 3/5 of 60
        self._tiers(hard=100, easy=60)
        self.assertEqual(compute(self.giri, self.skill).theory_ratio, Fraction(3, 5))
        self.assertEqual(compute(self.giri, self.skill).level, "Developing")  # practical 0 < 16
        self.link_labs(2)
        for lab in self.labs[:2]:
            self.submit(lab)
        result = compute(self.giri, self.skill)
        self.assertEqual(result.level, "Proficient")

    def test_just_below_advanced_ratio_is_not_advanced_even_with_full_labs(self):
        # Hard 100 + Medium 100 = 50 points = 5/6, which is below 17/20 (0.85)
        self._tiers(hard=100, medium=100)
        self.link_labs(4)
        for lab in self.labs[:4]:
            self.submit(lab)
        result = compute(self.giri, self.skill)
        self.assertLess(result.theory_ratio, Fraction(17, 20))
        self.assertEqual(result.practical_points, 32)
        self.assertEqual(result.level, "Proficient")

    def test_advanced_needs_ratio_and_thirty_two_practical_points(self):
        self._tiers(hard=100, medium=100, easy=100)  # 60 points = ratio 1
        self.link_labs(3)
        for lab in self.labs[:3]:
            self.submit(lab)
        self.assertEqual(compute(self.giri, self.skill).level, "Proficient")  # 24 practical < 32
        self.link_labs(4)
        self.submit(self.labs[3])
        self.assertEqual(compute(self.giri, self.skill).level, "Advanced")


class SkillLinkConstraintTests(SkillEngineBase):
    def test_link_must_be_course_tier_or_lab_not_both(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SkillLink.objects.create(skill=self.skill, course=self.core, difficulty="easy", lab=self.labs[0])

    def test_course_link_requires_a_difficulty(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SkillLink.objects.create(skill=self.skill, course=self.net, difficulty="")

    def test_duplicate_course_tier_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SkillLink.objects.create(skill=self.skill, course=self.core, difficulty="easy")
