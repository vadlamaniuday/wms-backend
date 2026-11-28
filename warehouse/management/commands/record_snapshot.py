from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date

from warehouse.models import OccupancySnapshot, Pallet

STORAGE_TOTAL = 24


class Command(BaseCommand):
    help = (
        "Record the current warehouse occupancy as a daily snapshot. Run this "
        "near the end of each day (for example from a scheduler) so the "
        "auditor history grows automatically. Existing rows are updated."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            help="Snapshot date in YYYY-MM-DD form. Defaults to today (UTC).",
        )

    def handle(self, *args, **options):
        raw_date = options.get("date")
        if raw_date:
            snapshot_date = parse_date(raw_date)
            if snapshot_date is None:
                raise CommandError("--date must be in YYYY-MM-DD form.")
        else:
            snapshot_date = timezone.localdate()

        occupied = Pallet.objects.filter(
            status=Pallet.Status.IN_STORAGE,
            location__is_transfer=False,
        ).count()
        occupied = max(0, min(STORAGE_TOTAL, occupied))

        snapshot, created = OccupancySnapshot.objects.update_or_create(
            date=snapshot_date,
            defaults={
                "occupied": occupied,
                "free": STORAGE_TOTAL - occupied,
                "is_seeded": False,
            },
        )
        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} snapshot for {snapshot.date}: "
                f"{snapshot.occupied} occupied, {snapshot.free} free."
            )
        )
