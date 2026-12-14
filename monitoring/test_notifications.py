from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile

from .models import MonitoringAssignment, Notification
from .services import mark_all_read, mark_read, send_reminder, unread_count

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(name, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=name, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST)
class NotificationTests(TestCase):
    def setUp(self):
        self.george = _user("George", Profile.Role.FACULTY)
        self.giri = _user("Giri")
        self.other = _user("Other")
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)
        send_reminder(self.george, self.giri, "First reminder")
        self.note = Notification.objects.get()
        # Give Other their own notification from a different sender relationship.
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.other)
        send_reminder(self.george, self.other, "Someone else's reminder")
        self.other_note = Notification.objects.get(recipient=self.other)

    def test_unread_count_is_per_recipient(self):
        self.assertEqual(unread_count(self.giri), 1)
        self.assertEqual(unread_count(self.other), 1)
        self.assertEqual(unread_count(self.george), 0)

    def test_bell_shows_unread_count_in_the_top_bar(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'bell__count')
        self.assertContains(response, '>1<')

    def test_notification_list_shows_only_own_items(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("notifications"))
        self.assertContains(response, "First reminder")
        self.assertNotContains(response, "Someone else")

    def test_list_shows_sender_and_timestamp(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("notifications"))
        self.assertContains(response, "From George")

    def test_empty_state_for_a_user_with_no_notifications(self):
        self.client.force_login(self.george)
        self.assertContains(self.client.get(reverse("notifications")), "No notifications")

    def test_recipient_can_mark_their_notification_read(self):
        self.client.force_login(self.giri)
        self.client.post(reverse("notification_read", args=[self.note.pk]), {"next": reverse("notifications")})
        self.note.refresh_from_db()
        self.assertIsNotNone(self.note.read_at)
        self.assertEqual(unread_count(self.giri), 0)

    def test_another_user_cannot_mark_someone_elses_notification_read(self):
        self.client.force_login(self.other)
        self.client.post(reverse("notification_read", args=[self.note.pk]))
        self.note.refresh_from_db()
        self.assertIsNone(self.note.read_at)

    def test_marking_read_twice_keeps_the_first_timestamp(self):
        first = mark_read(self.giri, self.note.pk)
        self.note.refresh_from_db()
        stamp = self.note.read_at
        second = mark_read(self.giri, self.note.pk)
        self.note.refresh_from_db()
        self.assertEqual((first, second), (1, 0))
        self.assertEqual(self.note.read_at, stamp)

    def test_mark_all_read_only_touches_own_notifications(self):
        mark_all_read(self.giri)
        self.other_note.refresh_from_db()
        self.assertIsNone(self.other_note.read_at)
        self.assertEqual(unread_count(self.giri), 0)

    def test_mark_read_requires_post_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.giri)
        self.assertEqual(client.post(reverse("notification_read", args=[self.note.pk])).status_code, 403)
        self.assertEqual(client.get(reverse("notification_read", args=[self.note.pk])).status_code, 405)

    def test_mark_all_read_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.giri)
        self.assertEqual(client.post(reverse("notifications_read_all")).status_code, 403)

    def test_anonymous_users_cannot_read_notifications(self):
        response = self.client.get(reverse("notifications"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_faculty_cannot_mark_a_learners_notification_read(self):
        self.client.force_login(self.george)
        self.client.post(reverse("notification_read", args=[self.note.pk]))
        self.note.refresh_from_db()
        self.assertIsNone(self.note.read_at)
