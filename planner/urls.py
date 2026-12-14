from django.urls import path

from . import views

urlpatterns = [
    path("planner/", views.planner_week, name="planner"),
    path("planner/blocks/new/", views.block_create, name="block_create"),
    path("planner/blocks/<int:pk>/complete/", views.block_complete, name="block_complete"),
    path("planner/blocks/<int:pk>/reopen/", views.block_reopen, name="block_reopen"),
    path("planner/blocks/<int:pk>/delete/", views.block_delete, name="block_delete"),
]
