from django.urls import path

from .views import (
    DashboardHistoryView,
    DashboardSummaryView,
    LoadView,
    LocationListView,
    PalletDetailView,
    ShuttleView,
    UnloadView,
)

app_name = "warehouse"

urlpatterns = [
    path("locations/", LocationListView.as_view(), name="locations"),
    path("pallets/<int:pk>/", PalletDetailView.as_view(), name="pallet-detail"),
    path("operations/load/", LoadView.as_view(), name="load"),
    path("operations/unload/", UnloadView.as_view(), name="unload"),
    path("shuttle/", ShuttleView.as_view(), name="shuttle"),
    path(
        "dashboard/summary/",
        DashboardSummaryView.as_view(),
        name="dashboard-summary",
    ),
    path(
        "dashboard/history/",
        DashboardHistoryView.as_view(),
        name="dashboard-history",
    ),
]
