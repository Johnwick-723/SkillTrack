from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from courses.models import Course
from labs.models import Lab
from skills.models import Skill


class LearningGoal(models.Model):
    """Progress is calculated on read from linked targets, so it can never drift from the records.

    `completed` is a display state derived from targets. The app writes only 'active' and 'archived'.
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed (derived)"
        ARCHIVED = "archived", "Archived"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="learning_goals")
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    target_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["active", "completed", "archived"]),
                name="goal_status_valid",
            ),
        ]

    def __str__(self):
        return self.title


class GoalLink(models.Model):
    """One target: a course, a lab, or a skill at a chosen level. Exactly one must be set."""

    class Level(models.TextChoices):
        DEVELOPING = "Developing", "Developing"
        PROFICIENT = "Proficient", "Proficient"
        ADVANCED = "Advanced", "Advanced"

    goal = models.ForeignKey(LearningGoal, on_delete=models.CASCADE, related_name="targets")
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    lab = models.ForeignKey(Lab, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    skill = models.ForeignKey(Skill, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    skill_level = models.CharField(max_length=20, choices=Level.choices, blank=True, default="")
    weight = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(course__isnull=False, lab__isnull=True, skill__isnull=True)
                    | Q(course__isnull=True, lab__isnull=False, skill__isnull=True)
                    | Q(course__isnull=True, lab__isnull=True, skill__isnull=False)
                ),
                name="goal_link_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=(
                    Q(skill__isnull=True, skill_level="")
                    | Q(skill__isnull=False) & ~Q(skill_level="")
                ),
                name="goal_skill_level_only_for_skill",
            ),
            models.CheckConstraint(condition=Q(weight__gte=1), name="goal_weight_positive"),
            models.UniqueConstraint(fields=["goal", "course"], name="unique_goal_course_target"),
            models.UniqueConstraint(fields=["goal", "lab"], name="unique_goal_lab_target"),
            models.UniqueConstraint(fields=["goal", "skill"], name="unique_goal_skill_target"),
        ]

    def clean(self):
        if self.skill_id and not self.skill_level:
            raise ValidationError("A skill target needs a level.")
