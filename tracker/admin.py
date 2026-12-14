from django.contrib import admin

from .models import ActivityLog, LearningTask, Profile, Skill


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "jostel_role", "updated_at")
    search_fields = ("user__username", "user__email", "jostel_role")


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "category", "difficulty", "status", "progress", "target_date")
    list_filter = ("status", "difficulty", "category")
    search_fields = ("name", "owner__username")


@admin.register(LearningTask)
class LearningTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "skill", "deadline", "is_completed")
    list_filter = ("is_completed", "deadline")
    search_fields = ("title", "owner__username")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("message", "user", "created_at")
    list_filter = ("created_at",)
    search_fields = ("message", "user__username")
