"""Activity timeline rows for a learner. Callers decide who may see them; this module only reads."""
from activity.models import ActivityEvent
from activity.streaks import eligible_events
from courses.models import Assessment
from labs.models import LabSubmission
from planner.models import PlannerBlock

KIND_LABELS = {
    ActivityEvent.Type.ASSESSMENT: "Assessment",
    ActivityEvent.Type.LAB: "Lab submission",
    ActivityEvent.Type.PLANNER: "Planner block",
}


def timeline(user, *, event_type=None, course_id=None, limit=200):
    qs = ActivityEvent.objects.filter(user=user).select_related("course")
    if event_type:
        qs = qs.filter(event_type=event_type)
    if course_id:
        qs = qs.filter(course_id=course_id)
    events = list(qs.order_by("-occurred_on", "-id")[:limit])
    counted = {e["id"] for e in eligible_events(user)}

    assessments = Assessment.objects.in_bulk([e.source_id for e in events if e.event_type == ActivityEvent.Type.ASSESSMENT])
    labs = LabSubmission.objects.select_related("lab").in_bulk([e.source_id for e in events if e.event_type == ActivityEvent.Type.LAB])
    blocks = PlannerBlock.objects.in_bulk([e.source_id for e in events if e.event_type == ActivityEvent.Type.PLANNER])

    rows = []
    for event in events:
        detail = ""
        if event.event_type == ActivityEvent.Type.ASSESSMENT and event.source_id in assessments:
            a = assessments[event.source_id]
            detail = f"{a.get_difficulty_display()} · {a.score_percent}% · {'passed' if a.passed else 'not passed'}"
        elif event.event_type == ActivityEvent.Type.LAB and event.source_id in labs:
            detail = labs[event.source_id].lab.title
        elif event.event_type == ActivityEvent.Type.PLANNER and event.source_id in blocks:
            detail = blocks[event.source_id].title
        rows.append({
            "id": event.id,
            "kind": event.event_type,
            "kind_label": KIND_LABELS.get(event.event_type, event.event_type),
            "occurred_on": event.occurred_on,
            "course": event.course,
            "detail": detail,
            "counted": event.id in counted,
        })
    return rows
