from .models import AuditLog


def record(action, *, actor=None, target=None, ip_address="", **metadata):
    """Append one audit entry. This module only inserts; it never updates or deletes."""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=type(target).__name__ if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        ip_address=ip_address or "",
        metadata=metadata,
    )
