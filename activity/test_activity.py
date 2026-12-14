from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from courses.models import Assessment, Course
from courses.services import grade_submission

from .models import ActivityEvent
from .services import local_date, record_event

User = get_user_model()


class ActivityEventTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="x")
        self.course = Course.objects.create(name="Core Python", slug="core-python", order=1)

    def test_one_event_per_source(self):
        record_event(self.user, ActivityEvent.Type.LAB, "lab_submission", 7)
        record_event(self.user, ActivityEvent.Type.LAB, "lab_submission", 7)
        self.assertEqual(ActivityEvent.objects.count(), 1)

    def test_database_rejects_duplicate_source(self):
        record_event(self.user, ActivityEvent.Type.LAB, "lab_submission", 9)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ActivityEvent.objects.create(user=self.user, event_type="lab_submitted", source_type="lab_submission",
                                             source_id=9, occurred_on=timezone.now().date())

    def test_events_are_immutable_once_recorded(self):
        event, _ = record_event(self.user, ActivityEvent.Type.LAB, "lab_submission", 11)
        event.occurred_on = event.occurred_on - timedelta(days=30)
        with self.assertRaises(PermissionError):
            event.save()

    def test_occurred_on_uses_users_timezone(self):
        self.user.profile.timezone = "Pacific/Kiritimati"  # UTC+14
        self.user.profile.save()
        late_utc = datetime(2026, 12, 10, 12, 0, tzinfo=dt_timezone.utc)
        self.assertEqual(local_date(self.user, late_utc).isoformat(), "2026-12-11")

    def test_completed_assessment_creates_event_even_when_failed(self):
        from courses.content.bank import QUESTIONS  # noqa: F401  (ensures module loads)
        from courses.models import Choice, Question
        q1 = Question.objects.create(course=self.course, difficulty="easy", text="Q1")
        wrong = Choice.objects.create(question=q1, text="wrong", is_correct=False)
        Choice.objects.create(question=q1, text="right", is_correct=True)
        grade_submission(user=self.user, course=self.course, difficulty="easy", answers={q1.id: wrong.id},
                         started_at=timezone.now(), attempt_token="fail-1")
        event = ActivityEvent.objects.get(event_type="assessment_completed")
        self.assertEqual(event.course, self.course)
        self.assertFalse(Assessment.objects.get().passed)
