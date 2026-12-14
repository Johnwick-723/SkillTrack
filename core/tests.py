from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile

User = get_user_model()

SECTION_URLS = [
    "dashboard",
    "skills",
    "courses",
    "roadmap",
    "labs",
    "goals",
    "planner",
    "progress",
]

NAV_LABELS = [
    "Dashboard",
    "Skills",
    "Courses",
    "Roadmap",
    "Practical Labs",
    "Learning Goals",
    "Planner",
    "Progress",
]


class AnonymousAccessTests(TestCase):
    def test_home_redirects_anonymous_user_to_login(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_every_section_requires_login(self):
        for name in SECTION_URLS:
            with self.subTest(section=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])

    def test_login_page_is_public(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_logout_requires_post(self):
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)


class AuthenticatedNavigationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="giri", password="a")
        self.client.force_login(self.user)

    def test_home_redirects_authenticated_user_to_dashboard(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("dashboard"))

    def test_every_section_renders_for_logged_in_user(self):
        for name in SECTION_URLS:
            with self.subTest(section=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_navigation_lists_all_eight_sections(self):
        response = self.client.get(reverse("dashboard"))
        for label in NAV_LABELS:
            with self.subTest(label=label):
                self.assertContains(response, label)

    def test_logout_via_post_ends_session(self):
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        follow_up = self.client.get(reverse("dashboard"))
        self.assertEqual(follow_up.status_code, 302)

    def test_squaddie_dashboard_shows_only_real_counts(self):
        # A new learner has no records, so every learner figure is zero, never invented.
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["summary"]["attempt_count"], 0)
        self.assertEqual(response.context["summary"]["completed_topics"], 0)
        self.assertContains(response, "No assessments yet")
        self.assertNotContains(response, "streak")


class FacultyDashboardTests(TestCase):
    def test_faculty_dashboard_shows_monitoring_panel(self):
        george = User.objects.create_user(username="george", password="a")
        george.profile.role = Profile.Role.FACULTY
        george.profile.save()
        self.client.force_login(george)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Monitoring")
        self.assertNotContains(response, "Your learning overview")
