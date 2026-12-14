"""Admin-issued, single-use, time-limited password reset codes.

Email delivery is not configured in V1, so a reset code is created by an administrator with
`issue_password_reset` and given to the user out of band. The user enters the code and chooses
a new password. A username alone can never reset a password: the code is the proof of
authorisation, and it is stored only as a SHA-256 hash.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import audit
from .models import AuditLog, PasswordResetToken


class InvalidResetCode(Exception):
    """Raised for any unusable code. The message is deliberately generic."""


def _hash(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def issue_reset_code(user, *, issued_by=None):
    """Create a new code for `user`. Earlier unused codes for that user are invalidated."""
    code = secrets.token_urlsafe(24)
    now = timezone.now()
    with transaction.atomic():
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
        PasswordResetToken.objects.create(
            user=user,
            token_hash=_hash(code),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TIMEOUT_MINUTES),
        )
        audit.record("password_reset_issued", actor=issued_by, target=user, source="admin_command")
    return code


def get_usable_token(code):
    """Return the unused, unexpired token for `code`, or raise InvalidResetCode."""
    token = PasswordResetToken.objects.select_related("user").filter(token_hash=_hash(code)).first()
    if token is None or token.used_at is not None or token.expires_at <= timezone.now():
        raise InvalidResetCode()
    if not token.user.is_active:
        raise InvalidResetCode()
    return token


def redeem_reset_code(code, new_password, *, ip_address=""):
    """Set the new password and consume the code atomically. Returns the user."""
    with transaction.atomic():
        # Lock the row so the same code cannot be redeemed twice by simultaneous requests.
        token = (
            PasswordResetToken.objects.select_for_update()
            .select_related("user")
            .filter(token_hash=_hash(code))
            .first()
        )
        now = timezone.now()
        if token is None or token.used_at is not None or token.expires_at <= now or not token.user.is_active:
            raise InvalidResetCode()

        user = token.user
        user.set_password(new_password)
        user.save(update_fields=["password"])
        # Changing the password invalidates existing sessions (Django checks the password hash).
        token.used_at = now
        token.save(update_fields=["used_at"])
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
        audit.record("password_reset_completed", actor=user, target=user, ip_address=ip_address)
    return user


def reset_attempts_blocked(ip_address):
    """Limit wrong-code attempts per IP using the audit trail, which is already append-only."""
    window_start = timezone.now() - timedelta(minutes=settings.PASSWORD_RESET_WINDOW_MINUTES)
    failures = AuditLog.objects.filter(
        action="password_reset_failed",
        ip_address=ip_address,
        created_at__gte=window_start,
    ).count()
    return failures >= settings.PASSWORD_RESET_MAX_FAILURES
