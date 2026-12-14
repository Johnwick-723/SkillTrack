from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import AuditLog

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class VoluntaryPasswordChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="current-1")

    def test_seeded_style_account_is_not_forced_to_change_password(self):
        self.client.post(reverse("login"), {"username": "Giri", "password": "current-1"})
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("skills")).status_code, 200)

    def test_change_password_while_signed_in_keeps_session(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("password_change"),
            {"old_password": "current-1", "new_password1": "chosen-2", "new_password2": "chosen-2"},
        )
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="password_changed", actor=self.user).exists())

    def test_wrong_current_password_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("password_change"),
            {"old_password": "not-it", "new_password1": "chosen-2", "new_password2": "chosen-2"},
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("current-1"))

    def test_mismatched_new_passwords_are_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("password_change"),
            {"old_password": "current-1", "new_password1": "chosen-2", "new_password2": "other-3"},
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("current-1"))

    def test_new_password_equal_to_current_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("password_change"),
            {"old_password": "current-1", "new_password1": "current-1", "new_password2": "current-1"},
        )
        self.assertContains(response, "different from your current one")

    def test_password_change_requires_login(self):
        response = self.client.get(reverse("password_change"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
