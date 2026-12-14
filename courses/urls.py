from django.urls import path

from . import views

urlpatterns = [
    path("courses/", views.catalog, name="courses"),
    path("courses/history/", views.history, name="course_history"),
    path("courses/<slug:slug>/", views.course_detail, name="course_detail"),
    path("courses/<slug:slug>/assess/<str:difficulty>/", views.take_assessment, name="take_assessment"),
    path("assessments/<int:pk>/", views.assessment_result, name="assessment_result"),
]
