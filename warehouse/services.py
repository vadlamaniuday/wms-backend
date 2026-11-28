from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from warehouse.exceptions import Conflict
from warehouse.models import Location, Movement, Pallet


def _get_locked_storage_location(code: str, field: str = "destination") -> Location:
    try:
        location = Location.objects.select_for_update().get(code=code)
    except Location.DoesNotExist:
        raise serializers.ValidationError(
            {field: "That storage location does not exist."}
        )
    if location.is_transfer:
        raise serializers.ValidationError(
            {field: "A1 is the transfer point and cannot store a pallet."}
        )
    return location


def load_pallet(
    *,
    actor,
    pallet_number: str,
    barcode: str,
    item_name: str,
    quantity: int,
    destination: str,
) -> Pallet:
    """Palletize at A1 and transfer straight to a free storage location.

    The location row is locked for the duration of the transaction. On
    PostgreSQL concurrent loads for the same cell therefore serialize and the
    second request gets a 409 instead of creating a duplicate placement.
    """

    with transaction.atomic():
        location = _get_locked_storage_location(destination)

        if Pallet.objects.filter(
            location=location,
            status=Pallet.Status.IN_STORAGE,
        ).exists():
            raise Conflict(
                f"Storage location {location.code} is already occupied. "
                "Refresh the map and choose a free location."
            )

        if Pallet.objects.filter(pallet_number=pallet_number).exists():
            raise serializers.ValidationError(
                {"pallet_number": "A pallet with this number already exists."}
            )
        if Pallet.objects.filter(barcode=barcode).exists():
            raise serializers.ValidationError(
                {"barcode": "A pallet with this barcode already exists."}
            )

        try:
            with transaction.atomic():
                pallet = Pallet.objects.create(
                    pallet_number=pallet_number,
                    barcode=barcode,
                    item_name=item_name,
                    quantity=quantity,
                    location=location,
                    status=Pallet.Status.IN_STORAGE,
                    loaded_by=actor,
                )
        except IntegrityError:
            # Covers races that slip past the existence checks. The nested
            # atomic block keeps the outer transaction usable.
            raise Conflict(
                "Another operation changed the warehouse while this load was "
                "being processed. Refresh the map and try again."
            )

        Movement.objects.create(
            kind=Movement.Kind.LOAD,
            pallet=pallet,
            pallet_number=pallet.pallet_number,
            barcode=pallet.barcode,
            item_name=pallet.item_name,
            quantity=pallet.quantity,
            from_location="A1",
            to_location=location.code,
            actor=actor,
        )
        return pallet


def unload_pallet(*, actor, location_code: str) -> Pallet:
    """Return a storage location's pallet to A1 and remove it from stock."""

    with transaction.atomic():
        location = _get_locked_storage_location(location_code, field="location")
        pallet = (
            Pallet.objects.select_for_update()
            .filter(location=location, status=Pallet.Status.IN_STORAGE)
            .first()
        )
        if pallet is None:
            raise serializers.ValidationError(
                {"location": f"Storage location {location.code} is empty."}
            )

        pallet.status = Pallet.Status.REMOVED
        pallet.location = None
        pallet.last_location_code = location.code
        pallet.removed_at = timezone.now()
        pallet.save(
            update_fields=(
                "status",
                "location",
                "last_location_code",
                "removed_at",
            )
        )

        Movement.objects.create(
            kind=Movement.Kind.UNLOAD,
            pallet=pallet,
            pallet_number=pallet.pallet_number,
            barcode=pallet.barcode,
            item_name=pallet.item_name,
            quantity=pallet.quantity,
            from_location=location.code,
            to_location="A1",
            actor=actor,
        )
        return pallet
