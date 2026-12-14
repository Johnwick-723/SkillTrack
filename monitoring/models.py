from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import F, Q


class MonitoringAssignment(models.Model):
    """The only relationship that allows Faculty to see a learner's records or send them reminders."""

    faculty = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="monitoring_assignments")
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="monitored_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["faculty", "learner"], name="unique_monitoring_assignment"),
            models.CheckConstraint(condition=~Q(faculty=F("learner")), name="monitor_not_self"),
        ]


class ReminderCooldown(models.Model):
    """One row per recipient. Claimed with INSERT ... ON CONFLICT DO NOTHING, then locked with SELECT FOR UPDATE."""

    recipient = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reminder_cooldown")
    last_sent_at = models.DateTimeField(null=True, blank=True)


class Reminder(models.Model):
    """A reminder Faculty sent. Immutable: history can be read but never edited or deleted."""

    class Status(models.TextChoices):
        DELIVERED_IN_APP = "delivered_in_app", "Delivered in app"

    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reminders_sent")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reminders_received")
    message = models.CharField(max_length=500)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.DELIVERED_IN_APP, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Reminders are historical and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Reminders are historical and cannot be deleted.")


class Notification(models.Model):
    """In-app notification. Only `read_at` may change, and only through the service layer."""

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notifications_sent")
    reminder = models.ForeignKey(Reminder, null=True, blank=True, on_delete=models.PROTECT, related_name="notifications")
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["recipient", "read_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Notifications are immutable; use mark_read.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Notifications cannot be deleted.")
