from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from activity.models import ActivityEvent
from courses.models import Course

from .models import PlannerBlock
from .services import BlockError, complete_block, delete_block, reopen_block, validate_window

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]
KOLKATA = ZoneInfo("Asia/Kolkata")


@override_settings(PASSWORD_HASHERS=FAST)
class PlannerBase(TestCase):
    def setUp(self):
        self.giri = User.objects.create_user(username="Giri", password="x")
        self.george = User.objects.create_user(username="George", password="x")
        self.george.profile.role = Profile.Role.FACULTY
        self.george.profile.save()
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        start = timezone.now() + timedelta(days=1)
        self.block = PlannerBlock.objects.create(
            user=self.giri, title="Study loops", start_at=start, end_at=start + timedelta(hours=1), course=self.core,
        )


class BlockModelTests(PlannerBase):
    def test_end_must_be_after_start(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PlannerBlock.objects.create(user=self.giri, title="bad", start_at=self.block.end_at, end_at=self.block.start_at)

    def test_completed_flag_and_completed_at_must_agree(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PlannerBlock.objects.create(user=self.giri, title="bad", start_at=self.block.start_at,
                                            end_at=self.block.end_at, completed=True, completed_at=None)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PlannerBlock.objects.create(user=self.giri, title="bad2", start_at=self.block.start_at,
                                            end_at=self.block.end_at, completed=False, completed_at=timezone.now())

    def test_course_association_is_optional(self):
        free = PlannerBlock.objects.create(user=self.giri, title="Free", start_at=self.block.start_at,
                                           end_at=self.block.end_at)
        self.assertIsNone(free.course)

    def test_window_longer_than_twelve_hours_is_refused(self):
        start = timezone.now()
        with self.assertRaises(BlockError):
            validate_window(start, start + timedelta(hours=13))


class CompletionRuleTests(PlannerBase):
    def test_meaningful_completion_creates_one_activity_event(self):
        complete_block(self.block, is_meaningful=True)
        self.block.refresh_from_db()
        self.assertTrue(self.block.completed)
        self.assertIsNotNone(self.block.completed_at)
        events = ActivityEvent.objects.filter(event_type="planner_block_completed", source_id=self.block.pk)
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.get().course, self.core)

    def test_non_meaningful_completion_creates_no_event(self):
        complete_block(self.block, is_meaningful=False)
        self.assertTrue(self.block.completed)
        self.assertFalse(ActivityEvent.objects.filter(event_type="planner_block_completed").exists())

    def test_reopen_and_recomplete_reuses_the_same_event(self):
        complete_block(self.block, is_meaningful=True)
        reopen_block(self.block)
        complete_block(self.block, is_meaningful=True)
        self.assertEqual(ActivityEvent.objects.filter(event_type="planner_block_completed").count(), 1)

    def test_later_meaningful_completion_after_non_meaningful_creates_event(self):
        complete_block(self.block, is_meaningful=False)
        reopen_block(self.block)
        complete_block(self.block, is_meaningful=True)
        self.assertEqual(ActivityEvent.objects.filter(event_type="planner_block_completed").count(), 1)

    def test_cannot_complete_twice(self):
        complete_block(self.block, is_meaningful=True)
        with self.assertRaises(BlockError):
            complete_block(self.block, is_meaningful=True)

    def test_cannot_reopen_an_open_block(self):
        with self.assertRaises(BlockError):
            reopen_block(self.block)

    def test_completed_block_cannot_be_deleted(self):
        complete_block(self.block, is_meaningful=True)
        with self.assertRaises(PermissionDenied):
            delete_block(self.block)
        self.assertTrue(PlannerBlock.objects.filter(pk=self.block.pk).exists())

    def test_open_block_can_be_deleted(self):
        delete_block(self.block)
        self.assertFalse(PlannerBlock.objects.filter(pk=self.block.pk).exists())


class PlannerViewTests(PlannerBase):
    def test_create_block_interprets_times_in_users_timezone(self):
        self.client.force_login(self.giri)
        day = (timezone.now().astimezone(KOLKATA) + timedelta(days=2)).date()
        response = self.client.post(reverse("block_create"), {
            "title": "Morning session", "course": self.core.pk, "day": day.isoformat(),
            "start": "09:00", "end": "10:30",
        })
        self.assertEqual(response.status_code, 302)
        block = PlannerBlock.objects.get(title="Morning session")
        self.assertEqual(block.start_at.astimezone(KOLKATA).hour, 9)
        self.assertEqual(block.start_at.astimezone(KOLKATA).date(), day)
        self.assertEqual(block.start_at.utcoffset(), timedelta(hours=0))  # stored in UTC

    def test_end_before_start_is_refused(self):
        self.client.force_login(self.giri)
        day = (timezone.now() + timedelta(days=2)).astimezone(KOLKATA).date()
        response = self.client.post(reverse("block_create"), {
            "title": "Backwards", "day": day.isoformat(), "start": "10:00", "end": "09:00",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PlannerBlock.objects.filter(title="Backwards").exists())

    def test_week_view_shows_blocks_for_that_week_only(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("planner"), {"week": self.block.start_at.astimezone(KOLKATA).date().isoformat()})
        self.assertContains(response, "Study loops")
        far = self.client.get(reverse("planner"), {"week": "2020-01-06"})
        self.assertNotContains(far, "Study loops")

    def test_complete_through_view_records_meaningful_flag(self):
        self.client.force_login(self.giri)
        self.client.post(reverse("block_complete", args=[self.block.pk]), {"is_meaningful": "on", "week": ""})
        self.block.refresh_from_db()
        self.assertTrue(self.block.is_meaningful)
        self.assertEqual(ActivityEvent.objects.filter(event_type="planner_block_completed").count(), 1)

    def test_other_learner_cannot_act_on_block(self):
        other = User.objects.create_user(username="Other", password="x")
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("block_complete", args=[self.block.pk]), {}).status_code, 404)
        self.assertEqual(self.client.post(reverse("block_delete", args=[self.block.pk]), {}).status_code, 404)

    def test_faculty_cannot_use_planner(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("planner")).status_code, 403)

    def test_timezone_change_does_not_rewrite_recorded_event_date(self):
        complete_block(self.block, is_meaningful=True)
        event = ActivityEvent.objects.get(event_type="planner_block_completed")
        original = event.occurred_on
        self.giri.profile.timezone = "America/New_York"
        self.giri.profile.save()
        event.refresh_from_db()
        self.assertEqual(event.occurred_on, original)
