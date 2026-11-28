from django.conf import settings
from django.db import models
from django.db.models import Q


class Location(models.Model):
    """One cell of the 5x5 warehouse floor.

    `A1` is the transfer point and is deliberately not counted as storage.
    """

    code = models.CharField(max_length=2, unique=True)
    row = models.PositiveSmallIntegerField()
    column = models.CharField(max_length=1)
    is_transfer = models.BooleanField(default=False)

    class Meta:
        ordering = ("row", "column")
        constraints = [
            models.UniqueConstraint(
                fields=("row", "column"),
                name="unique_location_row_column",
            ),
            models.CheckConstraint(
                condition=Q(row__gte=1, row__lte=5),
                name="location_row_between_1_and_5",
            ),
        ]

    def __str__(self) -> str:
        return self.code


class Pallet(models.Model):
    class Status(models.TextChoices):
        IN_STORAGE = "IN_STORAGE", "In storage"
        REMOVED = "REMOVED", "Removed from stock"

    pallet_number = models.CharField(max_length=50, unique=True)
    barcode = models.CharField(max_length=64, unique=True)
    item_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    location = models.ForeignKey(
        Location,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="pallets",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IN_STORAGE,
    )
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="loaded_pallets",
    )
    loaded_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    last_location_code = models.CharField(max_length=2, blank=True)

    class Meta:
        ordering = ("pallet_number",)
        constraints = [
            models.UniqueConstraint(
                fields=("location",),
                condition=Q(status="IN_STORAGE"),
                name="unique_active_pallet_per_location",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="pallet_quantity_at_least_one",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "location")),
        ]

    def __str__(self) -> str:
        return f"{self.pallet_number} - {self.item_name}"


class Shuttle(models.Model):
    class Status(models.TextChoices):
        IDLE = "IDLE", "Idle"
        MOVING = "MOVING", "Moving"
        CHARGING = "CHARGING", "Charging"
        MAINTENANCE = "MAINTENANCE", "Maintenance"

    identifier = models.CharField(max_length=32, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IDLE,
    )
    battery_percent = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("identifier",)
        verbose_name_plural = "shuttles"
        constraints = [
            models.CheckConstraint(
                condition=Q(battery_percent__gte=0, battery_percent__lte=100),
                name="shuttle_battery_between_0_and_100",
            ),
        ]

    def __str__(self) -> str:
        return self.identifier


class OccupancySnapshot(models.Model):
    """End-of-day occupancy for the auditor history chart."""

    date = models.DateField(unique=True)
    occupied = models.PositiveSmallIntegerField()
    free = models.PositiveSmallIntegerField()
    is_seeded = models.BooleanField(default=False)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("date",)
        constraints = [
            models.CheckConstraint(
                condition=Q(occupied__gte=0, occupied__lte=24),
                name="snapshot_occupied_between_0_and_24",
            ),
            models.CheckConstraint(
                condition=Q(free__gte=0, free__lte=24),
                name="snapshot_free_between_0_and_24",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date}: {self.occupied} occupied / {self.free} free"


class Movement(models.Model):
    class Kind(models.TextChoices):
        LOAD = "LOAD", "Load"
        UNLOAD = "UNLOAD", "Unload"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    pallet = models.ForeignKey(
        Pallet,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="movements",
    )
    pallet_number = models.CharField(max_length=50)
    barcode = models.CharField(max_length=64)
    item_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    from_location = models.CharField(max_length=2)
    to_location = models.CharField(max_length=2)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movements",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=("-created_at",)),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.pallet_number} {self.from_location}->{self.to_location}"
