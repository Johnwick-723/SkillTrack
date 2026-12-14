from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Profile
from monitoring.models import MonitoringAssignment


class Command(BaseCommand):
    help = "Assign a faculty member to monitor a learner. Idempotent. Faculty can only monitor assigned learners."

    def add_arguments(self, parser):
        parser.add_argument("faculty")
        parser.add_argument("learner")

    def handle(self, *args, **options):
        User = get_user_model()
        faculty = User.objects.filter(username=options["faculty"]).first()
        learner = User.objects.filter(username=options["learner"]).first()
        if faculty is None or learner is None:
            raise CommandError("Both usernames must exist.")
        if faculty.profile.role != Profile.Role.FACULTY:
            raise CommandError(f"{faculty.username} is not a faculty account.")
        if learner.profile.role != Profile.Role.SQUADDIE:
            raise CommandError(f"{learner.username} is not a learner account.")
        _, created = MonitoringAssignment.objects.get_or_create(faculty=faculty, learner=learner)
        self.stdout.write(f"{faculty.username} monitors {learner.username}" + ("" if created else " (already assigned)"))
