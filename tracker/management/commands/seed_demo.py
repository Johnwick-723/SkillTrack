from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tracker.models import ActivityLog, LearningTask, Profile, Skill
from tracker.services import log_activity

DEMO_USERNAME = "demo"
DEMO_PASSWORD = "DemoPass@123"
DEMO_EMAIL = "demo.squaddie@example.com"


class Command(BaseCommand):
    help = (
        "Create (or reset) a demo user with sample skills, learning tasks and "
        "activity so the dashboard and reports have data to show."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        today = timezone.localdate()

        user, created = User.objects.get_or_create(
            username=DEMO_USERNAME,
            defaults={
                "first_name": "Demo",
                "last_name": "Squaddie",
                "email": DEMO_EMAIL,
            },
        )
        user.first_name = "Demo"
        user.last_name = "Squaddie"
        user.email = DEMO_EMAIL
        user.set_password(DEMO_PASSWORD)
        user.save()

        # Start from a clean slate so the command can be run repeatedly.
        Skill.objects.filter(owner=user).delete()
        LearningTask.objects.filter(owner=user).delete()
        ActivityLog.objects.filter(user=user).delete()

        profile, _ = Profile.objects.get_or_create(user=user)
        profile.jostel_role = "Squaddie - Full-Stack Developer"
        profile.responsibilities = (
            "Building and maintaining internal web applications.\n"
            "Owning Django REST endpoints and React dashboards.\n"
            "Supporting code reviews and onboarding new team members."
        )
        profile.introduction = (
            "Final-year CS student focused on web development, moving toward "
            "AI-integrated applications."
        )
        profile.save()

        skills = {
            "django": Skill.objects.create(
                owner=user,
                name="Django ORM and Models",
                description="Model design, relationships, querysets and migrations.",
                category="Backend",
                difficulty=Skill.Difficulty.INTERMEDIATE,
                status=Skill.Status.LEARNING,
                progress=60,
                target_date=today + timedelta(days=30),
            ),
            "react": Skill.objects.create(
                owner=user,
                name="React Component Architecture",
                description="State management, hooks and reusable component patterns.",
                category="Frontend",
                difficulty=Skill.Difficulty.INTERMEDIATE,
                status=Skill.Status.LEARNING,
                progress=45,
                target_date=today + timedelta(days=45),
            ),
            "dsa": Skill.objects.create(
                owner=user,
                name="Data Structures and Algorithms",
                description="Arrays, hashing, trees and graph traversal.",
                category="Problem Solving",
                difficulty=Skill.Difficulty.ADVANCED,
                status=Skill.Status.NOT_STARTED,
                progress=0,
                target_date=today + timedelta(days=90),
            ),
            "sql": Skill.objects.create(
                owner=user,
                name="SQL Query Optimisation",
                description="Indexes, joins and reading query plans.",
                category="Database",
                difficulty=Skill.Difficulty.INTERMEDIATE,
                status=Skill.Status.COMPLETED,
                progress=100,
                target_date=today - timedelta(days=5),
            ),
            "python": Skill.objects.create(
                owner=user,
                name="Python Fundamentals",
                description="Core language, comprehensions and OOP basics.",
                category="Language",
                difficulty=Skill.Difficulty.BEGINNER,
                status=Skill.Status.COMPLETED,
                progress=100,
            ),
            "llm": Skill.objects.create(
                owner=user,
                name="LLM APIs and RAG",
                description="Calling LLM APIs, embeddings and retrieval-augmented generation.",
                category="AI",
                difficulty=Skill.Difficulty.ADVANCED,
                status=Skill.Status.NOT_STARTED,
                progress=0,
                target_date=today + timedelta(days=120),
            ),
        }

        tasks = [
            LearningTask(
                owner=user,
                skill=skills["django"],
                title="Build a model with a ForeignKey and a unique constraint",
                description="Practice related_name and on_delete choices.",
                start_date=today - timedelta(days=7),
                deadline=today + timedelta(days=3),
            ),
            LearningTask(
                owner=user,
                skill=skills["react"],
                title="Refactor a form into a reusable component",
                start_date=today - timedelta(days=3),
                deadline=today + timedelta(days=5),
            ),
            LearningTask(
                owner=user,
                skill=skills["dsa"],
                title="Solve 5 two-pointer problems",
                start_date=today,
                deadline=today + timedelta(days=14),
            ),
            LearningTask(
                owner=user,
                skill=skills["llm"],
                title="Read the embeddings chapter and summarise it",
                start_date=today - timedelta(days=10),
                deadline=today - timedelta(days=2),
            ),
            LearningTask(
                owner=user,
                skill=skills["sql"],
                title="Explain EXPLAIN output on a slow query",
                start_date=today - timedelta(days=20),
                deadline=today - timedelta(days=8),
                is_completed=True,
                completed_at=timezone.now() - timedelta(days=8),
            ),
            LearningTask(
                owner=user,
                skill=skills["python"],
                title="Write a generator-based file reader",
                start_date=today - timedelta(days=30),
                deadline=today - timedelta(days=20),
                is_completed=True,
                completed_at=timezone.now() - timedelta(days=21),
            ),
        ]
        for task in tasks:
            task.save()

        # Build a believable activity timeline, oldest first.
        activity_seed = [
            "Created your SkillTrack account",
            "Added skill 'Python Fundamentals'",
            "Changed 'Python Fundamentals' to Completed",
            "Added skill 'SQL Query Optimisation'",
            "Changed 'SQL Query Optimisation' to Completed",
            "Added skill 'Django ORM and Models'",
            "Added skill 'React Component Architecture'",
            "Added skill 'Data Structures and Algorithms'",
            "Added skill 'LLM APIs and RAG'",
            "Planned task 'Build a model with a ForeignKey and a unique constraint'",
            "Completed task 'Explain EXPLAIN output on a slow query'",
            "Updated profile",
        ]
        for message in activity_seed:
            entry = log_activity(user, message)
            # Spread entries over the last few weeks for a realistic timeline.
            ActivityLog.objects.filter(pk=entry.pk).update(
                created_at=timezone.now() - timedelta(hours=(len(activity_seed) - activity_seed.index(message)) * 9)
            )

        action = "Created" if created else "Reset"
        self.stdout.write(self.style.SUCCESS(f"{action} demo user '{DEMO_USERNAME}'."))
        self.stdout.write(f"  Skills:  {Skill.objects.filter(owner=user).count()}")
        self.stdout.write(f"  Tasks:   {LearningTask.objects.filter(owner=user).count()}")
        self.stdout.write(f"  Logs:    {ActivityLog.objects.filter(user=user).count()}")
        self.stdout.write("")
        self.stdout.write(self.style.WARNING("Demo login credentials"))
        self.stdout.write(f"  Username: {DEMO_USERNAME}")
        self.stdout.write(f"  Password: {DEMO_PASSWORD}")
