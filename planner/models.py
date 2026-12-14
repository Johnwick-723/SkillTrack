from django.conf import settings
from django.db import models
from django.db.models import F, Q

from courses.models import Course


class PlannerBlock(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="planner_blocks",
    )
    title = models.CharField(max_length=120)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.PROTECT, related_name="planner_blocks")
    completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    is_meaningful = models.BooleanField(
        default=False,
        help_text="Set by the learner when completing. Only meaningful completed blocks count toward streaks.",
    )

    class Meta:
        ordering = ["start_at", "id"]
        indexes = [models.Index(fields=["user", "start_at"])]
        constraints = [
            models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="planner_block_ends_after_start"),
            models.CheckConstraint(
                condition=(Q(completed=True, completed_at__isnull=False) | Q(completed=False, completed_at__isnull=True)),
                name="planner_completed_at_matches_status",
            ),
        ]

    def __str__(self):
        return self.title
