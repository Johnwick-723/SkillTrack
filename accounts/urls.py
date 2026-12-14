from django.contrib.auth.views import LogoutView
from django.urls import path

from . import theme_views, views

urlpatterns = [
    path("accounts/login/", views.LoginView.as_view(), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/password/change/", views.PasswordChangeView.as_view(), name="password_change"),
    path("accounts/password/reset/", views.ForgotPasswordView.as_view(), name="password_reset"),
    path("profile/", views.profile_view, name="profile"),
    path("theme/", theme_views.set_theme, name="set_theme"),
]
