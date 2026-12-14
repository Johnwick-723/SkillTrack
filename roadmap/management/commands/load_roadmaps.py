from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from courses.models import Course
from roadmap.content import ROADMAPS
from roadmap.models import Topic


class Command(BaseCommand):
    help = "Load roadmap topic trees for the five courses. Idempotent: adds missing topics only."

    def handle(self, *args, **options):
        with transaction.atomic():
            added = 0
            for course_slug, modules in ROADMAPS.items():
                course = Course.objects.filter(slug=course_slug).first()
                if course is None:
                    raise CommandError(f"Course '{course_slug}' is missing. Run load_course_content first.")
                for module_order, (module_title, subtopics) in enumerate(modules):
                    module, created = Topic.objects.get_or_create(
                        course=course,
                        parent=None,
                        title=module_title,
                        defaults={"order": module_order},
                    )
                    added += int(created)
                    for sub_order, subtopic_title in enumerate(subtopics):
                        _, created = Topic.objects.get_or_create(
                            course=course,
                            parent=module,
                            title=subtopic_title,
                            defaults={"order": sub_order},
                        )
                        added += int(created)
            self.stdout.write(f"Roadmap topics added: {added}")
