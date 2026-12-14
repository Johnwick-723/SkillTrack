import json

from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from accounts.models import Profile
from accounts.permissions import role_required
from courses.models import Course

from . import services
from .models import Topic, TopicStatus


@role_required(Profile.Role.SQUADDIE)
def roadmap_index(request):
    courses = []
    for course in Course.objects.all():
        progress = services.progress_for(request.user, course)
        courses.append({"course": course, **progress})
    return render(request, "roadmap/index.html", {"courses": courses})


@role_required(Profile.Role.SQUADDIE)
def course_roadmap(request, slug):
    course = get_object_or_404(Course, slug=slug)
    tree = services.build_tree(request.user, course)
    return render(
        request,
        "roadmap/course.html",
        {"course": course, "tree": tree, "progress": services.progress_for(request.user, course)},
    )


@role_required(Profile.Role.SQUADDIE)
def roadmap_data(request, slug):
    course = get_object_or_404(Course, slug=slug)
    return JsonResponse(services.build_tree(request.user, course))


def _owned_topic(topic_id):
    return get_object_or_404(Topic.objects.select_related("course"), pk=topic_id)


def _status_payload(status):
    return {
        "id": status.topic_id,
        "status": status.status,
        "suggested": status.suggested_status,
        "reason": status.suggestion_reason,
    }


@role_required(Profile.Role.SQUADDIE)
@require_POST
def set_topic_status(request, topic_id):
    topic = _owned_topic(topic_id)
    state = request.POST.get("status", "")
    if state not in TopicStatus.State.values:
        return JsonResponse({"error": "Unknown status."}, status=400)
    status = services.set_status(request.user, topic, state)
    return JsonResponse(_status_payload(status))


@role_required(Profile.Role.SQUADDIE)
@require_POST
def topic_suggestion(request, topic_id):
    topic = _owned_topic(topic_id)
    action = request.POST.get("action", "")
    if action == "accept":
        status = services.accept_suggestion(request.user, topic)
    elif action == "dismiss":
        status = services.dismiss_suggestion(request.user, topic)
    else:
        return JsonResponse({"error": "Unknown action."}, status=400)
    return JsonResponse(_status_payload(status))
