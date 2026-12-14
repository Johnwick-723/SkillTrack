from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .models import Profile, TimezoneChange, validate_timezone_name
from .permissions import role_required

User = get_user_model()


class CustomUserAndProfileTests(TestCase):
    def test_custom_user_model_is_configured(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.User")
        self.assertIs(get_user_model(), User)

    def test_profile_created_automatically_with_defaults(self):
        user = User.objects.create_user(username="giri", password="a")
        profile = Profile.objects.get(user=user)
        self.assertEqual(profile.role, Profile.Role.SQUADDIE)
        self.assertEqual(profile.timezone, "Asia/Kolkata")
        self.assertFalse(profile.is_faculty)

    def test_superuser_also_gets_profile(self):
        admin_user = User.objects.create_superuser(username="root", password="a", email="")
        self.assertTrue(Profile.objects.filter(user=admin_user).exists())

    def test_faculty_role_is_recognised(self):
        user = User.objects.create_user(username="george", password="a")
        profile = user.profile
        profile.role = Profile.Role.FACULTY
        profile.save()
        profile.refresh_from_db()
        self.assertTrue(profile.is_faculty)

    def test_invalid_timezone_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_timezone_name("Mars/Olympus")

    def test_valid_timezone_is_accepted(self):
        validate_timezone_name("Europe/London")  # must not raise


class PasswordPolicyTests(TestCase):
    def test_complexity_validators_are_removed(self):
        self.assertEqual(settings.AUTH_PASSWORD_VALIDATORS, [])

    def test_simple_password_is_accepted_and_hashed(self):
        user = User(username="george")
        user.set_password("a")
        self.assertTrue(user.check_password("a"))
        self.assertNotEqual(user.password, "a")
        self.assertTrue(user.password.startswith("pbkdf2_"))


class ProfileViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="giri", password="a")

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_timezone_change_is_recorded_once(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("profile"),
            {"display_name": "Giri", "timezone": "Europe/London"},
        )
        self.assertEqual(response.status_code, 302)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.timezone, "Europe/London")
        changes = TimezoneChange.objects.filter(user=self.user)
        self.assertEqual(changes.count(), 1)
        self.assertEqual(changes[0].old_timezone, "Asia/Kolkata")
        self.assertEqual(changes[0].new_timezone, "Europe/London")

    def test_unchanged_timezone_is_not_logged(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("profile"),
            {"display_name": "Giri", "timezone": "Asia/Kolkata"},
        )
        self.assertFalse(TimezoneChange.objects.filter(user=self.user).exists())

    def test_role_cannot_be_changed_from_profile_form(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("profile"),
            {"display_name": "", "timezone": "Asia/Kolkata", "role": "faculty"},
        )
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.role, Profile.Role.SQUADDIE)

    def test_invalid_timezone_is_rejected_by_form(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("profile"),
            {"display_name": "", "timezone": "Mars/Olympus"},
        )
        self.assertEqual(response.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.timezone, "Asia/Kolkata")
        self.assertFalse(TimezoneChange.objects.filter(user=self.user).exists())


class RoleRequiredDecoratorTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.view = role_required(Profile.Role.FACULTY)(
            lambda request: HttpResponse("ok")
        )

    def _request_as(self, user):
        request = self.factory.get("/monitor/")
        request.user = user
        return request

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.view(self._request_as(AnonymousUser()))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_squaddie_is_denied(self):
        user = User.objects.create_user(username="giri", password="a")
        with self.assertRaises(PermissionDenied):
            self.view(self._request_as(user))

    def test_faculty_is_allowed(self):
        user = User.objects.create_user(username="george", password="a")
        user.profile.role = Profile.Role.FACULTY
        user.profile.save()
        response = self.view(self._request_as(user))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
