from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from courses.models import Course
from planner.models import PlannerBlock
from planner.services import complete_block, reopen_block

from .models import ActivityEvent, StreakRecord
from .streaks import compute_streak, eligible_events, live_streak, recalculate, summary

User = get_user_model()
D = date(2026, 12, 10)


class PureStreakRuleTests(TestCase):
    def test_no_events_is_zero(self):
        info = compute_streak([], D)
        self.assertEqual((info.current, info.longest, info.last_active_on), (0, 0, None))

    def test_consecutive_days_build_a_run(self):
        info = compute_streak([D - timedelta(days=i) for i in range(4)], D)
        self.assertEqual((info.current, info.longest), (4, 4))

    def test_multiple_events_on_one_day_count_once(self):
        info = compute_streak([D, D, D, D - timedelta(days=1)], D)
        self.assertEqual(info.current, 2)

    def test_gap_breaks_the_current_run_but_not_the_longest(self):
        dates = [D - timedelta(days=d) for d in [0, 1, 2, 5, 6, 7, 8]]
        info = compute_streak(dates, D)
        self.assertEqual(info.current, 3)
        self.assertEqual(info.longest, 4)

    def test_yesterday_keeps_current_streak_alive_until_today_is_over(self):
        info = compute_streak([D - timedelta(days=1), D - timedelta(days=2)], D)
        self.assertEqual(info.current, 2)

    def test_two_days_without_activity_resets_current_to_zero(self):
        info = compute_streak([D - timedelta(days=2), D - timedelta(days=3)], D)
        self.assertEqual(info.current, 0)
        self.assertEqual(info.longest, 2)
        self.assertEqual(info.last_active_on, D - timedelta(days=2))

    def test_month_and_year_boundaries_are_consecutive(self):
        dates = [date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)]
        self.assertEqual(compute_streak(dates, date(2027, 1, 2)).current, 3)


class StreakIntegrationTests(TestCase):
    def setUp(self):
        global D
        self.user = User.objects.create_user(username="Giri", password="x")
        self.user.profile.timezone = "Asia/Kolkata"
        self.user.profile.save()
        # Anchor every test to the learner's real local today, so results do not depend on when they run.
        from activity.streaks import today_for
        D = today_for(self.user)
        self.core = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.net = Course.objects.create(name="Networks", slug="networks", order=2)
        self.n = 0

    def event(self, day, course=None, kind=ActivityEvent.Type.LAB):
        self.n += 1
        return ActivityEvent.objects.create(
            user=self.user, event_type=kind, source_type="test", source_id=self.n,
            course=course, occurred_on=day,
        )

    def test_overall_streak_recalculates_from_events(self):
        for i in range(3):
            self.event(D - timedelta(days=i), self.core)
        recalculate(self.user)
        record = StreakRecord.objects.get(user=self.user, scope_course=None)
        self.assertEqual((record.current_streak, record.longest_streak), (3, 3))
        self.assertEqual(record.last_active_on, D - timedelta(days=0))

    def test_recalculation_is_idempotent(self):
        self.event(D, self.core)
        recalculate(self.user)
        recalculate(self.user)
        recalculate(self.user)
        self.assertEqual(StreakRecord.objects.filter(user=self.user).count(), 2)

    def test_course_streaks_are_separate_from_overall(self):
        self.event(D, self.core)
        self.event(D - timedelta(days=1), self.net)
        self.event(D - timedelta(days=2), self.core)
        recalculate(self.user)
        core = StreakRecord.objects.get(user=self.user, scope_course=self.core)
        net = StreakRecord.objects.get(user=self.user, scope_course=self.net)
        overall = StreakRecord.objects.get(user=self.user, scope_course=None)
        self.assertEqual(overall.current_streak, 3)
        self.assertEqual(core.current_streak, 1)
        self.assertEqual(net.current_streak, 1)

    def test_planner_block_without_course_contributes_only_to_overall(self):
        start = timezone.now() - timedelta(days=1)
        block = PlannerBlock.objects.create(user=self.user, title="Free study", start_at=start,
                                            end_at=start + timedelta(hours=1))
        complete_block(block, is_meaningful=True)
        recalculate(self.user)
        self.assertEqual(StreakRecord.objects.get(user=self.user, scope_course=None).current_streak, 1)
        self.assertFalse(StreakRecord.objects.filter(user=self.user, scope_course__isnull=False).exists())

    def test_reopened_planner_block_stops_counting_but_event_is_kept(self):
        start = timezone.now() - timedelta(days=1)
        block = PlannerBlock.objects.create(user=self.user, title="Core", start_at=start,
                                            end_at=start + timedelta(hours=1), course=self.core)
        complete_block(block, is_meaningful=True)
        self.assertEqual(live_streak(self.user).current, 1)
        reopen_block(block)
        self.assertEqual(live_streak(self.user).current, 0)
        self.assertEqual(ActivityEvent.objects.filter(event_type="planner_block_completed").count(), 1)
        self.assertEqual(StreakRecord.objects.get(user=self.user, scope_course=None).current_streak, 0)

    def test_non_meaningful_planner_completion_does_not_count(self):
        start = timezone.now() - timedelta(days=1)
        block = PlannerBlock.objects.create(user=self.user, title="Light", start_at=start,
                                            end_at=start + timedelta(hours=1))
        complete_block(block, is_meaningful=False)
        self.assertEqual(live_streak(self.user).current, 0)

    def test_eligibility_excludes_planner_events_whose_block_is_gone_or_open(self):
        ActivityEvent.objects.create(user=self.user, event_type="planner_block_completed",
                                     source_type="planner_block", source_id=999, occurred_on=D)
        self.assertEqual(eligible_events(self.user), [])

    def test_summary_lists_courses_that_have_activity(self):
        self.event(D, self.core)
        names = [row["course"].name for row in summary(self.user)["courses"]]
        self.assertEqual(names, ["Core Python"])

    def test_same_source_cannot_create_two_events(self):
        self.event(D, self.core)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ActivityEvent.objects.create(user=self.user, event_type="lab_submitted", source_type="test",
                                             source_id=self.n, occurred_on=D)

    def test_streak_record_scope_constraints(self):
        StreakRecord.objects.create(user=self.user, scope_course=None)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StreakRecord.objects.create(user=self.user, scope_course=None)
        StreakRecord.objects.create(user=self.user, scope_course=self.core)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StreakRecord.objects.create(user=self.user, scope_course=self.core)

    def test_longest_cannot_be_below_current(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StreakRecord.objects.create(user=self.user, scope_course=None, current_streak=5, longest_streak=2)


class TimezoneBoundaryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="Giri", password="x")
        self.user.profile.timezone = "Asia/Kolkata"
        self.user.profile.save()

    def test_todays_date_uses_the_learners_timezone(self):
        from activity.streaks import today_for
        from datetime import datetime
        from zoneinfo import ZoneInfo
        # 20:00 UTC on 10 Dec is already 11 Dec in Kolkata (UTC+5:30)
        moment = datetime(2026, 12, 10, 20, 0, tzinfo=ZoneInfo("UTC"))
        with patch("django.utils.timezone.now", return_value=moment):
            self.assertEqual(today_for(self.user), date(2026, 12, 11))

    def test_changing_timezone_does_not_rewrite_stored_dates(self):
        event = ActivityEvent.objects.create(user=self.user, event_type="lab_submitted", source_type="t",
                                             source_id=1, occurred_on=date(2026, 12, 1))
        self.user.profile.timezone = "America/Los_Angeles"
        self.user.profile.save()
        event.refresh_from_db()
        self.assertEqual(event.occurred_on, date(2026, 12, 1))

    def test_timezone_change_affects_today_for_future_checks(self):
        from activity.streaks import today_for
        from datetime import datetime
        from zoneinfo import ZoneInfo
        moment = datetime(2026, 12, 10, 3, 0, tzinfo=ZoneInfo("UTC"))
        with patch("django.utils.timezone.now", return_value=moment):
            kolkata = today_for(self.user)
            self.user.profile.timezone = "America/Los_Angeles"
            self.user.profile.save()
            los_angeles = today_for(self.user)
        self.assertEqual(kolkata, date(2026, 12, 10))
        self.assertEqual(los_angeles, date(2026, 12, 9))
