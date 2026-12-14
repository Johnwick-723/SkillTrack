from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import LoginEvent, Profile
from activity.models import ActivityEvent
from courses.models import Assessment, Course
from labs.models import Lab, LabSubmission
from labs.storage import path_for_key
from skills.models import Skill, SkillLink

from .models import MonitoringAssignment, Notification, Reminder
from .services import send_reminder

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(name, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=name, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST, LAB_STORAGE_ROOT="/tmp/skilltrack-test-monitoring")
class FacultyReadOnlyTests(TestCase):
    def setUp(self):
        self.george = _user("George", Profile.Role.FACULTY)
        self.giri = _user("Giri")
        self.other = _user("Other")
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.lab = Lab.objects.create(course=self.core, title="Parser", order=1, checklist=["a"])
        self.submission = self._submission(self.giri, "giri-file.txt", b"giri content")
        self.other_submission = self._submission(self.other, "other-file.txt", b"other content")
        now = timezone.now()
        Assessment.objects.create(user=self.giri, course=self.core, difficulty="easy", question_count=4,
                                  correct_count=3, score_percent=Decimal("75.00"), passed=True,
                                  started_at=now, finished_at=now, attempt_token="perm-1")

    def _submission(self, user, name, data):
        import os
        from django.core.files.uploadedfile import SimpleUploadedFile
        from labs.services import submit_lab
        os.makedirs("/tmp/skilltrack-test-monitoring", exist_ok=True)
        return submit_lab(user=user, lab=self.lab, upload=SimpleUploadedFile(name, data),
                          checklist_ticks={"0": True}, implementation_notes="Notes that are long enough.")

    def test_faculty_can_view_an_assigned_learner(self):
        self.client.force_login(self.george)
        response = self.client.get(reverse("learner_detail", args=[self.giri.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "75.00%")

    def test_faculty_cannot_view_an_unassigned_learner(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("learner_detail", args=[self.other.pk])).status_code, 404)

    def test_learner_detail_shows_only_that_learners_records(self):
        self.client.force_login(self.george)
        response = self.client.get(reverse("learner_detail", args=[self.giri.pk]))
        self.assertNotContains(response, "other-file.txt")

    def test_faculty_viewing_a_learner_is_audited(self):
        from accounts.models import User as _U  # noqa: F401
        from accounts.models import AuditLog
        self.client.force_login(self.george)
        self.client.get(reverse("learner_detail", args=[self.giri.pk]))
        self.assertTrue(AuditLog.objects.filter(action="faculty_viewed_learner", actor=self.george).exists())

    def test_faculty_get_is_allowed_but_every_other_method_is_forbidden(self):
        self.client.force_login(self.george)
        url = reverse("learner_detail", args=[self.giri.pk])
        self.assertEqual(self.client.post(url, {"x": "1"}).status_code, 403)
        self.assertEqual(self.client.put(url).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)

    def test_faculty_cannot_write_learner_records_through_learner_endpoints(self):
        self.client.force_login(self.george)
        for name, args, data in [
            ("goal_create", [], {"title": "x"}),
            ("lab_submit", [self.lab.pk], {}),
            ("block_create", [], {"title": "x", "day": "2026-12-12", "start": "09:00", "end": "10:00"}),
            ("topic_status", [1], {"status": "completed"}),
            ("take_assessment", ["core-python", "easy"], {}),
        ]:
            with self.subTest(endpoint=name):
                self.assertEqual(self.client.post(reverse(name, args=args), data).status_code, 403)
        self.assertEqual(Assessment.objects.filter(user=self.giri).count(), 1)
        self.assertEqual(LabSubmission.objects.filter(user=self.giri).count(), 1)

    def test_faculty_can_download_an_assigned_learners_file_read_only(self):
        self.client.force_login(self.george)
        response = self.client.get(reverse("learner_lab_download", args=[self.giri.pk, self.submission.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"giri content")

    def test_faculty_cannot_download_an_unassigned_learners_file(self):
        self.client.force_login(self.george)
        self.assertEqual(
            self.client.get(reverse("learner_lab_download", args=[self.other.pk, self.other_submission.pk])).status_code,
            404,
        )

    def test_faculty_cannot_download_a_file_through_the_wrong_learner_url(self):
        self.client.force_login(self.george)
        self.assertEqual(
            self.client.get(reverse("learner_lab_download", args=[self.giri.pk, self.other_submission.pk])).status_code,
            404,
        )

    def test_squaddie_cannot_open_monitoring_pages(self):
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("monitor")).status_code, 403)
        self.assertEqual(self.client.get(reverse("learner_detail", args=[self.giri.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("learner_lab_download", args=[self.giri.pk, self.submission.pk])).status_code, 403)

    def test_anonymous_users_are_sent_to_login(self):
        for url in [reverse("monitor"), reverse("learner_detail", args=[self.giri.pk]), reverse("notifications")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_faculty_monitor_home_lists_only_assigned_learners(self):
        self.client.force_login(self.george)
        response = self.client.get(reverse("monitor"))
        self.assertContains(response, "Giri")
        self.assertNotContains(response, "Other")

    def test_learner_can_still_download_their_own_file(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("lab_download", args=[self.submission.pk]))
        self.assertEqual(response.status_code, 200)

    def test_faculty_cannot_download_through_the_learner_route(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("lab_download", args=[self.submission.pk])).status_code, 403)


class InactivityTests(TestCase):
    def setUp(self):
        self.giri = _user("Giri")
        self.george = _user("George", Profile.Role.FACULTY)
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)

    def _login_at(self, when):
        event = LoginEvent.objects.create(user=self.giri, ip_address="10.0.0.1")
        LoginEvent.objects.filter(pk=event.pk).update(created_at=when)

    def test_never_logged_in_is_inactive(self):
        from monitoring.services import inactivity
        self.assertTrue(inactivity(self.giri)["inactive"])

    def test_more_than_three_days_is_inactive(self):
        from monitoring.services import inactivity
        self._login_at(timezone.now() - timedelta(days=4))
        self.assertTrue(inactivity(self.giri)["inactive"])

    def test_within_three_days_is_active(self):
        from monitoring.services import inactivity
        self._login_at(timezone.now() - timedelta(days=2))
        self.assertFalse(inactivity(self.giri)["inactive"])

    def test_failed_logins_do_not_count_as_activity(self):
        from accounts.models import LoginAttempt
        from monitoring.services import inactivity
        LoginAttempt.objects.create(username="Giri", ip_address="10.0.0.1", succeeded=False)
        self.assertTrue(inactivity(self.giri)["inactive"])

    def test_faculty_sees_inactive_status_on_overview(self):
        self._login_at(timezone.now() - timedelta(days=5))
        self.client.force_login(self.george)
        self.assertContains(self.client.get(reverse("monitor")), "Inactive")
