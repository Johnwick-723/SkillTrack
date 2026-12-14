import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts import audit
from accounts.models import Profile
from accounts.permissions import faculty_read_only, role_required
from activity.streaks import summary as streak_summary
from activity.timeline import timeline
from courses.models import Assessment, Course
from goals.models import LearningGoal
from goals.services import evaluate_goal
from labs.models import LabSubmission
from labs.storage import StorageError, open_for_read
from roadmap import services as roadmap_services
from skills.config import LEVEL_NAMES
from skills.engine import compute
from skills.models import Skill, SkillSnapshot

from . import services
from .models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()


def _learner_or_404(faculty, pk):
    learner = get_object_or_404(User, pk=pk, profile__role=Profile.Role.SQUADDIE)
    if not services.is_assigned(faculty, learner):
        # Same response for "not assigned" and "does not exist", so the URL reveals nothing.
        raise Http404("Not found.")
    return learner


@role_required(Profile.Role.FACULTY)
@faculty_read_only()
def monitor_home(request):
    cards = []
    now = timezone.now()
    for learner in services.assigned_learners(request.user):
        cards.append({
            "learner": learner,
            "inactivity": services.inactivity(learner, now),
            "streak": streak_summary(learner)["overall"],
            "assessments": Assessment.objects.filter(user=learner).count(),
            "labs": LabSubmission.objects.filter(user=learner).values("lab_id").distinct().count(),
        })
    return render(request, "core/monitor.html", {"cards": cards})


@role_required(Profile.Role.FACULTY)
@faculty_read_only()
def learner_detail(request, pk):
    learner = _learner_or_404(request.user, pk)
    audit.record("faculty_viewed_learner", actor=request.user, target=learner, ip_address=request.META.get("REMOTE_ADDR", ""))
    now = timezone.now()

    event_type = request.GET.get("type") or None
    course_raw = request.GET.get("course") or ""
    course_id = int(course_raw) if course_raw.isdigit() else None

    courses = []
    for course in Course.objects.all():
        progress = roadmap_services.progress_for(learner, course)
        courses.append({"course": course, **progress})

    skills = []
    for skill in Skill.objects.all():
        skills.append({"skill": skill, "result": compute(learner, skill)})

    snapshots = list(SkillSnapshot.objects.filter(user=learner).select_related("skill").order_by("snapshot_date", "id"))
    series = {}
    for snap in snapshots:
        series.setdefault(snap.skill.name, []).append({"x": snap.snapshot_date.isoformat(), "y": float(snap.theory_ratio) * 100})

    goals = []
    for goal in LearningGoal.objects.filter(user=learner).exclude(status="archived"):
        goals.append({"goal": goal, "result": evaluate_goal(goal, learner)})

    context = {
        "learner": learner,
        "inactivity": services.inactivity(learner, now),
        "streaks": streak_summary(learner),
        "assessments": Assessment.objects.filter(user=learner).select_related("course").order_by("-finished_at")[:50],
        "courses": courses,
        "labs": LabSubmission.objects.filter(user=learner).select_related("lab__course").order_by("-created_at")[:50],
        "goals": goals,
        "skills": skills,
        "skill_series": series,
        "timeline": timeline(learner, event_type=event_type, course_id=course_id),
        "event_type": event_type or "",
        "course_id": course_id,
        "course_choices": Course.objects.all(),
        "kinds": [("assessment_completed", "Assessments"), ("lab_submitted", "Lab submissions"), ("planner_block_completed", "Planner blocks")],
        "reminders": services.reminder_history(request.user, learner)[:50],
        "next_reminder_at": services.next_reminder_time(learner),
        "reminder_cooldown_active": (services.next_reminder_time(learner) or now) > now,
        "levels": LEVEL_NAMES,
    }
    return render(request, "core/learner_detail.html", context)


@role_required(Profile.Role.FACULTY)
@faculty_read_only()
def learner_lab_download(request, pk, submission_id):
    """Read-only download of a learner's lab file for an assigned faculty member."""
    learner = _learner_or_404(request.user, pk)
    submission = get_object_or_404(LabSubmission.objects.select_related("lab"), pk=submission_id, user=learner)
    try:
        handle = open_for_read(submission.file_storage_key)
    except (FileNotFoundError, StorageError):
        logger.error("Missing stored file for lab submission %s", submission.pk)
        raise Http404("The file is no longer available.")
    audit.record("faculty_downloaded_submission", actor=request.user, target=submission)
    response = FileResponse(handle, as_attachment=True, filename=submission.original_filename,
                            content_type="application/octet-stream")
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


@role_required(Profile.Role.FACULTY)
@faculty_read_only(allow_writes=True)
@require_POST
def send_reminder_view(request, pk):
    """The only Faculty write endpoint. Enforces assignment, message rules and the 24-hour cooldown."""
    learner = _learner_or_404(request.user, pk)
    try:
        services.send_reminder(request.user, learner, request.POST.get("message", ""))
    except services.CooldownActive as exc:
        messages.error(request, f"A reminder was sent recently. You can send another after {exc.available_at:%d %b %Y, %H:%M}.")
    except services.MonitoringError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Reminder sent to {learner.username}.")
    return redirect("learner_detail", pk=learner.pk)


# ---- Notifications (both roles; each user sees only their own)

@login_required
def notifications_list(request):
    items = Notification.objects.filter(recipient=request.user).select_related("sender")[:100]
    return render(request, "monitoring/notifications.html", {"items": items, "unread": services.unread_count(request.user)})


@login_required
@require_POST
def notification_read(request, pk):
    services.mark_read(request.user, pk)  # other users' notifications match nothing
    return redirect(request.POST.get("next") or "notifications")


@login_required
@require_POST
def notifications_read_all(request):
    services.mark_all_read(request.user)
    return redirect("notifications")


@role_required(Profile.Role.SQUADDIE)
def activity_page(request):
    event_type = request.GET.get("type") or None
    course_raw = request.GET.get("course") or ""
    course_id = int(course_raw) if course_raw.isdigit() else None
    return render(request, "core/activity.html", {
        "rows": timeline(request.user, event_type=event_type, course_id=course_id),
        "event_type": event_type or "",
        "course_id": course_id,
        "course_choices": Course.objects.all(),
        "kinds": [("assessment_completed", "Assessments"), ("lab_submitted", "Lab submissions"), ("planner_block_completed", "Planner blocks")],
    })
