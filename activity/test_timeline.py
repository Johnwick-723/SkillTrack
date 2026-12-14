from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from courses.models import Assessment, Course
from labs.models import Lab, LabSubmission

from .models import ActivityEvent
from .timeline import timeline

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=FAST)
class TimelineTests(TestCase):
    def setUp(self):
        self.giri = User.objects.create_user(username="Giri", password="pw-test-1")
        self.other = User.objects.create_user(username="Other", password="pw-test-1")
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.net = Course.objects.create(name="Networks", slug="networks", order=2)
        self.lab = Lab.objects.create(course=self.core, title="Parser", order=1, checklist=["a"])
        now = timezone.now()
        self.assessment = Assessment.objects.create(
            user=self.giri, course=self.core, difficulty="easy", question_count=4, correct_count=3,
            score_percent=Decimal("75.00"), passed=True, started_at=now, finished_at=now, attempt_token="tl-1",
        )
        ActivityEvent.objects.create(user=self.giri, event_type="assessment_completed", source_type="assessment",
                                     source_id=self.assessment.pk, course=self.core, occurred_on=date(2026, 12, 9))
        sub = LabSubmission.objects.create(
            user=self.giri, lab=self.lab, file_storage_key="a" * 32, original_filename="x.py", content_type="t",
            size_bytes=3, checksum_sha256="0" * 64, checklist={"a": True}, implementation_notes="enough notes here",
        )
        ActivityEvent.objects.create(user=self.giri, event_type="lab_submitted", source_type="lab_submission",
                                     source_id=sub.pk, course=self.core, occurred_on=date(2026, 12, 10))
        ActivityEvent.objects.create(user=self.other, event_type="lab_submitted", source_type="lab_submission",
                                     source_id=999, course=self.core, occurred_on=date(2026, 12, 10))

    def test_timeline_contains_only_the_users_events(self):
        rows = timeline(self.giri)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["kind"] in {"assessment_completed", "lab_submitted"} for r in rows))

    def test_rows_describe_their_source(self):
        rows = {r["kind"]: r for r in timeline(self.giri)}
        self.assertIn("75.00%", rows["assessment_completed"]["detail"])
        self.assertEqual(rows["lab_submitted"]["detail"], "Parser")

    def test_filter_by_activity_type(self):
        rows = timeline(self.giri, event_type="assessment_completed")
        self.assertEqual([r["kind"] for r in rows], ["assessment_completed"])

    def test_filter_by_course(self):
        self.assertEqual(timeline(self.giri, course_id=self.net.pk), [])
        self.assertEqual(len(timeline(self.giri, course_id=self.core.pk)), 2)

    def test_learner_activity_page_renders_with_filters(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("activity"), {"type": "lab_submitted"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Parser")
        self.assertNotContains(response, "75.00%")

    def test_activity_page_is_not_available_to_faculty(self):
        george = User.objects.create_user(username="George", password="pw-test-1")
        george.profile.role = Profile.Role.FACULTY
        george.profile.save()
        self.client.force_login(george)
        self.assertEqual(self.client.get(reverse("activity")).status_code, 403)
