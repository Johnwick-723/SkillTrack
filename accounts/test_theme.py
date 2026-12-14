import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.theme import COOKIE_NAME

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CSS = Path(settings.BASE_DIR) / "static" / "css" / "app.css"


def _tokens(block_selector):
    text = CSS.read_text()
    start = text.index(block_selector)
    end = text.index("}", start)
    body = text[start:end]
    return {name: value.strip() for name, value in re.findall(r"--([\w-]+):\s*([^;]+);", body)}


def _luminance(hex_colour):
    h = hex_colour.lstrip("#")
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    la, lb = sorted([_luminance(a), _luminance(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


class ThemeTokenContrastTests(TestCase):
    """WCAG 2.x contrast: body text needs 4.5:1 against its surface, in both themes."""

    PAIRS = [
        ("text", "surface-card"), ("heading", "surface-card"), ("muted", "surface-card"),
        ("subtle", "surface-card"), ("accent-text", "surface-card"), ("red", "surface-card"),
        ("green", "surface-card"), ("amber", "surface-card"), ("text", "surface"),
        ("muted", "surface"), ("btn-text", "btn-bg"), ("node-done-text", "node-done"),
    ]

    def _check(self, tokens, label):
        for fg, bg in self.PAIRS:
            with self.subTest(theme=label, foreground=fg, background=bg):
                ratio = _contrast(tokens[fg], tokens[bg])
                self.assertGreaterEqual(ratio, 4.5, f"{label}: {fg} on {bg} is {ratio:.2f}:1")

    def test_light_theme_meets_contrast(self):
        self._check(_tokens(":root {"), "light")

    def test_dark_theme_meets_contrast(self):
        self._check(_tokens(':root[data-theme="dark"] {'), "dark")

    def test_dark_theme_is_not_pure_black(self):
        dark = _tokens(':root[data-theme="dark"] {')
        self.assertNotEqual(dark["surface"].lower(), "#000000")
        self.assertNotEqual(dark["surface"].lower(), "#000")


@override_settings(PASSWORD_HASHERS=FAST)
class ThemePersistenceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="pw-test-1")

    def test_first_time_visitor_gets_light_theme(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'data-theme="light"')

    def test_anonymous_choice_is_stored_in_cookie_and_applied(self):
        self.client.post(reverse("set_theme"), {"theme": "dark", "next": reverse("login")})
        self.assertEqual(self.client.cookies[COOKIE_NAME].value, "dark")
        self.assertContains(self.client.get(reverse("login")), 'data-theme="dark"')

    def test_signed_in_choice_is_saved_to_profile(self):
        self.client.force_login(self.user)
        self.client.post(reverse("set_theme"), {"theme": "dark", "next": reverse("dashboard")})
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.theme, "dark")

    def test_theme_survives_sign_out_and_sign_in(self):
        self.client.force_login(self.user)
        self.client.post(reverse("set_theme"), {"theme": "dark", "next": reverse("dashboard")})
        self.client.post(reverse("logout"))
        self.client.post(reverse("login"), {"username": "Giri", "password": "pw-test-1"})
        self.assertContains(self.client.get(reverse("dashboard")), 'data-theme="dark"')

    def test_profile_theme_takes_priority_over_stale_cookie(self):
        self.user.profile.theme = "dark"
        self.user.profile.save()
        self.client.force_login(self.user)
        self.client.cookies[COOKIE_NAME] = "light"
        self.assertContains(self.client.get(reverse("dashboard")), 'data-theme="dark"')

    def test_unknown_theme_is_rejected(self):
        response = self.client.post(reverse("set_theme"), {"theme": "neon"})
        self.assertEqual(response.status_code, 400)

    def test_external_next_url_is_not_followed(self):
        response = self.client.post(reverse("set_theme"), {"theme": "dark", "next": "https://evil.example/"})
        self.assertEqual(response["Location"], "/")

    def test_ajax_request_gets_json(self):
        response = self.client.post(reverse("set_theme"), {"theme": "dark"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(response.json(), {"theme": "dark"})

    def test_theme_toggle_is_present_on_every_layout(self):
        self.assertContains(self.client.get(reverse("login")), 'data-theme-toggle')
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("dashboard")), 'data-theme-toggle')


@override_settings(PASSWORD_HASHERS=FAST)
class BothThemesAcrossPagesTests(TestCase):
    """Every page renders in light and dark, with the attribute applied on the first paint."""

    def setUp(self):
        from courses.models import Course, Question, Choice
        from labs.models import Lab
        from skills.models import Skill
        from goals.models import LearningGoal
        self.user = User.objects.create_user(username="Giri", password="pw-test-1")
        course = Course.objects.create(name="Core Python", slug="core-python", order=1)
        Lab.objects.create(course=course, title="Parser", order=1, checklist=["a"])
        Skill.objects.create(name="Python")
        LearningGoal.objects.create(user=self.user, title="Goal")
        q = Question.objects.create(course=course, difficulty="easy", text="Q")
        Choice.objects.create(question=q, text="A", is_correct=True)
        Choice.objects.create(question=q, text="B", is_correct=False)

    def _urls(self):
        from courses.models import Course
        from goals.models import LearningGoal
        from labs.models import Lab
        course = Course.objects.get(slug="core-python")
        lab = Lab.objects.get(title="Parser")
        goal = LearningGoal.objects.get(title="Goal")
        return [
            reverse("dashboard"), reverse("courses"), reverse("course_detail", args=[course.slug]),
            reverse("take_assessment", args=[course.slug, "easy"]), reverse("course_history"),
            reverse("roadmap"), reverse("course_roadmap", args=[course.slug]),
            reverse("labs"), reverse("lab_detail", args=[lab.pk]),
            reverse("goals"), reverse("goal_detail", args=[goal.pk]),
            reverse("planner"), reverse("progress"), reverse("skills"), reverse("profile"),
        ]

    def test_every_learner_page_renders_in_both_themes(self):
        self.client.force_login(self.user)
        for theme in ["light", "dark"]:
            self.client.post(reverse("set_theme"), {"theme": theme, "next": "/"})
            for url in self._urls():
                with self.subTest(theme=theme, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, f'data-theme="{theme}"')

    def test_sign_in_page_renders_in_both_themes(self):
        for theme in ["light", "dark"]:
            self.client.post(reverse("set_theme"), {"theme": theme, "next": "/"})
            self.assertContains(self.client.get(reverse("login")), f'data-theme="{theme}"')
