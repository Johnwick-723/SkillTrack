from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from courses.models import Assessment, Course
from skills.engine import compute
from skills.models import Skill, SkillLink, SkillSnapshot
from skills.snapshots import record_snapshots

User = get_user_model()


class SnapshotTests(TestCase):
    def setUp(self):
        self.giri = User.objects.create_user(username="Giri", password="x")
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.skill = Skill.objects.create(name="Python")
        for d in ["easy", "medium", "hard"]:
            SkillLink.objects.create(skill=self.skill, course=self.core, difficulty=d)
        self.day = date(2026, 12, 10)

    def _pass(self, difficulty, score, token):
        now = timezone.now()
        Assessment.objects.create(user=self.giri, course=self.core, difficulty=difficulty, question_count=4,
                                  correct_count=4, score_percent=Decimal(str(score)), passed=True,
                                  started_at=now, finished_at=now, attempt_token=token)

    def test_snapshot_matches_the_engine_result(self):
        self._pass("hard", 100, "s-1")
        record_snapshots(self.giri, self.day)
        snap = SkillSnapshot.objects.get(user=self.giri, skill=self.skill, snapshot_date=self.day)
        result = compute(self.giri, self.skill)
        self.assertEqual(snap.level, result.level)
        self.assertEqual(snap.theory_points, Decimal(str(round(float(result.theory_points), 2))))
        self.assertEqual(snap.practical_points, Decimal("0.00"))

    def test_one_snapshot_per_skill_per_date(self):
        record_snapshots(self.giri, self.day)
        self.assertEqual(record_snapshots(self.giri, self.day), 0)
        self.assertEqual(SkillSnapshot.objects.filter(user=self.giri).count(), 1)

    def test_database_rejects_a_duplicate_for_the_same_date(self):
        record_snapshots(self.giri, self.day)
        snap = SkillSnapshot.objects.get()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SkillSnapshot.objects.create(user=self.giri, skill=self.skill, snapshot_date=self.day,
                                             theory_points=0, practical_points=0, theory_ratio=0, level="Beginner")
        self.assertEqual(SkillSnapshot.objects.get().pk, snap.pk)

    def test_existing_snapshot_is_never_overwritten(self):
        record_snapshots(self.giri, self.day)
        snap = SkillSnapshot.objects.get()
        self._pass("hard", 100, "s-2")
        record_snapshots(self.giri, self.day)  # later the same day: no change
        snap.refresh_from_db()
        self.assertEqual(snap.level, "Beginner")
        with self.assertRaises(PermissionError):
            snap.level = "Advanced"
            snap.save()

    def test_snapshots_cannot_be_deleted(self):
        record_snapshots(self.giri, self.day)
        with self.assertRaises(PermissionError):
            SkillSnapshot.objects.get().delete()

    def test_history_accumulates_one_row_per_day(self):
        record_snapshots(self.giri, self.day)
        record_snapshots(self.giri, self.day + timedelta(days=1))
        self.assertEqual(SkillSnapshot.objects.filter(user=self.giri).count(), 2)

    def test_snapshots_are_per_learner(self):
        other = User.objects.create_user(username="Other", password="x")
        record_snapshots(self.giri, self.day)
        self.assertFalse(SkillSnapshot.objects.filter(user=other).exists())
