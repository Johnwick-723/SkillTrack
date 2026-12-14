from django.urls import path

from . import views

urlpatterns = [
    path("monitor/", views.monitor_home, name="monitor"),
    path("monitor/learners/<int:pk>/", views.learner_detail, name="learner_detail"),
    path("monitor/learners/<int:pk>/labs/<int:submission_id>/download/", views.learner_lab_download, name="learner_lab_download"),
    path("monitor/learners/<int:pk>/reminders/", views.send_reminder_view, name="send_reminder"),
    path("notifications/", views.notifications_list, name="notifications"),
    path("notifications/<int:pk>/read/", views.notification_read, name="notification_read"),
    path("notifications/read-all/", views.notifications_read_all, name="notifications_read_all"),
    path("activity/", views.activity_page, name="activity"),
]
