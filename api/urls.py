"""URL configuration for the WMS API project."""

from django.contrib import admin
from django.urls import include, path

from api.views import HealthView, RootView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthView.as_view(), name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("accounts.admin_urls")),
    path("api/", include("warehouse.urls")),
    path("", RootView.as_view(), name="root"),
]
