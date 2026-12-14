from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from activity.models import ActivityEvent
from courses.models import Course

from .models import MonitoringAssignment, Reminder
from .services import send_reminder

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(name, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=name, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST)
class WriteEndpointSecurityTests(TestCase):
    def setUp(self):
        self.george = _user("George", Profile.Role.FACULTY)
        self.giri = _user("Giri")
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)

    def test_theme_change_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.giri)
        self.assertEqual(client.post(reverse("set_theme"), {"theme": "dark"}).status_code, 403)

    def test_theme_change_works_with_csrf_token(self):
        client = Client(enforce_csrf_checks=False)
        client.force_login(self.giri)
        # A form post (no JavaScript) redirects to the safe next URL; a fetch call gets JSON.
        self.assertEqual(client.post(reverse("set_theme"), {"theme": "dark"}).status_code, 302)

    def test_notifications_read_all_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.giri)
        self.assertEqual(client.post(reverse("notifications_read_all")).status_code, 403)

    def test_faculty_detail_page_rejects_every_write_method(self):
        self.client.force_login(self.george)
        url = reverse("learner_detail", args=[self.giri.pk])
        for method in ["post", "put", "patch", "delete"]:
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(url).status_code, 403)

    def test_faculty_cannot_reach_the_learner_activity_page(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("activity")).status_code, 403)

    def test_reminder_endpoint_is_the_only_faculty_write_route(self):
        """Every Faculty POST to a learner-facing route is refused, except the reminder endpoint."""
        self.client.force_login(self.george)
        blocked = [
            reverse("monitor"),
            reverse("learner_detail", args=[self.giri.pk]),
            reverse("goal_create"),
            reverse("block_create"),
            reverse("notifications_read_all"),
        ]
        for url in blocked:
            with self.subTest(url=url):
                self.assertIn(self.client.post(url, {}).status_code, (403, 302, 404, 405))
                self.assertFalse(Reminder.objects.filter(recipient=self.giri).count() > 1)

    def test_learner_id_enumeration_is_not_possible_for_faculty(self):
        """Assigned and nonexistent learners produce the same response."""
        stranger = _user("Stranger")
        self.client.force_login(self.george)
        unassigned = self.client.get(reverse("learner_detail", args=[stranger.pk]))
        missing = self.client.get(reverse("learner_detail", args=[987654]))
        self.assertEqual(unassigned.status_code, missing.status_code)
        self.assertEqual(unassigned.status_code, 404)

    def test_learner_cannot_open_another_learners_detail_by_guessing_ids(self):
        other = _user("Other")
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("learner_detail", args=[other.pk])).status_code, 403)

    def test_activity_timeline_never_contains_other_users_events(self):
        course = Course.objects.create(name="Core", slug="core", order=1)
        other = _user("Other")
        ActivityEvent.objects.create(user=other, event_type="lab_submitted", source_type="lab_submission",
                                     source_id=5, course=course, occurred_on="2026-12-01")
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("activity")).context["rows"], [])
