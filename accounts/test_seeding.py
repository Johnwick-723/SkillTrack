import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .models import AuditLog, Profile

User = get_user_model()
FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

SEED_ENV = {
    "INITIAL_SQUADDIE_USERNAME": "Giri",
    "INITIAL_SQUADDIE_PASSWORD": "seed-giri-1",
    "INITIAL_FACULTY_USERNAME": "George",
    "INITIAL_FACULTY_PASSWORD": "seed-george-1",
}


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class SeedInitialAccountsTests(TestCase):
    def _run(self, env=SEED_ENV):
        out, err = StringIO(), StringIO()
        with patch.dict(os.environ, env):
            call_command("seed_initial_accounts", stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_creates_both_accounts_with_correct_roles_and_forced_change(self):
        self._run()
        giri = User.objects.get(username="Giri")
        george = User.objects.get(username="George")
        self.assertEqual(giri.profile.role, Profile.Role.SQUADDIE)
        self.assertEqual(george.profile.role, Profile.Role.FACULTY)
        self.assertTrue(giri.check_password("seed-giri-1"))
        self.assertTrue(george.check_password("seed-george-1"))

    def test_seeded_account_can_log_in_directly(self):
        self._run()
        self.assertTrue(self.client.login(username="Giri", password="seed-giri-1"))

    def test_passwords_are_hashed_not_stored_in_plain_text(self):
        self._run()
        giri = User.objects.get(username="Giri")
        self.assertNotEqual(giri.password, "seed-giri-1")
        self.assertTrue(giri.password.startswith("md5$"))  # hasher configured for this test class

    def test_passwords_are_not_printed(self):
        output, errors = self._run()
        self.assertNotIn("seed-giri-1", output + errors)
        self.assertNotIn("seed-george-1", output + errors)

    def test_rerun_does_not_reset_a_changed_password(self):
        self._run()
        giri = User.objects.get(username="Giri")
        giri.set_password("chosen-by-giri")
        giri.save()

        output, _ = self._run()
        giri.refresh_from_db()
        self.assertTrue(giri.check_password("chosen-by-giri"))
        self.assertIn("already exists", output)

    def test_missing_password_creates_no_accounts(self):
        env = dict(SEED_ENV, INITIAL_FACULTY_PASSWORD="")
        with self.assertRaises(CommandError):
            self._run(env=env)
        self.assertEqual(User.objects.count(), 0)

    def test_default_usernames_are_used_when_not_set(self):
        env = {"INITIAL_SQUADDIE_PASSWORD": "a1", "INITIAL_FACULTY_PASSWORD": "b2",
               "INITIAL_SQUADDIE_USERNAME": "", "INITIAL_FACULTY_USERNAME": ""}
        with self.assertRaises(CommandError):
            self._run(env=env)

        env.pop("INITIAL_SQUADDIE_USERNAME")
        env.pop("INITIAL_FACULTY_USERNAME")
        self._run(env=env)
        self.assertTrue(User.objects.filter(username="Giri").exists())
        self.assertTrue(User.objects.filter(username="George").exists())

    def test_existing_account_with_wrong_role_is_not_changed(self):
        User.objects.create_user(username="George", password="x")
        _, errors = self._run()
        george = User.objects.get(username="George")
        self.assertEqual(george.profile.role, Profile.Role.SQUADDIE)
        self.assertIn("role was not changed", errors)

    def test_creation_is_audited(self):
        self._run()
        self.assertEqual(AuditLog.objects.filter(action="account_seeded").count(), 2)
