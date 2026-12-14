"""Roadmap state and suggestions.

Rules:
- Status is set only by the learner. Nothing changes it automatically.
- When a passed assessment matches a topic's checkpoint difficulty, the topic gets a
  "suggested: completed" flag. The learner accepts or dismisses it. The status does not
  change until they act.
- A completed topic is never suggested again.
"""
from django.db import transaction

from courses.models import Difficulty

from .models import Topic, TopicStatus


def states_for(user, course):
    return {
        status.topic_id: status
        for status in TopicStatus.objects.filter(user=user, topic__course=course)
    }


def build_tree(user, course):
    """Nested, JSON-ready tree for the SVG roadmap. Includes only this user's statuses."""
    topics = list(Topic.objects.filter(course=course).order_by("order", "id"))
    statuses = states_for(user, course)
    nodes = {}
    for topic in topics:
        status = statuses.get(topic.id)
        nodes[topic.id] = {
            "id": topic.id,
            "title": topic.title,
            "description": topic.description,
            "checkpoint": Difficulty(topic.checkpoint_difficulty).label if topic.checkpoint_difficulty else "",
            "status": status.status if status else TopicStatus.State.UPCOMING,
            "suggested": status.suggested_status if status else "",
            "reason": status.suggestion_reason if status else "",
            "children": [],
        }
    roots = []
    for topic in topics:
        if topic.parent_id:
            nodes[topic.parent_id]["children"].append(nodes[topic.id])
        else:
            roots.append(nodes[topic.id])
    return {"course": {"name": course.name, "slug": course.slug}, "roots": roots}


def progress_for(user, course):
    total = Topic.objects.filter(course=course).count()
    completed = TopicStatus.objects.filter(
        user=user, topic__course=course, status=TopicStatus.State.COMPLETED
    ).count()
    return {"total": total, "completed": completed}


@transaction.atomic
def set_status(user, topic, state):
    status, _ = TopicStatus.objects.get_or_create(user=user, topic=topic)
    status = TopicStatus.objects.select_for_update().get(pk=status.pk)
    status.status = state
    # A manual change answers the suggestion, so clear it.
    status.suggested_status = ""
    status.suggestion_reason = ""
    status.save()
    return status


@transaction.atomic
def accept_suggestion(user, topic):
    status, _ = TopicStatus.objects.get_or_create(user=user, topic=topic)
    status = TopicStatus.objects.select_for_update().get(pk=status.pk)
    if status.suggested_status:
        status.status = status.suggested_status
    status.suggested_status = ""
    status.suggestion_reason = ""
    status.save()
    return status


@transaction.atomic
def dismiss_suggestion(user, topic):
    status, _ = TopicStatus.objects.get_or_create(user=user, topic=topic)
    status = TopicStatus.objects.select_for_update().get(pk=status.pk)
    status.suggested_status = ""
    status.suggestion_reason = ""
    status.save()
    return status


def handle_passed_assessment(sender, assessment, **kwargs):
    """Signal handler: suggest completion for matching topics. Never changes status directly."""
    topics = Topic.objects.filter(
        course=assessment.course,
        checkpoint_difficulty=assessment.difficulty,
    )
    label = Difficulty(assessment.difficulty).label
    reason = f"Passed the {label} assessment for {assessment.course.name}"
    for topic in topics:
        with transaction.atomic():
            status, _ = TopicStatus.objects.get_or_create(user=assessment.user, topic=topic)
            status = TopicStatus.objects.select_for_update().get(pk=status.pk)
            if status.status == TopicStatus.State.COMPLETED:
                continue
            status.suggested_status = TopicStatus.State.COMPLETED
            status.suggestion_reason = reason
            status.save()
