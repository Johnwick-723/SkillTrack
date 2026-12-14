"""Streak calculation.

Eligible events are ActivityEvents whose source still qualifies:
- assessments and lab submissions: always eligible once recorded;
- planner completions: eligible only while the block is currently completed AND meaningful.
Reopened blocks therefore stop counting, but their historical event rows are never deleted.

A streak is a run of consecutive local calendar dates, each containing at least one eligible event.
Several events on one day count once. The current streak is alive if the last eligible date is
today or yesterday (in the learner's current timezone), so a day that is not yet over does not break it.
"""
from dataclasses import dataclass
from datetime import date

from django.db import transaction
from django.utils import timezone

from courses.models import Course
from planner.models import PlannerBlock

from .models import ActivityEvent, StreakRecord
from .services import local_date


@dataclass(frozen=True)
class StreakInfo:
    current: int
    longest: int
    last_active_on: date | None


def eligible_events(user, course_id=None):
    qs = ActivityEvent.objects.filter(user=user)
    if course_id is not None:
        qs = qs.filter(course_id=course_id)
    events = list(qs.values("id", "event_type", "source_id", "occurred_on", "course_id"))
    planner_ids = [e["source_id"] for e in events if e["event_type"] == ActivityEvent.Type.PLANNER]
    counted = set(
        PlannerBlock.objects.filter(user=user, pk__in=planner_ids, completed=True, is_meaningful=True)
        .values_list("pk", flat=True)
    )
    return [
        e for e in events
        if e["event_type"] != ActivityEvent.Type.PLANNER or e["source_id"] in counted
    ]


def compute_streak(dates, today):
    days = sorted(set(dates))
    if not days:
        return StreakInfo(0, 0, None)
    longest = run = 1
    for previous, current in zip(days, days[1:]):
        run = run + 1 if (current - previous).days == 1 else 1
        longest = max(longest, run)
    last = days[-1]
    current_run = 0
    if (today - last).days <= 1:
        current_run = 1
        index = len(days) - 1
        while index > 0 and (days[index] - days[index - 1]).days == 1:
            current_run += 1
            index -= 1
    return StreakInfo(current_run, longest, last)


def today_for(user):
    return local_date(user, timezone.now())


def live_streak(user, course_id=None):
    events = eligible_events(user, course_id)
    return compute_streak([e["occurred_on"] for e in events], today_for(user))


def recalculate(user):
    """Rewrite StreakRecord rows from eligible events. Called after any event or planner change."""
    today = today_for(user)
    with transaction.atomic():
        events = eligible_events(user)
        info = compute_streak([e["occurred_on"] for e in events], today)
        StreakRecord.objects.update_or_create(
            user=user, scope_course=None,
            defaults={"current_streak": info.current, "longest_streak": info.longest,
                      "last_active_on": info.last_active_on},
        )
        course_ids = {e["course_id"] for e in events if e["course_id"]}
        course_ids |= set(
            StreakRecord.objects.filter(user=user, scope_course__isnull=False)
            .values_list("scope_course_id", flat=True)
        )
        for course_id in course_ids:
            course_events = [e for e in events if e["course_id"] == course_id]
            course_info = compute_streak([e["occurred_on"] for e in course_events], today)
            StreakRecord.objects.update_or_create(
                user=user, scope_course=Course.objects.get(pk=course_id),
                defaults={"current_streak": course_info.current, "longest_streak": course_info.longest,
                          "last_active_on": course_info.last_active_on},
            )


def summary(user):
    """Live overall and per-course streaks for display. Does not write."""
    overall = live_streak(user)
    course_rows = []
    for course in Course.objects.all().order_by("order", "name"):
        info = live_streak(user, course.pk)
        if info.last_active_on or info.longest:
            course_rows.append({"course": course, "info": info})
    return {"overall": overall, "courses": course_rows}
