"""Light and dark theme selection.

Signed-in users: the choice is stored on Profile.theme. Everyone (including signed-out visitors on
the sign-in page) also gets a cookie, so the choice survives sign-out and page reloads. The server
renders data-theme on <html>, so the correct theme is painted on the first frame with no white flash.
"""
from django.conf import settings

THEMES = ("light", "dark")
DEFAULT_THEME = "light"
COOKIE_NAME = "skilltrack_theme"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


def resolve_theme(request):
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None) if user is not None and user.is_authenticated else None
    if profile is not None and profile.theme in THEMES:
        return profile.theme
    cookie = request.COOKIES.get(COOKIE_NAME)
    return cookie if cookie in THEMES else DEFAULT_THEME


def apply_cookie(response, theme):
    response.set_cookie(
        COOKIE_NAME,
        theme,
        max_age=COOKIE_MAX_AGE,
        samesite="Lax",
        secure=not settings.DEBUG,
        httponly=False,
    )
    return response
