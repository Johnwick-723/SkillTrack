import re
import unicodedata

from django.conf import settings

MAX_NAME_LENGTH = 120
NOTES_MIN = 20
NOTES_MAX = 2000


class UploadError(Exception):
    pass


def sanitize_filename(raw):
    """Return a safe display name: basename only, no control characters, no path, bounded length."""
    name = (raw or "").replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFKC", name)
    name = "".join(ch for ch in name if ch.isprintable() and ch not in "\x7f")
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" ._-")
    if not name:
        name = "upload"
    if len(name) > MAX_NAME_LENGTH:
        stem, dot, ext = name.rpartition(".")
        ext = ext[:16] if dot else ""
        keep = MAX_NAME_LENGTH - (len(ext) + 1 if ext else 0)
        name = (stem or name)[:keep] + (f".{ext}" if ext else "")
    return name


def validate_upload(upload):
    """Enforce size limits. Any file type is accepted, as agreed; the file is never executed or rendered."""
    if upload is None:
        raise UploadError("Choose a file to upload.")
    size = getattr(upload, "size", 0) or 0
    if size <= 0:
        raise UploadError("The file is empty.")
    limit = settings.LAB_UPLOAD_MAX_BYTES
    if size > limit:
        raise UploadError(f"The file is larger than the {limit // (1024 * 1024)} MB limit.")
    return size


def validate_notes(text):
    text = (text or "").strip()
    if len(text) < NOTES_MIN:
        raise UploadError(f"Describe your implementation in at least {NOTES_MIN} characters.")
    if len(text) > NOTES_MAX:
        raise UploadError(f"Keep the explanation under {NOTES_MAX} characters.")
    return text
