from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View

from . import audit
from .forms import LoginForm, PasswordChangeForm, ProfileForm, ResetPasswordForm
from .models import TimezoneChange
from .passwordreset import InvalidResetCode, redeem_reset_code, reset_attempts_blocked
from .ratelimit import get_client_ip, is_login_blocked, record_login_failure, record_login_success


def _locked_message():
    minutes = settings.LOGIN_RATE_LIMIT["ACCOUNT_LOCK_MINUTES"]
    # Same wording for locked accounts, unknown usernames and blocked IPs, so the response
    # does not reveal whether an account exists.
    return f"Too many failed sign-in attempts. Please wait about {minutes} minutes and try again."


def role_home_url(user):
    """Each role has its own dashboard: Faculty to monitoring, Squaddie to the learner dashboard."""
    profile = getattr(user, "profile", None)
    if profile is not None and profile.is_faculty:
        return reverse("monitor")
    return reverse("dashboard")


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def _submitted_username(self):
        return (self.request.POST.get("username") or "").strip()[:150]

    def _locked_response(self):
        form = self.get_form_class()()
        context = self.get_context_data(form=form, locked_message=_locked_message())
        return self.render_to_response(context, status=429)

    def post(self, request, *args, **kwargs):
        username = self._submitted_username()
        ip = get_client_ip(request)
        if is_login_blocked(username, ip):
            # Blocked attempts are not recorded as new failures, so they do not extend the lock.
            audit.record("login_blocked", ip_address=ip, username=username)
            return self._locked_response()
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        username = self._submitted_username()
        ip = get_client_ip(self.request)
        now_locked = record_login_failure(username, ip)
        audit.record("login_failed", ip_address=ip, username=username)
        if now_locked:
            return self._locked_response()
        return super().form_invalid(form)

    def form_valid(self, form):
        user = form.get_user()
        response = super().form_valid(form)
        ip = get_client_ip(self.request)
        record_login_success(user, ip)
        audit.record("login_succeeded", actor=user, target=user, ip_address=ip)
        return response

    def get_success_url(self):
        # A safe `next` URL wins. Otherwise go to the dashboard for the user's role.
        return self.get_redirect_url() or role_home_url(self.request.user)


class PasswordChangeView(auth_views.PasswordChangeView):
    """Voluntary password change for a signed-in user. Not a forced first-login step."""

    template_name = "registration/password_change.html"
    form_class = PasswordChangeForm
    success_url = reverse_lazy("dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        audit.record("password_changed", actor=user, target=user, ip_address=get_client_ip(self.request))
        messages.success(self.request, "Password updated.")
        return response


class ForgotPasswordView(View):
    """Reset with an administrator-issued, single-use, time-limited code. No username input."""

    template_name = "registration/forgot_password.html"

    def get(self, request):
        return render(request, self.template_name, {"form": ResetPasswordForm()})

    def post(self, request):
        ip = get_client_ip(request)
        if reset_attempts_blocked(ip):
            audit.record("password_reset_blocked", ip_address=ip)
            return render(
                request,
                self.template_name,
                {
                    "form": ResetPasswordForm(),
                    "blocked_message": "Too many incorrect reset codes. Please try again later.",
                },
                status=429,
            )

        form = ResetPasswordForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})

        try:
            redeem_reset_code(
                form.cleaned_data["reset_code"],
                form.cleaned_data["new_password1"],
                ip_address=ip,
            )
        except InvalidResetCode:
            audit.record("password_reset_failed", ip_address=ip)
            form.add_error(None, "This reset code is invalid, expired or already used.")
            return render(request, self.template_name, {"form": form})

        messages.success(request, "Your password has been reset. You can now log in.")
        return redirect("login")


@login_required
def profile_view(request):
    profile = request.user.profile
    old_timezone = profile.timezone

    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            with transaction.atomic():
                form.save()
                if old_timezone != profile.timezone:
                    TimezoneChange.objects.create(
                        user=request.user,
                        old_timezone=old_timezone,
                        new_timezone=profile.timezone,
                    )
            messages.success(request, "Profile updated.")
            return redirect("profile")
    else:
        form = ProfileForm(instance=profile)

    return render(request, "accounts/profile.html", {"form": form, "profile": profile})
