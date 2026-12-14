from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import ActivityEvent


def local_date(user, moment=None):
    """Calendar date for `moment` in the user's timezone. Changing the timezone never rewrites stored dates."""
    moment = moment or timezone.now()
    profile = getattr(user, "profile", None)
    zone = ZoneInfo(profile.timezone) if profile else ZoneInfo("Asia/Kolkata")
    return moment.astimezone(zone).date()


def record_event(user, event_type, source_type, source_id, course=None, moment=None):
    """Create the event for a qualifying action, or return the existing one. Returns (event, created).

    After a new event, streaks and skill snapshots are recalculated for the user, inside the same
    transaction as the qualifying action.
    """
    event, created = _create_event(user, event_type, source_type, source_id, course, moment)
    if created:
        from skills.snapshots import record_snapshots
        from .streaks import recalculate

        recalculate(user)
        record_snapshots(user, event.occurred_on)
    return event, created


def _create_event(user, event_type, source_type, source_id, course, moment):
    return ActivityEvent.objects.get_or_create(
        event_type=event_type,
        source_type=source_type,
        source_id=source_id,
        defaults={
            "user": user,
            "course": course,
            "occurred_on": local_date(user, moment),
        },
    )
