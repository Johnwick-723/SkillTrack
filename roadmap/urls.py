from django.urls import path

from . import views

urlpatterns = [
    path("roadmap/", views.roadmap_index, name="roadmap"),
    path("roadmap/<slug:slug>/", views.course_roadmap, name="course_roadmap"),
    path("roadmap/<slug:slug>/data/", views.roadmap_data, name="roadmap_data"),
    path("roadmap/topics/<int:topic_id>/status/", views.set_topic_status, name="topic_status"),
    path("roadmap/topics/<int:topic_id>/suggestion/", views.topic_suggestion, name="topic_suggestion"),
]
