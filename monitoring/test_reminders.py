from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from . import services
from .models import MonitoringAssignment, Notification, Reminder, ReminderCooldown
from .services import CooldownActive, MonitoringError, NotAuthorised, next_reminder_time, send_reminder

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(name, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=name, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST)
class ReminderServiceTests(TestCase):
    def setUp(self):
        self.george = _user("George", Profile.Role.FACULTY)
        self.giri = _user("Giri")
        self.stranger = _user("Other", Profile.Role.FACULTY)
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)

    def test_assigned_faculty_sends_reminder_and_notification_together(self):
        reminder = send_reminder(self.george, self.giri, "Please pick up the Django lab this week.")
        self.assertEqual(Reminder.objects.count(), 1)
        notification = Notification.objects.get()
        self.assertEqual(notification.reminder, reminder)
        self.assertEqual(notification.recipient, self.giri)
        self.assertEqual(notification.sender, self.george)
        self.assertIsNone(notification.read_at)

    def test_first_send_creates_the_cooldown_row(self):
        self.assertFalse(ReminderCooldown.objects.filter(recipient=self.giri).exists())
        send_reminder(self.george, self.giri, "Hello")
        row = ReminderCooldown.objects.get(recipient=self.giri)
        self.assertIsNotNone(row.last_sent_at)

    def test_second_reminder_within_24_hours_is_refused(self):
        send_reminder(self.george, self.giri, "First")
        with self.assertRaises(CooldownActive):
            send_reminder(self.george, self.giri, "Second")
        self.assertEqual(Reminder.objects.count(), 1)
        self.assertEqual(Notification.objects.count(), 1)

    def test_reminder_is_allowed_again_after_24_hours(self):
        send_reminder(self.george, self.giri, "First")
        row = ReminderCooldown.objects.get(recipient=self.giri)
        row.last_sent_at = row.last_sent_at - timedelta(hours=25)
        row.save()
        send_reminder(self.george, self.giri, "Second")
        self.assertEqual(Reminder.objects.count(), 2)

    def test_cooldown_is_exactly_24_hours_not_a_calendar_day(self):
        send_reminder(self.george, self.giri, "First")
        row = ReminderCooldown.objects.get(recipient=self.giri)
        row.last_sent_at = row.last_sent_at - timedelta(hours=23, minutes=59)
        row.save()
        with self.assertRaises(CooldownActive):
            send_reminder(self.george, self.giri, "Too soon")

    def test_unassigned_faculty_cannot_send(self):
        with self.assertRaises(NotAuthorised):
            send_reminder(self.stranger, self.giri, "Hi")
        self.assertEqual(Reminder.objects.count(), 0)

    def test_learner_cannot_send_reminders(self):
        other = _user("Learner2")
        MonitoringAssignment.objects.create(faculty=other, learner=self.giri)
        with self.assertRaises(NotAuthorised):
            send_reminder(self.giri, other, "Hi")

    def test_empty_and_overlong_messages_are_refused(self):
        with self.assertRaises(MonitoringError):
            send_reminder(self.george, self.giri, "   ")
        with self.assertRaises(MonitoringError):
            send_reminder(self.george, self.giri, "x" * 501)
        self.assertEqual(Reminder.objects.count(), 0)

    def test_failure_after_reminder_rolls_back_everything(self):
        with mock.patch("monitoring.services.Notification.objects.create", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                send_reminder(self.george, self.giri, "Atomic?")
        self.assertEqual(Reminder.objects.count(), 0)
        self.assertEqual(Notification.objects.count(), 0)
        row = ReminderCooldown.objects.filter(recipient=self.giri).first()
        self.assertTrue(row is None or row.last_sent_at is None)

    def test_claim_step_is_idempotent_on_the_unique_recipient(self):
        ReminderCooldown.objects.bulk_create([ReminderCooldown(recipient=self.giri)], ignore_conflicts=True)
        ReminderCooldown.objects.bulk_create([ReminderCooldown(recipient=self.giri)], ignore_conflicts=True)
        self.assertEqual(ReminderCooldown.objects.filter(recipient=self.giri).count(), 1)

    def test_database_rejects_two_cooldown_rows_for_one_recipient(self):
        ReminderCooldown.objects.create(recipient=self.giri)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ReminderCooldown.objects.create(recipient=self.giri)

    def test_cooldown_uses_the_database_clock(self):
        before = timezone.now()
        send_reminder(self.george, self.giri, "Clock check")
        stored = ReminderCooldown.objects.get(recipient=self.giri).last_sent_at
        self.assertLess(abs((stored - before).total_seconds()), 60)
        self.assertIsNotNone(next_reminder_time(self.giri))

    def test_reminder_history_is_immutable(self):
        reminder = send_reminder(self.george, self.giri, "Keep me")
        reminder.message = "Changed"
        with self.assertRaises(PermissionDenied):
            reminder.save()
        with self.assertRaises(PermissionDenied):
            reminder.delete()
        self.assertEqual(Reminder.objects.get().message, "Keep me")

    def test_notifications_cannot_be_edited_or_deleted(self):
        send_reminder(self.george, self.giri, "Locked")
        note = Notification.objects.get()
        note.message = "tampered"
        with self.assertRaises(PermissionDenied):
            note.save()
        with self.assertRaises(PermissionDenied):
            note.delete()


@override_settings(PASSWORD_HASHERS=FAST)
class ReminderEndpointTests(TestCase):
    def setUp(self):
        self.george = _user("George", Profile.Role.FACULTY)
        self.giri = _user("Giri")
        self.other_learner = _user("Other")
        self.stranger = _user("Stranger", Profile.Role.FACULTY)
        MonitoringAssignment.objects.create(faculty=self.george, learner=self.giri)
        self.url = reverse("send_reminder", args=[self.giri.pk])

    def test_assigned_faculty_can_post_a_reminder(self):
        self.client.force_login(self.george)
        response = self.client.post(self.url, {"message": "Check in with me"})
        self.assertRedirects(response, reverse("learner_detail", args=[self.giri.pk]), fetch_redirect_response=False)
        self.assertEqual(Reminder.objects.count(), 1)

    def test_unassigned_faculty_gets_404_not_a_hint(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.url, {"message": "Hi"}).status_code, 404)
        self.assertEqual(Reminder.objects.count(), 0)

    def test_nonexistent_learner_gets_the_same_404(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.post(reverse("send_reminder", args=[999999]), {"message": "x"}).status_code, 404)

    def test_squaddie_cannot_send_reminders(self):
        self.client.force_login(self.giri)
        self.assertEqual(self.client.post(self.url, {"message": "Self-reminder"}).status_code, 403)
        self.assertEqual(Reminder.objects.count(), 0)

    def test_anonymous_request_is_redirected_to_login(self):
        response = self.client.post(self.url, {"message": "x"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_reminder_endpoint_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.george)
        self.assertEqual(client.post(self.url, {"message": "No token"}).status_code, 403)
        self.assertEqual(Reminder.objects.count(), 0)

    def test_second_post_inside_cooldown_shows_error_message(self):
        self.client.force_login(self.george)
        self.client.post(self.url, {"message": "First"})
        response = self.client.post(self.url, {"message": "Second"}, follow=True)
        self.assertContains(response, "sent recently")
        self.assertEqual(Reminder.objects.count(), 1)
