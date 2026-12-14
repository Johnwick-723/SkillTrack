from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import Q

from courses.models import Course


class Lab(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="labs")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    # Schema addition: the completion checklist each submission must tick.
    checklist = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["course__order", "order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["course", "title"], name="unique_lab_title_per_course"),
        ]

    def __str__(self):
        return self.title


class LabSubmission(models.Model):
    """One uploaded file plus the learner's self-attestation. Append-only.

    A resubmission is a new row whose `supersedes` points at the previous one. Nothing is
    edited or deleted, so the full history stays visible. Labs are self-attested, never verified.
    """

    class Status(models.TextChoices):
        SELF_ATTESTED = "self_attested", "Self-attested"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lab_submissions")
    lab = models.ForeignKey(Lab, on_delete=models.PROTECT, related_name="submissions")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SELF_ATTESTED, editable=False)
    file_storage_key = models.CharField(max_length=32, unique=True)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    checksum_sha256 = models.CharField(max_length=64)
    checklist = models.JSONField(default=dict)
    implementation_notes = models.TextField()
    supersedes = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="superseded_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(size_bytes__gt=0), name="lab_upload_not_empty"),
            models.CheckConstraint(condition=Q(status="self_attested"), name="lab_status_is_self_attested"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Lab submissions are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Lab submissions are append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.lab} · {self.original_filename}"
