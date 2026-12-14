from django.urls import path

from . import views

urlpatterns = [
    path("goals/", views.goal_index, name="goals"),
    path("goals/new/", views.goal_create, name="goal_create"),
    path("goals/<int:pk>/", views.goal_detail, name="goal_detail"),
    path("goals/<int:pk>/targets/add/", views.goal_add_target, name="goal_add_target"),
    path("goals/<int:pk>/targets/<int:link_id>/remove/", views.goal_remove_target, name="goal_remove_target"),
    path("goals/<int:pk>/archive/", views.goal_archive, name="goal_archive"),
]
