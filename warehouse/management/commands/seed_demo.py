import os
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from warehouse.models import Location, OccupancySnapshot, Pallet, Shuttle

STORAGE_TOTAL = 24

COLUMNS = ("A", "B", "C", "D", "E")
ROWS = (1, 2, 3, 4, 5)

DEMO_ACCOUNTS = (
    ("EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", User.Role.ADMIN),
    ("EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", User.Role.AUDITOR),
    ("EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD", User.Role.TECHNICIAN),
)

DEMO_PALLETS = (
    ("DEMO-1001", "DEMO-BC-1001", "Steel bearings", 120, "A2"),
    ("DEMO-1002", "DEMO-BC-1002", "Copper wire spools", 48, "B2"),
    ("DEMO-1003", "DEMO-BC-1003", "Hydraulic hoses", 75, "C3"),
    ("DEMO-1004", "DEMO-BC-1004", "Safety gloves", 300, "D4"),
    ("DEMO-1005", "DEMO-BC-1005", "Aluminium sheets", 22, "E5"),
    ("DEMO-1006", "DEMO-BC-1006", "Packaging tape", 640, "A5"),
    ("DEMO-1007", "DEMO-BC-1007", "Ball bearings", 210, "C1"),
    ("DEMO-1008", "DEMO-BC-1008", "Industrial adhesive", 36, "E2"),
)


class Command(BaseCommand):
    help = (
        "Create the 5x5 warehouse grid, the shuttle, demo accounts from EVAL_* "
        "environment variables, and reproducible demo history. Safe to run "
        "repeatedly: accounts are updated in place and demo stock/history is "
        "seeded only once."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        self._seed_locations()
        self._seed_shuttle()
        demo_users = self._seed_users()
        self._seed_pallets(demo_users.get(User.Role.ADMIN))
        self._seed_history()
        self.stdout.write(self.style.SUCCESS("Demo data ready."))

    def _seed_locations(self):
        for row in ROWS:
            for column in COLUMNS:
                code = f"{column}{row}"
                Location.objects.update_or_create(
                    code=code,
                    defaults={
                        "row": row,
                        "column": column,
                        "is_transfer": code == "A1",
                    },
                )
        self.stdout.write(f"Locations: {Location.objects.count()} ensured.")

    def _seed_shuttle(self):
        shuttle, created = Shuttle.objects.get_or_create(
            identifier="SHTL-01",
            defaults={
                "status": Shuttle.Status.IDLE,
                "battery_percent": 87,
            },
        )
        state = "created" if created else "already present"
        self.stdout.write(
            f"Shuttle {shuttle.identifier}: {state} "
            f"({shuttle.status}, {shuttle.battery_percent}% battery)."
        )

    def _seed_users(self):
        users = {}
        for env_username, env_password, role in DEMO_ACCOUNTS:
            username = os.environ.get(env_username, "").strip()
            password = os.environ.get(env_password, "")

            if not username or not password:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping {role} demo account: set {env_username} and "
                        f"{env_password} to create it."
                    )
                )
                continue

            user, created = User.objects.update_or_create(
                username=username,
                defaults={
                    "role": role,
                    "is_active": True,
                    "is_staff": role == User.Role.ADMIN,
                },
            )
            user.set_password(password)
            user.save()
            users[role] = user
            state = "created" if created else "updated"
            self.stdout.write(
                f"Demo {role.lower()} '{username}': {state}."
            )

        if not users:
            self.stdout.write(
                self.style.WARNING(
                    "No demo accounts were created. Set the EVAL_* username and "
                    "password variables before running seed_demo."
                )
            )
        return users

    def _seed_pallets(self, admin_user):
        already_seeded = Pallet.objects.filter(
            pallet_number__startswith="DEMO-"
        ).exists()
        if already_seeded:
            self.stdout.write("Demo pallets: already seeded, leaving stock untouched.")
            return

        locations = {
            location.code: location
            for location in Location.objects.filter(is_transfer=False)
        }

        created_count = 0
        for pallet_number, barcode, item_name, quantity, code in DEMO_PALLETS:
            location = locations.get(code)
            if location is None:
                continue
            if Pallet.objects.filter(
                status=Pallet.Status.IN_STORAGE,
                location=location,
            ).exists():
                continue
            Pallet.objects.create(
                pallet_number=pallet_number,
                barcode=barcode,
                item_name=item_name,
                quantity=quantity,
                location=location,
                status=Pallet.Status.IN_STORAGE,
                loaded_by=admin_user,
            )
            created_count += 1

        self.stdout.write(f"Demo pallets: {created_count} created.")

    def _seed_history(self):
        occupied_now = (
            Pallet.objects.filter(
                status=Pallet.Status.IN_STORAGE,
                location__is_transfer=False,
            ).count()
        )
        base_series = (12, 10, 11, 9, 7)
        today = timezone.localdate()
        created = 0

        for index, occupied in enumerate(base_series):
            offset = 6 - index
            snapshot_date = today - timedelta(days=offset)
            occupied = max(0, min(STORAGE_TOTAL, occupied))
            _, was_created = OccupancySnapshot.objects.get_or_create(
                date=snapshot_date,
                defaults={
                    "occupied": occupied,
                    "free": STORAGE_TOTAL - occupied,
                    "is_seeded": True,
                },
            )
            if was_created:
                created += 1

        # The most recent historical point matches the freshly seeded stock so
        # the chart connects coherently to today's live value.
        yesterday = today - timedelta(days=1)
        previous = max(0, min(STORAGE_TOTAL, occupied_now))
        OccupancySnapshot.objects.get_or_create(
            date=yesterday,
            defaults={
                "occupied": previous,
                "free": STORAGE_TOTAL - previous,
                "is_seeded": True,
            },
        )

        self.stdout.write(
            f"Occupancy history: {created} seeded points ensured "
            f"(today live value: {occupied_now})."
        )
