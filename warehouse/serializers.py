from rest_framework import serializers

from warehouse.models import Location, Movement, Pallet, Shuttle


class PalletSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Pallet
        fields = (
            "id",
            "pallet_number",
            "item_name",
            "quantity",
            "loaded_at",
        )
        read_only_fields = fields


class PalletSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    loaded_by = serializers.SerializerMethodField()

    class Meta:
        model = Pallet
        fields = (
            "id",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "status",
            "location",
            "loaded_by",
            "loaded_at",
            "removed_at",
            "last_location_code",
        )
        read_only_fields = fields

    def get_location(self, obj):
        return obj.location.code if obj.location else None

    def get_loaded_by(self, obj):
        return obj.loaded_by.username if obj.loaded_by else None


class LocationSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    pallet = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = (
            "code",
            "row",
            "column",
            "is_transfer",
            "status",
            "pallet",
        )
        read_only_fields = fields

    def _active_pallet(self, obj):
        prefetched = getattr(obj, "active_pallets", None)
        if prefetched is not None:
            return prefetched[0] if prefetched else None
        return (
            Pallet.objects.filter(
                location=obj,
                status=Pallet.Status.IN_STORAGE,
            )
            .select_related("location")
            .first()
        )

    def get_status(self, obj):
        if obj.is_transfer:
            return "transfer"
        return "occupied" if self._active_pallet(obj) else "free"

    def get_pallet(self, obj):
        pallet = self._active_pallet(obj)
        if pallet is None:
            return None
        return PalletSummarySerializer(pallet).data


class LoadRequestSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(
        max_length=50,
        trim_whitespace=True,
    )
    barcode = serializers.CharField(
        max_length=64,
        trim_whitespace=True,
    )
    item_name = serializers.CharField(
        max_length=120,
        trim_whitespace=True,
    )
    quantity = serializers.IntegerField(min_value=1, max_value=100_000)
    destination = serializers.CharField(
        max_length=2,
        trim_whitespace=True,
    )

    def validate_destination(self, value):
        code = value.strip().upper()
        if code == "A1":
            raise serializers.ValidationError(
                "A1 is the transfer point and cannot be a load destination."
            )
        if not Location.objects.filter(code=code, is_transfer=False).exists():
            raise serializers.ValidationError(
                "Choose an existing storage location such as B2."
            )
        return code


class UnloadRequestSerializer(serializers.Serializer):
    location = serializers.CharField(
        max_length=2,
        trim_whitespace=True,
    )

    def validate_location(self, value):
        code = value.strip().upper()
        if code == "A1":
            raise serializers.ValidationError(
                "A1 is the transfer point; there is no storage pallet to unload."
            )
        if not Location.objects.filter(code=code, is_transfer=False).exists():
            raise serializers.ValidationError(
                "Choose an existing storage location such as B2."
            )
        return code


class ShuttleSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Shuttle
        fields = (
            "id",
            "identifier",
            "status",
            "status_display",
            "battery_percent",
            "updated_at",
        )
        read_only_fields = fields


class MovementSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(
        source="get_kind_display",
        read_only=True,
    )
    actor = serializers.SerializerMethodField()

    class Meta:
        model = Movement
        fields = (
            "id",
            "kind",
            "kind_display",
            "pallet_number",
            "barcode",
            "item_name",
            "quantity",
            "from_location",
            "to_location",
            "actor",
            "created_at",
        )
        read_only_fields = fields

    def get_actor(self, obj):
        return obj.actor.username if obj.actor else None


class HistoryQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(
        min_value=1,
        max_value=30,
        required=False,
        default=7,
    )
