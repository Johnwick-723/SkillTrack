from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AuditLog, PasswordResetToken
from .passwordreset import InvalidResetCode, get_usable_token, issue_reset_code, redeem_reset_code

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
GENERIC_FAILURE = "This reset code is invalid, expired or already used."


def _hash(code):
    import hashlib
    return hashlib.sha256(code.encode()).hexdigest()


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class IssueResetCodeCommandTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="old-pass-1")

    def _issue(self, username="Giri"):
        out = StringIO()
        call_command("issue_password_reset", username, stdout=out)
        return out.getvalue()

    def test_command_prints_code_once_and_stores_only_hash(self):
        output = self._issue()
        code = output.strip().splitlines()[-1]
        self.assertGreater(len(code), 20)
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertEqual(token.token_hash, _hash(code))
        self.assertNotIn(code, token.token_hash)

    def test_code_expires_after_configured_timeout(self):
        code = issue_reset_code(self.user)
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertAlmostEqual(
            (token.expires_at - timezone.now()).total_seconds(), 30 * 60, delta=10
        )

    def test_new_code_invalidates_earlier_unused_codes(self):
        old = issue_reset_code(self.user)
        new = issue_reset_code(self.user)
        with self.assertRaises(InvalidResetCode):
            get_usable_token(old)
        self.assertEqual(get_usable_token(new).user, self.user)

    def test_unknown_user_is_a_command_error(self):
        with self.assertRaises(CommandError):
            self._issue(username="nobody")

    def test_issuing_is_audited(self):
        self._issue()
        self.assertTrue(AuditLog.objects.filter(action="password_reset_issued", target_id=str(self.user.pk)).exists())


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ForgotPasswordFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="old-pass-1")
        self.url = reverse("password_reset")

    def _submit(self, code="", p1="chosen-new-1", p2="chosen-new-1", ip="10.0.0.1", **extra):
        data = {"reset_code": code, "new_password1": p1, "new_password2": p2}
        data.update(extra)
        return self.client.post(self.url, data, REMOTE_ADDR=ip)

    def test_reset_page_has_no_username_field(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="username"')
        self.assertContains(response, 'name="reset_code"')

    def test_username_alone_cannot_reset_password(self):
        response = self.client.post(
            self.url,
            {"username": "Giri", "new_password1": "chosen-new-1", "new_password2": "chosen-new-1"},
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("old-pass-1"))

    def test_valid_code_lets_user_choose_new_password(self):
        code = issue_reset_code(self.user)
        response = self._submit(code=code)
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("chosen-new-1"))
        self.assertFalse(self.user.check_password("old-pass-1"))
        self.assertTrue(self.client.login(username="Giri", password="chosen-new-1"))

    def test_code_is_single_use(self):
        code = issue_reset_code(self.user)
        self._submit(code=code)
        response = self._submit(code=code, p1="another-2", p2="another-2")
        self.assertContains(response, GENERIC_FAILURE)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("chosen-new-1"))

    def test_expired_code_is_rejected(self):
        code = issue_reset_code(self.user)
        later = timezone.now() + timedelta(minutes=31)
        with patch("django.utils.timezone.now", return_value=later):
            response = self._submit(code=code)
        self.assertContains(response, GENERIC_FAILURE)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("old-pass-1"))

    def test_wrong_code_is_generic_and_audited(self):
        response = self._submit(code="not-a-real-code")
        self.assertContains(response, GENERIC_FAILURE)
        self.assertTrue(AuditLog.objects.filter(action="password_reset_failed", ip_address="10.0.0.1").exists())

    def test_mismatched_passwords_rejected_without_consuming_code(self):
        code = issue_reset_code(self.user)
        response = self._submit(code=code, p1="one-two-3", p2="other-456")
        self.assertContains(response, "do not match")
        self.assertIsNotNone(get_usable_token(code))

    def test_completion_is_audited_and_invalidates_other_codes(self):
        first = issue_reset_code(self.user)
        second = issue_reset_code(self.user)  # supersedes the first
        redeem_reset_code(second, "chosen-new-1")
        self.assertTrue(AuditLog.objects.filter(action="password_reset_completed", actor=self.user).exists())
        with self.assertRaises(InvalidResetCode):
            redeem_reset_code(first, "again-2")

    def test_wrong_code_attempts_are_throttled_per_ip(self):
        for _ in range(10):
            self._submit(code="wrong", ip="10.9.9.9")
        response = self._submit(code="wrong", ip="10.9.9.9")
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Too many incorrect reset codes", status_code=429)

    def test_throttle_does_not_affect_other_ips(self):
        for _ in range(10):
            self._submit(code="wrong", ip="10.9.9.8")
        code = issue_reset_code(self.user)
        response = self._submit(code=code, ip="10.1.1.1")
        self.assertEqual(response.status_code, 302)

    def test_login_page_links_to_forgot_password(self):
        self.assertContains(self.client.get(reverse("login")), 'href="%s"' % self.url)
