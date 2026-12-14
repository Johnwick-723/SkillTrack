from django.conf import settings
from django.db import models
from django.utils import timezone
from django.db.models import Q

from courses.models import Course, Difficulty
from labs.models import Lab


class Skill(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SkillLink(models.Model):
    """Maps a skill to either one course tier (theory) or one lab (practical evidence)."""

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="links")
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices, blank=True, default="")
    lab = models.ForeignKey(Lab, null=True, blank=True, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(course__isnull=False, lab__isnull=True) & ~Q(difficulty="")
                    | Q(lab__isnull=False, course__isnull=True, difficulty="")
                ),
                name="skill_link_is_course_tier_or_lab",
            ),
            models.UniqueConstraint(fields=["skill", "course", "difficulty"], name="unique_skill_course_tier"),
            models.UniqueConstraint(fields=["skill", "lab"], name="unique_skill_lab"),
        ]


def _today():
    return timezone.now().date()


class SkillSnapshot(models.Model):
    """Historical record of a calculated skill result, one per skill per learner per local date.

    Snapshots are written by the engine, never typed in. They are immutable: an existing row for a
    date is never overwritten, and a new one can only be created for a date that has none.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="skill_snapshots")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="snapshots")
    snapshot_date = models.DateField(default=_today)
    theory_points = models.DecimalField(max_digits=7, decimal_places=2)
    practical_points = models.DecimalField(max_digits=7, decimal_places=2)
    theory_ratio = models.DecimalField(max_digits=6, decimal_places=4)
    level = models.CharField(max_length=20)
    computed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["snapshot_date", "id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "skill", "snapshot_date"], name="one_snapshot_per_skill_per_day"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Skill snapshots are historical and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Skill snapshots are historical and cannot be deleted.")
