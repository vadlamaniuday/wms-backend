from django.urls import path

from .views import (
    LoadView,
    LocationListView,
    PalletDetailView,
    UnloadView,
)

app_name = "warehouse"

urlpatterns = [
    path("locations/", LocationListView.as_view(), name="locations"),
    path("pallets/<int:pk>/", PalletDetailView.as_view(), name="pallet-detail"),
    path("operations/load/", LoadView.as_view(), name="load"),
    path("operations/unload/", UnloadView.as_view(), name="unload"),
]
