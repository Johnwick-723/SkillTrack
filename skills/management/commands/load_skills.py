from django.core.management.base import BaseCommand
from django.db import transaction

from courses.models import Course, Difficulty
from labs.models import Lab
from skills.models import Skill, SkillLink

# Starter skill map: one skill per course, linked to all three tiers and to that course's labs.
SKILL_FOR_COURSE = {
    "core-python": "Core Python",
    "computer-networks": "Computer Networks",
    "aws": "AWS",
    "cloud-computing": "Cloud Computing",
    "django": "Django",
}


class Command(BaseCommand):
    help = "Load the starter skill map. Idempotent. Every course link covers all three tiers."

    def handle(self, *args, **options):
        created_links = 0
        with transaction.atomic():
            for course_slug, skill_name in SKILL_FOR_COURSE.items():
                course = Course.objects.filter(slug=course_slug).first()
                if course is None:
                    self.stderr.write(f"Skipping {skill_name}: course '{course_slug}' is missing.")
                    continue
                skill, _ = Skill.objects.get_or_create(name=skill_name)
                for value, _label in Difficulty.choices:
                    _, created = SkillLink.objects.get_or_create(skill=skill, course=course, difficulty=value)
                    created_links += int(created)
                for lab in Lab.objects.filter(course=course):
                    _, created = SkillLink.objects.get_or_create(skill=skill, lab=lab)
                    created_links += int(created)
        self.stdout.write(f"Skill links added: {created_links}")
