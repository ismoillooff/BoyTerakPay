"""Ildiz URL konfiguratsiyasi. Barcha API /api/v1/ ostida versiyalanadi."""

from django.contrib import admin
from django.urls import include, path

from core.django_admin_guard import guarded_admin_login
from core.views import health_view

urlpatterns = [
    # Standart admin login'dan OLDIN turishi shart — hisob qulfi bilan o'ralgan.
    path("django-admin/login/", guarded_admin_login, name="django_admin_login_guarded"),
    path("django-admin/", admin.site.urls),
    path("api/v1/health/", health_view, name="health"),
    path("api/v1/", include("config.api_urls")),
]

admin.site.site_header = "Boyterak Pay — boshqaruv"
admin.site.site_title = "Boyterak Pay"
admin.site.index_title = "Bozor boshqaruvi"
