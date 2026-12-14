from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import AccountLockout, LoginAttempt, LoginEvent, User


def current_time():
    """Single clock for rate limiting. Tests patch this function."""
    return timezone.now()


def get_client_ip(request):
    """Return the client IP.

    X-Forwarded-For is trusted only when TRUST_X_FORWARDED_FOR is on (production behind
    Render's proxy). The proxy appends the real client address, so the rightmost entry is
    used. Leftmost entries are supplied by the client and cannot be trusted.
    """
    if settings.TRUST_X_FORWARDED_FOR:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        entries = [entry.strip() for entry in forwarded.split(",") if entry.strip()]
        if entries:
            return entries[-1]
    return request.META.get("REMOTE_ADDR") or "unknown"


def _limits():
    return settings.LOGIN_RATE_LIMIT


def is_login_blocked(username, ip):
    """Return True if a sign-in attempt must be refused before checking the password.

    - IP limit: too many failed attempts from this IP in the window (any username).
    - Account limit: an existing account whose lock is still active.
    - Unknown-username limit: the same failure threshold, so responses for real and
      non-existent usernames match and account existence is not revealed.
    """
    limits = _limits()
    now = current_time()

    ip_window_start = now - timedelta(minutes=limits["IP_WINDOW_MINUTES"])
    ip_failures = LoginAttempt.objects.filter(
        ip_address=ip, succeeded=False, created_at__gte=ip_window_start
    ).count()
    if ip_failures >= limits["IP_MAX_FAILURES"]:
        return True

    if not username:
        return False

    user = User.objects.filter(username=username).first()
    if user is not None:
        lockout = AccountLockout.objects.filter(user=user).first()
        return bool(lockout and lockout.locked_until and lockout.locked_until > now)

    account_window_start = now - timedelta(minutes=limits["ACCOUNT_WINDOW_MINUTES"])
    username_failures = LoginAttempt.objects.filter(
        username=username, succeeded=False, created_at__gte=account_window_start
    ).count()
    return username_failures >= limits["ACCOUNT_MAX_FAILURES"]


def record_login_failure(username, ip):
    """Record a failed attempt. Returns True if the account or IP is now locked out."""
    limits = _limits()
    now = current_time()

    LoginAttempt.objects.create(username=username, ip_address=ip, succeeded=False)

    user = User.objects.filter(username=username).first() if username else None
    if user is not None:
        with transaction.atomic():
            # Create-first: two simultaneous first failures cannot both insert a row, because
            # the OneToOne constraint rejects the second insert and get_or_create re-reads it.
            AccountLockout.objects.get_or_create(user=user)
            # Lock the existing row so concurrent failures increment the counter one at a time.
            lockout = AccountLockout.objects.select_for_update().get(user=user)

            window = timedelta(minutes=limits["ACCOUNT_WINDOW_MINUTES"])
            if lockout.window_started_at is None or now - lockout.window_started_at > window:
                lockout.window_started_at = now
                lockout.failed_count = 0
            lockout.failed_count += 1
            if lockout.failed_count >= limits["ACCOUNT_MAX_FAILURES"]:
                lockout.locked_until = now + timedelta(minutes=limits["ACCOUNT_LOCK_MINUTES"])
            lockout.save()

    return is_login_blocked(username, ip)


def record_login_success(user, ip):
    """Clear the account's failure counter and record the login."""
    with transaction.atomic():
        LoginAttempt.objects.create(username=user.username, ip_address=ip, succeeded=True)
        AccountLockout.objects.get_or_create(user=user)
        lockout = AccountLockout.objects.select_for_update().get(user=user)
        lockout.failed_count = 0
        lockout.window_started_at = None
        lockout.locked_until = None
        lockout.save()
        LoginEvent.objects.create(user=user, ip_address=ip)
