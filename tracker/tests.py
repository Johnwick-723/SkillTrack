from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import LearningTaskForm, SkillForm
from .models import ActivityLog, LearningTask, Profile, Skill

User = get_user_model()
PASSWORD = "StrongPass!123"


def make_user(username="alice", email=None, password=PASSWORD):
    return User.objects.create_user(
        username=username,
        email=email or f"{username}@example.com",
        password=password,
        first_name=username.title(),
    )


class AuthenticationTests(TestCase):
    def test_registration_creates_user_profile_and_logs_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newbie",
                "first_name": "New",
                "last_name": "Bie",
                "email": "newbie@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="newbie")
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(user.email, "newbie@example.com")
        self.assertIn("_auth_user_id", self.client.session)

    def test_registration_rejects_duplicate_email(self):
        make_user("first", email="taken@example.com")
        response = self.client.post(
            reverse("register"),
            {
                "username": "second",
                "first_name": "Two",
                "last_name": "Dup",
                "email": "TAKEN@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="second").exists())
        self.assertContains(response, "already exists")

    def test_login_with_valid_credentials(self):
        make_user("bob")
        response = self.client.post(reverse("login"), {"username": "bob", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)

    def test_login_with_wrong_password_is_rejected(self):
        make_user("carol")
        response = self.client.post(reverse("login"), {"username": "carol", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_clears_session(self):
        make_user("dave")
        self.client.login(username="dave", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_private_pages_redirect_anonymous_users_to_login(self):
        private_urls = [
            reverse("dashboard"),
            reverse("profile"),
            reverse("skill_list"),
            reverse("skill_create"),
            reverse("planner"),
            reverse("task_create"),
            reverse("progress"),
            reverse("system_status"),
        ]
        for url in private_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)


class DataIsolationTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner")
        self.intruder = make_user("intruder")
        self.skill = Skill.objects.create(owner=self.owner, name="Private Skill")
        self.task = LearningTask.objects.create(
            owner=self.owner,
            title="Private task",
            start_date=timezone.localdate(),
            deadline=timezone.localdate() + timedelta(days=3),
        )
        self.client.login(username="intruder", password=PASSWORD)

    def test_user_cannot_edit_another_users_skill(self):
        self.assertEqual(self.client.get(reverse("skill_update", args=[self.skill.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("skill_update", args=[self.skill.pk]), {"name": "Hijacked"}).status_code,
            404,
        )
        self.skill.refresh_from_db()
        self.assertEqual(self.skill.name, "Private Skill")

    def test_user_cannot_delete_another_users_skill(self):
        self.assertEqual(self.client.post(reverse("skill_delete", args=[self.skill.pk])).status_code, 404)
        self.assertTrue(Skill.objects.filter(pk=self.skill.pk).exists())

    def test_user_cannot_toggle_another_users_task(self):
        response = self.client.post(reverse("task_toggle", args=[self.task.pk]))
        self.assertEqual(response.status_code, 404)
        self.task.refresh_from_db()
        self.assertFalse(self.task.is_completed)

    def test_skill_list_only_shows_own_skills(self):
        response = self.client.get(reverse("skill_list"))
        self.assertNotContains(response, "Private Skill")


class SkillCrudTests(TestCase):
    def setUp(self):
        self.user = make_user("skillmaker")
        self.client.login(username="skillmaker", password=PASSWORD)

    def test_create_skill(self):
        response = self.client.post(
            reverse("skill_create"),
            {
                "name": "Docker",
                "description": "Containers",
                "category": "DevOps",
                "difficulty": "intermediate",
                "status": "learning",
                "progress": 20,
                "target_date": "",
            },
        )
        self.assertRedirects(response, reverse("skill_list"))
        skill = Skill.objects.get(owner=self.user, name="Docker")
        self.assertEqual(skill.progress, 20)
        self.assertTrue(ActivityLog.objects.filter(user=self.user, message__contains="Docker").exists())

    def test_read_skill_list(self):
        Skill.objects.create(owner=self.user, name="Visible Skill")
        response = self.client.get(reverse("skill_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Visible Skill")

    def test_update_skill_status_to_completed_sets_progress(self):
        skill = Skill.objects.create(owner=self.user, name="Git", status="learning", progress=30)
        self.client.post(
            reverse("skill_update", args=[skill.pk]),
            {
                "name": "Git",
                "description": "",
                "category": "Tools",
                "difficulty": "beginner",
                "status": "completed",
                "progress": 30,
                "target_date": "",
            },
        )
        skill.refresh_from_db()
        self.assertEqual(skill.status, "completed")
        self.assertEqual(skill.progress, 100)

    def test_delete_skill_keeps_linked_tasks(self):
        skill = Skill.objects.create(owner=self.user, name="Temp")
        task = LearningTask.objects.create(
            owner=self.user,
            skill=skill,
            title="Linked task",
            start_date=timezone.localdate(),
            deadline=timezone.localdate() + timedelta(days=1),
        )
        self.client.post(reverse("skill_delete", args=[skill.pk]))
        task.refresh_from_db()
        self.assertFalse(Skill.objects.filter(pk=skill.pk).exists())
        self.assertIsNone(task.skill)

    def test_duplicate_skill_name_is_rejected(self):
        Skill.objects.create(owner=self.user, name="Python")
        form = SkillForm(
            data={"name": "python", "difficulty": "beginner", "status": "not_started", "progress": 0},
            user=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_same_skill_name_allowed_for_different_users(self):
        other = make_user("other")
        Skill.objects.create(owner=other, name="Python")
        form = SkillForm(
            data={"name": "Python", "difficulty": "beginner", "status": "not_started", "progress": 0},
            user=self.user,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_progress_out_of_range_is_rejected(self):
        form = SkillForm(
            data={"name": "Bad", "difficulty": "beginner", "status": "learning", "progress": 150},
            user=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("progress", form.errors)


class TaskCrudTests(TestCase):
    def setUp(self):
        self.user = make_user("planner")
        self.client.login(username="planner", password=PASSWORD)
        self.today = timezone.localdate()

    def test_create_task_with_deadline_after_start(self):
        response = self.client.post(
            reverse("task_create"),
            {
                "title": "Read Django docs",
                "description": "",
                "skill": "",
                "start_date": self.today.isoformat(),
                "deadline": (self.today + timedelta(days=5)).isoformat(),
            },
        )
        self.assertRedirects(response, reverse("planner"))
        self.assertTrue(LearningTask.objects.filter(owner=self.user, title="Read Django docs").exists())

    def test_deadline_before_start_is_rejected(self):
        form = LearningTaskForm(
            data={
                "title": "Backwards",
                "start_date": self.today.isoformat(),
                "deadline": (self.today - timedelta(days=1)).isoformat(),
            },
            user=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("deadline", form.errors)

    def test_task_can_only_be_linked_to_own_skill(self):
        other = make_user("someone_else")
        foreign_skill = Skill.objects.create(owner=other, name="Their skill")
        form = LearningTaskForm(
            data={
                "title": "Sneaky",
                "skill": foreign_skill.pk,
                "start_date": self.today.isoformat(),
                "deadline": self.today.isoformat(),
            },
            user=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("skill", form.errors)

    def test_update_task(self):
        task = LearningTask.objects.create(
            owner=self.user,
            title="Old title",
            start_date=self.today,
            deadline=self.today + timedelta(days=2),
        )
        self.client.post(
            reverse("task_update", args=[task.pk]),
            {
                "title": "New title",
                "description": "",
                "skill": "",
                "start_date": self.today.isoformat(),
                "deadline": (self.today + timedelta(days=4)).isoformat(),
            },
        )
        task.refresh_from_db()
        self.assertEqual(task.title, "New title")

    def test_toggle_task_completion_and_back(self):
        task = LearningTask.objects.create(
            owner=self.user,
            title="Toggle me",
            start_date=self.today,
            deadline=self.today + timedelta(days=2),
        )
        self.client.post(reverse("task_toggle", args=[task.pk]))
        task.refresh_from_db()
        self.assertTrue(task.is_completed)
        self.assertIsNotNone(task.completed_at)

        self.client.post(reverse("task_toggle", args=[task.pk]))
        task.refresh_from_db()
        self.assertFalse(task.is_completed)
        self.assertIsNone(task.completed_at)

    def test_toggle_requires_post(self):
        task = LearningTask.objects.create(
            owner=self.user, title="GET is not allowed", start_date=self.today, deadline=self.today
        )
        self.assertEqual(self.client.get(reverse("task_toggle", args=[task.pk])).status_code, 405)

    def test_delete_task(self):
        task = LearningTask.objects.create(
            owner=self.user, title="Delete me", start_date=self.today, deadline=self.today
        )
        self.client.post(reverse("task_delete", args=[task.pk]))
        self.assertFalse(LearningTask.objects.filter(pk=task.pk).exists())

    def test_overdue_and_completed_filters(self):
        LearningTask.objects.create(
            owner=self.user,
            title="Late task",
            start_date=self.today - timedelta(days=10),
            deadline=self.today - timedelta(days=1),
        )
        LearningTask.objects.create(
            owner=self.user,
            title="Finished task",
            start_date=self.today - timedelta(days=10),
            deadline=self.today - timedelta(days=1),
            is_completed=True,
            completed_at=timezone.now(),
        )

        overdue = self.client.get(reverse("planner"), {"status": "overdue"})
        self.assertContains(overdue, "Late task")
        self.assertNotContains(overdue, "Finished task")

        completed = self.client.get(reverse("planner"), {"status": "completed"})
        self.assertContains(completed, "Finished task")
        self.assertNotContains(completed, "Late task")


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("profiled")
        self.client.login(username="profiled", password=PASSWORD)

    def test_profile_update(self):
        response = self.client.post(
            reverse("profile"),
            {
                "first_name": "Profiled",
                "last_name": "User",
                "email": "profiled.new@example.com",
                "jostel_role": "Squaddie - Backend",
                "responsibilities": "APIs and data models",
                "introduction": "Hello there",
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.email, "profiled.new@example.com")
        self.assertEqual(self.user.profile.jostel_role, "Squaddie - Backend")

    def test_profile_rejects_email_used_by_someone_else(self):
        make_user("someone", email="shared@example.com")
        response = self.client.post(
            reverse("profile"),
            {
                "first_name": "Profiled",
                "last_name": "User",
                "email": "shared@example.com",
                "jostel_role": "",
                "responsibilities": "",
                "introduction": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.email, "shared@example.com")


class HealthCheckTests(TestCase):
    def test_health_endpoint_returns_json_status(self):
        response = self.client.get(reverse("health_check"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database"], "connected")
        self.assertIn("server_processing_ms", payload)

    def test_health_endpoint_rejects_post(self):
        response = self.client.post(reverse("health_check"))
        self.assertEqual(response.status_code, 405)


class DashboardTests(TestCase):
    def setUp(self):
        self.user = make_user("dash")
        self.client.login(username="dash", password=PASSWORD)

    def test_dashboard_shows_statistics(self):
        Skill.objects.create(owner=self.user, name="A", status="completed")
        Skill.objects.create(owner=self.user, name="B", status="learning", progress=50)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats"]["total_skills"], 2)
        self.assertEqual(response.context["stats"]["completed_skills"], 1)
        self.assertEqual(response.context["stats"]["overall_progress"], 75)

    def test_progress_page_renders_chart_data(self):
        Skill.objects.create(owner=self.user, name="Chart skill", progress=40)
        response = self.client.get(reverse("progress"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Chart skill", response.context["chart_data"]["skills"]["labels"])
