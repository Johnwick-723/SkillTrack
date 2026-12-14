from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from courses.models import Course
from labs.content import LABS
from labs.models import Lab


class Command(BaseCommand):
    help = "Load starter lab definitions. Idempotent: adds missing labs and updates checklists."

    def handle(self, *args, **options):
        added = 0
        with transaction.atomic():
            for course_slug, entries in LABS.items():
                course = Course.objects.filter(slug=course_slug).first()
                if course is None:
                    raise CommandError(f"Course '{course_slug}' is missing. Run load_course_content first.")
                for order, (title, description, checklist) in enumerate(entries):
                    lab, created = Lab.objects.update_or_create(
                        course=course,
                        title=title,
                        defaults={"description": description, "order": order, "checklist": checklist},
                    )
                    added += int(created)
        self.stdout.write(f"Labs added: {added}")
