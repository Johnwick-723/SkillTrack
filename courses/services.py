"""Assessment submission and grading.

Integrity rules enforced here:
- The client sends only the selected choice for each question. Scores, pass flags and
  correctness are never read from the request.
- Every submitted question must belong to this course and difficulty.
- Every question in the assessment must be answered exactly once.
- Each selected choice must belong to its question.
- Correctness comes from the stored Choice.is_correct value.
- Each form carries a one-time attempt token, which is unique in the database.
"""
from django.db import IntegrityError, transaction
from django.utils import timezone

from activity.models import ActivityEvent
from activity.services import record_event

from .models import Assessment, AssessmentAnswer, Question
from .scoring import is_passed, score_percent
from .signals import assessment_passed

ANSWER_PREFIX = "question_"


class SubmissionError(Exception):
    """A learner-facing reason the submission was rejected. Nothing is saved when this is raised."""


class DuplicateSubmissionError(SubmissionError):
    """The attempt token was already used, so this form was submitted before."""


def parse_answers(data):
    """Turn posted fields into {question_id: choice_id}. Rejects malformed or repeated answers."""
    answers = {}
    for key in data.keys():
        if not key.startswith(ANSWER_PREFIX):
            continue
        values = data.getlist(key)
        if len(values) != 1:
            raise SubmissionError("Each question can be answered only once.")
        try:
            question_id = int(key[len(ANSWER_PREFIX):])
            choice_id = int(values[0])
        except ValueError as exc:
            raise SubmissionError("The submitted answers are malformed.") from exc
        if question_id in answers:
            raise SubmissionError("Each question can be answered only once.")
        answers[question_id] = choice_id
    return answers


def grade_submission(*, user, course, difficulty, answers, started_at, attempt_token):
    questions = list(
        Question.objects.filter(course=course, difficulty=difficulty).prefetch_related("choices")
    )
    if not questions:
        raise SubmissionError("This assessment has no questions yet.")

    by_id = {question.id: question for question in questions}
    if any(question_id not in by_id for question_id in answers):
        raise SubmissionError("Your answers include a question that is not part of this assessment.")
    if any(question_id not in answers for question_id in by_id):
        raise SubmissionError("Please answer every question before submitting.")

    graded = []
    correct = 0
    for question in questions:
        selected_id = answers[question.id]
        choice = next((c for c in question.choices.all() if c.id == selected_id), None)
        if choice is None:
            raise SubmissionError("One of your selected answers is not valid for its question.")
        graded.append((question, choice))
        if choice.is_correct:
            correct += 1

    total = len(questions)
    score = score_percent(correct, total)
    passed = is_passed(score)
    finished_at = timezone.now()
    if started_at > finished_at:
        started_at = finished_at

    try:
        with transaction.atomic():
            assessment = Assessment.objects.create(
                user=user,
                course=course,
                difficulty=difficulty,
                question_count=total,
                correct_count=correct,
                score_percent=score,
                passed=passed,
                started_at=started_at,
                finished_at=finished_at,
                attempt_token=attempt_token,
            )
            record_event(user, ActivityEvent.Type.ASSESSMENT, "assessment", assessment.pk, course=course)
            AssessmentAnswer.objects.bulk_create(
                [
                    AssessmentAnswer(
                        assessment=assessment,
                        question=question,
                        selected_choice=choice,
                        is_correct=choice.is_correct,
                    )
                    for question, choice in graded
                ]
            )
    except IntegrityError as exc:
        # The unique attempt token already exists: this form was submitted before.
        raise DuplicateSubmissionError("This assessment was already submitted.") from exc

    if passed:
        transaction.on_commit(
            lambda: assessment_passed.send(sender=Assessment, assessment=assessment)
        )
    return assessment
