"""
Shared business logic used by several views.

Keeping these calculations here means the dashboard, planner and progress
pages always agree with each other.
"""

from datetime import timedelta

from django.db.models import Avg
from django.utils import timezone

from .models import ActivityLog, LearningTask, Skill

UPCOMING_WINDOW_DAYS = 7


def log_activity(user, message, skill=None, task=None):
    """Record a timeline entry for the user."""
    return ActivityLog.objects.create(
        user=user,
        message=message[:255],
        skill=skill,
        task=task,
    )


def task_querysets(user):
    """
    Return the named task groups for a user. Every queryset is scoped to the
    owner, so no other user's tasks can leak into a view.
    """
    today = timezone.localdate()
    tasks = LearningTask.objects.filter(owner=user)
    return {
        "all": tasks,
        "pending": tasks.filter(is_completed=False),
        "upcoming": tasks.filter(
            is_completed=False,
            deadline__gte=today,
            deadline__lte=today + timedelta(days=UPCOMING_WINDOW_DAYS),
        ),
        "overdue": tasks.filter(is_completed=False, deadline__lt=today),
        "completed": tasks.filter(is_completed=True),
    }


def build_dashboard_stats(user):
    """Numbers shown on the dashboard and progress report."""
    skills = Skill.objects.filter(owner=user)
    groups = task_querysets(user)

    average_progress = skills.aggregate(avg=Avg("progress"))["avg"] or 0
    pending_count = groups["pending"].count()
    overdue_count = groups["overdue"].count()

    return {
        "total_skills": skills.count(),
        "completed_skills": skills.filter(status=Skill.Status.COMPLETED).count(),
        "learning_skills": skills.filter(status=Skill.Status.LEARNING).count(),
        "not_started_skills": skills.filter(status=Skill.Status.NOT_STARTED).count(),
        "overall_progress": round(average_progress),
        "pending_tasks": pending_count,
        "overdue_tasks": overdue_count,
        "on_track_tasks": pending_count - overdue_count,
        "upcoming_tasks": groups["upcoming"].count(),
        "completed_tasks": groups["completed"].count(),
    }
