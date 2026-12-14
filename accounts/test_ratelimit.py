from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from .models import AccountLockout, LoginAttempt
from .ratelimit import get_client_ip, is_login_blocked, record_login_failure, record_login_success

User = get_user_model()


class ClientIpTests(TestCase):
    def test_forwarded_header_ignored_when_proxy_not_trusted(self):
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="6.6.6.6", REMOTE_ADDR="10.1.1.1")
        with override_settings(TRUST_X_FORWARDED_FOR=False):
            self.assertEqual(get_client_ip(request), "10.1.1.1")

    def test_rightmost_forwarded_entry_used_when_proxy_trusted(self):
        request = RequestFactory().get(
            "/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7", REMOTE_ADDR="10.1.1.1"
        )
        with override_settings(TRUST_X_FORWARDED_FOR=True):
            self.assertEqual(get_client_ip(request), "203.0.113.7")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RateLimitRulesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="giri", password="pw-giri-1")

    def test_failures_outside_window_do_not_count_for_unknown_username(self):
        for _ in range(5):
            record_login_failure("nobody", "10.0.0.1")
        self.assertTrue(is_login_blocked("nobody", "10.0.0.1"))
        later = timezone.now() + timedelta(minutes=16)
        with patch("accounts.ratelimit.current_time", return_value=later):
            self.assertFalse(is_login_blocked("nobody", "10.0.0.2"))

    def test_first_failure_creates_lockout_row(self):
        self.assertFalse(AccountLockout.objects.filter(user=self.user).exists())
        record_login_failure("giri", "10.0.0.1")
        lockout = AccountLockout.objects.get(user=self.user)
        self.assertEqual(lockout.failed_count, 1)
        self.assertIsNone(lockout.locked_until)

    def test_lock_period_set_when_threshold_reached(self):
        before = timezone.now()
        for _ in range(5):
            record_login_failure("giri", "10.0.0.1")
        lockout = AccountLockout.objects.get(user=self.user)
        self.assertIsNotNone(lockout.locked_until)
        self.assertGreaterEqual(lockout.locked_until, before + timedelta(minutes=14))

    def test_one_lockout_row_per_user_is_enforced_by_database(self):
        AccountLockout.objects.create(user=self.user)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AccountLockout.objects.create(user=self.user)

    def test_success_clears_counters_and_lock(self):
        for _ in range(5):
            record_login_failure("giri", "10.0.0.1")
        record_login_success(self.user, "10.0.0.1")
        lockout = AccountLockout.objects.get(user=self.user)
        self.assertEqual(lockout.failed_count, 0)
        self.assertIsNone(lockout.locked_until)
        self.assertIsNone(lockout.window_started_at)

    def test_successful_attempts_are_not_counted_as_failures(self):
        record_login_success(self.user, "10.0.0.1")
        self.assertEqual(LoginAttempt.objects.filter(succeeded=False).count(), 0)
