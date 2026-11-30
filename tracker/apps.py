from django.apps import AppConfig


class TrackerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "tracker"
    verbose_name = "SkillTrack"

    def ready(self):
        # Registers the signal that creates a Profile for every new user.
        from . import signals  # noqa: F401
