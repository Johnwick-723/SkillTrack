import mimetypes
import re

from django.db import transaction

from activity.models import ActivityEvent
from activity.services import record_event

from .models import LabSubmission
from .storage import delete_file, new_key, write_stream
from .validation import UploadError, sanitize_filename, validate_notes, validate_upload


def _declared_type(upload):
    raw = getattr(upload, "content_type", "") or ""
    if re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", raw.lower()):
        return raw.lower()[:100]
    guessed, _ = mimetypes.guess_type(upload.name or "")
    return (guessed or "application/octet-stream")[:100]


def latest_submission(user, lab):
    return LabSubmission.objects.filter(user=user, lab=lab).order_by("-created_at", "-id").first()


def submit_lab(*, user, lab, upload, checklist_ticks, implementation_notes):
    """Create a self-attested submission. Returns the new LabSubmission.

    Order of operations: validate everything, store the file under a random key, then create the
    record and its activity event in one transaction. If the transaction fails, the stored file is removed.
    """
    items = list(lab.checklist or [])
    if not items:
        raise UploadError("This lab has no checklist yet, so it cannot be submitted.")
    ticked = {}
    for index, _ in enumerate(items):
        ticked[str(index)] = bool(checklist_ticks.get(str(index)))
    if not all(ticked.values()):
        raise UploadError("Tick every checklist item to confirm your work.")

    notes = validate_notes(implementation_notes)
    validate_upload(upload)
    original = sanitize_filename(upload.name)
    key = new_key()
    size, checksum = write_stream(upload, key)
    try:
        with transaction.atomic():
            previous = latest_submission(user, lab)
            submission = LabSubmission.objects.create(
                user=user,
                lab=lab,
                file_storage_key=key,
                original_filename=original,
                content_type=_declared_type(upload),
                size_bytes=size,
                checksum_sha256=checksum,
                checklist={items[int(i)]: v for i, v in ticked.items()},
                implementation_notes=notes,
                supersedes=previous,
            )
            record_event(user, ActivityEvent.Type.LAB, "lab_submission", submission.pk, course=lab.course)
    except Exception:
        delete_file(key)
        raise
    return submission
