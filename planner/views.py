from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Profile
from accounts.permissions import role_required

from .forms import BlockForm
from .models import PlannerBlock
from .services import BlockError, complete_block, delete_block, reopen_block, validate_window, week_bounds

GRID_START_HOUR = 7
GRID_END_HOUR = 22
HOURS = list(range(GRID_START_HOUR, GRID_END_HOUR))


def _week_from_request(request, zone):
    raw = request.GET.get("week") or request.POST.get("week")
    try:
        day = date.fromisoformat(raw) if raw else timezone.now().astimezone(zone).date()
    except ValueError:
        day = timezone.now().astimezone(zone).date()
    return day


def _layout(blocks, zone, monday):
    days = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        columns = []
        for block in blocks:
            local_start = block.start_at.astimezone(zone)
            if local_start.date() != day:
                continue
            local_end = block.end_at.astimezone(zone)
            grid_minutes = (GRID_END_HOUR - GRID_START_HOUR) * 60
            start_min = (local_start.hour * 60 + local_start.minute) - GRID_START_HOUR * 60
            end_min = (local_end.hour * 60 + local_end.minute) - GRID_START_HOUR * 60
            top = max(0, min(100, start_min / grid_minutes * 100))
            height = max(3, min(100 - top, (end_min - start_min) / grid_minutes * 100))
            columns.append({"block": block, "top": round(top, 2), "height": round(height, 2),
                            "time": f"{local_start:%H:%M}–{local_end:%H:%M}"})
        days.append({"date": day, "label": day.strftime("%a %d"), "blocks": columns})
    return days


@role_required(Profile.Role.SQUADDIE)
def planner_week(request, form=None):
    zone = ZoneInfo(request.user.profile.timezone)
    day = _week_from_request(request, zone)
    start, end, monday = week_bounds(request.user, day)
    blocks = list(
        PlannerBlock.objects.filter(user=request.user, start_at__gte=start, start_at__lt=end)
        .select_related("course")
    )
    context = {
        "days": _layout(blocks, zone, monday),
        "hours": HOURS,
        "monday": monday,
        "prev_week": (monday - timedelta(days=7)).isoformat(),
        "next_week": (monday + timedelta(days=7)).isoformat(),
        "week_label": f"{monday:%d %b} – {(monday + timedelta(days=6)):%d %b %Y}",
        "agenda": blocks,
        "form": form or BlockForm(user=request.user, initial={"day": monday}),
        "zone_name": request.user.profile.timezone,
        "week": monday.isoformat(),
    }
    return render(request, "planner/week.html", context)


@role_required(Profile.Role.SQUADDIE)
@require_POST
def block_create(request):
    form = BlockForm(request.POST, user=request.user)
    if not form.is_valid():
        response = planner_week(request, form=form)
        response.status_code = 400
        return response
    try:
        validate_window(form.cleaned_data["start_at"], form.cleaned_data["end_at"])
    except BlockError as exc:
        form.add_error(None, str(exc))
        response = planner_week(request, form=form)
        response.status_code = 400
        return response
    PlannerBlock.objects.create(
        user=request.user,
        title=form.cleaned_data["title"],
        course=form.cleaned_data["course"],
        start_at=form.cleaned_data["start_at"],
        end_at=form.cleaned_data["end_at"],
    )
    messages.success(request, "Block added.")
    return redirect(f"{reverse('planner')}?week={form.cleaned_data['day'].isoformat()}")


def _owned_block(request, pk):
    return get_object_or_404(PlannerBlock, pk=pk, user=request.user)


@role_required(Profile.Role.SQUADDIE)
@require_POST
def block_complete(request, pk):
    block = _owned_block(request, pk)
    is_meaningful = request.POST.get("is_meaningful") == "on"
    try:
        complete_block(block, is_meaningful=is_meaningful)
    except BlockError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            "Block completed. It counts toward your activity." if is_meaningful
            else "Block completed. It was not marked meaningful, so it does not count toward streaks.",
        )
    return redirect(f"{reverse('planner')}?week={request.POST.get('week', '')}")


@role_required(Profile.Role.SQUADDIE)
@require_POST
def block_reopen(request, pk):
    block = _owned_block(request, pk)
    try:
        reopen_block(block)
    except BlockError as exc:
        messages.error(request, str(exc))
    return redirect(f"{reverse('planner')}?week={request.POST.get('week', '')}")


@role_required(Profile.Role.SQUADDIE)
@require_POST
def block_delete(request, pk):
    block = _owned_block(request, pk)
    try:
        delete_block(block)
        messages.success(request, "Block deleted.")
    except PermissionDenied as exc:
        messages.error(request, str(exc))
    return redirect(f"{reverse('planner')}?week={request.POST.get('week', '')}")
