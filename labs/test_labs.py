import shutil
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from activity.models import ActivityEvent
from courses.models import Course

from .models import Lab, LabSubmission
from .services import submit_lab
from .storage import StorageError, path_for_key, storage_root
from .validation import UploadError, sanitize_filename, validate_notes, validate_upload

User = get_user_model()
FAST = ["django.contrib.auth.hashers.MD5PasswordHasher"]
NOTES = "I built the parser, validated each line and wrote two tests."


def _user(name, role=Profile.Role.SQUADDIE):
    user = User.objects.create_user(username=name, password="pw-test-1")
    user.profile.role = role
    user.profile.save()
    return user


class LabBase(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.override = override_settings(LAB_STORAGE_ROOT=self.tmp, PASSWORD_HASHERS=FAST)
        self.override.enable()
        self.course = Course.objects.create(name="Core Python", slug="core-python", order=1)
        self.lab = Lab.objects.create(
            course=self.course, title="Parser", order=1,
            checklist=["Reads the input", "Includes a test", "Runs cleanly"],
        )
        self.giri = _user("Giri")
        self.george = _user("George", Profile.Role.FACULTY)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def upload(self, name="solution.py", data=b"print('hi')\n", content_type="text/x-python"):
        return SimpleUploadedFile(name, data, content_type=content_type)

    def submit(self, user=None, name="solution.py", data=b"print('hi')\n", ticks=None, notes=NOTES):
        ticks = ticks if ticks is not None else {"0": True, "1": True, "2": True}
        return submit_lab(
            user=user or self.giri, lab=self.lab, upload=self.upload(name, data),
            checklist_ticks=ticks, implementation_notes=notes,
        )


class FilenameSanitisationTests(TestCase):
    def test_path_components_are_removed(self):
        self.assertEqual(sanitize_filename("../../etc/passwd"), "passwd")
        self.assertEqual(sanitize_filename("C:\\Users\\me\\report.pdf"), "report.pdf")

    def test_unsafe_characters_are_replaced(self):
        self.assertEqual(sanitize_filename("my file<script>.js"), "my file_script_.js")

    def test_control_characters_are_dropped(self):
        self.assertNotIn("\x00", sanitize_filename("evil\x00name.txt"))
        self.assertNotIn("\n", sanitize_filename("line\nbreak.txt"))

    def test_empty_or_dot_names_fall_back(self):
        self.assertEqual(sanitize_filename(""), "upload")
        self.assertEqual(sanitize_filename("..."), "upload")

    def test_long_names_keep_extension_and_are_bounded(self):
        name = sanitize_filename("a" * 400 + ".tar.gz")
        self.assertLessEqual(len(name), 120)
        self.assertTrue(name.endswith(".gz"))


class UploadValidationTests(LabBase):
    @override_settings(LAB_UPLOAD_MAX_BYTES=100)
    def test_file_over_limit_is_rejected(self):
        with self.assertRaises(UploadError):
            validate_upload(self.upload(data=b"x" * 101))

    @override_settings(LAB_UPLOAD_MAX_BYTES=100)
    def test_file_at_limit_is_accepted(self):
        self.assertEqual(validate_upload(self.upload(data=b"x" * 100)), 100)

    def test_empty_file_is_rejected(self):
        with self.assertRaises(UploadError):
            validate_upload(self.upload(data=b""))

    def test_missing_file_is_rejected(self):
        with self.assertRaises(UploadError):
            validate_upload(None)

    def test_notes_must_be_substantive(self):
        with self.assertRaises(UploadError):
            validate_notes("too short")
        with self.assertRaises(UploadError):
            validate_notes("x" * 2001)

    def test_any_file_type_is_accepted_but_stored_privately(self):
        sub = self.submit(name="payload.exe", data=b"MZ\x90\x00")
        self.assertEqual(sub.original_filename, "payload.exe")
        self.assertTrue(path_for_key(sub.file_storage_key).is_file())

    def test_stored_under_random_key_not_original_name(self):
        sub = self.submit(name="secret-plan.txt")
        self.assertRegex(sub.file_storage_key, r"^[0-9a-f]{32}$")
        self.assertNotIn("secret-plan", sub.file_storage_key)
        self.assertNotIn("secret-plan", str(path_for_key(sub.file_storage_key)))

    def test_two_uploads_of_same_file_get_different_keys(self):
        first = self.submit()
        second = self.submit()
        self.assertNotEqual(first.file_storage_key, second.file_storage_key)

    def test_checksum_matches_content(self):
        import hashlib
        data = b"abc" * 1000
        sub = self.submit(data=data)
        self.assertEqual(sub.checksum_sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(sub.size_bytes, len(data))

    def test_declared_content_type_is_normalised(self):
        sub = submit_lab(
            user=self.giri, lab=self.lab,
            upload=SimpleUploadedFile("a.txt", b"x" * 50, content_type="NOT A TYPE!!"),
            checklist_ticks={"0": True, "1": True, "2": True}, implementation_notes=NOTES,
        )
        self.assertEqual(sub.content_type, "text/plain")


class StorageSafetyTests(LabBase):
    def test_keys_must_be_32_hex_characters(self):
        for bad in ["../../etc/passwd", "abc", "g" * 32, "", None]:
            with self.subTest(key=bad):
                with self.assertRaises(StorageError):
                    path_for_key(bad)

    def test_storage_root_is_outside_static_and_media(self):
        from django.conf import settings
        root = str(storage_root())
        self.assertFalse(root.startswith(str(settings.BASE_DIR / "static")))
        self.assertFalse(root.startswith(str(settings.BASE_DIR / "media")))
        self.assertTrue(root.startswith(self.tmp) or root.startswith(str(settings.LAB_STORAGE_ROOT)))

    def test_failed_database_write_removes_stored_file(self):
        before = set(p for p in storage_root().rglob("*") if p.is_file())
        with patch_create_failure():
            with self.assertRaises(RuntimeError):
                self.submit()
        after = set(p for p in storage_root().rglob("*") if p.is_file())
        self.assertEqual(before, after)


class patch_create_failure:
    """Force LabSubmission.objects.create to fail so cleanup can be tested."""

    def __enter__(self):
        from unittest import mock
        self.patcher = mock.patch("labs.services.LabSubmission.objects.create", side_effect=RuntimeError("db down"))
        self.patcher.start()

    def __exit__(self, *exc):
        self.patcher.stop()
        return False


class DownloadAccessTests(LabBase):
    def setUp(self):
        super().setUp()
        self.sub = self.submit(name="report.txt", data=b"hello world content")

    def test_owner_can_download_with_attachment_headers(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("lab_download", args=[self.sub.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("report.txt", response["Content-Disposition"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("sandbox", response["Content-Security-Policy"])
        self.assertEqual(b"".join(response.streaming_content), b"hello world content")

    def test_other_learner_gets_404(self):
        other = _user("Other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("lab_download", args=[self.sub.pk])).status_code, 404)

    def test_faculty_cannot_download_learner_files(self):
        self.client.force_login(self.george)
        self.assertEqual(self.client.get(reverse("lab_download", args=[self.sub.pk])).status_code, 403)

    def test_anonymous_request_is_redirected_to_login(self):
        response = self.client.get(reverse("lab_download", args=[self.sub.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_missing_stored_file_returns_404_not_500(self):
        path_for_key(self.sub.file_storage_key).unlink()
        self.client.force_login(self.giri)
        self.assertEqual(self.client.get(reverse("lab_download", args=[self.sub.pk])).status_code, 404)

    def test_files_are_never_served_from_static_or_media_urls(self):
        response = self.client.get(f"/static/{self.sub.file_storage_key}")
        self.assertEqual(response.status_code, 404)

    def test_no_file_path_is_rendered_in_the_page(self):
        self.client.force_login(self.giri)
        response = self.client.get(reverse("lab_detail", args=[self.lab.pk]))
        self.assertNotContains(response, str(storage_root()))
        self.assertNotContains(response, self.sub.file_storage_key)


class SubmissionHistoryTests(LabBase):
    def test_resubmission_links_to_previous_version(self):
        first = self.submit()
        second = self.submit()
        self.assertIsNone(first.supersedes)
        self.assertEqual(second.supersedes, first)

    def test_history_keeps_every_version(self):
        self.submit(); self.submit(); self.submit()
        self.assertEqual(LabSubmission.objects.filter(user=self.giri, lab=self.lab).count(), 3)

    def test_submission_cannot_be_edited(self):
        sub = self.submit()
        sub.implementation_notes = "rewritten after the fact"
        with self.assertRaises(PermissionDenied):
            sub.save()

    def test_submission_cannot_be_deleted(self):
        sub = self.submit()
        with self.assertRaises(PermissionDenied):
            sub.delete()

    def test_queryset_status_cannot_be_anything_but_self_attested(self):
        sub = self.submit()
        self.assertEqual(sub.status, "self_attested")
        self.assertEqual(LabSubmission.Status.values, ["self_attested"])

    def test_zero_size_row_is_rejected_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LabSubmission.objects.create(
                    user=self.giri, lab=self.lab, file_storage_key="a" * 32, original_filename="x",
                    content_type="text/plain", size_bytes=0, checksum_sha256="0" * 64,
                    checklist={}, implementation_notes=NOTES,
                )

    def test_checklist_must_be_fully_ticked(self):
        with self.assertRaises(UploadError):
            self.submit(ticks={"0": True, "1": False, "2": True})
        self.assertEqual(LabSubmission.objects.count(), 0)

    def test_lab_without_checklist_cannot_be_submitted(self):
        self.lab.checklist = []
        self.lab.save()
        with self.assertRaises(UploadError):
            self.submit()

    def test_submission_creates_one_activity_event(self):
        sub = self.submit()
        events = ActivityEvent.objects.filter(event_type="lab_submitted", source_id=sub.pk)
        self.assertEqual(events.count(), 1)
        self.assertEqual(events.get().course, self.course)

    def test_resubmission_creates_its_own_event(self):
        self.submit(); self.submit()
        self.assertEqual(ActivityEvent.objects.filter(event_type="lab_submitted").count(), 2)


class LabViewTests(LabBase):
    def test_submit_view_saves_and_redirects(self):
        self.client.force_login(self.giri)
        response = self.client.post(
            reverse("lab_submit", args=[self.lab.pk]),
            {"file": self.upload(), "implementation_notes": NOTES, "tick_0": "on", "tick_1": "on", "tick_2": "on"},
        )
        self.assertRedirects(response, reverse("lab_detail", args=[self.lab.pk]), fetch_redirect_response=False)
        self.assertEqual(LabSubmission.objects.count(), 1)

    def test_invalid_submission_rerenders_with_status_400(self):
        self.client.force_login(self.giri)
        response = self.client.post(
            reverse("lab_submit", args=[self.lab.pk]),
            {"file": self.upload(), "implementation_notes": NOTES},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(LabSubmission.objects.count(), 0)

    def test_faculty_cannot_submit(self):
        self.client.force_login(self.george)
        response = self.client.post(reverse("lab_submit", args=[self.lab.pk]), {})
        self.assertEqual(response.status_code, 403)

    def test_lab_pages_require_login(self):
        for url in [reverse("labs"), reverse("lab_detail", args=[self.lab.pk])]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_load_labs_command_is_idempotent(self):
        call_command("load_course_content", stdout=StringIO())
        call_command("load_labs", stdout=StringIO())
        count = Lab.objects.count()
        call_command("load_labs", stdout=StringIO())
        self.assertEqual(Lab.objects.count(), count)
        self.assertTrue(all(lab.checklist for lab in Lab.objects.all()))


class LabModelConstraintTests(LabBase):
    def test_lab_title_unique_within_course(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Lab.objects.create(course=self.course, title="Parser", order=2)
