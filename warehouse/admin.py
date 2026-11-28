from django.contrib import admin

from .models import Location, Movement, OccupancySnapshot, Pallet, Shuttle


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("code", "row", "column", "is_transfer")
    list_filter = ("is_transfer", "row")
    ordering = ("row", "column")
    search_fields = ("code",)


@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display = (
        "pallet_number",
        "barcode",
        "item_name",
        "quantity",
        "location",
        "status",
        "loaded_at",
        "removed_at",
    )
    list_filter = ("status", "location")
    search_fields = ("pallet_number", "barcode", "item_name")
    autocomplete_fields = ("location",)
    readonly_fields = ("loaded_at", "removed_at")


@admin.register(Shuttle)
class ShuttleAdmin(admin.ModelAdmin):
    list_display = ("identifier", "status", "battery_percent", "updated_at")
    list_filter = ("status",)
    search_fields = ("identifier",)


@admin.register(OccupancySnapshot)
class OccupancySnapshotAdmin(admin.ModelAdmin):
    list_display = ("date", "occupied", "free", "is_seeded", "recorded_at")
    list_filter = ("is_seeded",)
    ordering = ("-date",)


@admin.register(Movement)
class MovementAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "kind",
        "pallet_number",
        "from_location",
        "to_location",
        "actor",
    )
    list_filter = ("kind",)
    search_fields = ("pallet_number", "barcode", "item_name")
    readonly_fields = (
        "kind",
        "pallet",
        "pallet_number",
        "barcode",
        "item_name",
        "quantity",
        "from_location",
        "to_location",
        "actor",
        "created_at",
    )

    def has_add_permission(self, request):
        return False
