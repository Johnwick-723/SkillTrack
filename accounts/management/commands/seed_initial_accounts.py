import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts import audit
from accounts.models import Profile, User

# Credentials come only from environment variables. They are never written into source code.
ACCOUNT_SPECS = (
    {
        "username_var": "INITIAL_SQUADDIE_USERNAME",
        "username_default": "Giri",
        "password_var": "INITIAL_SQUADDIE_PASSWORD",
        "role": Profile.Role.SQUADDIE,
    },
    {
        "username_var": "INITIAL_FACULTY_USERNAME",
        "username_default": "George",
        "password_var": "INITIAL_FACULTY_PASSWORD",
        "role": Profile.Role.FACULTY,
    },
)


class Command(BaseCommand):
    help = (
        "Create the two initial accounts from environment variables. Each account is "
        "created with their chosen password. Existing accounts are never modified, so "
        "running this command again cannot reset a password the user has already changed."
    )

    def handle(self, *args, **options):
        # Validate everything before writing anything, so a missing variable creates no accounts.
        planned = []
        for spec in ACCOUNT_SPECS:
            username = os.environ.get(spec["username_var"], spec["username_default"]).strip()
            password = os.environ.get(spec["password_var"], "")
            if not username:
                raise CommandError(f"{spec['username_var']} must not be empty.")
            if not password:
                raise CommandError(
                    f"{spec['password_var']} is not set. No accounts were created."
                )
            planned.append((username, password, spec["role"]))

        with transaction.atomic():
            for username, password, role in planned:
                existing = User.objects.filter(username=username).first()
                if existing is not None:
                    current_role = existing.profile.role
                    self.stdout.write(
                        f"{username}: already exists. Password and flags left unchanged."
                    )
                    if current_role != role:
                        self.stderr.write(
                            f"WARNING: {username} exists with role '{current_role}', "
                            f"expected '{role}'. The role was not changed."
                        )
                    continue

                user = User.objects.create_user(username=username, password=password)
                user.profile.role = role
                user.profile.save(update_fields=["role"])
                audit.record("account_seeded", target=user, role=role)
                self.stdout.write(
                    f"{username}: created as '{role}'."
                )
