from django.apps import AppConfig


class RoadmapConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "roadmap"

    def ready(self):
        from courses.signals import assessment_passed

        from .services import handle_passed_assessment

        assessment_passed.connect(
            handle_passed_assessment,
            dispatch_uid="roadmap_handle_passed_assessment",
        )
