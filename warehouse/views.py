from datetime import timedelta

from django.db.models import Prefetch, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAuditorOrAdminRole, IsTechnicianOrAdminRole

from .models import Location, Movement, OccupancySnapshot, Pallet, Shuttle
from .serializers import (
    HistoryQuerySerializer,
    LoadRequestSerializer,
    LocationSerializer,
    MovementSerializer,
    PalletSerializer,
    ShuttleSerializer,
    UnloadRequestSerializer,
)
from .services import load_pallet, unload_pallet

STORAGE_TOTAL = 24


class LocationListView(APIView):
    """The complete 5x5 floor, including the transfer point A1."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        locations = Location.objects.prefetch_related(
            Prefetch(
                "pallets",
                queryset=Pallet.objects.filter(
                    status=Pallet.Status.IN_STORAGE
                ).select_related("location"),
                to_attr="active_pallets",
            )
        )
        data = LocationSerializer(locations, many=True).data

        occupied = sum(1 for item in data if item["status"] == "occupied")
        storage_total = sum(1 for item in data if not item["is_transfer"])
        return Response(
            {
                "locations": data,
                "totals": {
                    "storage_locations": storage_total,
                    "occupied": occupied,
                    "free": storage_total - occupied,
                },
                "server_time": timezone.now().isoformat(),
            }
        )


class PalletDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        pallet = get_object_or_404(
            Pallet.objects.select_related("location", "loaded_by"),
            pk=pk,
        )
        return Response(PalletSerializer(pallet).data)


class LoadView(APIView):
    permission_classes = [IsTechnicianOrAdminRole]

    def post(self, request):
        serializer = LoadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        pallet = load_pallet(
            actor=request.user,
            pallet_number=data["pallet_number"],
            barcode=data["barcode"],
            item_name=data["item_name"],
            quantity=data["quantity"],
            destination=data["destination"],
        )
        return Response(
            {
                "message": (
                    f"Pallet {pallet.pallet_number} was palletized at A1 and "
                    f"transferred to {pallet.location.code}."
                ),
                "pallet": PalletSerializer(pallet).data,
            },
            status=status.HTTP_201_CREATED,
        )


class UnloadView(APIView):
    permission_classes = [IsTechnicianOrAdminRole]

    def post(self, request):
        serializer = UnloadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        pallet = unload_pallet(
            actor=request.user,
            location_code=data["location"],
        )
        return Response(
            {
                "message": (
                    f"Pallet {pallet.pallet_number} returned from "
                    f"{pallet.last_location_code} to A1 and left warehouse stock."
                ),
                "released_pallet": PalletSerializer(pallet).data,
            }
        )


class ShuttleView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        shuttle = Shuttle.objects.first()
        if shuttle is None:
            return Response(
                {"detail": "No shuttle is configured for this warehouse."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(ShuttleSerializer(shuttle).data)


class DashboardSummaryView(APIView):
    permission_classes = [IsAuditorOrAdminRole]

    def get(self, request):
        storage_locations = Location.objects.filter(is_transfer=False)
        storage_total = storage_locations.count()

        active_pallets = Pallet.objects.filter(
            status=Pallet.Status.IN_STORAGE,
            location__is_transfer=False,
        ).select_related("location", "loaded_by")
        occupied = active_pallets.count()
        total_units = active_pallets.aggregate(total=Sum("quantity"))["total"] or 0

        row_breakdown = []
        for row in range(1, 6):
            row_total = storage_locations.filter(row=row).count()
            row_occupied = active_pallets.filter(location__row=row).count()
            row_breakdown.append(
                {
                    "row": row,
                    "storage_locations": row_total,
                    "occupied": row_occupied,
                    "free": row_total - row_occupied,
                }
            )

        oldest_pallet = active_pallets.order_by("loaded_at", "id").first()
        recent_movements = Movement.objects.select_related("actor")[:8]

        return Response(
            {
                "storage_locations": storage_total,
                "occupied": occupied,
                "free": storage_total - occupied,
                "total_pallets": occupied,
                "total_units": total_units,
                "utilization_percent": (
                    round(occupied / storage_total * 100, 1)
                    if storage_total
                    else 0.0
                ),
                "row_breakdown": row_breakdown,
                "oldest_pallet": (
                    PalletSerializer(oldest_pallet).data
                    if oldest_pallet
                    else None
                ),
                "recent_movements": MovementSerializer(
                    recent_movements,
                    many=True,
                ).data,
                "generated_at": timezone.now().isoformat(),
            }
        )


class DashboardHistoryView(APIView):
    permission_classes = [IsAuditorOrAdminRole]

    def get(self, request):
        query = HistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        days = query.validated_data["days"]

        today = timezone.localdate()
        start = today - timedelta(days=days - 1)
        snapshots = {
            snapshot.date: snapshot
            for snapshot in OccupancySnapshot.objects.filter(
                date__gte=start,
                date__lte=today,
            )
        }
        occupied_now = Pallet.objects.filter(
            status=Pallet.Status.IN_STORAGE,
            location__is_transfer=False,
        ).count()

        points = []
        for offset in range(days):
            point_date = start + timedelta(days=offset)
            if point_date == today:
                occupied = occupied_now
                free = STORAGE_TOTAL - occupied
                source = "live"
            elif point_date in snapshots:
                snapshot = snapshots[point_date]
                occupied = snapshot.occupied
                free = snapshot.free
                source = "snapshot"
            else:
                occupied = None
                free = None
                source = "missing"

            points.append(
                {
                    "date": point_date.isoformat(),
                    "occupied": occupied,
                    "free": free,
                    "total": STORAGE_TOTAL,
                    "source": source,
                }
            )

        return Response(
            {
                "days": days,
                "window_start": start.isoformat(),
                "window_end": today.isoformat(),
                "points": points,
                "generated_at": timezone.now().isoformat(),
            }
        )
