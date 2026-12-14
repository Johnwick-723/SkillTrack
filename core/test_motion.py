"""Guards the motion rule: no animation in the shell, no route-change animation, and module-scoped motion only."""
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

TEMPLATES = Path(settings.BASE_DIR) / "templates"
STATIC = Path(settings.BASE_DIR) / "static"

# The only templates allowed to carry animation hooks, each for its own module's feedback.
MODULE_ANIMATION_TEMPLATES = {"core/progress.html"}
HOOK = re.compile(r"data-animate-to|data-draw|float-subtle|data-chart-scope")
SHELL_TEMPLATES = ["base.html", "base_auth.html", "partials/_sidebar.html", "partials/_topbar.html",
                   "partials/_page_header.html", "partials/_flash.html", "core/dashboard.html"]


def _css_block(css, selector):
    """Return the declaration block for the first rule starting with `selector`, comments removed."""
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    start = stripped.index(selector)
    return stripped[start:stripped.index("}", start)]


class MotionRuleTests(SimpleTestCase):
    def test_shell_and_dashboard_templates_have_no_animation_hooks(self):
        for name in SHELL_TEMPLATES:
            with self.subTest(template=name):
                self.assertIsNone(HOOK.search((TEMPLATES / name).read_text()))

    def test_only_allowed_module_templates_carry_animation_hooks(self):
        found = set()
        for path in TEMPLATES.rglob("*.html"):
            if HOOK.search(path.read_text()):
                found.add(path.relative_to(TEMPLATES).as_posix())
        self.assertEqual(found, MODULE_ANIMATION_TEMPLATES)

    def test_sidebar_topbar_and_shell_wrappers_have_no_animation_or_transition(self):
        css = (STATIC / "css/app.css").read_text()
        for selector in [".app {", ".sidebar {", ".topbar {", ".main {", ".content {", ".nav__link {", ".page-header {"]:
            block = _css_block(css, selector)
            with self.subTest(selector=selector):
                self.assertNotIn("transition:", block)
                self.assertNotIn("animation:", block)

    def test_no_route_change_listeners_in_scripts(self):
        for script in (STATIC / "js").glob("*.js"):
            text = script.read_text()
            self.assertNotIn("pushState", text, script.name)
            self.assertNotIn("popstate", text, script.name)
            self.assertNotIn("hashchange", text, script.name)

    def test_progress_animations_are_scoped_to_the_progress_page(self):
        app_js = (STATIC / "js/app.js").read_text()
        self.assertIn("document.querySelector('[data-chart-scope]')", app_js)
        self.assertIn("scope.querySelectorAll('[data-animate-to]')", app_js)
        self.assertNotRegex(app_js.replace("scope.querySelectorAll('[data-animate-to]')", ""), r"querySelectorAll\('\[data-animate-to\]'\)")

    def test_reduced_motion_disables_module_animations(self):
        css = (STATIC / "css/app.css").read_text()
        reduced = css[css.index("@media (prefers-reduced-motion: reduce)"):]
        self.assertIn("animation: none !important", reduced)
