from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),

    # Authentication
    path("login/", views.SkillTrackLoginView.as_view(), name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),

    # Profile
    path("profile/", views.profile_view, name="profile"),

    # Skills
    path("skills/", views.skill_list, name="skill_list"),
    path("skills/new/", views.skill_create, name="skill_create"),
    path("skills/<int:pk>/edit/", views.skill_update, name="skill_update"),
    path("skills/<int:pk>/delete/", views.skill_delete, name="skill_delete"),

    # Learning planner
    path("planner/", views.planner_list, name="planner"),
    path("planner/new/", views.task_create, name="task_create"),
    path("planner/<int:pk>/edit/", views.task_update, name="task_update"),
    path("planner/<int:pk>/delete/", views.task_delete, name="task_delete"),
    path("planner/<int:pk>/toggle/", views.task_toggle, name="task_toggle"),

    # Progress reports
    path("progress/", views.progress_report, name="progress"),

    # System status and networking
    path("status/", views.system_status, name="system_status"),
    path("api/health/", views.health_check, name="health_check"),
]
