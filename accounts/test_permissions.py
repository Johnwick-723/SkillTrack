from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .models import Profile
from .permissions import faculty_read_only, role_required

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(username, role):
    user = User.objects.create_user(username=username, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class RoleRoutingTests(TestCase):
    def setUp(self):
        self.giri = _user("Giri", Profile.Role.SQUADDIE)
        self.george = _user("George", Profile.Role.FACULTY)

    def test_faculty_can_open_monitoring_home(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("monitor")).status_code, 200)

    def test_squaddie_is_forbidden_from_monitoring_home(self):
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("monitor")).status_code, 403)

    def test_anonymous_user_is_sent_to_login_from_monitoring_home(self):
        response = self.client.get(reverse("monitor"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_faculty_write_request_to_monitoring_is_forbidden(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.post(reverse("monitor"), {}).status_code, 403)

    def test_faculty_login_routes_to_monitoring_dashboard(self):
        response = self.client.post(reverse("login"), {"username": "George", "password": "pw-test-1"})
        self.assertRedirects(response, reverse("monitor"), fetch_redirect_response=False)
        self.client.logout()

    def test_squaddie_login_routes_to_learner_dashboard(self):
        response = self.client.post(reverse("login"), {"username": "Giri", "password": "pw-test-1"})
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("dashboard")), "Roadmap topics completed")


class FacultyReadOnlyDecoratorTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _call(self, view, method, user):
        request = getattr(self.factory, method.lower())("/x/")
        request.user = user
        return view(request)

    def test_faculty_get_is_allowed_and_post_is_refused(self):
        view = faculty_read_only()(lambda request: HttpResponse("ok"))
        george = _user("George", Profile.Role.FACULTY)
        self.assertEqual(self._call(view, "GET", george).status_code, 200)
        with self.assertRaises(PermissionDenied):
            self._call(view, "POST", george)

    def test_explicit_write_exemption_allows_post_for_reminder_style_endpoints(self):
        view = faculty_read_only(allow_writes=True)(lambda request: HttpResponse("sent"))
        george = _user("George", Profile.Role.FACULTY)
        self.assertEqual(self._call(view, "POST", george).status_code, 200)

    def test_squaddie_writes_are_not_affected(self):
        view = faculty_read_only()(lambda request: HttpResponse("ok"))
        giri = _user("Giri", Profile.Role.SQUADDIE)
        self.assertEqual(self._call(view, "POST", giri).status_code, 200)

    def test_role_required_rejects_unlisted_roles(self):
        view = role_required(Profile.Role.FACULTY)(lambda request: HttpResponse("ok"))
        giri = _user("Giri", Profile.Role.SQUADDIE)
        with self.assertRaises(PermissionDenied):
            self._call(view, "GET", giri)
