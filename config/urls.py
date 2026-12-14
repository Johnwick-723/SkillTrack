from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("courses.urls")),
    path("", include("roadmap.urls")),
    path("", include("labs.urls")),
    path("", include("skills.urls")),
    path("", include("goals.urls")),
    path("", include("planner.urls")),
    path("", include("monitoring.urls")),
    path("", include("core.urls")),
]
