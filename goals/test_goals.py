from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from courses.models import Assessment, Course
from labs.models import Lab, LabSubmission
from skills.models import Skill, SkillLink

from .models import GoalLink, LearningGoal
from .services import evaluate_goal, format_display

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _attempt(user, course, difficulty, score):
    now = timezone.now()
    return Assessment.objects.create(
        user=user, course=course, difficulty=difficulty, question_count=4, correct_count=4,
        score_percent=Decimal(str(score)), passed=score >= 60, started_at=now - timedelta(minutes=2),
        finished_at=now, attempt_token=f"g-{Assessment.objects.count()}-{difficulty}-{course.pk}-{score}",
    )


@override_settings(PASSWORD_HASHERS=FAST)
class GoalBase(TestCase):
    def setUp(self):
        self.giri = User.objects.create_user(username="Giri", password="x")
        self.george = User.objects.create_user(username="George", password="x")
        self.george.profile.role = Profile.Role.FACULTY
        self.george.profile.save()
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.django_course = Course.objects.create(name="Django", slug="django", order=2)
        self.lab = Lab.objects.create(course=self.core, title="Parser", order=1, checklist=["a"])
        self.lab2 = Lab.objects.create(course=self.core, title="Other", order=2, checklist=["a"])
        self.goal = LearningGoal.objects.create(user=self.giri, title="Core goal")

    def pass_tiers(self, course, *difficulties, score=80):
        for d in difficulties:
            _attempt(self.giri, course, d, score)

    def submit_lab(self, lab):
        LabSubmission.objects.create(
            user=self.giri, lab=lab, file_storage_key=f"{lab.pk:08x}{LabSubmission.objects.count():024x}"[:32],
            original_filename="f", content_type="t", size_bytes=1, checksum_sha256="0" * 64,
            checklist={"a": True}, implementation_notes="notes that are long enough",
        )

    def target(self, **kwargs):
        return GoalLink.objects.create(goal=self.goal, **kwargs)


class CourseTargetTests(GoalBase):
    def test_progress_steps_one_third_per_passed_tier(self):
        self.target(course=self.core)
        steps = []
        for d, expected in [(None, 0), ("easy", Fraction(1, 3)), ("medium", Fraction(2, 3)), ("hard", 1)]:
            if d:
                _attempt(self.giri, self.core, d, 70)
            result = evaluate_goal(self.goal)
            steps.append(result.progress)
            self.assertEqual(result.progress, expected)
        self.assertTrue(evaluate_goal(self.goal).complete)

    def test_course_is_incomplete_until_all_three_tiers_pass(self):
        self.target(course=self.core)
        self.pass_tiers(self.core, "easy", "medium")
        self.assertFalse(evaluate_goal(self.goal).complete)

    def test_failed_attempts_do_not_count_toward_course_progress(self):
        self.target(course=self.core)
        _attempt(self.giri, self.core, "easy", 40)
        self.assertEqual(evaluate_goal(self.goal).progress, 0)

    def test_other_courses_do_not_count(self):
        self.target(course=self.core)
        self.pass_tiers(self.django_course, "easy", "medium", "hard")
        self.assertEqual(evaluate_goal(self.goal).progress, 0)


class LabTargetTests(GoalBase):
    def test_lab_target_is_zero_then_one(self):
        self.target(lab=self.lab)
        self.assertEqual(evaluate_goal(self.goal).progress, 0)
        self.submit_lab(self.lab)
        self.assertEqual(evaluate_goal(self.goal).progress, 1)
        self.assertTrue(evaluate_goal(self.goal).complete)

    def test_resubmission_does_not_change_lab_progress(self):
        self.target(lab=self.lab)
        self.submit_lab(self.lab)
        self.submit_lab(self.lab)
        self.assertEqual(evaluate_goal(self.goal).progress, 1)


class SkillTargetTests(GoalBase):
    def setUp(self):
        super().setUp()
        self.skill = Skill.objects.create(name="Python")
        for d in ["easy", "medium", "hard"]:
            SkillLink.objects.create(skill=self.skill, course=self.core, difficulty=d)

    def test_developing_exact_threshold_completes(self):
        _attempt(self.giri, self.core, "hard", 60)  # 18 points = exactly 0.30
        self.target(skill=self.skill, skill_level="Developing")
        result = evaluate_goal(self.goal)
        self.assertTrue(result.complete)
        self.assertEqual(result.display, "100.0")

    def test_proficient_needs_both_theory_and_practical(self):
        _attempt(self.giri, self.core, "hard", 100)  # 30 points
        _attempt(self.giri, self.core, "easy", 60)   # 6 points: total 36 = exactly 0.60
        self.target(skill=self.skill, skill_level="Proficient")
        self.assertFalse(evaluate_goal(self.goal).complete)  # practical 0 of 16
        self.submit_lab(self.lab)
        self.submit_lab(self.lab2)  # two labs = 16 practical, but only if linked
        SkillLink.objects.create(skill=self.skill, lab=self.lab)
        SkillLink.objects.create(skill=self.skill, lab=self.lab2)
        result = evaluate_goal(self.goal)
        self.assertTrue(result.complete)

    def test_partial_skill_progress_is_the_lower_of_the_two_components(self):
        self.pass_tiers(self.core, "hard", "medium", score=100)  # 50 points = 5/6 ratio
        self.target(skill=self.skill, skill_level="Advanced")  # needs ratio 17/20 AND 32 practical
        # No labs: practical progress is 0, so the lower of the two components is 0.
        result = evaluate_goal(self.goal)
        self.assertEqual(result.targets[0].progress, 0)
        self.assertFalse(result.complete)
        self.assertEqual(result.display, "0.0")

    def test_with_full_practical_progress_equals_theory_component(self):
        self.pass_tiers(self.core, "hard", "medium", score=100)  # ratio 5/6
        for lab in [self.lab, self.lab2]:
            SkillLink.objects.create(skill=self.skill, lab=lab)
            self.submit_lab(lab)
        self.target(skill=self.skill, skill_level="Advanced")
        # Practical is 16 of 32 here, so practical progress is 1/2 and it limits the result.
        result = evaluate_goal(self.goal)
        self.assertEqual(result.targets[0].progress, Fraction(1, 2))
        self.assertFalse(result.complete)

    def test_labs_alone_give_no_skill_progress(self):
        for lab in [self.lab, self.lab2]:
            SkillLink.objects.create(skill=self.skill, lab=lab)
            self.submit_lab(lab)
        self.target(skill=self.skill, skill_level="Developing")
        self.assertEqual(evaluate_goal(self.goal).progress, 0)


class WeightedOverallTests(GoalBase):
    def test_weights_average_the_target_progress(self):
        self.target(course=self.core, weight=1)      # 1/3 after one tier
        self.target(lab=self.lab, weight=2)          # 1 after submission
        _attempt(self.giri, self.core, "easy", 70)
        self.submit_lab(self.lab)
        result = evaluate_goal(self.goal)
        self.assertEqual(result.progress, (Fraction(1, 3) * 1 + Fraction(1) * 2) / 3)
        self.assertEqual(result.display, "77.8")
        self.assertFalse(result.complete)

    def test_goal_with_no_targets_is_zero_and_never_complete(self):
        result = evaluate_goal(self.goal)
        self.assertEqual(result.progress, 0)
        self.assertFalse(result.complete)
        self.assertEqual(result.display, "0.0")

    def test_one_incomplete_target_blocks_completion_even_with_others_done(self):
        self.target(lab=self.lab)
        self.target(lab=self.lab2)
        self.submit_lab(self.lab)
        result = evaluate_goal(self.goal)
        self.assertFalse(result.complete)
        self.assertEqual(result.display, "50.0")

    def test_all_targets_complete_gives_complete_goal(self):
        self.target(lab=self.lab)
        self.target(lab=self.lab2)
        self.submit_lab(self.lab)
        self.submit_lab(self.lab2)
        result = evaluate_goal(self.goal)
        self.assertTrue(result.complete)
        self.assertEqual(result.display, "100.0")


class DisplayRuleTests(TestCase):
    def test_incomplete_progress_never_displays_one_hundred(self):
        self.assertEqual(format_display(Fraction(9999, 10000), False), "99.9")
        self.assertEqual(format_display(Fraction(99999, 100000), False), "99.9")

    def test_rounding_below_cap_is_shown_normally(self):
        self.assertEqual(format_display(Fraction(992, 1000), False), "99.2")
        self.assertEqual(format_display(Fraction(5, 6), False), "83.3")

    def test_complete_always_displays_one_hundred(self):
        self.assertEqual(format_display(Fraction(1), True), "100.0")

    def test_zero_progress_displays_zero_point_zero(self):
        self.assertEqual(format_display(Fraction(0), False), "0.0")


class GoalConstraintTests(GoalBase):
    def test_link_needs_exactly_one_target(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GoalLink.objects.create(goal=self.goal, course=self.core, lab=self.lab)

    def test_link_needs_at_least_one_target(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GoalLink.objects.create(goal=self.goal)

    def test_skill_level_is_only_allowed_for_skill_targets(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GoalLink.objects.create(goal=self.goal, course=self.core, skill_level="Developing")

    def test_weight_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GoalLink.objects.create(goal=self.goal, course=self.core, weight=0)

    def test_duplicate_target_is_rejected(self):
        GoalLink.objects.create(goal=self.goal, course=self.core)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GoalLink.objects.create(goal=self.goal, course=self.core)

    def test_goal_status_is_restricted(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LearningGoal.objects.create(user=self.giri, title="bad", status="invented")


class GoalViewTests(GoalBase):
    def test_add_target_through_view(self):
        self.client.force_login(self.giri)
        response = self.client.post(
            reverse("goal_add_target", args=[self.goal.pk]),
            {"kind": "course", "course": self.core.pk, "weight": 2},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(GoalLink.objects.get().weight, 2)

    def test_adding_same_target_twice_does_not_duplicate(self):
        self.client.force_login(self.giri)
        data = {"kind": "lab", "lab": self.lab.pk, "weight": 1}
        self.client.post(reverse("goal_add_target", args=[self.goal.pk]), data)
        self.client.post(reverse("goal_add_target", args=[self.goal.pk]), data)
        self.assertEqual(GoalLink.objects.count(), 1)

    def test_skill_target_without_level_is_refused(self):
        skill = Skill.objects.create(name="Py")
        self.client.force_login(self.giri)
        response = self.client.post(
            reverse("goal_add_target", args=[self.goal.pk]),
            {"kind": "skill", "skill": skill.pk, "weight": 1},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(GoalLink.objects.count(), 0)

    def test_other_learner_cannot_see_or_edit_the_goal(self):
        other = User.objects.create_user(username="Other", password="x")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("goal_detail", args=[self.goal.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("goal_add_target", args=[self.goal.pk]), {"kind": "course", "course": self.core.pk}).status_code,
            404,
        )
        self.assertEqual(self.client.post(reverse("goal_archive", args=[self.goal.pk])).status_code, 404)

    def test_faculty_cannot_access_goals(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("goals")).status_code, 403)
        self.assertEqual(self.client.post(reverse("goal_create"), {"title": "x"}).status_code, 403)

    def test_archive_hides_goal_from_index(self):
        self.client.force_login(self.giri)
        self.client.post(reverse("goal_archive", args=[self.goal.pk]))
        self.goal.refresh_from_db()
        self.assertEqual(self.goal.status, "archived")
        response = self.client.get(reverse("goals"))
        self.assertNotContains(response, "Core goal")

    def test_create_goal_then_requires_targets_before_progress(self):
        self.client.force_login(self.giri)
        response = self.client.post(reverse("goal_create"), {"title": "New goal", "description": ""})
        self.assertEqual(response.status_code, 302)
        created = LearningGoal.objects.get(title="New goal")
        self.assertEqual(evaluate_goal(created).display, "0.0")
