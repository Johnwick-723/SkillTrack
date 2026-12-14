from zoneinfo import available_timezones

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models

DEFAULT_TIMEZONE = "Asia/Kolkata"


def validate_timezone_name(value):
    if value not in available_timezones():
        raise ValidationError(
            f"'{value}' is not a valid IANA timezone name.",
            code="invalid_timezone",
        )


class User(AbstractUser):
    pass


class Profile(models.Model):
    class Role(models.TextChoices):
        SQUADDIE = "squaddie", "Squaddie"
        FACULTY = "faculty", "Faculty"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SQUADDIE)
    display_name = models.CharField(max_length=150, blank=True)
    timezone = models.CharField(
        max_length=64,
        default=DEFAULT_TIMEZONE,
        validators=[validate_timezone_name],
    )
    theme = models.CharField(max_length=5, choices=[("light", "Light"), ("dark", "Dark")], default="light")

    @property
    def is_faculty(self):
        return self.role == self.Role.FACULTY

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class TimezoneChange(models.Model):
    """History of timezone changes. Existing ActivityEvent dates are never rewritten."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="timezone_changes",
    )
    old_timezone = models.CharField(max_length=64)
    new_timezone = models.CharField(max_length=64)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.user.username}: {self.old_timezone} -> {self.new_timezone}"


class LoginAttempt(models.Model):
    """Every sign-in attempt. Failed attempts drive IP-level and unknown-username limits."""

    username = models.CharField(max_length=150, blank=True)
    ip_address = models.CharField(max_length=45)
    succeeded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["ip_address", "created_at"]),
            models.Index(fields=["username", "created_at"]),
        ]


class AccountLockout(models.Model):
    """Per-account failure counter and temporary lock. Row is locked during updates."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lockout",
    )
    failed_count = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)


class LoginEvent(models.Model):
    """Successful logins only. Logins are never counted as learning activity."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="login_events",
    )
    ip_address = models.CharField(max_length=45)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class AuditLog(models.Model):
    """Application-level append-only log. Rows can be inserted and read, never edited or deleted through the app."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=64)
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    ip_address = models.CharField(max_length=45, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Audit entries are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Audit entries are append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"


class PasswordResetToken(models.Model):
    """Single-use, time-limited reset code. Only a SHA-256 hash is stored, never the code."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
