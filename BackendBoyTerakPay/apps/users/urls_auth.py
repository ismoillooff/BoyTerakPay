from django.urls import path

from apps.users.views_admin_auth import (
    AdminLoginView,
    AdminLogoutView,
    AdminMeView,
    AdminRefreshView,
)
from apps.users.views_auth import MeView, MiniAppAuthView, MiniAppPasswordLoginView

urlpatterns = [
    # --- Telegram Mini App
    path("telegram/miniapp/", MiniAppAuthView.as_view(), name="miniapp-auth"),
    # --- Mini App brauzerda (Telegram'siz): telefon + parol
    path("miniapp/login/", MiniAppPasswordLoginView.as_view(), name="miniapp-password-login"),
    path("me/", MeView.as_view(), name="auth-me"),

    # --- Admin web (ALOHIDA xavfsizlik chegarasi, 76-bo'lim)
    path("admin/login/", AdminLoginView.as_view(), name="admin-login"),
    path("admin/refresh/", AdminRefreshView.as_view(), name="admin-refresh"),
    path("admin/logout/", AdminLogoutView.as_view(), name="admin-logout"),
    path("admin/me/", AdminMeView.as_view(), name="admin-me"),
]
