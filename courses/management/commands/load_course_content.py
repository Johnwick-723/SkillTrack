from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from courses.content.bank import COURSES, QUESTIONS
from courses.models import Choice, Course, Question


class Command(BaseCommand):
    help = (
        "Load the five courses and the starter MCQ bank. Idempotent: re-running updates "
        "names and missing questions but never deletes anything."
    )

    def handle(self, *args, **options):
        # Validate the bank before writing anything.
        for course_slug, difficulty, text, correct, wrong in QUESTIONS:
            if correct in wrong or len(set(wrong)) != len(wrong):
                raise CommandError(f"Bad choices for question: {text}")

        with transaction.atomic():
            for order, (name, slug) in enumerate(COURSES):
                Course.objects.update_or_create(slug=slug, defaults={"name": name, "order": order})
            self.stdout.write(f"Courses ready: {len(COURSES)}")

            created = 0
            for course_slug, difficulty, text, correct, wrong in QUESTIONS:
                course = Course.objects.get(slug=course_slug)
                question, was_created = Question.objects.get_or_create(
                    course=course, difficulty=difficulty, text=text
                )
                created += int(was_created)
                # Clear the correct flag first so the one-correct-per-question constraint holds.
                Choice.objects.filter(question=question, is_correct=True).update(is_correct=False)
                for choice_text in [correct, *wrong]:
                    Choice.objects.update_or_create(
                        question=question,
                        text=choice_text,
                        defaults={"is_correct": choice_text == correct},
                    )
            self.stdout.write(f"Questions added: {created} (existing questions were left unchanged)")
