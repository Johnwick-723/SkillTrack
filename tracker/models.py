from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Profile(models.Model):
    """
    Extra profile information for a user. Name and email live on Django's
    built-in User model; this model adds the JosTEL-specific fields.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    jostel_role = models.CharField("JosTEL role", max_length=120, blank=True)
    responsibilities = models.TextField(
        blank=True,
        help_text="What you are responsible for at work.",
    )
    introduction = models.TextField(
        "Short introduction",
        max_length=500,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"


class Skill(models.Model):
    class Difficulty(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not Started"
        LEARNING = "learning", "Learning"
        COMPLETED = "completed", "Completed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skills",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, default="General", blank=True)
    difficulty = models.CharField(
        max_length=20,
        choices=Difficulty.choices,
        default=Difficulty.BEGINNER,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NOT_STARTED,
    )
    progress = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Progress in percent (0 to 100).",
    )
    target_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_skill_name_per_user",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Keep progress consistent with the status for the two end states.
        if self.status == self.Status.COMPLETED:
            self.progress = 100
        elif self.status == self.Status.NOT_STARTED:
            self.progress = 0
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return (
            self.target_date is not None
            and self.status != self.Status.COMPLETED
            and self.target_date < timezone.localdate()
        )


class LearningTask(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="learning_tasks",
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
        help_text="Optional. Leave empty for a general learning task.",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    start_date = models.DateField(default=timezone.localdate)
    deadline = models.DateField()
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["deadline", "-id"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.start_date and self.deadline and self.deadline < self.start_date:
            raise ValidationError({"deadline": "The deadline cannot be before the start date."})

    def mark_completed(self):
        self.is_completed = True
        self.completed_at = timezone.now()

    def mark_pending(self):
        self.is_completed = False
        self.completed_at = None

    @property
    def state(self):
        """One of: completed, overdue, upcoming, pending."""
        if self.is_completed:
            return "completed"
        today = timezone.localdate()
        if self.deadline < today:
            return "overdue"
        if (self.deadline - today).days <= 7:
            return "upcoming"
        return "pending"


class ActivityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    message = models.CharField(max_length=255)
    skill = models.ForeignKey(
        Skill,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activities",
    )
    task = models.ForeignKey(
        LearningTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activities",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "activity logs"

    def __str__(self):
        return self.message
