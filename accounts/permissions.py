from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _profile_of(request):
    return getattr(request.user, "profile", None)


def role_required(*roles):
    """Allow access only to authenticated users whose Profile role is in `roles`.

    Enforced on the server. Hiding links in templates is not a security control.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            profile = _profile_of(request)
            if profile is None or profile.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def faculty_read_only(allow_writes=False):
    """Reject non-read methods from Faculty accounts.

    Use allow_writes=True only on the reminder endpoint, which enforces its own cooldown.
    Squaddie requests are not affected by this check.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            profile = _profile_of(request)
            is_faculty = profile is not None and profile.is_faculty
            if is_faculty and not allow_writes and request.method not in SAFE_METHODS:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
