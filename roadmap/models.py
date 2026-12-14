from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from courses.models import Course, Difficulty


class Topic(models.Model):
    """A node in a course roadmap. Structure only: no lesson content in V1."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="topics")
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
    )
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    # Assumption pending confirmation: a completed assessment at this difficulty
    # suggests marking this topic as completed. Blank means no suggestions.
    checkpoint_difficulty = models.CharField(
        max_length=10, choices=Difficulty.choices, blank=True, default=""
    )

    class Meta:
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["course", "parent"])]

    def clean(self):
        if self.parent_id:
            if self.parent_id == self.pk:
                raise ValidationError("A topic cannot be its own parent.")
            if self.parent.course_id != self.course_id:
                raise ValidationError("A parent topic must belong to the same course.")
            ancestor = self.parent
            while ancestor is not None:
                if ancestor.pk == self.pk:
                    raise ValidationError("Topic parents cannot form a loop.")
                ancestor = ancestor.parent

    def __str__(self):
        return self.title


class TopicStatus(models.Model):
    class State(models.TextChoices):
        COMPLETED = "completed", "Completed"
        ONGOING = "ongoing", "Ongoing"
        UPCOMING = "upcoming", "Upcoming"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="topic_statuses",
    )
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="statuses")
    status = models.CharField(max_length=10, choices=State.choices, default=State.UPCOMING)
    # Only "completed" can be suggested, and only by the system. Blank means no suggestion.
    suggested_status = models.CharField(max_length=10, blank=True, default="")
    suggestion_reason = models.CharField(max_length=200, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "topic"], name="one_topic_status_per_user"),
            models.CheckConstraint(
                condition=Q(status__in=["completed", "ongoing", "upcoming"]),
                name="topic_status_is_valid",
            ),
            models.CheckConstraint(
                condition=Q(suggested_status="") | Q(suggested_status="completed"),
                name="suggestion_is_completed_or_empty",
            ),
        ]

    def __str__(self):
        return f"{self.user} · {self.topic} · {self.status}"
