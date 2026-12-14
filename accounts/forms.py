from zoneinfo import available_timezones

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm as DjangoPasswordChangeForm

from .models import Profile

TIMEZONE_CHOICES = [(tz, tz) for tz in sorted(available_timezones())]


class ProfileForm(forms.ModelForm):
    """Only display name and timezone are editable. Role is never editable here."""

    timezone = forms.ChoiceField(choices=TIMEZONE_CHOICES, label="Timezone")

    class Meta:
        model = Profile
        fields = ["display_name", "timezone"]


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"autocomplete": "username"})
        self.fields["password"].widget.attrs.update(
            {"autocomplete": "current-password", "id": "id_password"}
        )


class PasswordChangeForm(DjangoPasswordChangeForm):
    """Voluntary change for a signed-in user: current password, new password twice."""

    def clean(self):
        cleaned = super().clean()
        old = cleaned.get("old_password")
        new = cleaned.get("new_password1")
        if old and new and old == new:
            self.add_error(
                "new_password1",
                "Choose a password that is different from your current one.",
            )
        return cleaned


class ResetPasswordForm(forms.Form):
    """Reset with an administrator-issued code. Deliberately has no username field."""

    reset_code = forms.CharField(label="Reset code", max_length=128, strip=True)
    new_password1 = forms.CharField(label="New password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "id": "id_new_password1"}))
    new_password2 = forms.CharField(label="Confirm new password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "id": "id_new_password2"}))

    def clean(self):
        cleaned = super().clean()
        first = cleaned.get("new_password1")
        second = cleaned.get("new_password2")
        if first and second and first != second:
            self.add_error("new_password2", "The two passwords do not match.")
        return cleaned
