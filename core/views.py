import math

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.models import Profile
from accounts.permissions import faculty_read_only, role_required
from courses.models import Assessment, Course, Difficulty
from roadmap import services as roadmap_services

# Sections not yet built. Each renders a visual workspace with no data.
WORKSPACES = {}

HOUR_LABELS = ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"]
WEEK_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return redirect("login")


def _learner_summary(user):
    """Counts from existing records only. Zero is shown honestly when nothing exists yet."""
    attempts = Assessment.objects.filter(user=user)
    total_topics = sum(
        roadmap_services.progress_for(user, course)["total"] for course in Course.objects.all()
    )
    completed_topics = sum(
        roadmap_services.progress_for(user, course)["completed"] for course in Course.objects.all()
    )
    from labs.models import LabSubmission

    return {
        "labs_done": LabSubmission.objects.filter(user=user).values("lab_id").distinct().count(),
        "course_count": Course.objects.count(),
        "attempt_count": attempts.count(),
        "passed_count": attempts.filter(passed=True).count(),
        "completed_topics": completed_topics,
        "total_topics": total_topics,
        "recent": attempts.select_related("course")[:4],
    }


@login_required
def dashboard(request):
    profile = getattr(request.user, "profile", None)
    if profile is not None and profile.is_faculty:
        return render(request, "core/dashboard.html", {"profile": profile})
    return render(
        request,
        "core/dashboard.html",
        {"profile": profile, "summary": _learner_summary(request.user)},
    )


@role_required(Profile.Role.SQUADDIE)
def progress(request):
    courses = []
    for course in Course.objects.all():
        stats = roadmap_services.progress_for(request.user, course)
        percent = round(100 * stats["completed"] / stats["total"]) if stats["total"] else 0
        courses.append({"course": course, "percent": percent, **stats})
    attempts = list(Assessment.objects.filter(user=request.user).select_related("course")[:10])
    chronological = list(reversed(attempts))
    from activity.streaks import summary as streak_summary
    from goals.services import evaluate_goal
    from goals.models import LearningGoal

    goal_rows = [
        {"goal": goal, "result": evaluate_goal(goal, request.user)}
        for goal in LearningGoal.objects.filter(user=request.user).exclude(status="archived")
    ]
    topics_total = sum(item["total"] for item in courses)
    topics_completed = sum(item["completed"] for item in courses)
    return render(
        request,
        "core/progress.html",
        {
            "courses": courses,
            "attempts": attempts,
            "chart": _spark_points(chronological),
            "topics_total": topics_total,
            "topics_completed": topics_completed,
            "goal_rows": goal_rows,
            "streaks": streak_summary(request.user),
        },
    )


def _spark_points(attempts, width=640, height=120, pad=8):
    """Points for the score trend. Empty when there are no attempts, so nothing is drawn."""
    if not attempts:
        return None
    count = len(attempts)
    step = (width - 2 * pad) / max(count - 1, 1)
    points = []
    for index, attempt in enumerate(attempts):
        x = pad + index * step if count > 1 else width / 2
        y = pad + (height - 2 * pad) * (1 - float(attempt.score_percent) / 100)
        points.append({"x": round(x, 1), "y": round(y, 1), "score": attempt.score_percent})
    line = " ".join(f"{p['x']},{p['y']}" for p in points)
    area = f"{pad},{height - pad} " + line + f" {points[-1]['x']},{height - pad}"
    return {"points": points, "line": line, "area": area, "width": width, "height": height}


@role_required(Profile.Role.SQUADDIE)
def workspace(request, section):
    template, title, phase = WORKSPACES[section]
    return render(
        request,
        f"core/{template}",
        {"title": title, "phase": phase, "hours": HOUR_LABELS, "days": WEEK_DAYS},
    )
