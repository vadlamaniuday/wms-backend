from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from warehouse.models import (
    Location,
    OccupancySnapshot,
    Pallet,
    Shuttle,
)


class WarehouseApiTestCase(APITestCase):
    """Shared warehouse fixture used by the API test suites."""

    @classmethod
    def setUpTestData(cls):
        locations = [
            Location(
                code=f"{column}{row}",
                row=row,
                column=column,
                is_transfer=f"{column}{row}" == "A1",
            )
            for row in range(1, 6)
            for column in "ABCDE"
        ]
        Location.objects.bulk_create(locations)

        cls.admin = User.objects.create_user(
            username="admin_user",
            password="AdminPass-2026!",
            role=User.Role.ADMIN,
        )
        cls.auditor = User.objects.create_user(
            username="auditor_user",
            password="AuditorPass-2026!",
            role=User.Role.AUDITOR,
        )
        cls.technician = User.objects.create_user(
            username="tech_user",
            password="TechPass-2026!",
            role=User.Role.TECHNICIAN,
        )

        cls.occupied = Location.objects.get(code="C3")
        cls.free = Location.objects.get(code="B2")
        cls.empty = Location.objects.get(code="D4")
        cls.demo_pallet = Pallet.objects.create(
            pallet_number="DEMO-1",
            barcode="BC-DEMO-1",
            item_name="Demo item",
            quantity=5,
            location=cls.occupied,
            loaded_by=cls.technician,
        )

        cls.shuttle = Shuttle.objects.create(
            identifier="SHTL-01",
            status=Shuttle.Status.IDLE,
            battery_percent=87,
        )

        today = timezone.localdate()
        for offset, occupied in zip(range(1, 7), (8, 9, 10, 11, 12, 13)):
            OccupancySnapshot.objects.create(
                date=today - timedelta(days=offset),
                occupied=occupied,
                free=24 - occupied,
                is_seeded=True,
            )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)
