from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    AccountLockout,
    AuditLog,
    LoginAttempt,
    LoginEvent,
    PasswordResetToken,
    Profile,
    TimezoneChange,
    User,
)


@admin.register(User)
class AppUserAdmin(UserAdmin):
    pass


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "timezone")
    list_filter = ("role",)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Records written by the application are displayed but never edited in admin."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TimezoneChange)
class TimezoneChangeAdmin(ReadOnlyAdmin):
    list_display = ("user", "old_timezone", "new_timezone", "changed_at")


@admin.register(LoginAttempt)
class LoginAttemptAdmin(ReadOnlyAdmin):
    list_display = ("username", "ip_address", "succeeded", "created_at")
    list_filter = ("succeeded",)


@admin.register(AccountLockout)
class AccountLockoutAdmin(ReadOnlyAdmin):
    list_display = ("user", "failed_count", "locked_until")


@admin.register(LoginEvent)
class LoginEventAdmin(ReadOnlyAdmin):
    list_display = ("user", "ip_address", "created_at")


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "action", "actor", "target_type", "target_id", "ip_address")
    list_filter = ("action",)


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(ReadOnlyAdmin):
    list_display = ("user", "created_at", "expires_at", "used_at")
    exclude = ("token_hash",)
