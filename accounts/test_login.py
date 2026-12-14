from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AccountLockout, AuditLog, LoginAttempt, LoginEvent

User = get_user_model()

# MD5 keeps repeated test logins fast. Production uses the default PBKDF2 hasher.
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOCKED_TEXT = "Too many failed sign-in attempts"
GENERIC_FAILURE = "Please enter a correct username and password"


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class LoginPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="giri", password="pw-giri-1")

    def test_login_page_has_password_visibility_toggle(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-password-toggle="id_password"')
        self.assertContains(response, 'type="password"')
        self.assertContains(response, "js/login.js")
        self.assertContains(response, 'aria-label="Show password"')

    def test_successful_login_redirects_to_dashboard_and_records_event(self):
        response = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}
        )
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertTrue(LoginEvent.objects.filter(user=self.user).exists())
        self.assertTrue(LoginAttempt.objects.filter(username="giri", succeeded=True).exists())
        self.assertTrue(
            AuditLog.objects.filter(action="login_succeeded", actor=self.user).exists()
        )

    def test_wrong_password_shows_generic_message_and_records_failure(self):
        response = self.client.post(
            reverse("login"), {"username": "giri", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, GENERIC_FAILURE)
        self.assertFalse(LoginEvent.objects.filter(user=self.user).exists())
        self.assertEqual(
            LoginAttempt.objects.filter(username="giri", succeeded=False).count(), 1
        )
        self.assertTrue(AuditLog.objects.filter(action="login_failed").exists())

    def test_unknown_username_shows_same_generic_message(self):
        response = self.client.post(
            reverse("login"), {"username": "nobody", "password": "x"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, GENERIC_FAILURE)


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class AccountLockoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="giri", password="pw-giri-1")

    def _fail(self, username="giri", times=1, ip="10.0.0.1"):
        responses = []
        for _ in range(times):
            responses.append(
                self.client.post(
                    reverse("login"),
                    {"username": username, "password": "wrong"},
                    REMOTE_ADDR=ip,
                )
            )
        return responses

    def test_account_locks_after_five_failures_even_with_correct_password(self):
        responses = self._fail(times=5)
        self.assertEqual(responses[-1].status_code, 429)
        self.assertContains(responses[-1], LOCKED_TEXT, status_code=429)

        response = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.1"
        )
        self.assertContains(response, LOCKED_TEXT, status_code=429)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_lock_expires_after_lock_period(self):
        self._fail(times=5)
        later = timezone.now() + timedelta(minutes=16)
        with patch("accounts.ratelimit.current_time", return_value=later):
            response = self.client.post(
                reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.1"
            )
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_successful_login_resets_failure_counter(self):
        self._fail(times=4)
        response = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.1"
        )
        self.assertEqual(response.status_code, 302)
        self.client.logout()

        self._fail(times=4)
        response = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.1"
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AccountLockout.objects.get(user=self.user).failed_count, 0)

    def test_unknown_username_gets_same_lockout_as_known_account(self):
        unknown = self._fail(username="nobody", times=5, ip="10.0.0.2")[-1]
        known = self._fail(username="giri", times=5, ip="10.0.0.3")[-1]
        self.assertEqual(unknown.status_code, 429)
        self.assertEqual(known.status_code, 429)
        self.assertContains(unknown, LOCKED_TEXT, status_code=429)
        self.assertContains(known, LOCKED_TEXT, status_code=429)

    def test_ip_lockout_blocks_valid_credentials_from_same_ip_only(self):
        for index in range(20):
            self._fail(username=f"nobody{index}", times=1, ip="10.0.0.5")

        blocked = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.5"
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertContains(blocked, LOCKED_TEXT, status_code=429)

        other_ip = self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.9"
        )
        self.assertEqual(other_ip.status_code, 302)

    def test_blocked_attempts_are_logged_as_blocked(self):
        self._fail(times=5)
        self.client.post(
            reverse("login"), {"username": "giri", "password": "pw-giri-1"}, REMOTE_ADDR="10.0.0.1"
        )
        self.assertTrue(AuditLog.objects.filter(action="login_blocked").exists())
