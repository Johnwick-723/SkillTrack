from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .content.bank import QUESTIONS
from .models import Assessment, AssessmentAnswer, Choice, Course, Question
from .services import DuplicateSubmissionError, SubmissionError, grade_submission, parse_answers
from .signals import assessment_passed
from .views import ATTEMPT_SESSION_KEY

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _user(username, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=username, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class AssessmentTestBase(TestCase):
    def setUp(self):
        call_command("load_course_content", stdout=StringIO())
        self.giri = _user("Giri")
        self.george = _user("George", Profile.Role.FACULTY)
        self.core = Course.objects.get(slug="core-python")
        self.django = Course.objects.get(slug="django")

    def _questions(self, course, difficulty):
        return list(Question.objects.filter(course=course, difficulty=difficulty).prefetch_related("choices"))

    def _correct_post(self, course, difficulty, token):
        data = {"attempt_token": token}
        for question in self._questions(course, difficulty):
            correct = question.choices.get(is_correct=True)
            data[f"question_{question.id}"] = str(correct.id)
        return data

    def _start(self, slug, difficulty):
        """GET the take page, which issues the attempt token, and return the token."""
        response = self.client.get(reverse("take_assessment", args=[slug, difficulty]))
        self.assertEqual(response.status_code, 200)
        return self.client.session[ATTEMPT_SESSION_KEY]["token"]


class LoaderTests(AssessmentTestBase):
    def test_five_courses_and_sixty_questions_are_loaded(self):
        self.assertEqual(Course.objects.count(), 5)
        self.assertEqual(Question.objects.count(), 60)

    def test_every_course_and_difficulty_has_four_questions(self):
        for course in Course.objects.all():
            for difficulty in ["easy", "medium", "hard"]:
                with self.subTest(course=course.slug, difficulty=difficulty):
                    self.assertEqual(len(self._questions(course, difficulty)), 4)

    def test_every_question_has_exactly_one_correct_choice(self):
        for question in Question.objects.all():
            with self.subTest(question=question.pk):
                self.assertEqual(question.choices.filter(is_correct=True).count(), 1)

    def test_loader_is_idempotent(self):
        call_command("load_course_content", stdout=StringIO())
        call_command("load_course_content", stdout=StringIO())
        self.assertEqual(Course.objects.count(), 5)
        self.assertEqual(Question.objects.count(), 60)
        self.assertEqual(Choice.objects.filter(is_correct=True).count(), 60)

    def test_bank_expectations_match_loaded_data(self):
        self.assertEqual(len(QUESTIONS), 60)


class GradingTests(AssessmentTestBase):
    def test_all_correct_scores_one_hundred_and_passes(self):
        answers = {q.id: q.choices.get(is_correct=True).id for q in self._questions(self.core, "easy")}
        assessment = grade_submission(
            user=self.giri, course=self.core, difficulty="easy", answers=answers,
            started_at=timezone.now(), attempt_token="t-all-correct",
        )
        self.assertEqual(assessment.score_percent, Decimal("100.00"))
        self.assertTrue(assessment.passed)
        self.assertEqual(assessment.correct_count, 4)

    def test_mixed_answers_score_correctly(self):
        questions = self._questions(self.core, "easy")
        answers = {}
        for index, question in enumerate(questions):
            wanted = index < 2  # two correct, two wrong
            choice = question.choices.filter(is_correct=wanted).first()
            answers[question.id] = choice.id
        assessment = grade_submission(
            user=self.giri, course=self.core, difficulty="easy", answers=answers,
            started_at=timezone.now(), attempt_token="t-mixed",
        )
        self.assertEqual(assessment.correct_count, 2)
        self.assertEqual(assessment.score_percent, Decimal("50.00"))
        self.assertFalse(assessment.passed)

    def test_answer_rows_record_server_side_correctness(self):
        questions = self._questions(self.core, "easy")
        answers = {q.id: q.choices.filter(is_correct=False).first().id for q in questions}
        assessment = grade_submission(
            user=self.giri, course=self.core, difficulty="easy", answers=answers,
            started_at=timezone.now(), attempt_token="t-rows",
        )
        rows = AssessmentAnswer.objects.filter(assessment=assessment)
        self.assertEqual(rows.count(), 4)
        self.assertTrue(all(row.is_correct is False for row in rows))

    def test_missing_answer_is_rejected_and_nothing_is_saved(self):
        questions = self._questions(self.core, "easy")
        answers = {q.id: q.choices.first().id for q in questions[:-1]}
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-missing")
        self.assertEqual(Assessment.objects.count(), 0)
        self.assertEqual(AssessmentAnswer.objects.count(), 0)

    def test_question_from_another_course_is_rejected(self):
        own = self._questions(self.core, "easy")
        foreign = self._questions(self.django, "easy")[0]
        answers = {q.id: q.choices.first().id for q in own[:3]}
        answers[foreign.id] = foreign.choices.first().id
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-foreign")
        self.assertEqual(Assessment.objects.count(), 0)

    def test_question_from_another_difficulty_is_rejected(self):
        easy = self._questions(self.core, "easy")
        medium_question = self._questions(self.core, "medium")[0]
        answers = {q.id: q.choices.first().id for q in easy[:3]}
        answers[medium_question.id] = medium_question.choices.first().id
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-level")

    def test_choice_from_a_different_question_is_rejected(self):
        questions = self._questions(self.core, "easy")
        answers = {q.id: q.choices.first().id for q in questions}
        answers[questions[0].id] = questions[1].choices.first().id  # wrong question's choice
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-cross")

    def test_nonexistent_choice_is_rejected(self):
        questions = self._questions(self.core, "easy")
        answers = {q.id: q.choices.first().id for q in questions}
        answers[questions[0].id] = 999999
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-nochoice")

    def test_tier_without_questions_is_rejected(self):
        empty_course = Course.objects.create(name="Empty", slug="empty", order=99)
        with self.assertRaises(SubmissionError):
            grade_submission(user=self.giri, course=empty_course, difficulty="easy", answers={},
                             started_at=timezone.now(), attempt_token="t-empty")

    def test_passing_sends_signal_once_after_commit(self):
        received = []
        handler = lambda sender, assessment, **kw: received.append(assessment)
        assessment_passed.connect(handler, weak=False)
        try:
            questions = self._questions(self.core, "easy")
            answers = {q.id: q.choices.get(is_correct=True).id for q in questions}
            with self.captureOnCommitCallbacks(execute=True):
                grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                                 started_at=timezone.now(), attempt_token="t-signal-pass")
            self.assertEqual(len(received), 1)
        finally:
            assessment_passed.disconnect(handler)

    def test_failing_does_not_send_signal(self):
        received = []
        handler = lambda sender, assessment, **kw: received.append(assessment)
        assessment_passed.connect(handler, weak=False)
        try:
            questions = self._questions(self.core, "easy")
            answers = {q.id: q.choices.filter(is_correct=False).first().id for q in questions}
            with self.captureOnCommitCallbacks(execute=True):
                grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                                 started_at=timezone.now(), attempt_token="t-signal-fail")
            self.assertEqual(received, [])
        finally:
            assessment_passed.disconnect(handler)

    def test_reused_attempt_token_is_a_duplicate(self):
        questions = self._questions(self.core, "easy")
        answers = {q.id: q.choices.get(is_correct=True).id for q in questions}
        grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                         started_at=timezone.now(), attempt_token="t-dup")
        with self.assertRaises(DuplicateSubmissionError):
            grade_submission(user=self.giri, course=self.core, difficulty="easy", answers=answers,
                             started_at=timezone.now(), attempt_token="t-dup")
        self.assertEqual(Assessment.objects.count(), 1)


class ParseAnswersTests(TestCase):
    def test_repeated_question_field_is_rejected(self):
        from django.http import QueryDict
        data = QueryDict("question_5=1&question_5=2")
        with self.assertRaises(SubmissionError):
            parse_answers(data)

    def test_same_question_under_two_spellings_is_rejected(self):
        from django.http import QueryDict
        data = QueryDict("question_5=1&question_05=2")
        with self.assertRaises(SubmissionError):
            parse_answers(data)

    def test_non_numeric_values_are_rejected(self):
        from django.http import QueryDict
        for raw in ["question_x=1", "question_5=abc"]:
            with self.subTest(raw=raw):
                with self.assertRaises(SubmissionError):
                    parse_answers(QueryDict(raw))

    def test_unrelated_fields_are_ignored(self):
        from django.http import QueryDict
        data = QueryDict("csrfmiddlewaretoken=x&score_percent=100&passed=1&question_3=7")
        self.assertEqual(parse_answers(data), {3: 7})


class SubmitViewTests(AssessmentTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.giri)

    def test_correct_submission_saves_server_scored_attempt(self):
        token = self._start("core-python", "easy")
        response = self.client.post(
            reverse("take_assessment", args=["core-python", "easy"]),
            self._correct_post(self.core, "easy", token),
        )
        attempt = Assessment.objects.get()
        self.assertRedirects(response, reverse("assessment_result", args=[attempt.pk]), fetch_redirect_response=False)
        self.assertEqual(attempt.score_percent, Decimal("100.00"))
        self.assertTrue(attempt.passed)
        self.assertEqual(attempt.user, self.giri)

    def test_client_supplied_score_and_pass_flags_are_ignored(self):
        token = self._start("core-python", "easy")
        data = self._correct_post(self.core, "easy", token)
        # Tamper: claim a perfect score and a pass with wrong answers.
        for question in self._questions(self.core, "easy"):
            data[f"question_{question.id}"] = str(question.choices.filter(is_correct=False).first().id)
        data.update({"score_percent": "100", "passed": "1", "correct_count": "4", "is_correct": "1"})
        self.client.post(reverse("take_assessment", args=["core-python", "easy"]), data)
        attempt = Assessment.objects.get()
        self.assertEqual(attempt.score_percent, Decimal("0.00"))
        self.assertFalse(attempt.passed)
        self.assertEqual(attempt.correct_count, 0)

    def test_post_without_token_is_rejected(self):
        self._start("core-python", "easy")
        data = self._correct_post(self.core, "easy", "")
        self.client.post(reverse("take_assessment", args=["core-python", "easy"]), data)
        self.assertEqual(Assessment.objects.count(), 0)

    def test_post_with_wrong_token_is_rejected(self):
        self._start("core-python", "easy")
        response = self.client.post(
            reverse("take_assessment", args=["core-python", "easy"]),
            self._correct_post(self.core, "easy", "forged-token"),
        )
        self.assertEqual(Assessment.objects.count(), 0)
        self.assertEqual(response.status_code, 302)

    def test_double_submit_creates_only_one_attempt(self):
        token = self._start("core-python", "easy")
        data = self._correct_post(self.core, "easy", token)
        url = reverse("take_assessment", args=["core-python", "easy"])
        first = self.client.post(url, data)
        second = self.client.post(url, data)
        self.assertEqual(Assessment.objects.count(), 1)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(second.status_code, 302)  # redirected with an error message

    def test_token_for_one_course_cannot_submit_another(self):
        token = self._start("core-python", "easy")
        response = self.client.post(
            reverse("take_assessment", args=["django", "easy"]),
            self._correct_post(self.django, "easy", token),
        )
        self.assertEqual(Assessment.objects.count(), 0)
        self.assertEqual(response.status_code, 302)

    def test_incomplete_submission_rerenders_and_keeps_token_for_retry(self):
        token = self._start("core-python", "easy")
        data = self._correct_post(self.core, "easy", token)
        data.pop(f"question_{self._questions(self.core, 'easy')[0].id}")
        response = self.client.post(reverse("take_assessment", args=["core-python", "easy"]), data)
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Please answer every question", status_code=400)
        self.assertEqual(Assessment.objects.count(), 0)
        self.assertEqual(self.client.session[ATTEMPT_SESSION_KEY]["token"], token)

    def test_unknown_difficulty_returns_404(self):
        self.assertEqual(self.client.get(reverse("take_assessment", args=["core-python", "expert"])).status_code, 404)

    def test_unknown_course_returns_404(self):
        self.assertEqual(self.client.get(reverse("take_assessment", args=["nope", "easy"])).status_code, 404)

    def test_empty_tier_redirects_with_message(self):
        Course.objects.create(name="Empty", slug="empty", order=99)
        response = self.client.get(reverse("take_assessment", args=["empty", "easy"]))
        self.assertRedirects(response, reverse("course_detail", args=["empty"]), fetch_redirect_response=False)

    def test_result_page_shows_score_and_review_to_owner(self):
        token = self._start("core-python", "easy")
        self.client.post(reverse("take_assessment", args=["core-python", "easy"]),
                         self._correct_post(self.core, "easy", token))
        attempt = Assessment.objects.get()
        response = self.client.get(reverse("assessment_result", args=[attempt.pk]))
        self.assertContains(response, "100%")
        self.assertContains(response, "Passed")

    def test_other_learner_gets_404_for_someone_elses_result(self):
        token = self._start("core-python", "easy")
        self.client.post(reverse("take_assessment", args=["core-python", "easy"]),
                         self._correct_post(self.core, "easy", token))
        attempt = Assessment.objects.get()
        other = _user("Other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("assessment_result", args=[attempt.pk])).status_code, 404)

    def test_course_page_and_history_show_own_attempts(self):
        token = self._start("core-python", "easy")
        self.client.post(reverse("take_assessment", args=["core-python", "easy"]),
                         self._correct_post(self.core, "easy", token))
        self.assertContains(self.client.get(reverse("course_detail", args=["core-python"])), "100.00%")
        self.assertContains(self.client.get(reverse("course_history")), "Core Python")

    def test_history_does_not_show_other_learners_attempts(self):
        other = _user("Other")
        grade_submission(
            user=other, course=self.core, difficulty="easy",
            answers={q.id: q.choices.first().id for q in self._questions(self.core, "easy")},
            started_at=timezone.now(), attempt_token="t-other",
        )
        self.assertEqual(self.client.get(reverse("course_history")).context["attempts"].count(), 0)


class PermissionTests(AssessmentTestBase):
    def test_anonymous_users_are_sent_to_login(self):
        urls = [
            reverse("courses"),
            reverse("course_detail", args=["core-python"]),
            reverse("take_assessment", args=["core-python", "easy"]),
            reverse("course_history"),
            reverse("assessment_result", args=[1]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])

    def test_faculty_can_view_catalogue_but_not_take_assessments(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("courses")).status_code, 200)
        self.assertEqual(self.client.get(reverse("course_detail", args=["core-python"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("take_assessment", args=["core-python", "easy"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("course_history")).status_code, 403)

    def test_faculty_cannot_submit_an_assessment(self):
        self.client.force_login(self.george)
        response = self.client.post(
            reverse("take_assessment", args=["core-python", "easy"]),
            {"attempt_token": "x", "question_1": "1"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Assessment.objects.count(), 0)

    def test_faculty_course_page_shows_no_learner_attempts(self):
        self.client.force_login(self.george)
        response = self.client.get(reverse("course_detail", args=["core-python"]))
        self.assertFalse(response.context["is_learner"])
        self.assertNotContains(response, "Recent attempts")


class ModelConstraintTests(AssessmentTestBase):
    def _assessment(self, **overrides):
        values = dict(
            user=self.giri, course=self.core, difficulty="easy", question_count=4, correct_count=4,
            score_percent=Decimal("100.00"), passed=True, started_at=timezone.now(),
            finished_at=timezone.now(), attempt_token=overrides.pop("attempt_token", "tok-x"),
        )
        values.update(overrides)
        return Assessment(**values)

    def test_passed_flag_must_match_score(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._assessment(score_percent=Decimal("40.00"), passed=True).save()

    def test_score_cannot_exceed_one_hundred(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._assessment(score_percent=Decimal("120.00"), passed=True).save()

    def test_correct_count_cannot_exceed_question_count(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._assessment(correct_count=5, question_count=4).save()

    def test_one_answer_per_question_per_assessment(self):
        assessment = self._assessment(attempt_token="tok-unique-answer")
        assessment.save()
        question = self._questions(self.core, "easy")[0]
        choice = question.choices.first()
        AssessmentAnswer.objects.create(assessment=assessment, question=question, selected_choice=choice, is_correct=choice.is_correct)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AssessmentAnswer.objects.create(assessment=assessment, question=question, selected_choice=choice, is_correct=choice.is_correct)

    def test_attempt_token_is_unique(self):
        self._assessment(attempt_token="tok-same").save()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self._assessment(attempt_token="tok-same").save()

    def test_only_one_correct_choice_per_question(self):
        question = self._questions(self.core, "easy")[0]
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Choice.objects.create(question=question, text="Second correct", is_correct=True)

    def test_choice_text_is_unique_within_question(self):
        question = self._questions(self.core, "easy")[0]
        existing = question.choices.first()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Choice.objects.create(question=question, text=existing.text, is_correct=False)

    def test_answer_clean_rejects_choice_from_other_question(self):
        questions = self._questions(self.core, "easy")
        answer = AssessmentAnswer(
            assessment=self._assessment(attempt_token="tok-clean"),
            question=questions[0],
            selected_choice=questions[1].choices.first(),
            is_correct=False,
        )
        with self.assertRaises(Exception):
            answer.clean()
