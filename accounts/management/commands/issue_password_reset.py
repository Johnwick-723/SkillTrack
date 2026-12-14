from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from accounts.passwordreset import issue_reset_code


class Command(BaseCommand):
    help = (
        "Issue a single-use password reset code for a user. The code is printed once. "
        "Give it to the user through a trusted channel. It expires after "
        "PASSWORD_RESET_TIMEOUT_MINUTES and works once. The user chooses their own new password."
    )

    def add_arguments(self, parser):
        parser.add_argument("username", help="Username of the account to reset.")

    def handle(self, *args, **options):
        username = options["username"].strip()
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No user named '{username}'.")
        if not user.is_active:
            raise CommandError(f"'{username}' is inactive. Reactivate the account first.")

        code = issue_reset_code(user)
        self.stdout.write(f"Reset code for {username} (shown once, valid for a limited time):")
        self.stdout.write(code)
