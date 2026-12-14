"""Private file storage for lab uploads.

- Files live under LAB_STORAGE_ROOT, which is outside STATIC and MEDIA roots and never served directly.
- Each file gets a random 32-hex key. The original filename is only metadata.
- Keys are validated before use, and resolved paths must stay inside the storage root.
- Production should point LAB_STORAGE_ROOT at a private volume, or swap this module for an
  object-store backend (for example Cloudflare R2). The interface below stays the same.
"""
import hashlib
import os
import re
import secrets
from pathlib import Path

from django.conf import settings

KEY_PATTERN = re.compile(r"^[0-9a-f]{32}$")
CHUNK = 64 * 1024


class StorageError(Exception):
    pass


def storage_root():
    return Path(settings.LAB_STORAGE_ROOT).resolve()


def new_key():
    return secrets.token_hex(16)


def path_for_key(key):
    if not KEY_PATTERN.match(key or ""):
        raise StorageError("Invalid storage key.")
    root = storage_root()
    path = (root / key[:2] / key[2:4] / key).resolve()
    if os.path.commonpath([str(root), str(path)]) != str(root):
        raise StorageError("Storage path escaped the storage root.")
    return path


def write_stream(upload, key):
    """Write an uploaded file to its key. Returns (size_bytes, sha256_hex)."""
    path = path_for_key(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with open(path, "xb") as handle:  # 'x' refuses to overwrite an existing file
            for chunk in upload.chunks(CHUNK):
                digest.update(chunk)
                size += len(chunk)
                handle.write(chunk)
    except Exception:
        delete_file(key)
        raise
    return size, digest.hexdigest()


def open_for_read(key):
    return open(path_for_key(key), "rb")


def delete_file(key):
    try:
        path_for_key(key).unlink()
    except (FileNotFoundError, StorageError):
        pass
