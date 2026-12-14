import time

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import DatabaseError, connection
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .forms import (
    AccountForm,
    LearningTaskForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    SkillForm,
)
from .models import ActivityLog, LearningTask, Profile, Skill
from .services import build_dashboard_stats, log_activity, task_querysets

PLANNER_FILTERS = [
    ("all", "All"),
    ("pending", "Open"),
    ("upcoming", "Upcoming"),
    ("overdue", "Overdue"),
    ("completed", "Completed"),
]


# ---------------------------------------------------------------- authentication

def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return redirect("login")


class SkillTrackLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            Profile.objects.get_or_create(user=user)
            login(request, user)
            log_activity(user, "Created your SkillTrack account")
            messages.success(request, f"Welcome to SkillTrack, {user.username}!")
            return redirect("dashboard")
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


# ---------------------------------------------------------------- dashboard

@login_required
def dashboard(request):
    stats = build_dashboard_stats(request.user)
    groups = task_querysets(request.user)

    recent_activities = ActivityLog.objects.filter(user=request.user).select_related("skill", "task")[:8]
    attention_tasks = list(groups["overdue"].select_related("skill")[:5]) + list(
        groups["upcoming"].select_related("skill")[:5]
    )

    chart_data = {
        "labels": ["Not Started", "Learning", "Completed"],
        "values": [
            stats["not_started_skills"],
            stats["learning_skills"],
            stats["completed_skills"],
        ],
    }

    return render(
        request,
        "tracker/dashboard.html",
        {
            "stats": stats,
            "recent_activities": recent_activities,
            "attention_tasks": attention_tasks,
            "chart_data": chart_data,
        },
    )


# ---------------------------------------------------------------- profile

@login_required
def profile_view(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        account_form = AccountForm(request.POST, instance=request.user)
        profile_form = ProfileForm(request.POST, instance=profile)
        if account_form.is_valid() and profile_form.is_valid():
            account_form.save()
            profile_form.save()
            log_activity(request.user, "Updated your profile")
            messages.success(request, "Profile updated.")
            return redirect("profile")
        messages.error(request, "Please correct the highlighted fields.")
    else:
        account_form = AccountForm(instance=request.user)
        profile_form = ProfileForm(instance=profile)

    return render(
        request,
        "tracker/profile.html",
        {"account_form": account_form, "profile_form": profile_form},
    )


# ---------------------------------------------------------------- skills

@login_required
def skill_list(request):
    skills = Skill.objects.filter(owner=request.user)

    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if query:
        skills = skills.filter(Q(name__icontains=query) | Q(category__icontains=query))
    if status in Skill.Status.values:
        skills = skills.filter(status=status)

    return render(
        request,
        "tracker/skills/list.html",
        {
            "skills": skills,
            "query": query,
            "status": status,
            "status_choices": Skill.Status.choices,
        },
    )


@login_required
def skill_create(request):
    if request.method == "POST":
        form = SkillForm(request.POST, user=request.user)
        if form.is_valid():
            skill = form.save(commit=False)
            skill.owner = request.user
            skill.save()
            log_activity(request.user, f"Added skill '{skill.name}'", skill=skill)
            messages.success(request, f"Skill '{skill.name}' created.")
            return redirect("skill_list")
    else:
        form = SkillForm(user=request.user)

    return render(
        request,
        "tracker/form_page.html",
        {
            "form": form,
            "title": "Add a skill",
            "submit_label": "Create skill",
            "cancel_url": reverse("skill_list"),
        },
    )


@login_required
def skill_update(request, pk):
    skill = get_object_or_404(Skill, pk=pk, owner=request.user)
    old_status = skill.status

    if request.method == "POST":
        form = SkillForm(request.POST, instance=skill, user=request.user)
        if form.is_valid():
            skill = form.save()
            if skill.status != old_status:
                message = f"Changed '{skill.name}' to {skill.get_status_display()}"
            else:
                message = f"Updated skill '{skill.name}'"
            log_activity(request.user, message, skill=skill)
            messages.success(request, f"Skill '{skill.name}' updated.")
            return redirect("skill_list")
    else:
        form = SkillForm(instance=skill, user=request.user)

    return render(
        request,
        "tracker/form_page.html",
        {
            "form": form,
            "title": f"Edit '{skill.name}'",
            "submit_label": "Save changes",
            "cancel_url": reverse("skill_list"),
        },
    )


@login_required
def skill_delete(request, pk):
    skill = get_object_or_404(Skill, pk=pk, owner=request.user)

    if request.method == "POST":
        name = skill.name
        skill.delete()
        log_activity(request.user, f"Deleted skill '{name}'")
        messages.success(request, f"Skill '{name}' deleted.")
        return redirect("skill_list")

    return render(
        request,
        "tracker/confirm_delete.html",
        {
            "object_label": "skill",
            "object_name": skill.name,
            "detail": "Tasks linked to this skill will be kept as general tasks.",
            "cancel_url": reverse("skill_list"),
        },
    )


# ---------------------------------------------------------------- learning planner

@login_required
def planner_list(request):
    groups = task_querysets(request.user)
    current = request.GET.get("status", "all")
    if current not in groups:
        current = "all"

    tasks = groups[current].select_related("skill")
    tabs = [
        {"key": key, "label": label, "count": groups[key].count()}
        for key, label in PLANNER_FILTERS
    ]

    return render(
        request,
        "tracker/planner/list.html",
        {
            "tasks": tasks,
            "current": current,
            "tabs": tabs,
            "today": timezone.localdate(),
        },
    )


@login_required
def task_create(request):
    if request.method == "POST":
        form = LearningTaskForm(request.POST, user=request.user)
        if form.is_valid():
            task = form.save(commit=False)
            task.owner = request.user
            task.save()
            log_activity(request.user, f"Planned task '{task.title}'", skill=task.skill, task=task)
            messages.success(request, f"Task '{task.title}' added to the planner.")
            return redirect("planner")
    else:
        initial = {}
        preset_skill = request.GET.get("skill")
        if preset_skill and Skill.objects.filter(owner=request.user, pk=preset_skill).exists():
            initial["skill"] = preset_skill
        form = LearningTaskForm(user=request.user, initial=initial)

    return render(
        request,
        "tracker/form_page.html",
        {
            "form": form,
            "title": "Plan a learning task",
            "submit_label": "Add task",
            "cancel_url": reverse("planner"),
        },
    )


@login_required
def task_update(request, pk):
    task = get_object_or_404(LearningTask, pk=pk, owner=request.user)

    if request.method == "POST":
        form = LearningTaskForm(request.POST, instance=task, user=request.user)
        if form.is_valid():
            task = form.save()
            log_activity(request.user, f"Updated task '{task.title}'", skill=task.skill, task=task)
            messages.success(request, f"Task '{task.title}' updated.")
            return redirect("planner")
    else:
        form = LearningTaskForm(instance=task, user=request.user)

    return render(
        request,
        "tracker/form_page.html",
        {
            "form": form,
            "title": f"Edit '{task.title}'",
            "submit_label": "Save changes",
            "cancel_url": reverse("planner"),
        },
    )


@login_required
def task_delete(request, pk):
    task = get_object_or_404(LearningTask, pk=pk, owner=request.user)

    if request.method == "POST":
        title = task.title
        task.delete()
        log_activity(request.user, f"Deleted task '{title}'")
        messages.success(request, f"Task '{title}' deleted.")
        return redirect("planner")

    return render(
        request,
        "tracker/confirm_delete.html",
        {
            "object_label": "task",
            "object_name": task.title,
            "detail": "This cannot be undone.",
            "cancel_url": reverse("planner"),
        },
    )


@login_required
@require_POST
def task_toggle(request, pk):
    task = get_object_or_404(LearningTask, pk=pk, owner=request.user)

    if task.is_completed:
        task.mark_pending()
        message = f"Reopened task '{task.title}'"
        messages.info(request, f"Task '{task.title}' marked as open again.")
    else:
        task.mark_completed()
        message = f"Completed task '{task.title}'"
        messages.success(request, f"Nice work! '{task.title}' is complete.")
    task.save()
    log_activity(request.user, message, skill=task.skill, task=task)

    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("planner")


# ---------------------------------------------------------------- progress reports

@login_required
def progress_report(request):
    stats = build_dashboard_stats(request.user)
    skills = list(Skill.objects.filter(owner=request.user).order_by("name"))
    groups = task_querysets(request.user)

    completed_history = groups["completed"].select_related("skill").order_by("-completed_at", "-id")[:25]
    timeline = ActivityLog.objects.filter(user=request.user).select_related("skill", "task")[:30]

    chart_data = {
        "skills": {
            "labels": [skill.name for skill in skills],
            "values": [skill.progress for skill in skills],
        },
        "tasks": {
            "labels": ["Completed", "On track", "Overdue"],
            "values": [
                stats["completed_tasks"],
                stats["on_track_tasks"],
                stats["overdue_tasks"],
            ],
        },
    }

    return render(
        request,
        "tracker/progress.html",
        {
            "stats": stats,
            "skills": skills,
            "completed_history": completed_history,
            "timeline": timeline,
            "chart_data": chart_data,
        },
    )


# ---------------------------------------------------------------- networking / system status

@login_required
def system_status(request):
    return render(request, "tracker/status.html")


@require_GET
def health_check(request):
    """
    Lightweight endpoint used by the System Status page. It reports whether
    Django can reach the database and how long the server took to respond.
    """
    started = time.perf_counter()
    database_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        database_ok = False

    payload = {
        "status": "ok" if database_ok else "degraded",
        "service": "SkillTrack",
        "database": "connected" if database_ok else "unavailable",
        "server_time": timezone.now().isoformat(),
        "server_processing_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    return JsonResponse(payload, status=200 if database_ok else 503)
