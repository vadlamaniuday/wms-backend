from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsTechnicianOrAdminRole

from .models import Location, Pallet
from .serializers import (
    LoadRequestSerializer,
    LocationSerializer,
    PalletSerializer,
    UnloadRequestSerializer,
)
from .services import load_pallet, unload_pallet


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
