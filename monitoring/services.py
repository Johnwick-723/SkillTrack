"""Monitoring, reminders and notifications.

Reminder cooldown, following the approved create-first design:
  1. Inside one transaction, claim the cooldown row with INSERT ... ON CONFLICT DO NOTHING
     (Django's bulk_create(ignore_conflicts=True); PostgreSQL uses ON CONFLICT, SQLite INSERT OR IGNORE).
  2. Lock that row with SELECT ... FOR UPDATE, so concurrent senders queue behind the first.
  3. Read the database clock (Now()) inside the same transaction.
  4. Refuse if last_sent_at is within the last 24 hours.
  5. Create the reminder and its notification, and update last_sent_at to the database time.
  6. Commit. Any failure rolls back all of it, so the cooldown never advances without a reminder.

SQLite ignores SELECT FOR UPDATE, so SQLite cannot prove the concurrency guarantee. That is verified
against PostgreSQL in Phase 10.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.functions import Now
from django.utils import timezone

from accounts import audit
from accounts.models import LoginEvent

from .models import MonitoringAssignment, Notification, Reminder, ReminderCooldown

REMINDER_COOLDOWN = timedelta(hours=24)
INACTIVITY_THRESHOLD = timedelta(days=3)
MESSAGE_MAX = 500


class MonitoringError(Exception):
    pass


class NotAuthorised(MonitoringError):
    pass


class CooldownActive(MonitoringError):
    def __init__(self, available_at):
        super().__init__("A reminder was sent recently.")
        self.available_at = available_at


def is_assigned(faculty, learner):
    return MonitoringAssignment.objects.filter(faculty=faculty, learner=learner).exists()


def assigned_learners(faculty):
    ids = MonitoringAssignment.objects.filter(faculty=faculty).values_list("learner_id", flat=True)
    return get_user_model().objects.filter(pk__in=ids).order_by("username")


def last_successful_login(learner):
    event = LoginEvent.objects.filter(user=learner).order_by("-created_at").first()
    return event.created_at if event else None


def inactivity(learner, now=None):
    """Inactive means no successful login for more than three days. Page views and failed logins do not count."""
    now = now or timezone.now()
    last = last_successful_login(learner)
    inactive = last is None or (now - last) > INACTIVITY_THRESHOLD
    return {"last_login": last, "inactive": inactive, "days": None if last is None else (now - last).days}


def _clean_message(text):
    text = (text or "").strip()
    if not text:
        raise MonitoringError("Write a message before sending.")
    if len(text) > MESSAGE_MAX:
        raise MonitoringError(f"Keep the message under {MESSAGE_MAX} characters.")
    return text


def send_reminder(faculty, learner, message):
    """Send one in-app reminder. Returns the Reminder, or raises NotAuthorised / CooldownActive."""
    if not is_assigned(faculty, learner):
        raise NotAuthorised("Reminders can only be sent to your assigned learners.")
    text = _clean_message(message)

    with transaction.atomic():
        # 1. Claim: create the row if it does not exist. Concurrent first requests both try; one wins.
        ReminderCooldown.objects.bulk_create([ReminderCooldown(recipient=learner)], ignore_conflicts=True)
        # 2. Lock the row. Other senders wait here until this transaction commits or rolls back.
        cooldown = (
            ReminderCooldown.objects.select_for_update()
            .annotate(db_now=Now())
            .get(recipient=learner)
        )
        # 3-4. Check the cooldown against the database clock, not the application clock.
        if cooldown.last_sent_at is not None and cooldown.last_sent_at + REMINDER_COOLDOWN > cooldown.db_now:
            raise CooldownActive(cooldown.last_sent_at + REMINDER_COOLDOWN)
        # 5. Create the reminder and its notification, then advance the cooldown.
        reminder = Reminder.objects.create(sent_by=faculty, recipient=learner, message=text)
        Notification.objects.create(recipient=learner, sender=faculty, reminder=reminder, message=text)
        cooldown.last_sent_at = cooldown.db_now
        cooldown.save(update_fields=["last_sent_at"])
        audit.record("reminder_sent", actor=faculty, target=reminder)
    return reminder


def next_reminder_time(learner):
    row = ReminderCooldown.objects.filter(recipient=learner).first()
    if row is None or row.last_sent_at is None:
        return None
    return row.last_sent_at + REMINDER_COOLDOWN


def reminder_history(faculty, learner):
    return Reminder.objects.filter(sent_by=faculty, recipient=learner).select_related("recipient")


def unread_count(user):
    return Notification.objects.filter(recipient=user, read_at__isnull=True).count()


def mark_read(user, notification_id):
    """Only the recipient can mark a notification read. Returns the number of rows changed."""
    return Notification.objects.filter(pk=notification_id, recipient=user, read_at__isnull=True).update(
        read_at=timezone.now()
    )


def mark_all_read(user):
    return Notification.objects.filter(recipient=user, read_at__isnull=True).update(read_at=timezone.now())
