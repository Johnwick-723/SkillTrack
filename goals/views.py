from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Profile
from accounts.permissions import role_required

from .forms import GoalForm, TargetForm
from .models import GoalLink, LearningGoal
from .services import evaluate_goal


def _goal_rows(user):
    rows = []
    for goal in LearningGoal.objects.filter(user=user).exclude(status="archived"):
        result = evaluate_goal(goal, user)
        rows.append({"goal": goal, "result": result, "percent": result.display})
    return rows


@role_required(Profile.Role.SQUADDIE)
def goal_index(request, form=None):
    form = form or GoalForm()
    return render(request, "goals/index.html", {"rows": _goal_rows(request.user), "form": form})


@role_required(Profile.Role.SQUADDIE)
@require_POST
def goal_create(request):
    form = GoalForm(request.POST)
    if not form.is_valid():
        response = goal_index(request, form=form)
        response.status_code = 400
        return response
    goal = form.save(commit=False)
    goal.user = request.user
    goal.save()
    messages.success(request, "Goal created. Add targets to track its progress.")
    return redirect("goal_detail", pk=goal.pk)


@role_required(Profile.Role.SQUADDIE)
def goal_detail(request, pk, target_form=None):
    goal = get_object_or_404(LearningGoal, pk=pk, user=request.user)
    result = evaluate_goal(goal, request.user)
    return render(
        request,
        "goals/detail.html",
        {"goal": goal, "result": result, "target_form": target_form or TargetForm(initial={"kind": "course"})},
    )


@role_required(Profile.Role.SQUADDIE)
@require_POST
def goal_add_target(request, pk):
    goal = get_object_or_404(LearningGoal, pk=pk, user=request.user)
    form = TargetForm(request.POST)
    if not form.is_valid():
        response = goal_detail(request, pk, target_form=form)
        response.status_code = 400
        return response
    target = form.cleaned_data["target"]
    kind = form.cleaned_data["kind"]
    lookup = {"course": "course", "lab": "lab", "skill": "skill"}[kind]
    link, created = GoalLink.objects.get_or_create(
        goal=goal,
        **{lookup: target},
        defaults={"weight": form.cleaned_data["weight"], "skill_level": form.cleaned_data["skill_level"]},
    )
    if not created:
        messages.info(request, "That target is already part of this goal.")
    else:
        messages.success(request, "Target added.")
    return redirect("goal_detail", pk=goal.pk)


@role_required(Profile.Role.SQUADDIE)
@require_POST
def goal_remove_target(request, pk, link_id):
    goal = get_object_or_404(LearningGoal, pk=pk, user=request.user)
    link = get_object_or_404(GoalLink, pk=link_id, goal=goal)
    link.delete()
    messages.success(request, "Target removed.")
    return redirect("goal_detail", pk=goal.pk)


@role_required(Profile.Role.SQUADDIE)
@require_POST
def goal_archive(request, pk):
    goal = get_object_or_404(LearningGoal, pk=pk, user=request.user)
    goal.status = LearningGoal.Status.ARCHIVED
    goal.save(update_fields=["status"])
    messages.success(request, "Goal archived.")
    return redirect("goals")
