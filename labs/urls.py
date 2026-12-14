from django.urls import path

from . import views

urlpatterns = [
    path("labs/", views.lab_index, name="labs"),
    path("labs/<int:pk>/", views.lab_detail, name="lab_detail"),
    path("labs/<int:pk>/submit/", views.lab_submit, name="lab_submit"),
    path("labs/submissions/<int:pk>/download/", views.lab_download, name="lab_download"),
]
