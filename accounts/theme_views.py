from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .theme import THEMES, apply_cookie


@require_POST
def set_theme(request):
    theme = request.POST.get("theme", "")
    if theme not in THEMES:
        return JsonResponse({"error": "Unknown theme."}, status=400)
    if request.user.is_authenticated and getattr(request.user, "profile", None) is not None:
        profile = request.user.profile
        if profile.theme != theme:
            profile.theme = theme
            profile.save(update_fields=["theme"])
    if request.headers.get("Accept", "").startswith("application/json") or request.headers.get("X-Requested-With") == "fetch":
        response = JsonResponse({"theme": theme})
    else:
        next_url = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            next_url = "/"
        response = redirect(next_url)
    return apply_cookie(response, theme)
