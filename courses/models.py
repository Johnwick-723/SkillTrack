from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Difficulty(models.TextChoices):
    EASY = "easy", "Easy"
    MEDIUM = "medium", "Medium"
    HARD = "hard", "Hard"


class Course(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Question(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="questions")
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices)
    text = models.TextField()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "difficulty", "text"],
                name="unique_question_per_course_and_difficulty",
            ),
        ]

    def __str__(self):
        return f"[{self.course.name} / {self.get_difficulty_display()}] {self.text[:60]}"


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=300)
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["question", "text"], name="unique_choice_text_per_question"),
            # At most one correct choice per question, enforced by the database.
            models.UniqueConstraint(
                fields=["question"],
                condition=Q(is_correct=True),
                name="one_correct_choice_per_question",
            ),
        ]

    def __str__(self):
        return self.text


class Assessment(models.Model):
    """One completed MCQ attempt. Created only by the server after grading."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assessments",
    )
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="assessments")
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices)
    question_count = models.PositiveSmallIntegerField()
    correct_count = models.PositiveSmallIntegerField()
    score_percent = models.DecimalField(max_digits=5, decimal_places=2)
    passed = models.BooleanField()
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField()
    # One-time token issued with each attempt form. Unique, so a double-submit cannot create two attempts.
    attempt_token = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["-finished_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(question_count__gte=1) & Q(correct_count__lte=F("question_count")),
                name="assessment_counts_valid",
            ),
            models.CheckConstraint(
                condition=Q(score_percent__gte=0) & Q(score_percent__lte=100),
                name="assessment_score_in_range",
            ),
            # The pass threshold (60) matches courses.scoring.PASS_THRESHOLD. Changing it needs a migration.
            models.CheckConstraint(
                condition=(
                    Q(passed=True, score_percent__gte=60)
                    | Q(passed=False, score_percent__lt=60)
                ),
                name="assessment_passed_matches_score",
            ),
        ]

    def __str__(self):
        return f"{self.user} {self.course} {self.difficulty}: {self.score_percent}%"


class AssessmentAnswer(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    selected_choice = models.ForeignKey(Choice, on_delete=models.PROTECT, related_name="+")
    is_correct = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assessment", "question"],
                name="one_answer_per_question_per_assessment",
            ),
        ]

    def clean(self):
        # The database cannot express "choice belongs to question" without a composite key,
        # so the service layer and this check enforce it.
        if self.selected_choice_id and self.question_id and self.selected_choice.question_id != self.question_id:
            raise ValidationError("The selected choice does not belong to this question.")
