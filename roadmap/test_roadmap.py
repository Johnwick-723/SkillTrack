import json
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from courses.models import Course, Question
from courses.services import grade_submission

from .content import ROADMAPS
from .models import Topic, TopicStatus
from .services import accept_suggestion, build_tree, dismiss_suggestion, handle_passed_assessment, set_status

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(username, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=username, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class RoadmapBase(TestCase):
    def setUp(self):
        call_command("load_course_content", stdout=StringIO())
        call_command("load_roadmaps", stdout=StringIO())
        self.giri = _user("Giri")
        self.other = _user("Other")
        self.george = _user("George", Profile.Role.FACULTY)
        self.core = Course.objects.get(slug="core-python")
        self.django = Course.objects.get(slug="django")
        self.modules = list(Topic.objects.filter(course=self.core, parent=None).order_by("order"))
        self.first_module = self.modules[0]
        self.subtopic = Topic.objects.filter(parent=self.first_module).order_by("order").first()

    def _pass_assessment(self, user, course, difficulty, token):
        questions = Question.objects.filter(course=course, difficulty=difficulty).prefetch_related("choices")
        answers = {q.id: q.choices.get(is_correct=True).id for q in questions}
        with self.captureOnCommitCallbacks(execute=True):
            return grade_submission(
                user=user, course=course, difficulty=difficulty, answers=answers,
                started_at=timezone.now(), attempt_token=token,
            )

    def _fail_assessment(self, user, course, difficulty, token):
        questions = Question.objects.filter(course=course, difficulty=difficulty).prefetch_related("choices")
        answers = {q.id: q.choices.filter(is_correct=False).first().id for q in questions}
        with self.captureOnCommitCallbacks(execute=True):
            return grade_submission(
                user=user, course=course, difficulty=difficulty, answers=answers,
                started_at=timezone.now(), attempt_token=token,
            )


class ContentAndTreeTests(RoadmapBase):
    def test_every_course_has_five_modules_with_subtopics(self):
        for slug, modules in ROADMAPS.items():
            course = Course.objects.get(slug=slug)
            self.assertEqual(Topic.objects.filter(course=course, parent=None).count(), 5)
            for title, subs in modules:
                with self.subTest(course=slug, module=title):
                    module = Topic.objects.get(course=course, parent=None, title=title)
                    self.assertEqual(module.children.count(), len(subs))

    def test_roadmap_loader_is_idempotent(self):
        before = Topic.objects.count()
        call_command("load_roadmaps", stdout=StringIO())
        self.assertEqual(Topic.objects.count(), before)

    def test_tree_nests_children_under_parents_in_order(self):
        tree = build_tree(self.giri, self.core)
        self.assertEqual(len(tree["roots"]), 5)
        first = tree["roots"][0]
        self.assertEqual(first["title"], "Foundations")
        self.assertEqual([c["title"] for c in first["children"]], ROADMAPS["core-python"][0][1])

    def test_default_status_is_upcoming(self):
        tree = build_tree(self.giri, self.core)
        self.assertEqual(tree["roots"][0]["status"], "upcoming")
        self.assertEqual(tree["roots"][0]["suggested"], "")

    def test_tree_reflects_only_the_requesting_users_statuses(self):
        set_status(self.other, self.first_module, TopicStatus.State.COMPLETED)
        tree = build_tree(self.giri, self.core)
        self.assertEqual(tree["roots"][0]["status"], "upcoming")

    def test_topic_parent_must_belong_to_same_course(self):
        django_topic = Topic.objects.filter(course=self.django, parent=None).first()
        bad = Topic(course=self.core, parent=django_topic, title="Wrong")
        with self.assertRaises(ValidationError):
            bad.clean()

    def test_topic_cannot_be_its_own_parent(self):
        topic = self.first_module
        topic.parent = topic
        with self.assertRaises(ValidationError):
            topic.clean()

    def test_one_status_row_per_user_and_topic(self):
        TopicStatus.objects.create(user=self.giri, topic=self.first_module)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TopicStatus.objects.create(user=self.giri, topic=self.first_module)

    def test_suggestion_field_only_accepts_completed_or_blank(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TopicStatus.objects.create(user=self.giri, topic=self.first_module, suggested_status="ongoing")

    def test_status_field_only_accepts_valid_states(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TopicStatus.objects.create(user=self.giri, topic=self.first_module, status="done")


class ManualStatusTests(RoadmapBase):
    def test_learner_can_set_each_status(self):
        for state in ["completed", "ongoing", "upcoming"]:
            with self.subTest(state=state):
                status = set_status(self.giri, self.first_module, state)
                self.assertEqual(status.status, state)

    def test_manual_change_clears_a_pending_suggestion(self):
        Topic.objects.filter(pk=self.first_module.pk).update(checkpoint_difficulty="easy")
        self._pass_assessment(self.giri, self.core, "easy", "tok-clear")
        self.assertEqual(TopicStatus.objects.get(user=self.giri, topic=self.first_module).suggested_status, "completed")
        set_status(self.giri, self.first_module, "ongoing")
        status = TopicStatus.objects.get(user=self.giri, topic=self.first_module)
        self.assertEqual(status.suggested_status, "")
        self.assertEqual(status.status, "ongoing")

    def test_status_endpoint_accepts_valid_and_rejects_invalid(self):
        self.client.force_login(self.giri)
        url = reverse("topic_status", args=[self.first_module.pk])
        ok = self.client.post(url, {"status": "completed"})
        self.assertEqual(ok.json()["status"], "completed")
        bad = self.client.post(url, {"status": "finished"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(TopicStatus.objects.get(user=self.giri, topic=self.first_module).status, "completed")


class SuggestionTests(RoadmapBase):
    def setUp(self):
        super().setUp()
        Topic.objects.filter(pk=self.first_module.pk).update(checkpoint_difficulty="easy")
        self.first_module.refresh_from_db()

    def test_passed_matching_assessment_suggests_completion_without_changing_status(self):
        self._pass_assessment(self.giri, self.core, "easy", "tok-s1")
        status = TopicStatus.objects.get(user=self.giri, topic=self.first_module)
        self.assertEqual(status.suggested_status, "completed")
        self.assertIn("Easy", status.suggestion_reason)
        self.assertEqual(status.status, "upcoming")

    def test_failed_assessment_makes_no_suggestion(self):
        self._fail_assessment(self.giri, self.core, "easy", "tok-s2")
        self.assertFalse(TopicStatus.objects.filter(user=self.giri, topic=self.first_module).exists())

    def test_other_difficulty_makes_no_suggestion(self):
        self._pass_assessment(self.giri, self.core, "medium", "tok-s3")
        self.assertFalse(TopicStatus.objects.filter(user=self.giri, topic=self.first_module).exists())

    def test_other_course_makes_no_suggestion(self):
        self._pass_assessment(self.giri, self.django, "easy", "tok-s4")
        self.assertFalse(TopicStatus.objects.filter(user=self.giri, topic=self.first_module).exists())

    def test_completed_topic_is_not_suggested_again(self):
        set_status(self.giri, self.first_module, "completed")
        self._pass_assessment(self.giri, self.core, "easy", "tok-s5")
        status = TopicStatus.objects.get(user=self.giri, topic=self.first_module)
        self.assertEqual(status.suggested_status, "")
        self.assertEqual(status.status, "completed")

    def test_suggestion_belongs_only_to_the_learner_who_passed(self):
        self._pass_assessment(self.giri, self.core, "easy", "tok-s6")
        self.assertFalse(TopicStatus.objects.filter(user=self.other).exists())

    def test_accepting_marks_completed_and_clears_suggestion(self):
        self._pass_assessment(self.giri, self.core, "easy", "tok-s7")
        accept_suggestion(self.giri, self.first_module)
        status = TopicStatus.objects.get(user=self.giri, topic=self.first_module)
        self.assertEqual(status.status, "completed")
        self.assertEqual(status.suggested_status, "")

    def test_dismissing_keeps_status_and_clears_suggestion(self):
        self._pass_assessment(self.giri, self.core, "easy", "tok-s8")
        dismiss_suggestion(self.giri, self.first_module)
        status = TopicStatus.objects.get(user=self.giri, topic=self.first_module)
        self.assertEqual(status.status, "upcoming")
        self.assertEqual(status.suggested_status, "")

    def test_suggestion_endpoints_accept_and_dismiss(self):
        self._pass_assessment(self.giri, self.core, "easy", "tok-s9")
        self.client.force_login(self.giri)
        url = reverse("topic_suggestion", args=[self.first_module.pk])
        self.assertEqual(self.client.post(url, {"action": "accept"}).json()["status"], "completed")
        self.assertEqual(self.client.post(url, {"action": "explode"}).status_code, 400)

    def test_signal_handler_is_registered_with_assessments(self):
        from courses.signals import assessment_passed
        self.assertTrue(assessment_passed.has_listeners())


class RoadmapPermissionTests(RoadmapBase):
    def test_anonymous_users_are_redirected(self):
        urls = [
            reverse("roadmap"),
            reverse("course_roadmap", args=["core-python"]),
            reverse("roadmap_data", args=["core-python"]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_faculty_is_forbidden_from_roadmap_pages_and_writes(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("roadmap")).status_code, 403)
        self.assertEqual(self.client.get(reverse("roadmap_data", args=["core-python"])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("topic_status", args=[self.first_module.pk]), {"status": "completed"}).status_code,
            403,
        )
        self.assertFalse(TopicStatus.objects.filter(topic=self.first_module).exists())

    def test_learner_cannot_change_another_learners_status(self):
        # Status is per-user: a learner's POST only ever writes their own row.
        self.client.force_login(self.giri)
        self.client.post(reverse("topic_status", args=[self.first_module.pk]), {"status": "completed"})
        self.assertFalse(TopicStatus.objects.filter(user=self.other).exists())

    def test_get_is_not_allowed_on_write_endpoints(self):
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("topic_status", args=[self.first_module.pk])).status_code, 405)

    def test_write_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.giri)
        response = client.post(reverse("topic_status", args=[self.first_module.pk]), {"status": "completed"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(TopicStatus.objects.filter(user=self.giri).exists())

    def test_unknown_topic_returns_404(self):
        self.client.force_login(self.giri)
        self.assertEqual(self.client.post(reverse("topic_status", args=[999999]), {"status": "completed"}).status_code, 404)

    def test_roadmap_data_is_json_with_no_other_users_data(self):
        set_status(self.other, self.first_module, "completed")
        self.client.force_login(self.giri)
        data = self.client.get(reverse("roadmap_data", args=["core-python"])).json()
        self.assertEqual(data["roots"][0]["status"], "upcoming")

    def test_course_page_embeds_tree_as_json_script(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("course_roadmap", args=["core-python"]))
        self.assertContains(response, 'id="roadmap-data"')
        self.assertContains(response, "Foundations")
        self.assertContains(response, "roadmap.js")

    def test_index_shows_progress_counts(self):
        set_status(self.giri, self.first_module, "completed")
        self.client.force_login(self.giri)
        response = self.client.get(reverse("roadmap"))
        item = next(i for i in response.context["courses"] if i["course"].slug == "core-python")
        self.assertEqual(item["completed"], 1)
        self.assertEqual(item["total"], 20)

    def test_roadmap_pages_do_not_change_status_on_read(self):
        self.client.force_login(self.giri)
        self.client.get(reverse("course_roadmap", args=["core-python"]))
        self.client.get(reverse("roadmap_data", args=["core-python"]))
        self.assertFalse(TopicStatus.objects.filter(user=self.giri).exists())
