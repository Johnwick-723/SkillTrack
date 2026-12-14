from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from activity.models import ActivityEvent
from activity.services import record_event


class BlockError(Exception):
    """Learner-facing reason an operation was refused."""


def _zone(user):
    return ZoneInfo(user.profile.timezone)


def validate_window(start_at, end_at):
    if end_at <= start_at:
        raise BlockError("The block must end after it starts.")
    if end_at - start_at > timedelta(hours=12):
        raise BlockError("A single block can be at most 12 hours long.")


@transaction.atomic
def complete_block(block, *, is_meaningful):
    """Mark a block completed. Only meaningful completions create an activity event.

    Re-completing a block reuses its existing event (get_or_create), so the same block
    never produces two events.
    """
    if block.completed:
        raise BlockError("This block is already completed.")
    block.completed = True
    block.completed_at = timezone.now()
    block.is_meaningful = bool(is_meaningful)
    block.save(update_fields=["completed", "completed_at", "is_meaningful"])
    if block.is_meaningful:
        record_event(
            block.user,
            ActivityEvent.Type.PLANNER,
            "planner_block",
            block.pk,
            course=block.course,
        )
    else:
        from activity.streaks import recalculate
        recalculate(block.user)
    return block


@transaction.atomic
def reopen_block(block):
    if not block.completed:
        raise BlockError("This block is not completed.")
    block.completed = False
    block.completed_at = None
    block.save(update_fields=["completed", "completed_at"])
    # The block's event stays in history, but it no longer qualifies, so streaks must be recalculated.
    from activity.streaks import recalculate
    recalculate(block.user)
    return block


def delete_block(block):
    if block.completed:
        raise PermissionDenied("Completed blocks are kept as part of your activity record.")
    block.delete()


def week_bounds(user, day):
    """Monday 00:00 to next Monday 00:00 in the user's timezone, returned as aware datetimes."""
    zone = _zone(user)
    monday = day - timedelta(days=day.weekday())
    start = datetime.combine(monday, time.min, tzinfo=zone)
    return start, start + timedelta(days=7), monday
