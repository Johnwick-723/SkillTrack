from django.conf import settings
from django.db import models

from courses.models import Course


class ActivityEvent(models.Model):
    """One record per qualifying action. Streaks (Phase 7) are derived from these rows.

    Logins and page views never create events. Each source produces at most one event,
    enforced by the unique constraint below, so retries and repeated actions cannot double count.
    """

    class Type(models.TextChoices):
        ASSESSMENT = "assessment_completed", "Assessment completed"
        LAB = "lab_submitted", "Lab submitted"
        PLANNER = "planner_block_completed", "Planner block completed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="activity_events",
    )
    event_type = models.CharField(max_length=32, choices=Type.choices)
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    source_type = models.CharField(max_length=32)
    source_id = models.PositiveBigIntegerField()
    occurred_on = models.DateField(help_text="Calendar date in the user's timezone when the event was recorded.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_on", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["event_type", "source_type", "source_id"],
                name="one_activity_event_per_source",
            ),
        ]
        indexes = [models.Index(fields=["user", "occurred_on"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Activity events are immutable once recorded.")
        super().save(*args, **kwargs)


class StreakRecord(models.Model):
    """Stored streak state. Recalculated from eligible ActivityEvents, never incremented blindly.

    scope_course is NULL for the overall streak and set for a course streak. Two partial unique
    indexes keep one record per user for overall and one per (user, course), which a plain unique
    constraint cannot do because NULLs are distinct.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="streak_records")
    scope_course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_active_on = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=models.Q(scope_course__isnull=True),
                name="one_overall_streak_per_user",
            ),
            models.UniqueConstraint(
                fields=["user", "scope_course"], condition=models.Q(scope_course__isnull=False),
                name="one_course_streak_per_user",
            ),
            models.CheckConstraint(
                condition=models.Q(current_streak__lte=models.F("longest_streak")),
                name="current_streak_not_above_longest",
            ),
        ]
