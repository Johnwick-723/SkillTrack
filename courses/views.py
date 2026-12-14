import hmac
import math
import secrets
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from accounts.permissions import role_required

from .models import Assessment, AssessmentAnswer, Choice, Course, Difficulty, Question
from .services import DuplicateSubmissionError, SubmissionError, grade_submission, parse_answers

ATTEMPT_SESSION_KEY = "active_assessment_attempt"


def _is_learner(user):
    profile = getattr(user, "profile", None)
    return profile is not None and profile.role == Profile.Role.SQUADDIE


@login_required
def catalog(request):
    courses = Course.objects.annotate(question_total=Count("questions"))
    return render(request, "courses/catalog.html", {"courses": courses})


@login_required
def course_detail(request, slug):
    course = get_object_or_404(Course, slug=slug)
    learner = _is_learner(request.user)
    tiers = []
    for value, label in Difficulty.choices:
        entry = {
            "value": value,
            "label": label,
            "question_count": Question.objects.filter(course=course, difficulty=value).count(),
        }
        if learner:
            attempts = Assessment.objects.filter(user=request.user, course=course, difficulty=value)
            entry["attempts"] = attempts.count()
            entry["best"] = attempts.aggregate(best=Max("score_percent"))["best"]
            entry["passed"] = attempts.filter(passed=True).exists()
        tiers.append(entry)

    history = (
        Assessment.objects.filter(user=request.user, course=course)[:10] if learner else []
    )
    return render(
        request,
        "courses/detail.html",
        {"course": course, "tiers": tiers, "history": history, "is_learner": learner},
    )


@role_required(Profile.Role.SQUADDIE)
def history(request):
    attempts = Assessment.objects.filter(user=request.user).select_related("course")
    return render(request, "courses/history.html", {"attempts": attempts})


def _attempt_matches(active, token, slug, difficulty):
    if not active or not token:
        return False
    return (
        hmac.compare_digest(active.get("token", ""), token)
        and active.get("course") == slug
        and active.get("difficulty") == difficulty
    )


def _safe_selected(data):
    try:
        return parse_answers(data)
    except SubmissionError:
        return {}


def _tier_links(course, current):
    """Easy / Medium / Hard links for the assessment page. Each tier shows the learner's best score."""
    links = []
    for value, label in Difficulty.choices:
        links.append({
            "value": value,
            "label": label,
            "url": reverse("take_assessment", args=[course.slug, value]),
            "is_current": value == current,
        })
    return links


RING_RADIUS = 72
RING_CIRCUMFERENCE = round(2 * math.pi * RING_RADIUS, 2)


def _form_rows(questions, selected):
    """Pair each question with its choices and a checked flag, so the template needs no logic."""
    return [
        {
            "question": question,
            "choices": [
                {"choice": choice, "checked": selected.get(question.id) == choice.id}
                for choice in question.choices.all()
            ],
        }
        for question in questions
    ]


@role_required(Profile.Role.SQUADDIE)
def take_assessment(request, slug, difficulty):
    if difficulty not in Difficulty.values:
        raise Http404("Unknown difficulty.")
    course = get_object_or_404(Course, slug=slug)
    questions = list(
        Question.objects.filter(course=course, difficulty=difficulty).prefetch_related("choices")
    )
    if not questions:
        messages.info(request, "This assessment has no questions yet.")
        return redirect("course_detail", slug=slug)

    if request.method == "POST":
        active = request.session.get(ATTEMPT_SESSION_KEY)
        token = request.POST.get("attempt_token", "")
        if not _attempt_matches(active, token, slug, difficulty):
            messages.error(
                request,
                "This assessment was already submitted or has expired. Start a new attempt.",
            )
            return redirect("take_assessment", slug=slug, difficulty=difficulty)

        try:
            answers = parse_answers(request.POST)
            started_at = datetime.fromisoformat(active["started_at"])
            assessment = grade_submission(
                user=request.user,
                course=course,
                difficulty=difficulty,
                answers=answers,
                started_at=started_at,
                attempt_token=token,
            )
        except DuplicateSubmissionError as exc:
            request.session.pop(ATTEMPT_SESSION_KEY, None)
            messages.error(request, str(exc))
            return redirect("course_detail", slug=slug)
        except SubmissionError as exc:
            # Keep the token so the learner can correct the form and resubmit.
            return render(
                request,
                "courses/take.html",
                {
                    "course": course,
                    "difficulty": difficulty,
                    "difficulty_label": Difficulty(difficulty).label,
                    "rows": _form_rows(questions, _safe_selected(request.POST)),
                    "tiers": _tier_links(course, difficulty),
                    "attempt_token": token,
                    "error": str(exc),
                },
                status=400,
            )

        request.session.pop(ATTEMPT_SESSION_KEY, None)
        return redirect("assessment_result", pk=assessment.pk)

    token = secrets.token_urlsafe(24)
    request.session[ATTEMPT_SESSION_KEY] = {
        "token": token,
        "course": slug,
        "difficulty": difficulty,
        "started_at": timezone.now().isoformat(),
    }
    return render(
        request,
        "courses/take.html",
        {
            "course": course,
            "difficulty": difficulty,
            "difficulty_label": Difficulty(difficulty).label,
            "rows": _form_rows(questions, {}),
            "tiers": _tier_links(course, difficulty),
            "attempt_token": token,
            "error": "",
        },
    )


@role_required(Profile.Role.SQUADDIE)
def assessment_result(request, pk):
    # Only the owner can view a result. Anyone else receives 404, not a hint that it exists.
    assessment = get_object_or_404(
        Assessment.objects.select_related("course"), pk=pk, user=request.user
    )
    answers = list(
        AssessmentAnswer.objects.filter(assessment=assessment).select_related("question", "selected_choice")
    )
    correct_choices = {
        choice.question_id: choice.text
        for choice in Choice.objects.filter(
            question_id__in=[a.question_id for a in answers], is_correct=True
        )
    }
    review = [
        {
            "question": answer.question.text,
            "selected": answer.selected_choice.text,
            "correct": correct_choices.get(answer.question_id, ""),
            "is_correct": answer.is_correct,
        }
        for answer in answers
    ]
    fraction = float(assessment.score_percent) / 100
    ring = {
        "circumference": RING_CIRCUMFERENCE,
        "offset": round(RING_CIRCUMFERENCE * (1 - fraction), 2),
    }
    return render(
        request,
        "courses/result.html",
        {"assessment": assessment, "review": review, "ring": ring},
    )
